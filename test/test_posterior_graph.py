#!/usr/bin/env python3
"""posterior_graph track: the contract, the reference sampler's identifiability, and the scoring and its gates.

The graph is built so the answer is known without running anything:
  R   shared by plasmids P1 (R x) and P2 (R y), three copies each, truth = two plasmids
  R2  shared the same way, but truth = ONE plasmid, the concatemer (R2 x2 R2 y2)
  b   a switch with a dead-end spur: only one closed walk exists, so nothing is ambiguous
Segment copy numbers are identical whether R is two plasmids or one concatemer, so no depth can tell them
apart: a tool that is sure about R or R2 is guessing, and a tool that abstains there is right.
"""
import copy
import csv
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import flow_posterior as fp  # noqa: E402
import posterior_graph as pg  # noqa: E402
import posterior_graph_score as ps  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    if not ok:
        FAILED.append(name)
        print(f"FAIL {name} {detail}")


GFA = """H\tVN:Z:1.0
S\tC1\t*\tLN:i:200000\tdp:f:50
S\tC2\t*\tLN:i:150000\tdp:f:50
L\tC1\t+\tC2\t+\t0M
L\tC2\t+\tC1\t+\t0M
S\tR\t*\tLN:i:1000\tdp:f:300
S\tx\t*\tLN:i:3000\tdp:f:150
S\ty\t*\tLN:i:4000\tdp:f:150
L\tR\t+\tx\t+\t0M
L\tx\t+\tR\t+\t0M
L\tR\t+\ty\t+\t0M
L\ty\t+\tR\t+\t0M
S\tR2\t*\tLN:i:1000\tdp:f:200
S\tx2\t*\tLN:i:2500\tdp:f:100
S\ty2\t*\tLN:i:3500\tdp:f:100
L\tR2\t+\tx2\t+\t0M
L\tx2\t+\tR2\t+\t0M
L\tR2\t+\ty2\t+\t0M
L\ty2\t+\tR2\t+\t0M
S\ta\t*\tLN:i:2000\tdp:f:200
S\tb\t*\tLN:i:1000\tdp:f:200
S\tc\t*\tLN:i:3000\tdp:f:200
S\td\t*\tLN:i:500\tdp:f:200
L\ta\t+\tb\t+\t0M
L\tb\t+\tc\t+\t0M
L\tc\t+\ta\t+\t0M
L\tb\t+\td\t+\t0M
"""
TRUTH = [("P1", 1, "R+"), ("P1", 2, "x+"), ("P2", 1, "R+"), ("P2", 2, "y+"),
         ("P5", 1, "R2+"), ("P5", 2, "x2+"), ("P5", 3, "R2+"), ("P5", 4, "y2+"),
         ("P3", 1, "a+"), ("P3", 2, "b+"), ("P3", 3, "c+"), ("chromosome", 1, "C1+"), ("chromosome", 2, "C2+")]
FAST = dict(fp.defaults(), steps=20000, burn=4000, thin=40, chains=4)
SEED = int(os.environ.get("PB_TEST_SEED", "1"))

# --- selective accuracy and calibration, on numbers worked by hand -------------------------------------------
acc, area = ps.selective([(0.1, True), (0.2, True), (0.3, True), (0.4, True), (0.9, False)])
check("accuracy at 80% coverage drops the one uncertain wrong item", abs(acc - 1.0) < 1e-9, acc)
check("area under the risk-coverage curve is the mean risk", abs(area - 0.04) < 1e-9, area)
acc, area = ps.selective([(0.5, True), (0.5, False)])
check("tied uncertainty cannot be split: the pair is taken together", abs(acc - 0.5) < 1e-9 and abs(area - 0.5) < 1e-9, (acc, area))
check("a perfectly calibrated set has no calibration error", abs(ps.ece([(1.0, 1), (1.0, 1), (0.0, 0)])) < 1e-9)
check("p = 0.8 when half are true is 0.3 off", abs(ps.ece([(0.8, 1), (0.8, 0)]) - 0.3) < 1e-9)
check("entropy: one class is 0, two equal classes is 1", pg.norm_entropy([5]) == 0.0 and abs(pg.norm_entropy([3, 3]) - 1.0) < 1e-9)
walk = ("b+", "a+", "c-", "a+", "d+")  # a repeated node: the rotation must still be chosen the same way
rotations = [walk[i:] + walk[:i] for i in range(len(walk))]
check("a circular walk has one spelling under rotation and reverse complement",
      len({fp.canonical_walk(w) for w in rotations} | {fp.canonical_walk(fp.reverse_complement(w)) for w in rotations}) == 1)
check("a junction and its reverse complement have one spelling", pg.canon_triple("a+", "b+", "c+") == pg.canon_triple("c-", "b-", "a-"))

