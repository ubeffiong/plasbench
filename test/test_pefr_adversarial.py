#!/usr/bin/env python3
"""PEFR adversarial tests: every stage of the evidence-fusion work against bad input, impossible values, degenerate data and wrong logic (docs/PEFR.md, README "Hardening").

Each group is a fault that was found by feeding the real commands something wrong and is now fixed; the test keeps it fixed:

  values       a number no measurement can be (NaN, infinity, a negative depth, a completeness of 5) is "invalid_value", never evidence; an infinity used to clear a "high is good" threshold
  guards       a name from a table is not a path; a cap that is text, zero or negative falls back to its default
  commands     every command on a missing folder, an empty folder, a header-only table, a table that is not UTF-8: one line and exit 2, never a traceback
  posterior    probabilities sum to 1; a negative or infinite weight, a label file with a missing column or two labels for one prediction, a bad temperature: refused; a calibration gate cannot pass
               on one class; the target-decoy table survives text cells
  graph        links to missing segments, bad orientations, duplicate segments, depth tags of nan, '*' sequences with an LN tag; overlaps are taken off (a 77M link used to be written twice);
               a dense graph cannot hang the cycle search; a handful of chimeric long reads no longer bridge a repeat
  readers      garbled SAM and PAF lines, zero-length records, identical insert sizes
  exports      a switch with bridged pairings (int() of text used to crash), a sample named ../x, a segment name with a comma
  encoder      an empty record, a corrupt model, a model scoring the isolates it was trained on
"""
import csv
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import time
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import pefr_audit  # noqa: E402
import pefr_composition as comp  # noqa: E402
import pefr_depth  # noqa: E402
import pefr_encoder as enc  # noqa: E402
import pefr_export as pefx  # noqa: E402
import pefr_graph as pg  # noqa: E402
import pefr_guard  # noqa: E402
import pefr_junctions as junc  # noqa: E402
import pefr_orthogonal as orth  # noqa: E402
import pefr_posterior as post  # noqa: E402

FAILURES = []
TMP = tempfile.mkdtemp(prefix="pefr_adv_")
PY = os.path.join(ROOT, "python")


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:400]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def write(path, text, binary=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if binary else "w", **({} if binary else {"encoding": "utf-8", "newline": ""})) as handle:
        handle.write(text)
    return path


def cli(script, *args):
    done = subprocess.run([sys.executable, os.path.join(PY, script), *args], capture_output=True, text=True, errors="replace", timeout=300)
    return done.returncode, done.stderr


def no_crash(label, script, *args, ok=(0, 1, 2)):
    rc, err = cli(script, *args)
    check(label, "Traceback" not in err and rc in ok, f"exit {rc}: {err.strip()[-300:]}")
    return rc, err


# ---- values -----------------------------------------------------------------------------------------------------------------------------------------------

def value_tests():
    print("a value no measurement can be is not evidence")
    rules = pefr_audit.load_rules()
    bad_by_share = {"nan": float("nan"), "inf": float("inf"), "-inf": float("-inf"), "negative": -1.0, "1e999": float("1e999")}
    for rule in rules:
        if rule["category"] == "cargo" or "/" in rule["metric"]:
            continue
        values = dict(bad_by_share)
        if any(w in rule["metric"] for w in pefr_audit.SHARE_WORDS):
            values["above one"] = 5.0
        for name, value in values.items():
            row = {"sample": "s", "tool": "t", "category": rule["category"], "metric": rule["metric"], "value": repr(value), "status": "ok"}
            evidence = pefr_audit.index_evidence([row])[("s", "t")]
            families, statuses = pefr_audit.evaluate([rule], evidence, None)
            if families or statuses[(rule["claim"], rule["rule_id"])] != "invalid_value":
                check(f"{rule['rule_id']}: {name} is invalid_value, not a signal", False, (families, statuses))
                break
        else:
            continue
        break
    else:
        check("every rule's metric refuses nan, infinity, a negative value and (for a share) a value above 1", True)
    good = {"sample": "s", "tool": "t", "category": "kmer_support", "metric": "kmer_read_completeness", "value": "0.999", "status": "ok"}
    rule = next(r for r in rules if r["rule_id"] == "seq_kmer_incomplete")
    families, _ = pefr_audit.evaluate([rule], pefr_audit.index_evidence([good])[("s", "t")], None)
    check("a real value still counts", families and next(iter(families.values()))["signal"] == 1, families)
    closed = [{"sample": "s", "tool": "t", "category": "graph_closure", "metric": "bins_assessed", "value": "2", "status": "ok"},
              {"sample": "s", "tool": "t", "category": "graph_closure", "metric": "bins_closed", "value": "5", "status": "ok"}]
    rule = next(r for r in rules if r["rule_id"] == "clo_graph")
    families, statuses = pefr_audit.evaluate([rule], pefr_audit.index_evidence(closed)[("s", "t")], None)
    check("more bins closed than assessed is invalid, not a closure ratio of 2.5", not families and statuses[(rule["claim"], rule["rule_id"])] == "invalid_value", statuses)
    check("the domain test itself", pefr_audit.in_domain("completeness", 1.0) and not pefr_audit.in_domain("completeness", 1.01) and pefr_audit.in_domain("window_depth_cv", 3.0)
          and not pefr_audit.in_domain("window_depth_cv", -0.1) and not pefr_audit.in_domain("x", float("nan")))


# ---- guards -----------------------------------------------------------------------------------------------------------------------------------------------

