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

if FAILED:
    print(f"test_posterior_graph: {len(FAILED)} failed")
    sys.exit(1)
print("test_posterior_graph: ok")