with tempfile.TemporaryDirectory() as tmp:
    def path(name):
        return os.path.join(tmp, name)

    with open(path("g.gfa"), "w") as f:
        f.write(GFA)
    with open(path("truth.tsv"), "w") as f:
        f.write("plasmid\torder\tnode\n" + "".join(f"{a}\t{b}\t{c}\n" for a, b, c in TRUTH))
    graph = pg.read_gfa(path("g.gfa"))

    # --- the graph -----------------------------------------------------------------------------------------
    check("switches are the segments with more than one way in or out", graph.switches() == ["R", "R2", "b"], graph.switches())
    check("R has four junctions (two ways in times two out)", len(graph.junctions_at("R")) == 4)
    check("the digest is the file's SHA-256", graph.digest.startswith("sha256:") and len(graph.digest) == 71)

    # --- the sampler: identifiability ------------------------------------------------------------------------
    doc = fp.run(graph, "oracle", FAST, seed=SEED)
    problems = pg.validate(doc, graph)
    check("the sampler's file follows the contract", not problems, problems[:3])
    check("six simple cycles: the chromosome, four plasmid loops and a-b-c", doc["diagnostics"]["simple_cycles"] == 6, doc["diagnostics"])
    check("pairs of loops that meet are joined into concatemers", doc["diagnostics"]["compound_walks"] == 2, doc["diagnostics"])
    check("enumeration was not cut short and the chains agree", not doc["diagnostics"]["enumeration_truncated"] and doc["diagnostics"]["converged"], doc["diagnostics"])
    sw = {s["unitig_id"]: s for s in doc["switches"]}
    check("shared repeat R: the data cannot resolve it, so it abstains", sw["R"]["abstain"] and sw["R"]["switch_entropy"] >= 0.5, sw["R"])
    check("shared repeat R2 abstains too", sw["R2"]["abstain"] and sw["R2"]["switch_entropy"] >= 0.5, sw["R2"])
    check("the unique switch b is locked with entropy 0", not sw["b"]["abstain"] and sw["b"]["switch_entropy"] == 0.0, sw["b"])
    check("the parsimony prior hides the ambiguity: posterior entropy is below the equivalence entropy",
          sw["R"]["posterior_entropy"] < sw["R"]["switch_entropy"] and sw["R2"]["posterior_entropy"] < sw["R2"]["switch_entropy"], (sw["R"], sw["R2"]))
    jun = {pg.canon_triple(j["prev"], j["node"], j["next"]): j for j in doc["junctions"]}
    lock = jun[("a+", "b+", "c+")]
    check("the locked junction has probability 1", lock["p"] == 1.0 and lock["locked"])
    for t in graph.junctions_at("R"):
        check(f"at an abstained switch p is the equivalence marginal, not the prior's ({t})", t in jun and jun[t]["p"] == jun[t]["p_equivalence"] and not jun[t]["locked"])
    check("nothing at R is declared certain", all(0.2 < jun[t]["p"] < 0.95 for t in graph.junctions_at("R")), [jun[t]["p"] for t in graph.junctions_at("R")])
    check("the MAP walks are closed plasmids, not the chromosome", all("C1" not in r["unitigs"] for r in doc["replicons"]) and len(doc["replicons"]) == 3, [r["unitigs"] for r in doc["replicons"]])
    check("each replicon says which of its switches abstain", sum(len(r["abstain_regions"]) for r in doc["replicons"]) == 2)
    again = fp.run(graph, "oracle", FAST, seed=SEED)
    check("the same seed gives the same file", json.dumps(again, sort_keys=True) == json.dumps(doc, sort_keys=True))

    # --- physical links identify what depth cannot ----------------------------------------------------------
    links = {pg.canon_triple("x+", "R+", "x+"): 12.0, pg.canon_triple("y+", "R+", "y+"): 12.0,
             pg.canon_triple("x+", "R+", "y+"): 0.0, pg.canon_triple("y+", "R+", "x+"): 0.0}
    linked = fp.run(graph, "oracle", FAST, links=links, seed=SEED)
    lsw = {s["unitig_id"]: s for s in linked["switches"]}
    ljun = {pg.canon_triple(j["prev"], j["node"], j["next"]): j for j in linked["junctions"]}
    check("long reads that cross R and show only x-R-x and y-R-y resolve it", lsw["R"]["switch_entropy"] < 0.3 and not lsw["R"]["abstain"], lsw["R"])
    lp = lambda t: ljun[t]["p"] if t in ljun else 0.0  # noqa: E731  (a junction no sample uses is not listed: p = 0)
    check("... and the cross pairings fall to near zero", lp(pg.canon_triple("x+", "R+", "y+")) < 0.2 and lp(pg.canon_triple("y+", "R+", "x+")) < 0.2
          and lp(pg.canon_triple("x+", "R+", "x+")) > 0.8 and lp(pg.canon_triple("y+", "R+", "y+")) > 0.8, {k: v["p"] for k, v in ljun.items() if k[1].startswith("R+")})
    check("R2 still abstains, since no link was given for it", lsw["R2"]["abstain"])

    # --- enumeration cut short: every switch abstains --------------------------------------------------------
    cut = fp.run(graph, "oracle", dict(FAST, max_cycles=2), seed=SEED)
    check("a truncated enumeration is flagged and abstains everywhere", cut["diagnostics"]["enumeration_truncated"] and all(s["abstain"] for s in cut["switches"]), cut["diagnostics"])
    check("... and the file still validates", not pg.validate(cut, graph))

    with open(path("dup.gfa"), "w") as f:
        f.write("S\tu\t*\tLN:i:10\nS\tu\t*\tLN:i:20\n")
    try:
        pg.read_gfa(path("dup.gfa"))
        check("a segment defined twice is refused", False)
    except ValueError as exc:
        check("a segment defined twice is refused", "twice" in str(exc))

    # --- no cycle at all: a valid file that says no plasmid -----------------------------------------------------
    with open(path("line.gfa"), "w") as f:
        f.write("S\tu\t*\tLN:i:90000\tdp:f:40\nS\tv\t*\tLN:i:60000\tdp:f:40\nL\tu\t+\tv\t+\t0M\n")
    line = pg.read_gfa(path("line.gfa"))
    empty = fp.run(line, "line", FAST)
    check("a graph with no closed walk gives a valid file with no replicon", not pg.validate(empty, line) and empty["replicons"] == [] and empty["posterior_samples"] >= 1)

    # --- the contract rejects what it must -----------------------------------------------------------------
    def broken(mutate):
        d = copy.deepcopy(doc)
        mutate(d)
        return pg.validate(d, graph)

    check("a different graph is refused", broken(lambda d: d.update(graph_digest="sha256:" + "0" * 64)))
    check("an unknown segment is refused", broken(lambda d: d["junctions"][0].update(node="nope+")))
    check("a junction that does not follow the links is refused", broken(lambda d: d["junctions"][0].update(prev="C1+", node="R+", next="x+")))
    check("p above 1 is refused", broken(lambda d: d["junctions"][0].update(p=1.2)))
    check("the same junction listed twice is refused", broken(lambda d: d["junctions"].append(dict(d["junctions"][0]))))
    check("a missing orientation is refused", broken(lambda d: d["junctions"][0].update(prev="x")))
    check("a copy-number estimate outside its interval is refused", broken(lambda d: d["replicons"][0].update(copy_number_ci95=[9.0, 10.0])))
    check("an entropy above 1 is refused", broken(lambda d: d["switches"][0].update(switch_entropy=1.5)))
    check("a wrong contract name is refused", broken(lambda d: d.update(contract="other/1")))

    # --- scoring: who is rewarded and who is caught --------------------------------------------------------
    truth_walks = ps.read_truth_walks(path("truth.tsv"), graph)
    truth_j, passes, _ = ps.truth_tables(truth_walks)
    check("truth passes R twice and b once", passes["R"] == 2 and passes["b"] == 1)

    def make(probs, unc):
        d = copy.deepcopy(doc)
        d["junctions"] = [{"prev": t[0], "node": t[1], "next": t[2], "p": p} for t, p in probs.items()]
        d["switches"] = [{"unitig_id": u, "switch_entropy": e} for u, e in unc.items()]
        d["replicons"], d["diagnostics"] = [], {}
        return d

    def at(u):
        return graph.junctions_at(u)

    T = pg.canon_triple
    both_plasmids = {T("x+", "R+", "x+"), T("y+", "R+", "y+"), T("x2+", "R2+", "x2+"), T("y2+", "R2+", "y2+")}
    # wrong at both repeats: R is two plasmids (so the cross pairings are a chimera) and R2 is one concatemer (so two plasmids are wrong)
    wrong_both = {T("x+", "R+", "y+"), T("y+", "R+", "x+"), T("x2+", "R2+", "x2+"), T("y2+", "R2+", "y2+")}
    resolved_b = {("a+", "b+", "c+"): 1.0, ("a+", "b+", "d+"): 0.0}
    tools = {
        "sampler": doc,
        # always answers "two plasmids" and is sure: right at R, wrong at R2
        "guesser": make({**resolved_b, **{t: (1.0 if t in both_plasmids else 0.0) for u in ("R", "R2") for t in at(u)}}, {"R": 0.0, "R2": 0.0, "b": 0.0}),
        # is sure, and wrong at both: a fabricated chimera at R and a split concatemer at R2
        "hallucinator": make({**resolved_b, **{t: (1.0 if t in wrong_both else 0.0) for u in ("R", "R2") for t in at(u)}}, {"R": 0.0, "R2": 0.0, "b": 0.0}),
        # honest about R and R2, resolves b
        "calibrated": make({**resolved_b, **{t: 0.5 for u in ("R", "R2") for t in at(u)}}, {"R": 0.9, "R2": 0.9, "b": 0.0}),
        # abstains on everything, including what can be resolved
        "abstainer": make({t: 0.5 for u in ("R", "R2", "b") for t in at(u)}, {"R": 1.0, "R2": 1.0, "b": 1.0}),
    }
    for name, d in tools.items():
        with open(path(name + ".json"), "w") as f:
            json.dump(d, f)
        check(f"{name}'s file follows the contract", not pg.validate(d, graph), pg.validate(d, graph)[:2])
    bad = copy.deepcopy(doc)
    bad["graph_digest"] = "sha256:" + "1" * 64
    with open(path("wrongdigest.json"), "w") as f:
        json.dump(bad, f)
    cmd = [sys.executable, os.path.join(ROOT, "python", "posterior_graph_score.py"), "--gfa", path("g.gfa"), "--truth-walks", path("truth.tsv"),
           "--out", path("s.tsv"), "--junctions-out", path("j.tsv"), "--plasmids-out", path("p.tsv")]
    for name in list(tools) + ["wrongdigest"]:
        cmd += ["--pred", f"{name}={path(name + '.json')}"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    check("the scorer runs", r.returncode == 0, r.stderr)
    rows = {(x["tool"], x["stratum"]): x for x in csv.DictReader(open(path("s.tsv")), delimiter="\t")}
    num = lambda tool, stratum, col: float(rows[(tool, stratum)][col])  # noqa: E731
    check("a file for a different graph is not scored", rows[("wrongdigest", "all")]["status"] == "invalid")
    check("three items: R and R2 are repeat-ambiguous, b is unique", rows[("sampler", "all")]["n_items"] == "3" and rows[("sampler", "repeat_ambiguous")]["n_items"] == "2" and rows[("sampler", "unique")]["n_items"] == "1")
    check("the sampler (equivalence masks, no links) passes every gate", rows[("sampler", "all")]["gate_pass"] == "yes", rows[("sampler", "all")])
    check("calibrated abstention passes too", rows[("calibrated", "all")]["gate_pass"] == "yes")
    check("the guesser is sure at R and R2 and wrong at R2: half of its sure answers are wrong", num("guesser", "repeat_ambiguous", "false_certainty_rate") == 0.5)
    check("a lucky guess is not rewarded: calibrated p = 0.5 beats the guesser's Brier on the ambiguous switches",
          num("calibrated", "repeat_ambiguous", "brier") < num("guesser", "repeat_ambiguous", "brier"), (num("calibrated", "repeat_ambiguous", "brier"), num("guesser", "repeat_ambiguous", "brier")))
    check("the guesser fails the false-certainty gate", rows[("guesser", "all")]["gate_chimera"] == "no" and rows[("guesser", "all")]["gate_pass"] == "no")
    check("the hallucinator is wrong every time it is sure", num("hallucinator", "repeat_ambiguous", "false_certainty_rate") == 1.0)
    check("the hallucinator has the worst Brier of all", all(num("hallucinator", "all", "brier") > num(t, "all", "brier") for t in ("sampler", "calibrated", "guesser")))
    check("the abstainer fails coverage and recall on what could be resolved", rows[("abstainer", "all")]["gate_coverage"] == "no" and rows[("abstainer", "all")]["gate_recall"] == "no" and rows[("abstainer", "all")]["gate_pass"] == "no")
    check("abstaining recalls nothing", num("abstainer", "unique", "locked_recall") == 0.0)
    check("no row carries a rank", "rank" not in rows[("sampler", "all")])
    plasmids = {(x["tool"], x["plasmid"]): x for x in csv.DictReader(open(path("p.tsv")), delimiter="\t")}
    check("per plasmid: abstained at R for the sampler, wrong for the hallucinator, resolved at b",
          plasmids[("sampler", "P1")]["status"] == "abstained" and plasmids[("hallucinator", "P5")]["status"] == "wrong" and plasmids[("sampler", "P3")]["status"] == "resolved"
          and plasmids[("sampler", "P1")]["stratum"] == "repeat_ambiguous" and plasmids[("sampler", "P3")]["stratum"] == "unique",
          {k: v["status"] for k, v in plasmids.items() if k[0] in ("sampler", "hallucinator")})

    # --- an uncertainty derived from p when the file has no switch table -----------------------------------------
    nosw = copy.deepcopy(tools["calibrated"])
    del nosw["switches"]
    probs, items, _o = ps.score_tool(graph, nosw, truth_walks, 0.5)
    byu = {it["u"]: it for it in items}
    check("without a switch table, p = 0.5 is maximal uncertainty and p = 1 is none", byu["R"]["unc"] == 1.0 and byu["b"]["unc"] == 0.0)

    # --- the command line ------------------------------------------------------------------------------------
    out = path("cli.json")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "python", "flow_posterior.py"), "--gfa", path("g.gfa"), "--sample", "cli", "--out", out,
                        "--steps", "6000", "--burn", "1500", "--thin", "30", "--chains", "3"], capture_output=True, text=True)
    check("flow_posterior writes a file", r.returncode == 0 and os.path.exists(out), r.stderr)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "python", "posterior_graph.py"), out, "--gfa", path("g.gfa")], capture_output=True, text=True)
    check("the validator accepts it", r.returncode == 0 and "OK" in r.stdout, r.stdout + r.stderr)
    json.dump(dict(json.load(open(out)), graph_digest="sha256:" + "2" * 64), open(path("tamper.json"), "w"))
    r = subprocess.run([sys.executable, os.path.join(ROOT, "python", "posterior_graph.py"), path("tamper.json"), "--gfa", path("g.gfa")], capture_output=True, text=True)
    check("the validator rejects a file for another graph", r.returncode == 1 and "INVALID" in r.stdout)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "python", "flow_posterior.py"), "--gfa", path("missing.gfa"), "--sample", "x", "--out", out], capture_output=True, text=True)
    check("a missing graph is an error, not a crash", r.returncode == 2 and "ERROR" in r.stderr)