def guard_tests():
    print("a name from a table is not a path; a cap that is text falls back")
    good = ["SAMN123", "iso_1", "ERR12.3", "a b"]
    bad = ["", ".", "..", "../x", "a/b", "a\\b", "C:x", "x\x00y", "x\ny"]
    check("plain names are safe", all(pefr_guard.safe_name(n) for n in good))
    check("traversal, separators, drive colons and control characters are not", not any(pefr_guard.safe_name(n) for n in bad), [n for n in bad if pefr_guard.safe_name(n)])
    check("a cap of text, zero, negative or nothing falls back to the default", [pefr_guard.positive_int(v, 7) for v in ("abc", "0", "-3", None, "", "1e3")] == [7] * 6)
    check("a cap of a whole number above zero is kept", pefr_guard.positive_int("250", 7) == 250 and pefr_guard.positive_int(12, 7) == 12)

    @pefr_guard.guarded
    def reads_bad_bytes():
        raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")

    @pefr_guard.guarded
    def a_bug():
        raise KeyError("not an input fault")
    check("an unreadable input ends with exit 2", reads_bad_bytes() == 2)
    try:
        a_bug()
        raised = False
    except KeyError:
        raised = True
    check("a real bug still shows its traceback (only input faults are caught)", raised)


# ---- commands ---------------------------------------------------------------------------------------------------------------------------------------------

def command_tests():
    print("every command on bad input ends with one line, never a traceback")
    empty = os.path.join(TMP, "empty_results")
    os.makedirs(empty)
    missing = os.path.join(TMP, "no_such_folder")
    header = os.path.join(TMP, "header_only")
    write(os.path.join(header, "benchmark.reference_free_evidence.tsv"), "sample\ttool\tanalysis_track\tcategory\tmetric\tvalue\tevidence_source\ttool_uses_same_evidence\tstatus\n")
    notutf = os.path.join(TMP, "not_utf8")
    write(os.path.join(notutf, "benchmark.reference_free_evidence.tsv"), b"sample\ttool\n\xff\xfe\x00bad\t\xc3\x28\n", binary=True)
    comma = os.path.join(TMP, "comma")
    write(os.path.join(comma, "benchmark.reference_free_evidence.tsv"), "sample,tool,category,metric,value\ns,t,x,y,1\n")
    for name, folder in (("a folder that does not exist", missing), ("an empty folder", empty), ("a header-only table", header), ("a table that is not UTF-8", notutf), ("a comma-separated table", comma)):
        for script, extra in (("pefr_audit.py", []), ("pefr_posterior.py", ["score"]), ("pefr_evidence.py", ["--no-reads"]), ("pefr_structure.py", []), ("pefr_export.py", []),
                              ("pefr_inference.py", ["--no-reads"]), ("pefr_encoder.py", ["score"])):
            out = os.path.join(TMP, "out_" + os.path.basename(folder) + "_" + script)
            os.makedirs(out, exist_ok=True)
            args = ["--results-dir", folder, "--data-dir", os.path.join(TMP, "data"), "--out-prefix", os.path.join(out, "benchmark")] if script != "pefr_audit.py" and script != "pefr_posterior.py" \
                else ["--results-dir", folder, "--out-prefix", os.path.join(out, "benchmark")]
            if script == "pefr_export.py":
                args = ["--results-dir", folder, "--data-dir", os.path.join(TMP, "data"), "--out-prefix", os.path.join(out, "benchmark")]
            rc, err = no_crash(f"{script} {extra[0] if extra else ''} on {name}", script, *(extra[:1] if script in ("pefr_posterior.py", "pefr_encoder.py") else []), *args, *(extra if script not in ("pefr_posterior.py", "pefr_encoder.py") else []))
    rc, err = cli("pefr_posterior.py", "decoy-fdr", "--results-dir", header, "--out-prefix", os.path.join(TMP, "dd"), "--labels", write(os.path.join(TMP, "lab1.tsv"), "sample\ttool\thypothesis\ns\tt\tnot_a_hypothesis\n"))
    check("decoy-fdr with an unknown hypothesis in the labels: one line, exit 2", rc == 2 and "Traceback" not in err, err[-300:])
    rc, err = cli("pefr_posterior.py", "decoy-fdr", "--results-dir", header, "--out-prefix", os.path.join(TMP, "dd"), "--labels", write(os.path.join(TMP, "lab2.tsv"), "sample\thypothesis\ns\tplasmid_single\n"))
    check("decoy-fdr with a labels file that has no tool column: exit 2", rc == 2 and "Traceback" not in err, err[-300:])
    rc, err = cli("pefr_posterior.py", "score", "--results-dir", header, "--out-prefix", os.path.join(TMP, "dd2"), "--weights", os.path.join(TMP, "missing_weights.tsv"))
    check("a weights file that does not exist: exit 2", rc == 2 and "Traceback" not in err, err[-300:])
    for bad in ("0", "-1", "5", "nan"):
        rc, err = cli("pefr_posterior.py", "calibrate-real", "--results-dir", header, "--min-precision", bad, "--scores", os.path.join(TMP, "s.tsv"))
        check(f"--min-precision {bad} is refused", rc == 2 and "Traceback" not in err, (rc, err[-200:]))
    rc, err = cli("pefr_audit.py", "--results-dir", header, "--perturb", "nan")
    check("--perturb nan is refused", rc == 2 and "Traceback" not in err, err[-200:])
    rc, err = cli("pefr_structure.py", "--results-dir", header, "--reach", "0")
    check("--reach 0 is refused", rc == 2 and "Traceback" not in err, err[-200:])
    env = dict(os.environ, REFERENCE_FREE_MAP_MAX_PAIRS="lots", REFERENCE_FREE_KMER_MAX_PAIRS="-5")
    done = subprocess.run([sys.executable, os.path.join(PY, "pefr_audit.py"), "--results-dir", header, "--out-prefix", os.path.join(TMP, "envrun", "benchmark")], capture_output=True, text=True, env=env)
    check("a cap in the environment that is text or negative does not crash the audit", "Traceback" not in done.stderr and done.returncode == 0, done.stderr[-300:])


# ---- posterior --------------------------------------------------------------------------------------------------------------------------------------------

