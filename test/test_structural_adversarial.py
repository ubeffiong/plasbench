#!/usr/bin/env python3
"""The structural-evidence scripts against hostile and mistaken input: a damaged table or an impossible alignment stops the script with one ERROR line
(never a traceback, never a quietly wrong number), a bad logic case is classified as the evidence says, and the new tables stay out of every score.

Every case here was found by feeding the scripts degenerate input (empty, truncated, reversed, duplicated, binary, mismatched, impossible), see the
changelog entry for the hardening. A script that reads a wrong number quietly is worse than one that stops, so most checks expect a stop.
"""
import csv
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import long_read_facts as lrf  # noqa: E402
import truth_read_support as trs  # noqa: E402
from plasbench_common import valid_intervals  # noqa: E402

FAILED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  [{str(detail)[:300]}]"))
    if not cond:
        FAILED.append(name)


def paf(q, ql, qs, qe, strand, t, tl, ts, te, mapq=60, tags=""):
    n = te - ts
    return "\t".join(map(str, [q, ql, qs, qe, strand, t, tl, ts, te, n, n, mapq])) + tags + "\n"


def tsv(header, rows):
    return "\t".join(header) + "\n" + "".join("\t".join(map(str, r)) + "\n" for r in rows)


P, C = 20000, 50000
TRUTH = tsv(["sequence_id", "molecule_type", "length"], [["chr", "CHROMOSOME", C], ["p1", "PLASMID", P]])
GOOD_PAF = "".join(paf(f"r{i}", 12000, 0, 12000, "+", "p1", P, 5000 + i, 17000 + i) for i in range(6)) \
    + "".join(paf(f"c{i}", 9000, 0, 9000, "+", "chr", C, 1000 * i, 1000 * i + 9000) for i in range(20))
FEATURES = tsv(["sequence_id", "start", "end", "feature_type", "label", "family"], [["p1", 8000, 8600, "amr", "blaX", "bla"]])