# --- regression: `converged` must never ignore a replicon's copy number -----------------------------------------
# The first version judged convergence by the switches alone. A graph with no switch has none to judge, so chains that had not settled on a
# plasmid's copy number still reported converged: true.
check("copy-number spread: chains at 2 and 8 copies differ by 0.75", abs(fp.copy_spread({"chain_copies": [{0: [2, 2, 2]}, {0: [8, 8, 8]}]}, [0]) - 0.75) < 1e-9)
check("copy-number spread: chains that agree give 0", fp.copy_spread({"chain_copies": [{0: [4, 4]}, {0: [4, 4]}]}, [0]) == 0.0)
check("one chain cannot disagree with itself", fp.copy_spread({"chain_copies": [{0: [4, 4]}]}, [0]) == 0.0)
check("agreeing junctions do not excuse a copy-number disagreement", not fp.is_converged(0.0, 0.0, 0.75, 0.2))
check("every term can break convergence", not fp.is_converged(0.5, 0.0, 0.0, 0.2) and not fp.is_converged(0.0, 0.5, 0.0, 0.2))
check("all three within tolerance converges", fp.is_converged(0.1, 0.1, 0.1, 0.2))
NOSWITCH = ("S\tC1\t*\tLN:i:200000\tdp:f:50\nS\tC2\t*\tLN:i:150000\tdp:f:50\nL\tC1\t+\tC2\t+\t0M\nL\tC2\t+\tC1\t+\t0M\n"
            "S\tp0\t*\tLN:i:3000\tdp:f:400\nS\tp1\t*\tLN:i:4000\tdp:f:400\nL\tp0\t+\tp1\t+\t0M\nL\tp1\t+\tp0\t+\t0M\n")