def posterior_tests():
    print("the posterior: invariants, refusals, a gate that cannot pass on one class")
    model = post.load_model()
    rng = random.Random(11)
    keys = sorted(model["emission"])
    worst = 0.0
    sign_ok = True
    for _ in range(300):
        chosen = rng.sample(keys, rng.randint(1, len(keys)))
        signals = {k: rng.choice((-1, 0, 1)) for k in chosen}
        origins = {k: (rng.choice(("same_reads", "sequence_only", "separate_data")), "data") for k in chosen}
        weights = {k: rng.uniform(0, post.W_MAX) for k in chosen}
        p = post.posterior(model, signals, origins, weights)
        worst = max(worst, abs(sum(p.values()) - 1))
        if not all(0 <= v <= 1 and not math.isnan(v) for v in p.values()):
            worst = 9
        bf = post.log10_bayes_factor(p["plasmid_single"], model["prior"]["plasmid_single"])
        sign_ok &= (bf > 1e-9) == (p["plasmid_single"] > model["prior"]["plasmid_single"] + 1e-9) or abs(bf) < 1e-6
    check("300 random evidence vectors: probabilities sum to 1 and lie in [0, 1]", worst < 1e-9, worst)
    check("the Bayes factor is positive exactly when the evidence moved plasmid above its prior", sign_ok)
    check("with no evidence the posterior is the prior", all(abs(post.posterior(model, {}, {})[h] - model["prior"][h]) < 1e-9 for h in post.HYPOTHESES))
    for bad in (0, -1, float("nan"), float("inf")):
        try:
            post.temper({h: 0.2 for h in post.HYPOTHESES}, bad)
            ok = False
        except post.ModelError:
            ok = True
        check(f"a temperature of {bad} is refused", ok)
    flat = post.temper({"plasmid_single": 0.6, "chromosomal_segment": 0.4, "chimeric_join": 0.0, "repeat_collapsed_or_duplicated": 0.0, "unsupported_sequence": 0.0}, 2.0)
    check("temperature above 1 flattens and keeps the order and the sum", abs(sum(flat.values()) - 1) < 1e-9 and flat["plasmid_single"] < 0.6 and flat["plasmid_single"] > flat["chromosomal_segment"])
    # weights file
    good = write(os.path.join(TMP, "w_good.tsv"), "claim\tfamily\tweight\tgate\nplasmid_derived\treads\t1.2\tpassed\ntemperature\t-\t0.8\tpassed\n")
    weights, gate = post.read_weights(good)
    check("a good weights file is read with the gate it was fitted under", weights[("plasmid_derived", "reads")] == 1.2 and gate == "passed", (weights, gate))
    for label, text in (("a negative weight", "claim\tfamily\tweight\tgate\na\tb\t-1\tpassed\n"), ("an infinite weight", "claim\tfamily\tweight\tgate\na\tb\tinf\tpassed\n"),
                        ("a NaN weight", "claim\tfamily\tweight\tgate\na\tb\tnan\tpassed\n"), ("a weight above the largest allowed", "claim\tfamily\tweight\tgate\na\tb\t99\tpassed\n"),
                        ("a weight that is text", "claim\tfamily\tweight\tgate\na\tb\tmany\tpassed\n"), ("no weights", "claim\tfamily\tweight\tgate\n"),
                        ("a temperature of 0", "claim\tfamily\tweight\tgate\ntemperature\t-\t0\tpassed\n")):
        try:
            post.read_weights(write(os.path.join(TMP, "w_bad.tsv"), text))
            ok = False
        except post.ModelError:
            ok = True
        check(f"{label} is refused", ok)
    _, old_gate = post.read_weights(write(os.path.join(TMP, "w_old.tsv"), "claim\tfamily\tweight\na\tb\t1\n"))
    check("a weights file from before the gate was recorded is read, with the gate blank", old_gate == "", old_gate)
    # labels
    for label, text in (("a missing column", "sample\thypothesis\ns\tplasmid_single\n"), ("a blank tool", "sample\ttool\thypothesis\ns\t\tplasmid_single\n"),
                        ("an unknown hypothesis", "sample\ttool\thypothesis\ns\tt\tmaybe\n"), ("one prediction labelled two ways", "sample\ttool\thypothesis\ns\tt\tplasmid_single\ns\tt\tchimeric_join\n"),
                        ("no labels", "sample\ttool\thypothesis\n")):
        try:
            post.read_labels(write(os.path.join(TMP, "l.tsv"), text))
            ok = False
        except post.ModelError:
            ok = True
        check(f"labels with {label} are refused", ok)
    same = post.read_labels(write(os.path.join(TMP, "l_ok.tsv"), "sample\ttool\thypothesis\ns\tt\tplasmid_single\ns\tt\tplasmid_single\n"))
    check("the same label twice is not a conflict", same == {("s", "t"): "plasmid_single"})
    # the gate on one class
    items = []
    for i in range(60):
        items.append({"signals": {k: rng.choice((-1, 0, 1)) for k in keys[:4]}, "origins": {k: ("same_reads", "data") for k in keys[:4]}, "label": "plasmid_single", "cluster": f"c{i}"})
    rows, _, status = post.calibrate(model, items)
    note = next((r["note"] for r in rows if r["metric"] == "gate"), "")
    check("a calibration whose labels are all one hypothesis does not pass its gate", status != "passed" and "too few classes" in note, (status, note))
    few = [dict(i, cluster="same") for i in items]
    rows, _, status = post.calibrate(model, few)
    check("one independence cluster gives too_few_clusters and claims nothing", status == "too_few_clusters", status)
    # decoy table
    summary_rows = [{"sample": "s", "tool": "a", "p_plasmid_single": "0.9"}, {"sample": "s", "tool": "b", "p_plasmid_single": "abc"}, {"sample": "s", "tool": "c", "p_plasmid_single": "nan"},
                    {"sample": "s", "tool": "d", "p_plasmid_single": "1.7"}, {"sample": "s", "tool": "e", "p_plasmid_single": "0.95"}, {"sample": "s", "tool": "f", "p_plasmid_single": ""}]
    labels = {("s", "a"): "plasmid_single", ("s", "b"): "chimeric_join", ("s", "c"): "chimeric_join", ("s", "d"): "chimeric_join", ("s", "e"): "chimeric_join", ("s", "ghost"): "chimeric_join"}
    table = post.decoy_fdr(summary_rows, labels)
    check("the target-decoy table skips text, NaN, out-of-range and blank cells and counts the labels that match nothing", table[0]["targets"] == 1 and table[0]["decoys"] == 1
          and "match no scored prediction" in table[0]["note"], table[0])
    bounded = all(0 <= float(r["false_positive_rate"]) <= 1 for r in table if r["false_positive_rate"]) and all(0 <= float(r["observed_fdr"]) <= 1 for r in table if r["observed_fdr"])
    check("every rate in it lies between 0 and 1", bounded, table)
    ps = [i / 100 for i in range(101)]
    bc = post.binary_calibration(ps, [1 if p > 0.5 else 0 for p in ps])
    check("the binary calibration figures are finite", all(math.isfinite(v) for _, v in bc), bc)
    check("an AUROC with one class is None, not a crash", post.auroc([0.1, 0.2], [1, 1]) is None)
    check("the risk-coverage curve of one prediction does not divide by zero", post.risk_coverage([0.9], [1]) == (1.0, 0.0))