def cli(script, *args, cwd=None):
    return subprocess.run([sys.executable, str(ROOT / "python" / script), *map(str, args)], capture_output=True, text=True, cwd=cwd,
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"))


def stops_cleanly(r):
    return r.returncode != 0 and "ERROR:" in r.stderr and "Traceback" not in r.stderr


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)

    def put(name, text):
        with open(tmp / name, "w", newline="", encoding="utf-8") as _fh:
            _fh.write(text)
        return tmp / name

    truth, features = put("truth.tsv", TRUTH), put("features.tsv", FEATURES)

    def support(paf_text, truth_path=None, features_path=None, name="x"):
        return cli("truth_read_support.py", "--paf", put(f"{name}.paf", paf_text), "--truth", truth_path or truth, "--features", features_path or features,
                   "--out", tmp / f"{name}.out.tsv", "--loci-out", tmp / f"{name}.loci.tsv")

    r = support(GOOD_PAF, name="good")
    check("the good input runs", r.returncode == 0, r.stderr)

    # --- an alignment file that cannot be trusted stops the script
    r = support(GOOD_PAF + "this is not a PAF row\n", name="garbage")
    check("a row that is not a PAF row stops the read-support check (it would lower the depth and read as 'not supported')", stops_cleanly(r), r.stderr[-200:])
    r = support(GOOD_PAF.replace("\t60\n", "\t60\n", 1)[:-15], name="trunc")
    check("a PAF cut off mid-row stops the check", stops_cleanly(r), r.stderr[-200:])
    r = support(GOOD_PAF.replace(f"\t{P}\t", f"\t{P + 5}\t", 1), name="tlen")
    check("a PAF made against another version of the reference (target length differs) stops the check", stops_cleanly(r) and "another version" in r.stderr, r.stderr[-300:])
    r = support(paf("r0", 12000, 0, 12000, "+", "p1", P, 15000, 25000), name="beyond")
    check("an alignment that runs past the end of the replicon stops the check instead of crashing on an index", stops_cleanly(r) and "impossible" in r.stderr, r.stderr[-300:])
    r = support(paf("r0", 12000, 0, 12000, "+", "p1", P, 9000, 9000), name="empty_aln")
    check("an alignment of no length stops the check", stops_cleanly(r), r.stderr[-200:])
    r = support(paf("r0", 5000, 0, 12000, "+", "p1", P, 1000, 13000), name="qbeyond")
    check("an alignment longer than its read stops the check", stops_cleanly(r), r.stderr[-200:])

    # --- the truth table
    for tag, text, want in (
            ("zero length", tsv(["sequence_id", "molecule_type", "length"], [["chr", "CHROMOSOME", C], ["p1", "PLASMID", 0]]), "not positive"),
            ("negative length", tsv(["sequence_id", "molecule_type", "length"], [["chr", "CHROMOSOME", C], ["p1", "PLASMID", -5]]), "not positive"),
            ("text length", tsv(["sequence_id", "molecule_type", "length"], [["chr", "CHROMOSOME", C], ["p1", "PLASMID", "NaN"]]), "not an integer"),
            ("duplicate id", tsv(["sequence_id", "molecule_type", "length"], [["chr", "CHROMOSOME", C], ["chr", "PLASMID", P]]), "duplicate"),
            ("unknown molecule type", tsv(["sequence_id", "molecule_type", "length"], [["chr", "CHROMOSOME", C], ["p1", "VIRUS", P]]), "molecule_type"),
            ("missing column", tsv(["sequence_id", "length"], [["chr", C], ["p1", P]]), "lacks the column"),
            ("empty", "", "no rows"),
            ("header only", "sequence_id\tmolecule_type\tlength\n", "no rows"),
            ("spaces for tabs", TRUTH.replace("\t", "  "), "lacks the column")):
        r = support(GOOD_PAF, truth_path=put("bad_truth.tsv", text), name="tt")
        check(f"truth table with {tag} stops the check with a message naming it", stops_cleanly(r) and want in r.stderr, r.stderr[-250:])
    r = support(GOOD_PAF, truth_path=put("crlf_truth.tsv", TRUTH.replace("\n", "\r\n")), name="crlf")
    check("a truth table with Windows line endings is read, not rejected", r.returncode == 0, r.stderr[-200:])
    r = support(GOOD_PAF, truth_path=put("bom_truth.tsv", "\ufeff" + TRUTH), name="bom")
    check("a truth table with a byte-order mark is read, not rejected", r.returncode == 0, r.stderr[-200:])

    # --- the features table: bad rows are dropped with a count, never guessed
    bad_features = tsv(["sequence_id", "start", "end", "feature_type", "label", "family"],
                       [["p1", 8000, 8600, "amr", "blaX", "bla"], ["p1", 9000, 8500, "amr", "reversed", "x"], ["p1", "abc", 9, "amr", "text", "x"],
                        ["p1", -5, 100, "amr", "negative", "x"], ["p1", 8000, 8600, "amr", "blaX", "bla"], ["", 1, 2, "amr", "noid", "x"]])
    r = support(GOOD_PAF, features_path=put("bad_features.tsv", bad_features), name="bf")
    check("a features table with reversed, non-numeric, negative, repeated and id-less rows still runs", r.returncode == 0, r.stderr[-200:])
    check("... and says how many rows it dropped", "5 row(s) of the features table dropped" in r.stderr, r.stderr[-300:])
    loci = list(csv.DictReader((l for l in open(tmp / "bf.loci.tsv") if not l.startswith("#")), delimiter="\t")) if (tmp / "bf.loci.tsv").exists() else []
    check("... and the one good gene is assessed once", len([row for row in loci if row.get("label") == "blaX"]) == 1, loci)
    kept, dropped = valid_intervals([{"sequence_id": "p", "start": "5", "end": "9", "feature_type": "amr", "label": "g"}] * 2)
    check("a gene listed twice (two annotators, a table appended to itself) is one gene", len(kept) == 1 and dropped == 1 and kept[0]["start"] == 5, (kept, dropped))
    kept, _ = valid_intervals([{"sequence_id": "p", "start": 5, "end": 9, "feature_type": "amr", "label": "g"},
                               {"sequence_id": "p", "start": 5, "end": 9, "feature_type": "amr", "label": "h"}])
    check("two different genes at the same place are two genes", len(kept) == 2)

    # --- the locus slices share the same refusals
    loci_tsv = put("loci.tsv", tsv(["sequence_id", "start", "end", "feature_type", "label", "status"], [["p1", 8000, 8600, "amr", "blaX", "unspanned"]]))
    r = cli("truth_locus_slices.py", "--paf", put("tl.paf", GOOD_PAF.replace(f"\t{P}\t", f"\t{P + 5}\t", 1)), "--truth", truth, "--loci", loci_tsv, "--out-dir", tmp / "s1")
    check("the locus slices refuse a PAF made against another reference", stops_cleanly(r), r.stderr[-200:])
    r = cli("truth_locus_slices.py", "--paf", put("tl2.paf", GOOD_PAF), "--truth", truth, "--loci", put("loci_bad.tsv", "sequence_id\tstart\np1\t5\n"), "--out-dir", tmp / "s2")
    check("the locus slices refuse a loci table without an end column", stops_cleanly(r), r.stderr[-200:])
    r = cli("truth_locus_slices.py", "--paf", put("tl3.paf", GOOD_PAF), "--truth", truth, "--loci", put("loci_dup.tsv", (tmp / "loci.tsv").read_text() + (tmp / "loci.tsv").read_text().split("\n", 1)[1]),
            "--out-dir", tmp / "s3")
    manifest = list(csv.DictReader((l for l in open(tmp / "s3" / "manifest.tsv") if not l.startswith("#")), delimiter="\t")) if (tmp / "s3" / "manifest.tsv").exists() else []
    check("a locus listed twice gets one slice, not two that overwrite each other", r.returncode == 0 and len(manifest) == 1, (r.stderr[-200:], manifest))

    # --- tool-side checks: a damaged alignment file is not a missed gene
    gene_paf = put("gene.paf", paf("blaX", 600, 0, 600, "+", "p1", P, 8000, 8600, 60, "\tcg:Z:600M"))
    args = ["--sample", "s", "--tool", "t", "--features", features, "--out", tmp / "gi.tsv"]
    r = cli("amr_gene_integrity.py", "--paf", gene_paf, *args)
    check("the integrity check runs on a good alignment", r.returncode == 0, r.stderr[-200:])
    r = cli("amr_gene_integrity.py", "--paf", put("gene_bad.paf", "blaX\t600\t0\n"), *args)
    check("a truncated alignment row stops the integrity check (it would read as 'gene not recovered' for every gene)", stops_cleanly(r), r.stderr[-200:])
    r = cli("amr_gene_integrity.py", "--paf", gene_paf, "--sample", "s", "--tool", "t", "--features", put("amr_nocols.tsv", "a\tb\n1\t2\n"), "--out", tmp / "gi2.tsv")
    check("an integrity check with a features table lacking its columns stops with a message", stops_cleanly(r), r.stderr[-200:])
    r = cli("circular_recovery.py", "--sample", "s", "--tool", "t", "--truth", put("t_bad.tsv", "sequence_id\n"), "--paf", gene_paf, "--pred-fasta", put("p.fa", ">a\nACGT\n"),
            "--out", tmp / "cr.tsv")
    check("circular recovery with a truth table lacking its columns stops with a message", stops_cleanly(r), r.stderr[-200:])
    r = cli("amr_chromosomal_leak.py", "--sample", "s", "--tool", "t", "--truth", truth, "--features", put("f_bad.tsv", "x\ty\n1\t2\n"), "--paf", gene_paf,
            "--pred-fasta", put("p2.fa", ">a\nACGT\n"), "--out", tmp / "lk.tsv")
    check("the leak check with a features table lacking its columns stops with a message", stops_cleanly(r), r.stderr[-200:])

    # --- long-read facts: a file that is not a FASTQ is not read as one
    def facts(text, name="f.fq", **extra):
        path = put(name, text)
        args = ["--sample", "s", "--reads", path, "--reference-length", 70000, "--out", tmp / "facts.tsv"]
        for k, v in extra.items():
            args += [f"--{k.replace('_', '-')}", v]
        return cli("long_read_facts.py", *args)

    good_fq = "".join(f"@r{i}\n{'A' * 50}\n+\n{'I' * 50}\n" for i in range(4))
    check("a good FASTQ is read", facts(good_fq, platform="ont").returncode == 0)
    check("a quality line of another length stops it", stops_cleanly(facts(good_fq.replace("I" * 50, "I" * 49, 1))))
    check("a missing '+' line stops it", stops_cleanly(facts(good_fq.replace("+\n", "-\n", 1))))
    check("a cut-off file stops it", stops_cleanly(facts(good_fq[:-30])))
    check("a FASTQ with only a header stops it", stops_cleanly(facts("@r1\n")))
    check("text that is neither FASTQ nor FASTA stops it", stops_cleanly(facts("hello\nworld\n")))
    check("a platform that is not ont, hifi or clr is recorded as invalid, not accepted", lrf.resolve_platform("nanopore", "")[0] == "invalid", lrf.resolve_platform("nanopore", ""))
    check("a platform written in capitals is understood", lrf.resolve_platform("ONT", "")[0] == "ont")
    check("two ENA runs of the same platform and a declared one agree", lrf.resolve_platform("ont", "ont") == ("ont", "declared"))

