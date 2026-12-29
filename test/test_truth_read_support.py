#!/usr/bin/env python3
"""python/truth_read_support.py: structural evidence measured from long reads on constructed PAFs.

Each case is a small replicon with a known structure, so the expected status follows from the construction:
  p1 true circle      6 reads cross the origin, an IS (8000-9300, unique flank) spanned by 3 reads         -> closure supported, locus spanned, level high
  p2 false circle     last 300 bp repeat the first 300 bp and no read crosses the origin                   -> not_supported, end_overlap 300, level unresolved
  p2b overlap + reads reads cross AND the end repeats                                                      -> level unresolved (closure and length disagree)
  p3 collapsed IS     reads cross the origin but every read is shorter than the IS plus flank              -> locus unspanned, level low
  p4 repeated flank   left flank is a copy of another region (1000-2000) and reads span it                 -> ambiguous_flank, level moderate
  p5 chimeric         the only reads covering the IS also align 40% elsewhere                              -> unspanned, chimeric_spanning_reads 3
  p6 absent           no read aligns (small plasmid lost to size selection)                                -> not_assessed, loci no_long_reads
  p7 very low depth   two short reads                                                                      -> depth band very_low, level low
  p1 also has a locus 200-800 (less than 1000 bp of flank before the end)                                  -> near_replicon_end, not counted
"""
import csv
import random
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import truth_read_support as trs  # noqa: E402

FAILED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILED.append(name)


rnd = random.Random(7)
def dna(n): return "".join(rnd.choice("ACGT") for _ in range(n))


CHR_LEN, P_LEN = 100000, 20000
ref = {"chr": dna(CHR_LEN)}
for p in ("p1", "p2", "p2b", "p3", "p4", "p5", "p6", "p7"):
    ref[p] = dna(P_LEN)
for p in ("p2", "p2b"):                      # a duplicated end: the last 300 bp repeat the first 300 bp
    ref[p] = ref[p][:-300] + ref[p][:300]
ref["p4"] = ref["p4"][:9000] + ref["p4"][1000:2000] + ref["p4"][10000:]   # left flank of a locus at 10000 is a copy of 1000-2000
assert all(len(ref[p]) == P_LEN for p in ref if p != "chr")

PAF = []
_n = [0]


def aln(q, qlen, qs, qe, t, tlen, ts, te, mapq=60, strand="+"):
    PAF.append(f"{q}\t{qlen}\t{qs}\t{qe}\t{strand}\t{t}\t{tlen}\t{ts}\t{te}\t{te - ts}\t{te - ts}\t{mapq}")


def name():
    _n[0] += 1
    return f"read{_n[0]}"


def tile(t, tlen, rlen, step):
    for s in range(0, tlen - rlen + 1, step):
        aln(name(), rlen, 0, rlen, t, tlen, s, s + rlen)


def crossing(t, tlen, n):
    for _ in range(n):
        q = name()
        aln(q, 6000, 0, 3000, t, tlen, tlen - 3000, tlen)
        aln(q, 6000, 3000, 6000, t, tlen, 0, 3000)


def spanning(t, tlen, n, ts=6000, te=11000):
    for _ in range(n):
        aln(name(), te - ts, 0, te - ts, t, tlen, ts, te)


tile("chr", CHR_LEN, 10000, 1000)
tile("p1", P_LEN, 4000, 400); crossing("p1", P_LEN, 6); spanning("p1", P_LEN, 3)
tile("p2", P_LEN, 4000, 400)
tile("p2b", P_LEN, 4000, 400); crossing("p2b", P_LEN, 6)
tile("p3", P_LEN, 1500, 150); crossing("p3", P_LEN, 6)
tile("p4", P_LEN, 4000, 400); crossing("p4", P_LEN, 6); spanning("p4", P_LEN, 4, 8500, 12500)
tile("p5", P_LEN, 1500, 150); crossing("p5", P_LEN, 6)
for _ in range(3):                             # reads that cover p5's IS plus flank but also align 4000 of 10000 bp elsewhere
    q = name()
    aln(q, 10000, 0, 5000, "p5", P_LEN, 6000, 11000)
    aln(q, 10000, 5000, 9000, "chr", CHR_LEN, 1000, 5000)
aln(name(), 2000, 0, 2000, "p7", P_LEN, 100, 2100); aln(name(), 2000, 0, 2000, "p7", P_LEN, 5000, 7000)
aln(name(), 4000, 0, 4000, "p1", P_LEN, 6500, 10500, mapq=3)    # below the mapping-quality floor: must change nothing
paf_text = "\n".join(PAF) + "\n"

truth = [{"sequence_id": "chr", "molecule_type": "CHROMOSOME", "length": str(CHR_LEN)}] + \
        [{"sequence_id": p, "molecule_type": "PLASMID", "length": str(P_LEN)} for p in ("p1", "p2", "p2b", "p3", "p4", "p5", "p6", "p7")]