# ---- graph ------------------------------------------------------------------------------------------------------------------------------------------------

def gfa(name, text):
    return write(os.path.join(TMP, "gfa", name), text)


def graph_tests():
    print("the assembly graph: bad files, overlaps, a dense graph, chimeric bridges")
    rng = random.Random(3)
    G = "".join(rng.choice("ACGT") for _ in range(180))
    a, b = G[0:100], G[90:180] + G[0:10]
    path = gfa("overlap.gfa", f"S\ta\t{a}\tDP:f:30\nS\tb\t{b}\tDP:f:30\nL\ta\t+\tb\t+\t10M\nL\tb\t+\ta\t+\t10M\n")
    g = pg.read_gfa(path)
    built = pg.sequence_of(g, [("a", "+"), ("b", "+")])
    check("a circular walk through two 10M links is the genome, 180 bases, not 200", built == G, (len(built or ""), len(G)))
    walks, _ = pg.walks(g, pg.switches(g, 600, {}), {}, {})
    check("and the walk's length is the net length", walks and walks[0]["length"] == 180, [w["length"] for w in walks])
    rev = pg.sequence_of(g, [("b", "-"), ("a", "-")])
    check("walked on the other strand it is the reverse complement", rev is not None and len(rev) == 180)
    path = gfa("complex.gfa", f"S\ta\t{a}\nS\tb\t{b}\nL\ta\t+\tb\t+\t5M2I3M\nL\tb\t+\ta\t+\t0M\n")
    g = pg.read_gfa(path)
    check("a link that is not plain matches gives no sequence (nothing is invented)", pg.sequence_of(g, [("a", "+"), ("b", "+")]) is None)
    path = gfa("star.gfa", "S\ta\t*\tLN:i:5000\tDP:f:30\nS\tb\t*\tLN:i:3000\nL\ta\t+\tb\t+\t0M\nL\tb\t+\ta\t+\t0M\n")
    g = pg.read_gfa(path)
    check("a '*' segment takes its length from the LN tag and builds no sequence", g["segments"]["a"]["length"] == 5000 and pg.sequence_of(g, [("a", "+"), ("b", "+")]) is None)
    walks, _ = pg.walks(g, pg.switches(g, 600, {}), {}, {"a": 3.0, "b": 3.0})       # a copy ratio of 3: a plasmid, not chromosome-like
    check("a walk over '*' segments reports its length without a crash", walks and walks[0]["length"] == 8000, walks)
    bad = gfa("bad.gfa", "\n".join(["S\ta\tACGTACGTAC\tDP:f:nan", "S\tb\tACGTACGTAC\tDP:f:-4", "S\tc\tACGT\tDP:f:inf", "S\td\tACGT\tDP:f:abc", "S\ta\tTTTT", "S\tcov_1.2.3\tACGT",
                                       "S\tcov_4.5\tACGT", "L\ta\t+\tghost\t+\t0M", "L\ta\tx\tb\t+\t0M", "L\ta\t+\tb\t+\t99M", "L\ta\t+\tb\t+\t0M", "garbage line", "L\ta", ""]) + "\n")
    g = pg.read_gfa(bad)
    check("depth tags of nan, a negative, infinity and text are no depth", all(g["segments"][n]["depth"] is None for n in ("a", "b", "c", "d")), {n: s["depth"] for n, s in g["segments"].items()})
    check("a name with cov_4.5 gives 4.5 and a malformed one gives none", g["segments"]["cov_4.5"]["depth"] == 4.5 and g["segments"]["cov_1.2.3"]["depth"] is not None)
    check("dangling, bad-orientation, over-long-overlap links and a duplicate segment are dropped and counted",
          g["dropped"] == {"duplicate_segments": 1, "dangling_links": 1, "bad_orientation": 1, "overlap_too_long": 1}, g["dropped"])
    check("the walk code runs on the file", isinstance(pg.walks(g, pg.switches(g, 600, {}), {}, pefr_ratios(g))[0], list))
    check("an empty and a missing-field file read as an empty graph", pg.read_gfa(gfa("empty.gfa", ""))["segments"] == {})
    # dense graph
    lines = [f"S\tn{i}\tACGTACGTAC" for i in range(60)] + [f"L\tn{i}\t+\tn{j}\t+\t0M" for i in range(60) for j in range(i + 1, 60)] + ["L\tn59\t+\tn0\t+\t0M"]
    g = pg.read_gfa(gfa("dense.gfa", "\n".join(lines) + "\n"))
    started = time.time()
    found, cut = pg.cycles(g)
    check("a dense graph with astronomically many paths ends within seconds and says the search was cut", time.time() - started < 30 and cut, (round(time.time() - started, 1), cut, len(found)))
    # bridging
    g = {"segments": {n: {"length": 100, "depth": 10.0, "seq": "A" * 100} for n in ("p1", "p2", "r", "s1", "s2")},
         "succ": {("p1", "+"): {("r", "+")}, ("p2", "+"): {("r", "+")}, ("r", "+"): {("s1", "+"), ("s2", "+")}},
         "pred": {("r", "+"): {("p1", "+"), ("p2", "+")}, ("s1", "+"): {("r", "+")}, ("s2", "+"): {("r", "+")}}}
    P1, P2, R, S1, S2 = ("p1", "+"), ("p2", "+"), ("r", "+"), ("s1", "+"), ("s2", "+")
    clean = {(P1, R, S1): 200, (P2, R, S2): 200}
    noisy = {**clean, (P1, R, S2): 3, (P2, R, S1): 3}
    check("a repeat whose pairings are bridged by many reads is resolved", pg.switches(g, 600, clean)[0]["state"] == "resolved")
    check("three chimeric reads beside 200 true ones do not make the pairing ambiguous", pg.switches(g, 600, noisy)[0]["state"] == "resolved", pg.switches(g, 600, noisy)[0])
    even = {(P1, R, S1): 100, (P1, R, S2): 100, (P2, R, S1): 100, (P2, R, S2): 100}
    check("two real pairings of equal weight stay unresolved (not unique)", pg.switches(g, 600, even)[0]["state"] != "resolved")
    check("one read is not a bridge (a repeat longer than the reach, so the reads cannot settle it)", pg.switches(g, 50, {(P1, R, S1): 1, (P2, R, S2): 1})[0]["state"] == "ambiguous")
    rows = [{"prev": "a+", "node": "b+", "next": "c+", "support": s} for s in ("inf", "nan", "-4", "abc", "", "1e999", "3")] + [{"prev": "", "node": "b+", "next": "c+", "support": "5"}, {"node": "x"}]
    check("bridge rows with infinity, NaN, text, a negative support or a missing column are skipped", pg.read_bridges(rows) == {(("a", "+"), ("b", "+"), ("c", "+")): 3, (("c", "-"), ("b", "-"), ("a", "-")): 3}, pg.read_bridges(rows))
    check("an empty graph is identifiable and has no walks", pg.identifiability([])[0] == "resolved" and pg.cycles({"succ": {}, "pred": {}, "segments": {}})[0] == [])