# --- bad logic cases, classified as the evidence says
cfg = trs.load_thresholds(str(ROOT / "config" / "truth_read_support.tsv"))


def build(truth_rows, lines, features=()):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "a.paf")
        open(path, "w").write("".join(lines))
        reps, loci, _ = trs.build([{"sequence_id": s, "molecule_type": m, "length": n} for s, m, n in truth_rows], path, None, list(features), cfg, False)
    return {r["sequence_id"]: r for r in reps}, loci


chr_reads = [paf(f"c{i}", 9000, 0, 9000, "+", "chr", C, 1000 * i, 1000 * i + 9000) for i in range(30)]
reps, _ = build([("p1", "PLASMID", P)], [paf(f"r{i}", 8000, 0, 8000, "+", "p1", P, 100 * i, 8000 + 100 * i) for i in range(40)])
check("no chromosome in the truth: no depth ratio is invented and no crash", reps["p1"]["depth_ratio_to_chromosome"] == "" and reps["p1"]["depth_band"] == "not_assessed", reps["p1"])
reps, _ = build([("chr", "CHROMOSOME", C), ("p1", "PLASMID", P)], [paf(f"r{i}", 8000, 0, 8000, "+", "p1", P, 0, 8000, mapq=1) for i in range(40)])
check("reads that all map with mapq 1 count as no reads, not as weak support", reps["p1"]["level"] == "not_assessed", reps["p1"])
reps, _ = build([("chr", "CHROMOSOME", C), ("tiny", "PLASMID", 3000)],
                [paf(f"w{i}", 9000, k * 3000, (k + 1) * 3000, "+", "tiny", 3000, 0, 3000) for i in range(12) for k in range(3)] + chr_reads)