def feat(sid, start, end, kind="insertion_sequence", label="IS26"):
    return {"sequence_id": sid, "start": str(start), "end": str(end), "feature_type": kind, "label": label, "family": "IS6"}


features = [feat("p1", 8000, 9300), feat("p1", 200, 800), feat("p3", 8000, 9300), feat("p4", 10000, 11000), feat("p5", 8000, 9300),
            feat("p6", 8000, 9300), feat("p1", 12000, 12500, kind="rRNA", label="16S")]    # the rRNA row is not a checked kind

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    paf = td / "reads.paf"
    paf.write_text(paf_text)
    cfg = trs.load_thresholds(str(ROOT / "config" / "truth_read_support.tsv"))
    reps, loci, stats = trs.build(truth, str(paf), ref, features, cfg, False)
    R = {r["sequence_id"]: r for r in reps}
    L = {(r["sequence_id"], int(r["start"])): r for r in loci}

    # --- closure
    check("p1 closure supported by the 6 crossing reads", R["p1"]["junction_status"] == "supported" and R["p1"]["junction_reads"] == 6, str(R["p1"]))
    check("p1 has no duplicated end", R["p1"]["end_overlap_bp"] == 0, str(R["p1"]["end_overlap_bp"]))
    check("p2 (false circle) has no crossing read: not_supported", R["p2"]["junction_status"] == "not_supported" and R["p2"]["junction_reads"] == 0, str(R["p2"]))
    check("p2 duplicated end is measured (300 bp)", R["p2"]["end_overlap_bp"] == 300, str(R["p2"]["end_overlap_bp"]))
    check("p2 is unresolved, with the reason", R["p2"]["level"] == "unresolved" and "none crosses" in R["p2"]["level_reason"], str(R["p2"]["level_reason"]))
    check("p2b reads cross but the end repeats: unresolved (closure and length disagree)", R["p2b"]["level"] == "unresolved" and "disagree" in R["p2b"]["level_reason"], str(R["p2b"]))
    check("end-depth ratio is reported for p1", isinstance(R["p1"]["end_depth_ratio"], float), str(R["p1"]["end_depth_ratio"]))

    # --- spanning
    check("p1 IS is spanned by clean reads with unique flank", L[("p1", 8000)]["status"] == "spanned" and L[("p1", 8000)]["clean_spanning_reads"] >= 3, str(L[("p1", 8000)]))
    # 3 explicit reads (6000-11000) + 2 tiling reads that start at 6400 and 6800 = 5; the mapq-3 read (6500-10500) would make it 6
    check("the MAPQ-3 read is ignored: exactly 5 clean spanning reads", L[("p1", 8000)]["clean_spanning_reads"] == 5, str(L[("p1", 8000)]["clean_spanning_reads"]))
    check("a locus within 1000 bp of the replicon end is near_replicon_end and not counted", L[("p1", 200)]["status"] == "near_replicon_end" and R["p1"]["loci_assessed"] == 1, str(R["p1"]))
    check("rRNA is not a checked feature kind", ("p1", 12000) not in L)
    check("p1 level is high with consistency wording", R["p1"]["level"] == "high" and "consistency, not validation" in R["p1"]["level_reason"], str(R["p1"]["level_reason"]))
    check("p3 collapsed IS: no read covers it with flank -> unspanned", L[("p3", 8000)]["status"] == "unspanned", str(L[("p3", 8000)]))
    check("p3 level is low (1 of 1 assessed loci unspanned)", R["p3"]["level"] == "low", str(R["p3"]["level_reason"]))
    check("p4 repeated flank -> ambiguous_flank although reads span it", L[("p4", 10000)]["status"] == "ambiguous_flank" and L[("p4", 10000)]["clean_spanning_reads"] >= 3, str(L[("p4", 10000)]))
    check("p4 left flank uniqueness is measured as low", float(L[("p4", 10000)]["flank_left_unique"]) < 0.5, str(L[("p4", 10000)]["flank_left_unique"]))
    check("p4 level is moderate (closure fine, one repeated flank)", R["p4"]["level"] == "moderate", str(R["p4"]["level_reason"]))
    check("p5 chimeric spanning reads are counted apart and do not make the locus spanned",
          L[("p5", 8000)]["status"] == "unspanned" and L[("p5", 8000)]["chimeric_spanning_reads"] == 3 and L[("p5", 8000)]["clean_spanning_reads"] == 0, str(L[("p5", 8000)]))

    # --- depth and missing evidence
    check("p6 without reads is not_assessed, never a pass", R["p6"]["level"] == "not_assessed" and R["p6"]["junction_status"] == "not_assessed", str(R["p6"]))
    check("p6 locus is no_long_reads", L[("p6", 8000)]["status"] == "no_long_reads", str(L[("p6", 8000)]))
    check("p7 depth band very_low and level low", R["p7"]["depth_band"] == "very_low" and R["p7"]["level"] == "low", str(R["p7"]))
    check("p1 depth ratio to the chromosome is reported and in a band", R["p1"]["depth_band"] in {"low_copy", "multi_copy"} and R["p1"]["depth_ratio_to_chromosome"] != "", str(R["p1"]))
    check("chromosome rows have a depth ratio of about 1", abs(R["chr"]["depth_ratio_to_chromosome"] - 1.0) < 1e-6, str(R["chr"]["depth_ratio_to_chromosome"]))
    check("the chromosome is skipped for locus checks (no loci rows for it)", not any(r["sequence_id"] == "chr" for r in loci))

    # --- evidence basis
    check("default basis is consistency_only", all(r["evidence_basis"] == "consistency_only" for r in reps))
    reps_i, _, _ = trs.build(truth, str(paf), ref, features, cfg, True)
    Ri = {r["sequence_id"]: r for r in reps_i}
    check("independent reads relabel the basis and drop the consistency caveat", Ri["p1"]["evidence_basis"] == "independent_reads" and "consistency, not validation" not in Ri["p1"]["level_reason"], str(Ri["p1"]))

    # --- without a reference or features: the checks that need them are not assessed, the rest still work
    reps_n, loci_n, _ = trs.build(truth, str(paf), None, [], cfg, False)
    Rn = {r["sequence_id"]: r for r in reps_n}
    check("no reference: duplicated end not assessed (blank), closure still measured", Rn["p2"]["end_overlap_bp"] == "" and Rn["p1"]["junction_status"] == "supported")
    check("no features: no locus rows", loci_n == [])

    # --- the command line
    out, lout = td / "truth_read_support.tsv", td / "truth_read_support_loci.tsv"
    fa = td / "ref.fa"
    fa.write_text("".join(f">{k}\n{v}\n" for k, v in ref.items()))
    (td / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\n" + "".join(f"{t['sequence_id']}\t{t['molecule_type']}\t{t['length']}\n" for t in truth))
    with open(td / "feat.tsv", "w") as h:
        h.write("sequence_id\tstart\tend\tfeature_type\tlabel\tsource\tversion\tfamily\tn_calls\tstrand\tcompleteness\n")
        for f in features:
            h.write(f"{f['sequence_id']}\t{f['start']}\t{f['end']}\t{f['feature_type']}\t{f['label']}\t-\t-\t{f['family']}\t1\t+\t1\n")
    cmd = [sys.executable, str(ROOT / "python" / "truth_read_support.py"), "--paf", str(paf), "--truth", str(td / "truth.tsv"), "--reference", str(fa),
           "--features", str(td / "feat.tsv"), "--out", str(out), "--loci-out", str(lout)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    check("command line runs", r.returncode == 0, r.stderr[-400:])
    text = out.read_text().splitlines()
    check("output starts with a comment recording the thresholds", text[0].startswith("# truth_read_support") and "min_flank_bp=1000" in text[0], text[0][:120])
    rows = list(csv.DictReader(text[1:], delimiter="\t"))
    check("one row per truth replicon with the level", len(rows) == len(truth) and {x["sequence_id"]: x["level"] for x in rows}["p1"] == "high")
    check("loci table is written", len(lout.read_text().splitlines()) > 2)

    bad = td / "bad.tsv"
    bad.write_text("parameter\tvalue\nnot_a_parameter\t3\n")
    r = subprocess.run(cmd + ["--config", str(bad)], capture_output=True, text=True)
    check("an unknown threshold name is an error, not ignored", r.returncode != 0 and "not_a_parameter" in r.stderr, r.stderr[-300:])
    bad.write_text("parameter\tvalue\nmin_flank_bp\tmany\n")
    r = subprocess.run(cmd + ["--config", str(bad)], capture_output=True, text=True)
    check("a non-numeric threshold is an error", r.returncode != 0 and "not a number" in r.stderr, r.stderr[-300:])

# --- the config file and the defaults agree
cfg_file = trs.load_thresholds(str(ROOT / "config" / "truth_read_support.tsv"))
check("config/truth_read_support.tsv lists every parameter with its default value", cfg_file == trs.DEFAULTS, str({k: (cfg_file[k], trs.DEFAULTS[k]) for k in cfg_file if cfg_file[k] != trs.DEFAULTS[k]}))

# --- advisory only: no scorer, ranking, selection or recommender may read these tables
offenders = []
for path in list((ROOT / "python").glob("*.py")) + list((ROOT / "plasbench").rglob("*.py")):
    if path.name in ("truth_read_support.py", "truth_amr_linkage.py"):
        continue
    if any(w in path.read_text(encoding="utf-8", errors="replace") for w in ("truth_read_support", "truth_amr_linkage")):
        offenders.append(path.name)
bad_readers = [n for n in offenders if any(w in n.lower() for w in ("score", "rank", "recommend", "select", "tier", "leaderboard", "aggregate", "composite"))]
check("no scorer, ranking, selection or recommender reads the advisory tables", not bad_readers, str(bad_readers))

print("\nFAILED: " + ", ".join(FAILED) if FAILED else "\nall passed")
sys.exit(1 if FAILED else 0)