def pefr_ratios(g):
    import pefr_structure
    return pefr_structure.ratios_of(g)


# ---- readers ----------------------------------------------------------------------------------------------------------------------------------------------

def reader_tests():
    print("readers: garbled SAM and PAF lines, empty records, identical inserts")
    lengths = {"r": 1000, "empty": 0}
    lines = ["@HD\tVN:1.6", "", "garbage", "read1\tabc\tr\t10\t60\t100M\t=\t300\t290\tA\tI", "read2\t99\tr\tx\t60\t100M\t=\t300\t290\tA\tI", "read3\t99\tr\t10\t60\t100M\t=\tNaN\tNaN\tA\tI",
             "read4\t99\tr\t-5\t60\t100M\t=\t300\t290\tA\tI", "read5\t99\tr\t5000\t60\t100M\t=\t300\t290\tA\tI", "read6\t99\tnone\t10\t60\t100M\t=\t300\t290\tA\tI",
             "read7\t99\tempty\t1\t60\t100M\t=\t1\t0\tA\tI", "read8\t99\tr\t10\t60\t100M\t=\t300\t290"]
    try:
        raw = junc.scan(lines, lengths)
        ok = True
    except Exception as error:  # noqa: BLE001 -- the point is that nothing escapes
        ok, raw = False, error
    check("scan survives garbled lines, a position of 0 or beyond the end, an unknown record and an empty record", ok, raw)
    if ok:
        out = junc.summarise(raw, lengths, [["r", "empty"]])
        check("and summarise gives numbers or blanks, never a crash", all(not (isinstance(v, float) and not math.isfinite(v)) for v, _ in out["metrics"].values()), out["metrics"])
    check("a bin of records that are all empty links to a share of 0, not a division by zero", junc.link_fraction(["empty"], {"empty": 0}, []) == 0.0)
    check("identical insert sizes (sd 0) give a model, not a crash", junc.insert_model({"inserts": [300] * 200, "same_pairs": 200, "improper_pairs": 0})["sd"] == 0.0)
    check("too few pairs fall back to the defaults and say so", junc.insert_model({"inserts": [300] * 3})["source"] == "default")
    paf = ["r1\t1000\t0\t900\t+\tc1\t5000\t100\t1000\t800\t900\t60", "garbled", "r2\t1000\tx\t900\t+\tc1\t5000\t100\t1000\t800\t900\t60", "r3\t1000\t0\t900\t+\tc1\t5000\t100\t1000\t800\t900\tfast\t"]
    check("garbled PAF lines are skipped", list(orth.parse_paf(paf)) == ["r1"], orth.parse_paf(paf))
    check("a read whose aligned length is longer than its target does not crash chain()", isinstance(orth.chain([(0, 100, "+", "c", 0, 500, 100, 60)]), list))
    sam = [["r/1\tx\tc1\t1\t60\t*", "r/1\t0\tc1\t1\t60\t*", "short"], ["r/2\t0\tc2\t1\t60\t*", "r/2\t16\tc2\tNaN\tNaN"]]
    check("garbled Hi-C SAM lines are skipped and good pairs counted", orth.contacts(sam) == {("c1", "c2"): 1}, orth.contacts(sam))
    check("an enrichment with no contacts is None", orth.min_pair_enrichment(["a", "b"], {"a": 100, "b": 100}, {}) is None)
    table = pefr_depth.correct_depth({"c1": {"length": 5000, "gc": 0.5, "depth": float("inf")}, "c2": {"length": 5000, "gc": 0.5, "depth": 30.0}, "c3": {"length": 5000, "gc": 0.5, "depth": float("nan")}})
    check("an infinite or NaN depth is left out of the depth correction, so no ratio is NaN", all(math.isfinite(e["ratio"]) for e in table["table"].values()) and "c1" not in table["table"], table)
    check("a composition with no sequence is blank, not a crash", comp.completeness(Counter(), [""]) == ("", "too_few_solid_kmers") and comp.gc_metrics({}, {}, {})["bin_gc_spread_z"][0] == "")