with tempfile.TemporaryDirectory() as tmp:
    with open(os.path.join(tmp, "noswitch.gfa"), "w") as f:
        f.write(NOSWITCH)
    g0 = pg.read_gfa(os.path.join(tmp, "noswitch.gfa"))
    check("the regression graph has no switch", g0.switches() == [])
    unsettled = 0
    for seed in range(1, 13):
        d = fp.run(g0, "noswitch", dict(fp.defaults(), steps=60, burn=10, thin=5, chains=4), seed=seed)["diagnostics"]
        check(f"seed {seed}: no switch, so no junction can disagree", d["chain_disagreement_posterior"] == 0.0 and d["chain_disagreement_equivalence"] == 0.0)
        check(f"seed {seed}: converged is exactly 'copy numbers agree'", d["converged"] == (d["copy_number_disagreement"] <= 0.2), d)
        if d["copy_number_disagreement"] > 0.2:
            unsettled += 1
            check(f"seed {seed}: unsettled copy numbers are not reported as converged", d["converged"] is False, d)
    check("short chains do leave copy numbers unsettled on some seeds (the case being guarded)", unsettled >= 1, unsettled)

# --- degraded and malformed input: clean errors, never a traceback ---------------------------------------------------
PY = sys.executable


def cli(script, *args, env=None):
    return subprocess.run([PY, os.path.join(ROOT, "python", script), *args], capture_output=True, text=True, env=dict(os.environ, **(env or {})))