check("a plasmid shorter than the reads, wrapped three times by each, is closed and its depth counts every wrap",
      reps["tiny"]["junction_status"] == "supported" and reps["tiny"]["mean_long_read_depth"] == 36.0, reps["tiny"])
minus = []
for i in range(8):
    minus += [paf(f"m{i}", 8000, 0, 4000, "-", "p1", P, 0, 4000), paf(f"m{i}", 8000, 4000, 8000, "-", "p1", P, P - 4000, P)]
reps, _ = build([("chr", "CHROMOSOME", C), ("p1", "PLASMID", P)], minus + chr_reads)
check("reads crossing the origin on the minus strand close the plasmid", reps["p1"]["junction_status"] == "supported", reps["p1"])
mixed = [paf("q0", 8000, 0, 4000, "+", "p1", P, P - 4000, P), paf("q0", 8000, 4000, 8000, "-", "p1", P, 0, 4000)]
reps, _ = build([("chr", "CHROMOSOME", C), ("p1", "PLASMID", P)], mixed * 6 + [paf(f"z{i}", 8000, 0, 8000, "+", "p1", P, 100 * i, 8000 + 100 * i) for i in range(30)] + chr_reads)
check("a read whose two halves are on opposite strands does not close the plasmid", reps["p1"]["junction_reads"] == 0, reps["p1"])
feat = [{"sequence_id": "p1", "start": 8000, "end": 8600, "feature_type": "amr", "label": "blaX", "family": "bla"}]
reps, loci = build([("chr", "CHROMOSOME", C), ("p1", "PLASMID", P)], [paf(f"s{i}", 3000, 0, 2600, "+", "p1", P, 7000, 9600) for i in range(5)] + chr_reads, feat)
check("reads covering exactly the locus and its 1000 bp flank span it", loci[0]["status"] == "spanned", loci)
reps, loci = build([("chr", "CHROMOSOME", C), ("p1", "PLASMID", P)], [paf(f"s{i}", 3000, 0, 2599, "+", "p1", P, 7001, 9600) for i in range(5)] + chr_reads, feat)
check("reads one base short of the flank do not", loci[0]["status"] == "unspanned", loci)
reps, loci = build([("chr", "CHROMOSOME", C), ("p1", "PLASMID", P)], [paf(f"s{i}", 3000, 0, 2600, "+", "p1", P, 7000, 9600) for i in range(2)] + chr_reads, feat)
check("two spanning reads are 'weakly spanned', never 'spanned'", loci[0]["status"] == "weakly_spanned", loci)
reps, loci = build([("chr", "CHROMOSOME", C), ("p1", "PLASMID", P)], [paf("s0", 3000, 0, 2600, "+", "p1", P, 7000, 9600)] + chr_reads,
                   [dict(feat[0], start=0, end=600), dict(feat[0], start=P - 600, end=P, label="end")])