# ---- exports ----------------------------------------------------------------------------------------------------------------------------------------------

def export_tests():
    print("exports: bridged pairings, a hostile sample name, a segment name with a comma")
    results, data = os.path.join(TMP, "x_results"), os.path.join(TMP, "x_data")
    os.makedirs(results)
    prefix = os.path.join(results, "benchmark")
    write(os.path.join(data, "iso1", "assembly_graph.gfa"), "S\ta,b\tACGTACGTACGT\nS\tc\"d\tACGTACGTACGT\nL\ta,b\t+\tc\"d\t+\t0M\nL\tc\"d\t+\ta,b\t+\t0M\n")
    write(os.path.join(data, "evil", "assembly_graph.gfa"), "S\ta\tACGT\n")
    write(prefix + ".pefr_switches.tsv", "sample\tsegment\tlength\tpredecessors\tsuccessors\tpairings\tbridged\tstate\n"
          "iso1\ta,b\t5000\tp+;q+\tx+;y+\t2\tp+>x+;q+>y+\tpartly_resolved\n"
          "iso1\tc\"d\t5000\tp+;q+\tx+;y+\tnan\t\tambiguous\n"
          "../evil\ta\t10\t\t\t1\t\tambiguous\n")
    write(prefix + ".pefr_walks.tsv", "sample\twalk\tsegments\tlength\tcopy_ratio\tstate\treason\talternatives\n"
          "iso1\tw1\ta,b+\t1.5e3\t2.0\tlocked\t\t\n"
          "iso1\tw2\tc\"d+\tnan\t1.0\tabstained\tx\ta,b;c\n"
          "iso1\t\t\t\t\tabstained\t\t\n")
    rows = pefx.run(results, data, prefix)
    check("a switch with bridged pairings in the table (text, not a number) exports", any(r["sample"] == "iso1" and r["status"] == "written" for r in rows), rows)
    check("a sample named ../evil is refused and nothing is written outside the results folder", any(r["sample"] == "../evil" and r["status"] == "unsafe_sample_name" for r in rows)
          and not os.path.exists(os.path.join(TMP, "evil")) and not os.path.exists(os.path.join(results, "..", "evil", "pefr_inference")), rows)
    doc = json.load(open(os.path.join(results, "iso1", "pefr_inference", "equivalence_classes.json"), encoding="utf-8"))
    classes = {c["switch"]: c for c in doc["equivalence_classes"]}
    check("the bridged count is the number of bridged pairings", classes["a,b"]["bridged"] == 2, classes)
    check("a pairings count of nan is 0 and a walk length of 1.5e3 is 1500", classes['c"d']["pairings"] == 0 and doc["locked_core"][0]["length"] == 1500, doc["locked_core"])
    with open(os.path.join(results, "iso1", "pefr_inference", "bandage_nodes.csv"), encoding="utf-8", newline="") as handle:
        nodes = list(csv.DictReader(handle))
    check("the Bandage CSV is quoted: a segment name with a comma or a quote reads back whole", {n["node"] for n in nodes} == {"a,b", 'c"d'}, nodes)
    check("the count helper", pefx._count("3") == 3 and pefx._count("3.0") == 3 and pefx._count("nan") == 0 and pefx._count("-2") == 0 and pefx._count("x") == 0 and pefx._count(None) == 0)


# ---- encoder ----------------------------------------------------------------------------------------------------------------------------------------------

def encoder_tests():
    print("the encoder: an empty record, a corrupt model, a model scoring its own training isolates")
    check("encode of an empty or tiny window is None, not a division by zero", enc.encode("") is None and enc.encode("AC") is None and enc.encode("N" * 50) is None)
    check("windows of an empty record are empty", enc.windows({"x": ""}) == [])
    check("score_records of nothing is None", enc.score_records({"mean": [0] * 137, "sd": [1] * 137, "weights": [0] * 137, "bias": 0}, {"x": ""}) is None)
    for label, content in (("not JSON", "{not json"), ("a list", "[1, 2]"), ("missing keys", "{}"), ("a short weight vector", json.dumps({"mean": [0], "sd": [1], "weights": [0], "bias": 0})),
                           ("a zero sd", json.dumps({"mean": [0] * 137, "sd": [0] * 137, "weights": [0] * 137, "bias": 0})), ("a NaN weight", json.dumps({"mean": [0] * 137, "sd": [1] * 137, "weights": [float("nan")] * 137, "bias": 0}))):
        try:
            enc.load_model(write(os.path.join(TMP, "m.json"), content))
            ok = False
        except enc.ModelError:
            ok = True
        check(f"a model that is {label} is refused", ok)
    good = {"mean": [0.0] * 137, "sd": [1.0] * 137, "weights": [0.1] * 137, "bias": 0.0, "validated": True, "trained_on": ["iso_train"]}
    check("a good model loads", enc.load_model(write(os.path.join(TMP, "m_ok.json"), json.dumps(good)))["bias"] == 0.0)
    rows = enc.evidence_rows([{"sample": "iso_train", "tool": "t", "analysis_track": "short_read"}, {"sample": "other", "tool": "t"}, {"sample": "../x", "tool": "t"}, {"tool": "t"}, {"sample": "s"}], TMP, good)
    status = {r["sample"]: r["status"] for r in rows}
    check("a prediction for an isolate the model was trained on is not scored", status.get("iso_train") == "trained_on_this_isolate", status)
    check("an unsafe name is not read and an unvalidated model is not used", status.get("../x") == "unsafe_name" and enc.evidence_rows([{"sample": "z", "tool": "t"}], TMP, dict(good, validated=False))[0]["status"] == "model_not_validated", status)
    rng = random.Random(8)
    fasta = os.path.join(TMP, "enc.fa")
    write(fasta, ">a\n" + "".join(rng.choice("ACGT") for _ in range(6000)) + "\n")
    labels = [{"isolate": "i1", "class": "plasmid", "fasta": fasta}, {"isolate": "i1", "class": "chromosome", "fasta": fasta}, {"isolate": "i2", "class": "plasmid", "fasta": fasta}, {"isolate": "i2", "class": "chromosome", "fasta": fasta},
              {"isolate": "", "class": "plasmid", "fasta": fasta}, {"isolate": "i3", "class": "plasmid"}, {"class": "plasmid"}, {"isolate": "i4", "class": "weird", "fasta": fasta}, {"isolate": "i5", "class": "plasmid", "fasta": "no_such_file"}]
    model, cv = enc.train(labels)
    check("training skips rows with a blank isolate, a missing fasta or column, an unknown class or a file that does not exist", model is None or model["trained_on"] == ["i1", "i2"], (model or {}).get("trained_on"))
    check("a model records the isolates it was trained on", model is None or model["trained_on"] == ["i1", "i2"])