def clean(r, code, label, words=()):
    check(f"{label}: exit {code}", r.returncode == code, (r.returncode, r.stdout[-200:], r.stderr[-300:]))
    check(f"{label}: no traceback", "Traceback" not in r.stderr, r.stderr[-300:])
    for w in words:
        check(f"{label}: says {w!r}", w in r.stderr + r.stdout, (r.stdout[-200:], r.stderr[-300:]))


with tempfile.TemporaryDirectory() as tmp:
    def path(name):
        return os.path.join(tmp, name)

    def put(name, text):
        with open(path(name), "w", newline="") as f:
            f.write(text)
        return path(name)

    good_gfa = put("good.gfa", GFA)
    walks_tsv = put("truth.tsv", "plasmid\torder\tnode\n" + "".join(f"{a}\t{b}\t{c}\n" for a, b, c in TRUTH))
    out = path("o.json")
    fast = ["--steps", "6000", "--burn", "1500", "--thin", "30", "--chains", "3"]
    # the sampler
    clean(cli("flow_posterior.py", "--gfa", path("absent.gfa"), "--sample", "x", "--out", out), 2, "sampler, graph missing", ("ERROR",))
    clean(cli("flow_posterior.py", "--gfa", put("empty.gfa", ""), "--sample", "x", "--out", out), 2, "sampler, empty graph", ("single-copy depth",))
    clean(cli("flow_posterior.py", "--gfa", put("badS.gfa", "S\tonly\n"), "--sample", "x", "--out", out), 2, "sampler, a segment with no sequence", ("GFA line 1",))
    clean(cli("flow_posterior.py", "--gfa", put("badL.gfa", "S\ta\t*\tLN:i:5\tdp:f:9\nL\ta\t+\tzz\t+\t0M\n"), "--sample", "x", "--out", out), 2, "sampler, a link to a missing segment", ("zz",))
    clean(cli("flow_posterior.py", "--gfa", put("nodepth.gfa", "S\ta\t*\tLN:i:5000\nS\tb\t*\tLN:i:5000\nL\ta\t+\tb\t+\t0M\nL\tb\t+\ta\t+\t0M\n"), "--sample", "x", "--out", out), 2,
          "sampler, a graph with no depth", ("single-copy depth",))
    clean(cli("flow_posterior.py", "--gfa", good_gfa, "--sample", "x", "--out", out, "--steps", "100", "--burn", "100"), 2, "sampler, burn-in not shorter than the run", ("--burn",))
    clean(cli("flow_posterior.py", "--gfa", good_gfa, "--sample", "x", "--out", out, "--depth", put("d.tsv", "node\tdepth\nR\tmany\n")), 2, "sampler, a depth table with text for a number")
    clean(cli("flow_posterior.py", "--gfa", good_gfa, "--sample", "x", "--out", out, "--links", put("l.tsv", "prev\tnode\tnext\tsupport\nC1+\tR+\tx+\t3\n")), 2,
          "sampler, a link that is not a junction of the graph", ("not a junction",))
    check("a failed run leaves no output file", not os.path.exists(out))
    # a truncated enumeration: succeeds, says so, and every switch abstains
    cut = path("cut.json")
    r = cli("flow_posterior.py", "--gfa", good_gfa, "--sample", "oracle", "--out", cut, "--max-cycles", "2", *fast)
    clean(r, 0, "sampler, enumeration cut short", ("truncated=True", "switch(es) abstained"))
    cdoc = json.load(open(cut))
    check("the truncated file flags itself and abstains everywhere", cdoc["diagnostics"]["enumeration_truncated"] and all(s["abstain"] for s in cdoc["switches"])
          and all(reg["reason"] == "unreliable_inference" for rep in cdoc["replicons"] for reg in rep["abstain_regions"]))
    check("the truncated file's junctions are all unlocked", all(not j["locked"] for j in cdoc["junctions"]))
    clean(cli("posterior_graph.py", cut, "--gfa", good_gfa), 0, "validator, truncated file", ("OK",))
    other_gfa = put("other.gfa", GFA.replace("LN:i:1000\tdp:f:300", "LN:i:1001\tdp:f:300"))
    clean(cli("posterior_graph.py", cut, "--gfa", other_gfa), 1, "validator, a different graph", ("different graph",))
    clean(cli("posterior_graph.py", put("junk.json", "{not json"), "--gfa", good_gfa), 2, "validator, not JSON", ("ERROR",))
    clean(cli("posterior_graph.py", put("arr.json", "[1, 2]"), "--gfa", good_gfa), 1, "validator, JSON that is not an object", ("INVALID",))
    clean(cli("posterior_graph.py", path("absent.json")), 2, "validator, file missing", ("ERROR",))
    # the scorer
    scored = path("s.tsv")
    base = ["--truth-walks", walks_tsv, "--out", scored]
    clean(cli("posterior_graph_score.py", "--gfa", path("absent.gfa"), *base, "--pred", f"x={cut}"), 2, "scorer, graph missing", ("ERROR",))
    clean(cli("posterior_graph_score.py", "--gfa", good_gfa, "--truth-walks", put("t1.tsv", "plasmid\torder\tnode\nP\t1\tnope+\n"), "--out", scored, "--pred", f"x={cut}"), 2, "scorer, truth names an unknown node", ("not an oriented node",))
    clean(cli("posterior_graph_score.py", "--gfa", good_gfa, "--truth-walks", put("t2.tsv", "plasmid\torder\tnode\nP\t1\tR+\nP\t2\tb+\n"), "--out", scored, "--pred", f"x={cut}"), 2, "scorer, truth steps that are not links", ("not a link",))
    clean(cli("posterior_graph_score.py", "--gfa", good_gfa, "--truth-walks", put("t3.tsv", "plasmid\tnode\nP\tR+\n"), "--out", scored, "--pred", f"x={cut}"), 2, "scorer, truth without an order column", ("order",))
    clean(cli("posterior_graph_score.py", "--gfa", good_gfa, *base, "--pred", f"x={put('notjson.json', 'nope')}"), 2, "scorer, a prediction that is not JSON", ("ERROR",))
    clean(cli("posterior_graph_score.py", "--gfa", good_gfa, *base, "--pred", "x"), 2, "scorer, a --pred without a path", ("tool=JSON",))
    clean(cli("posterior_graph_score.py", "--gfa", good_gfa, *base, "--pred", f"x={path('nowhere.json')}"), 2, "scorer, a prediction file that is missing", ("ERROR",))
    clean(cli("posterior_graph_score.py", "--gfa", good_gfa, *base, "--pred", f"cut={cut}", "--pred", f"wrong={put('w.json', json.dumps({'contract': 'x'}))}"), 0, "scorer, one truncated and one invalid file", ("not scored",))
    rows = list(csv.DictReader(open(scored), delimiter="\t"))
    check("the invalid file gets one invalid row and the truncated file is flagged unreliable",
          [r["status"] for r in rows if r["tool"] == "wrong"] == ["invalid"] and {r["producer_flag"] for r in rows if r["tool"] == "cut"} == {"unreliable"}, rows[:2])
    check("every row says the gates are experimental", {r["gate_status"] for r in rows} == {"experimental"})

    # --- the gates are experimental and gate nothing unless asked -------------------------------------------------------
    gate_rows = [ln.rstrip("\n").split("\t") for ln in open(os.path.join(ROOT, "config", "posterior_graph_gates.tsv")) if ln.strip() and not ln.startswith("#")]
    check("the gate registry lists four gates, every one experimental", [g[0] for g in gate_rows[1:]] == ["tau_low", "min_coverage", "min_recall", "max_false_certainty"]
          and {g[2] for g in gate_rows[1:]} == {"experimental"}, gate_rows)
    check("the scorer reads its defaults from that registry", ps.load_gates() == {"tau_low": 0.5, "min_coverage": 0.5, "min_recall": 0.5, "max_false_certainty": 0.2})
    check("a missing registry falls back to the built-in proposals", ps.load_gates(path("none.tsv")) == ps.GATE_DEFAULTS)
    sure = {"contract": pg.CONTRACT, "sample_id": "oracle", "graph_digest": pg.read_gfa(good_gfa).digest, "posterior_samples": 1, "replicons": [],
            "junctions": [{"prev": "x+", "node": "R+", "next": "y+", "p": 1.0}, {"prev": "y+", "node": "R+", "next": "x+", "p": 1.0},
                          {"prev": "a+", "node": "b+", "next": "c+", "p": 1.0}],
            "switches": [{"unitig_id": "R", "switch_entropy": 0.0}, {"unitig_id": "R2", "switch_entropy": 0.0}, {"unitig_id": "b", "switch_entropy": 0.0}]}
    sure_path = put("sure.json", json.dumps(sure))
    r = cli("posterior_graph_score.py", "--gfa", good_gfa, *base, "--pred", f"sure={sure_path}")
    clean(r, 0, "scorer, a tool that fails a gate, by default", ("would fail: sure", "experimental"))
    clean(cli("posterior_graph_score.py", "--gfa", good_gfa, *base, "--pred", f"sure={sure_path}", "--enforce-gates"), 4, "scorer, the same with --enforce-gates")

    # --- the demo in demo/posterior_graph runs as documented, through the plasbench command ------------------------------------
    demo = os.path.join(ROOT, "demo", "posterior_graph")
    env = dict(os.environ, PYTHONPATH=ROOT)
    post = path("demo.posterior.json")
    steps = ["--steps", "20000", "--burn", "4000", "--thin", "40"]
    run = lambda *a: subprocess.run([PY, "-m", "plasbench", "analysis", *a], capture_output=True, text=True, cwd=ROOT, env=env)  # noqa: E731
    r = run("flow-posterior", "--gfa", "demo/posterior_graph/oracle.gfa", "--sample", "oracle", "--out", post, *steps)
    clean(r, 0, "demo: flow-posterior")
    r = run("posterior-graph-validate", post, "--gfa", "demo/posterior_graph/oracle.gfa")
    clean(r, 0, "demo: posterior-graph-validate", ("OK",))
    r = run("posterior-graph-score", "--gfa", "demo/posterior_graph/oracle.gfa", "--truth-walks", "demo/posterior_graph/oracle_truth_walks.tsv",
            "--pred", f"sampler={post}", "--out", path("demo.tsv"), "--junctions-out", path("demo_j.tsv"), "--plasmids-out", path("demo_p.tsv"))
    clean(r, 0, "demo: posterior-graph-score")
    dsw = {s["unitig_id"]: s["abstain"] for s in json.load(open(post))["switches"]}
    check("demo: the two shared repeats abstain and the unique switch is resolved", dsw == {"R": True, "R2": True, "b": False}, dsw)
    drows = {(r["stratum"]): r for r in csv.DictReader(open(path("demo.tsv")), delimiter="\t")}
    check("demo: the stratified table has all three strata and passes its experimental gates", set(drows) == {"all", "unique", "repeat_ambiguous"} and drows["all"]["gate_pass"] == "yes")
    with open(os.path.join(demo, "oracle.gfa"), "rb") as f:
        check("demo: the graph file has LF line endings (its digest is part of the contract)", b"\r" not in f.read())
    clean(run("posterior-graph-validate", "--help"), 0, "demo: the analysis names resolve")

    # --- the stage-6 job: a data folder, one sample at a time, every failure named -----------------------------------------------
    data, results = path("data"), path("results")
    os.makedirs(os.path.join(data, "oracle", "posterior_graph"))
    os.makedirs(os.path.join(data, "nograph"))
    os.makedirs(os.path.join(data, "nodepth"))
    os.makedirs(os.path.join(data, "big"))
    os.makedirs(os.path.join(data, "stray"))
    os.makedirs(results)
    for name, text in (("oracle/assembly_graph.gfa", GFA), ("nodepth/assembly_graph.gfa", "S\ta\t*\tLN:i:5000\nS\tb\t*\tLN:i:5000\nL\ta\t+\tb\t+\t0M\nL\tb\t+\ta\t+\t0M\n"),
                       ("big/assembly_graph.gfa", GFA), ("stray/assembly_graph.gfa", GFA),
                       ("oracle/truth_walks.tsv", "plasmid\torder\tnode\n" + "".join(f"{a}\t{b}\t{c}\n" for a, b, c in TRUTH))):
        with open(os.path.join(data, *name.split("/")), "w", newline="") as f:
            f.write(text)
    sure_doc = json.loads(open(sure_path).read())
    with open(os.path.join(data, "oracle", "posterior_graph", "sure.json"), "w") as f:
        json.dump(sure_doc, f)
    with open(os.path.join(data, "oracle", "posterior_graph", "broken.json"), "w") as f:
        f.write("{oops")
    with open(os.path.join(data, "stray", "posterior_graph.json"), "w") as f:
        f.write("{}")
    os.makedirs(os.path.join(data, "stray", "posterior_graph"))
    with open(os.path.join(data, "stray", "posterior_graph", "elsewhere.json"), "w") as f:
        json.dump(dict(sure_doc, sample_id="another_sample"), f)
    sheet = put("sheet.tsv", "sample_id\tassembly_accession\noracle\tX\nnograph\t\nnodepth\t\nbig\t\nstray\t\nghost\t\n")
    prefix = os.path.join(results, "benchmark")
    env6 = {"POSTERIOR_GRAPH_STEPS": "9000", "POSTERIOR_GRAPH_CHAINS": "3", "POSTERIOR_GRAPH_MAX_SEGMENTS": "20000"}
    r = cli("posterior_graph_run.py", "--sample-sheet", sheet, "--data-dir", data, "--results-dir", results, "--out-prefix", prefix, env=env6)
    clean(r, 0, "stage 6 job", ("6 sample(s)",))
    status = {(x["sample"], x["producer"]): x for x in csv.DictReader(open(prefix + ".posterior_graph_status.tsv"), delimiter="\t")}
    check("the reference sampler ran on the sample with a graph and its output was scored", status[("oracle", "plasbench-flow-reference")]["status"] == "scored")
    check("a tool-supplied file was validated and scored", status[("oracle", "sure")]["status"] == "scored")
    check("an unreadable tool file is named, not fatal", status[("oracle", "broken")]["status"] == "invalid" and "not readable JSON" in status[("oracle", "broken")]["reason"])
    check("a tool file for another sample is refused", status[("stray", "elsewhere")]["status"] == "invalid" and "folder of sample" in status[("stray", "elsewhere")]["reason"])
    check("a sample with no graph says so", status[("nograph", "plasbench-flow-reference")]["status"] == "no_graph")
    check("a sample in the sheet with no folder says so too", status[("ghost", "plasbench-flow-reference")]["status"] == "no_graph")
    check("a graph with no depth says so", status[("nodepth", "plasbench-flow-reference")]["status"] == "no_depth", status[("nodepth", "plasbench-flow-reference")])
    check("the sampler's file is on disk and valid", not pg.validate(json.load(open(os.path.join(results, "posterior_graph", "oracle.reference.posterior.json"))), pg.read_gfa(good_gfa)))
    switches6 = [x for x in csv.DictReader(open(prefix + ".posterior_switches.tsv"), delimiter="\t") if x["producer"] == "plasbench-flow-reference" and x["sample"] == "oracle"]
    check("the switches table names R and R2 as abstaining and b as resolved", {x["unitig_id"]: x["abstain"] for x in switches6} == {"R": "yes", "R2": "yes", "b": "no"}, switches6)
    scored6 = list(csv.DictReader(open(prefix + ".posterior_graph.tsv"), delimiter="\t"))
    check("the scored table carries the sample, the tool and the experimental gate status", {r["sample"] for r in scored6} == {"oracle"} and {r["tool"] for r in scored6} == {"plasbench-flow-reference", "sure"}
          and {r["gate_status"] for r in scored6} == {"experimental"})
    sure_all = next(r for r in scored6 if r["tool"] == "sure" and r["stratum"] == "all")
    check("the confident tool is flagged by its gate (experimental, not enforced)", sure_all["gate_pass"] == "no")
    for name, fields in (("posterior_graph_status", None), ("posterior_switches", None), ("posterior_graph", ps.SUMMARY_FIELDS), ("posterior_junctions", ps.JUNCTION_FIELDS), ("posterior_plasmids", ps.PLASMID_FIELDS)):
        header = open(prefix + f".{name}.tsv").readline().rstrip("\n").split("\t")
        check(f"{name}.tsv has its columns", bool(header) and (fields is None or header == fields), header)
    r = cli("posterior_graph_run.py", "--sample-sheet", sheet, "--data-dir", data, "--results-dir", results, "--out-prefix", prefix + "2", env=dict(env6, POSTERIOR_GRAPH_MAX_SEGMENTS="3"))
    clean(r, 0, "stage 6 job, graphs above the size limit", ("too_large",))
    clean(cli("posterior_graph_run.py", "--sample-sheet", path("none.tsv"), "--data-dir", data, "--results-dir", results, "--out-prefix", prefix), 2, "stage 6 job, sample sheet missing", ("sample sheet",))
    r = cli("posterior_graph_run.py", "--sample-sheet", put("nocol.tsv", "name\nx\n"), "--data-dir", data, "--results-dir", results, "--out-prefix", prefix + "3")
    clean(r, 0, "stage 6 job, a sheet with no sample_id column does nothing", ("nothing to do",))