check("a locus at either end of a replicon is not assessed rather than judged on half its flank", {l["status"] for l in loci} == {"near_replicon_end"}, loci)
reps, loci = build([("chr", "CHROMOSOME", C), ("p1", "PLASMID", P)], chr_reads, [dict(feat[0], sequence_id="elsewhere")])
check("a feature on a sequence that is not in the truth is ignored", loci == [], loci)

# --- the report must survive damaged tables: a broken advisory table may not stop the whole report from being written
import report_wiring  # noqa: E402

for tag, text in (("short and non-numeric rows", "sequence_id\tlength\tlevel\tloci_assessed\nonly_id\n\x00\tabc\tzzz\tmany\n"),
                  ("a header only", "sequence_id\tlevel\n"), ("empty", ""), ("binary", "\x00\x01\x02\n\x03"),
                  ("markup in a reason", "sequence_id\tlevel\tlevel_reason\tloci_assessed\np\thigh\t<script>alert(1)</script>\t2\n")):
    with tempfile.TemporaryDirectory() as td:
        sample = Path(td) / "s1"
        sample.mkdir()
        (sample / "truth_read_support.tsv").write_bytes(text.encode("utf-8"))
        (sample / "truth_amr_linkage.tsv").write_bytes(b"label\nx\n")
        try:
            html = report_wiring.structural_evidence_html(td)
            ok = "Structural evidence" in html and "<script>alert" not in html
            detail = html[:200]
        except Exception as exc:  # noqa: BLE001 - the point is that nothing escapes
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        check(f"the report section survives a damaged read-support table ({tag})", ok, detail)

# --- silos: the new tables are read by the report and by people, never by a score
SCORING = ["score_plasmids.py", "score_bins.py", "score_amr_placement.py", "recommend.py", "rank_tools.py", "aggregate.py", "reference_tier.py", "truth_tiers.py"]
NEW_TABLES = ["truth_read_support", "truth_amr_linkage", "long_read_facts", "locus_slices", "long_read_platform", "amr_chromosomal_leak", "amr_gene_integrity", "circular_recovery"]
leaks = []
for name in SCORING:
    path = ROOT / "python" / name
    if path.exists():
        text = path.read_text(encoding="utf-8", errors="replace")
        leaks += [(name, table) for table in NEW_TABLES if re.search(rf"\b{table}\b", text)]
check("no scoring, ranking or tiering module names a structural-evidence table or script", not leaks, leaks)
shell = (ROOT / "scripts" / "05_score.sh").read_text(encoding="utf-8")
call = shell.index('python3 "$HERE/../python/amr_gene_integrity.py"')
check("the tool-side checks run only when switched on and a failure only warns",
      re.search(r'RUN_STRUCTURAL_TOOL_CHECKS[^\n]*-eq 1', shell) is not None and "|| warn" in shell[call:call + 900], "")