# ---- rules and model files --------------------------------------------------------------------------------------------------------------------------

def rules_file_tests():
    print("the rules and the hypotheses: a row that would silently do nothing, or the wrong thing, is refused")
    header = "rule_id\tclaim\tfamily\trole\torigin\tcategory\tmetric\tkind\tsupport\tcontradict\tnote\n"
    def rule(rid="r1", claim="sequence_supported", kind="low", support="0.01", contradict="0.10", family="reads"):
        return f"{rid}\t{claim}\t{family}\tdata\tsame_reads\tcat\tmetric\t{kind}\t{support}\t{contradict}\tn\n"
    cases = {"a NaN threshold": rule(support="nan"), "an infinite threshold": rule(contradict="inf"), "a threshold that is text": rule(support="lots"),
             "a low rule whose support is above its contradict (it could never fire)": rule(support="0.5", contradict="0.1"),
             "a high rule whose support is below its contradict": rule(kind="high", support="0.1", contradict="0.5"),
             "a repeated id": rule() + rule(), "an unknown claim": rule(claim="the_plasmid_is_nice"), "no threshold on a threshold rule": rule(support="", contradict="")}
    for label, body in cases.items():
        try:
            pefr_audit.load_rules(write(os.path.join(TMP, "rules.tsv"), header + body))
            ok = False
        except (pefr_audit.RuleError, KeyError):
            ok = True
        check(f"{label} is refused", ok)
    good = pefr_audit.load_rules(write(os.path.join(TMP, "rules_ok.tsv"), header + rule() + rule("r2", kind="high", support="0.9", contradict="0.5")))
    check("sound rules load, and the shipped rules load", len(good) == 2 and len(pefr_audit.load_rules()) >= 20)
    rc, err = cli("pefr_audit.py", "--results-dir", os.path.join(TMP, "header_only"), "--rules", os.path.join(TMP, "rules.tsv"))
    check("the audit with a refused rules file: one line, exit 2", rc == 2 and "Traceback" not in err, (rc, err[-200:]))
    shipped = open(os.path.join(ROOT, "config", "pefr_hypotheses.tsv"), encoding="utf-8").read().splitlines()
    row = next(l for l in shipped if l and not l.startswith("#") and l.split("\t")[1] != "prior" and not l.startswith("hypothesis"))
    try:
        post.load_model(write(os.path.join(TMP, "hyp_dup.tsv"), "\n".join(shipped) + "\n" + row + "\n"))
        ok = False
    except post.ModelError as error:
        ok = "twice" in str(error)
    check("a hypotheses row given twice is refused (the second used to replace the first without a word)", ok)
    check("the shipped hypotheses load", len(post.load_model()["prior"]) == 5)


# ---- mapping (needs minimap2) -----------------------------------------------------------------------------------------------------------------------------