# --- robustness: random graphs always give a valid, bounded, repeatable file ---------------------------------------------------
import random  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    for seed in range(1, 9):
        rng = random.Random(seed)
        lines, names = [], []
        for i in range(rng.randint(4, 9)):
            lines.append(f"S\ts{i}\t*\tLN:i:{rng.randint(800, 30000)}\tdp:f:{rng.choice([40, 50, 50, 100, 200, 400])}")
            names.append(f"s{i}")
        for _ in range(rng.randint(len(names), 2 * len(names))):
            a, b = rng.choice(names), rng.choice(names)
            lines.append(f"L\t{a}\t{rng.choice('+-')}\t{b}\t{rng.choice('+-')}\t0M")
        gpath = os.path.join(tmp, f"r{seed}.gfa")
        with open(gpath, "w", newline="") as f:
            f.write("\n".join(lines) + "\n")
        g = pg.read_gfa(gpath)
        params = dict(fp.defaults(), steps=1500, burn=300, thin=20, chains=3, max_cycles=60, max_walks=120, max_bp=10 ** 9)
        d1 = fp.run(g, f"r{seed}", params, seed=seed)
        d2 = fp.run(g, f"r{seed}", params, seed=seed)
        check(f"random graph {seed}: the file follows the contract", not pg.validate(d1, g), pg.validate(d1, g)[:2])
        check(f"random graph {seed}: probabilities and entropies are in [0, 1]", all(0 <= j["p"] <= 1 for j in d1["junctions"]) and all(0 <= s["switch_entropy"] <= 1 for s in d1["switches"]))
        check(f"random graph {seed}: the same seed gives the same file", json.dumps(d1, sort_keys=True) == json.dumps(d2, sort_keys=True))
        check(f"random graph {seed}: every reported walk is a closed walk of the graph",
              all(g.has_edge(rep["walk"][i], rep["walk"][(i + 1) % len(rep["walk"])]) for rep in d1["replicons"] for i in range(len(rep["walk"]))))
        check(f"random graph {seed}: a truncated enumeration is never reported as locked", not d1["diagnostics"]["enumeration_truncated"] or all(s["abstain"] for s in d1["switches"]))

if FAILED:
    print(f"test_posterior_graph: {len(FAILED)} failed")
    sys.exit(1)
print("test_posterior_graph: ok")