truth_sh = (ROOT / "scripts" / "02_truth.sh").read_text(encoding="utf-8")
check("every new stage-2 step is switched by a setting that exists in config/config.sh",
      all(re.search(rf"^export {flag}=", (ROOT / "config" / "config.sh").read_text(encoding="utf-8"), re.M)
          for flag in re.findall(r"\$\{(RUN_TRUTH_READ_SUPPORT|RUN_TRUTH_LOCUS_SLICES|RUN_LONG_READ_FACTS|LONG_READ_PLATFORM_LOOKUP):-1\}", truth_sh)))
check("every new stage-2 step only warns when it fails (the isolate's truth is never lost to an advisory check)",
      all("|| warn" in truth_sh[m.start():m.start() + 700] for m in re.finditer(r"python3 \"\$HERE/\.\./python/(truth_read_support|truth_locus_slices|long_read_facts|truth_amr_linkage)\.py\"", truth_sh)))

check("reads are labelled independent only when the sheet declares it, and never for a truth this stage built from them",
      re.search(r'yes\|true\|1\) \[\[ "\$TRUTH_SOURCE" == "self_assembled_hybrid" \]\] \|\| TRS_ARGS\+=\(--independent-reads\)', truth_sh) is not None, "")

check("an empty platform is never passed on the command line (the Unicycler route takes none and argparse rejects an empty value)",
      all(truth_sh[max(0, m.start() - 25):m.start()].endswith("${LR_PLATFORM_ROUTE:+") for m in re.finditer(re.escape('--platform "$LR_PLATFORM_ROUTE"'), truth_sh))
      and '${LR_PLATFORM_ROUTE:+--platform' in truth_sh, "")

# --- the platform order of precedence as the stage evaluates it: the sample's own column, then the settings, then nothing
line = re.search(r'^\s*(LR_DECLARED="\$\(sample_column[^\n]*)$', truth_sh, re.M)
check("the stage's platform line is found", line is not None)
if line:
    with tempfile.TemporaryDirectory() as tmp:
        sheet = Path(tmp) / "samples.tsv"
        with open(sheet, "w", newline="", encoding="utf-8") as _fh:
            _fh.write("sample_id\tlong_read_platform\nA\thifi\nB\t\n")

        def declared(sample, **env):
            script = ('cd "$ROOT"; source scripts/lib.sh; SAMPLE_SHEET="$SHEET"; SAMPLE="$S"; set +u\n' + line.group(1) + '\necho "$LR_DECLARED"')
            r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=dict(os.environ, ROOT=ROOT.as_posix(), SHEET=sheet.as_posix(), S=sample, **env))
            if r.returncode != 0:
                return f"ERR {r.stderr[-120:]}"
            return (r.stdout.rstrip("\n").split("\n") or [""])[-1]

        sees_repo = subprocess.run(["bash", "-c", 'cd "$ROOT" && test -f scripts/lib.sh'], capture_output=True, env=dict(os.environ, ROOT=ROOT.as_posix())).returncode == 0
        works = sees_repo and declared("A") == "hifi"
        if not works:
            print("skip the platform-precedence checks: the bash on this machine cannot run the stage's lines (on Windows `bash` may be WSL's); they run on Linux, macOS and in WSL")
        if works:
            check("a sample's own platform wins over the global setting", declared("A", LONG_READ_PLATFORM="ont") == "hifi", declared("A", LONG_READ_PLATFORM="ont"))
            check("the global setting is used when the sample says nothing", declared("B", LONG_READ_PLATFORM="ont") == "ont", declared("B", LONG_READ_PLATFORM="ont"))
            check("HYBRID_TRUTH_PLATFORM is the last resort", declared("B", HYBRID_TRUTH_PLATFORM="hifi") == "hifi", declared("B", HYBRID_TRUTH_PLATFORM="hifi"))
            check("nothing declared is nothing, not a guess", declared("B") == "", declared("B"))

print()
if FAILED:
    print("FAILED:", FAILED)
    sys.exit(1)
print("all passed")