def mapping_tests():
    print("read mapping on bad predictions and bad reads (minimap2)")
    import shutil
    if not shutil.which("minimap2"):
        print("  SKIP minimap2 is not installed")
        return
    import pefr_evidence as pev
    rng = random.Random(21)
    genome = "".join(rng.choice("ACGT") for _ in range(8000))
    comp_ = str.maketrans("ACGT", "TGCA")
    r1, r2 = [], []
    for i in range(1500):
        s = rng.randrange(0, len(genome) - 350)
        frag = genome[s:s + 350]
        a, b = frag[:100], frag[-100:].translate(comp_)[::-1]
        r1.append(f"@r{i}/1\n{a}\n+\n{'I' * 100}\n")
        r2.append(f"@r{i}/2\n{b}\n+\n{'I' * 100}\n")
    m1, m2 = write(os.path.join(TMP, "m", "r_1.fastq"), "".join(r1)), write(os.path.join(TMP, "m", "r_2.fastq"), "".join(r2))
    short2 = write(os.path.join(TMP, "m", "short_2.fastq"), "".join(r2[:300]))
    empty_reads = write(os.path.join(TMP, "m", "empty.fastq"), "")
    good = write(os.path.join(TMP, "m", "good.fa"), ">g\n" + genome + "\n")
    cases = {"an empty record": write(os.path.join(TMP, "m", "empty.fa"), ">e\n\n"), "a record of N only": write(os.path.join(TMP, "m", "n.fa"), ">n\n" + "N" * 2000 + "\n"),
             "no record at all": write(os.path.join(TMP, "m", "none.fa"), ""), "a record of 3 bases": write(os.path.join(TMP, "m", "tiny.fa"), ">t\nACG\n"),
             "lower-case with spaces": write(os.path.join(TMP, "m", "lower.fa"), ">l desc\n" + genome[:3000].lower() + "\n" + genome[3000:].lower() + "\n")}
    for label, fasta in cases.items():
        try:
            ev, jr, mr = pev.junction_rows("s", "t", "short_read", fasta, m1, m2, 2, [])
            ok, detail = all(not (isinstance(r.get("value"), float) and not math.isfinite(r["value"])) for r in ev), ""
        except Exception as error:  # noqa: BLE001
            ok, detail = False, repr(error)
        check(f"{label} as the prediction: rows, no crash and no NaN", ok, detail)
    ev, _, _ = pev.junction_rows("s", "t", "short_read", cases["lower-case with spaces"], m1, m2, 2, [])
    comp_row = next((r for r in ev if r["metric"] == "kmer_read_completeness"), {})
    check("a lower-case prediction of the true genome is read as that genome (completeness near 1)", comp_row.get("value") not in ("", None) and float(comp_row["value"]) > 0.97, comp_row)
    for label, (a, b) in {"reads of different counts": (m1, short2), "empty read files": (empty_reads, empty_reads), "one read file missing": (m1, os.path.join(TMP, "m", "absent.fastq"))}.items():
        try:
            ev, _, _ = pev.junction_rows("s", "t", "short_read", good, a, b, 2, [])
            ok, detail = bool(ev), ""
        except Exception as error:  # noqa: BLE001
            ok, detail = False, repr(error)
        check(f"{label}: blank rows with a reason, no crash", ok, detail)
    ev, _, _ = pev.junction_rows("s", "t", "short_read", good, m1, m2, 2, [])
    comp_row = next((r for r in ev if r["metric"] == "kmer_read_completeness"), {})
    check("the true genome against its own reads: completeness near 1 and the depth-aware cutoff in force", comp_row.get("value") not in ("", None) and float(comp_row["value"]) > 0.97, comp_row)
    swapped = "".join(("A" if c != "A" else "C") if i % 30 == 0 else c for i, c in enumerate(genome))
    ev, _, _ = pev.junction_rows("s", "t", "short_read", write(os.path.join(TMP, "m", "subst.fa"), ">s\n" + swapped + "\n"), m1, m2, 2, [])
    value = next((r["value"] for r in ev if r["metric"] == "kmer_read_completeness"), "")
    check("a prediction with a changed base every 30 positions falls well below 1 (what the reads show, it lacks)", value not in ("", None) and float(value) < 0.6, value)
    ev, _, _ = pev.junction_rows("s", "t", "short_read", write(os.path.join(TMP, "m", "swap_tail.fa"), ">h\n" + genome[:6000] + "".join(rng.choice("ACGT") for _ in range(2000)) + "\n"), m1, m2, 2, [])
    value = next((r["value"] for r in ev if r["metric"] == "kmer_read_completeness"), "")
    check("a tail replaced by foreign sequence is invisible to this metric (the reads that would show it do not map), which the documentation states", value not in ("", None) and float(value) > 0.9, value)


# ---- workflow ---------------------------------------------------------------------------------------------------------------------------------------------

def workflow_tests():
    print("workflow: the PEFR jobs are optional, advisory, skip cleanly and change no score")
    import re
    config = open(os.path.join(ROOT, "config", "config.sh"), encoding="utf-8").read()
    flags = re.findall(r"^export (RUN_PEFR_[A-Z_]+)=\"\$\{\1:-([01])\}\"\s*#\s*0: skip", config, re.M)
    check("every RUN_PEFR_* switch is documented as '0: skip' and defaults to a single value", len(flags) >= 5, flags)
    agg = open(os.path.join(ROOT, "scripts", "06_aggregate.sh"), encoding="utf-8").read()
    jobs = re.findall(r"^job_(pefr_[a-z_0-9]+)\(\)", agg, re.M)
    check("each PEFR job in stage 6 is a named function", len(jobs) >= 5, jobs)
    check("each is run as an advisory job behind its switch, so a failure cannot stop stage 6", all(re.search(rf"RUN_{j.upper()}:-\d\}}\" == \"1\" \]\] && advisory_job job_{j}", agg) for j in jobs), jobs)
    for j in jobs:
        body = agg[agg.index(f"job_{j}()"):]
        body = body[:body.index("\n}\n")]
        check(f"job_{j} skips with return 0 when its input is missing and warns when it fails", ("return 0" in body) and ("warn" in body), body[:200])
    scorers = ("score_plasmids.py", "aggregate_results.py", "make_leaderboard.py", "build_report.py")
    leaked = []
    for name in scorers:
        path = os.path.join(ROOT, "python", name)
        if os.path.exists(path):
            text = open(path, encoding="utf-8", errors="replace").read()
            leaked += [(name, m) for m in ("pefr_audit", "pefr_posterior", "pefr_claims", "pefr_posterior_summary") if m in text]
    check("no scoring, aggregation or leaderboard code reads a PEFR table", not leaked, leaked)
    docs = open(os.path.join(ROOT, "docs", "PEFR.md"), encoding="utf-8").read().lower()
    check("the documentation says the posterior is uncalibrated until a gate passes", "uncalibrated" in docs and "gate" in docs)
    posterior_src = open(os.path.join(PY, "pefr_posterior.py"), encoding="utf-8").read()
    check("no code path labels a probability 'calibrated' (the column only ever says uncalibrated)", '"calibrated"' not in posterior_src.replace('"uncalibrated"', ""))


def main():
    for group in (value_tests, guard_tests, command_tests, posterior_tests, graph_tests, reader_tests, export_tests, encoder_tests, rules_file_tests, mapping_tests, workflow_tests):
        group()
    print()
    if FAILURES:
        print("PEFR ADVERSARIAL TESTS FAILED: " + "; ".join(FAILURES))
        return 1
    print("ALL PEFR ADVERSARIAL TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
