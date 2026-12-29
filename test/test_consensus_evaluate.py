#!/usr/bin/env python3
"""consensus_evaluate.py: the evaluation of the fused methods works on a copy, never changes the run it reads, records a method that cannot apply as skipped, and refuses what it must.

No tool and no stage 5 is run here (--no-score); stage 5 and the scores.tsv guarantee are covered by test_consensus_stage.sh and test_derived_arm.py."""
import hashlib
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "test"))
import consensus_evaluate as cev  # noqa: E402
import test_consensus_fuse as fx  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def tree_hash(folder):
    digest = hashlib.sha256()
    for path in sorted(Path(folder).rglob("*")):
        if path.is_file():
            digest.update(str(path.relative_to(folder)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def status_file(results, tools):
    (Path(results) / "tool_status.tsv").write_text("sample\ttool\tstatus\tprediction_fasta\treason\truntime_seconds\tpeak_rss_kb\n" + "".join(f"S1\t{t}\tcompleted\t\tok\t\t\n" for t in tools), encoding="utf-8")


def run(root, *extra, methods="consensus_k,consensus_k_rules,consensus_mob_gplas2", out="out"):
    argv = ["--source-results", str(root / "results"), "--data-dir", str(root / "data"), "--sample-sheet", str(root / "sheet.tsv"), "--out-dir", str(root / out), "--methods", methods, "--no-score", *extra]
    return cev.main(argv)


def main():
    print("a finished run: the copy gets the fused predictions and the source is untouched")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        fx.build(root, fx.TOOLS, fx.MOB, fx.BINS, list(fx.TOOLS))
        status_file(root / "results", fx.TOOLS)
        (root / "sheet.tsv").write_text("sample_id\tassembly_accession\tsra_run\nS1\tNA\tSRR1\n", encoding="utf-8")
        before = tree_hash(root / "results")
        code = run(root)
        check("it finishes", code == 0, code)
        check("the run it read is byte-identical afterwards", tree_hash(root / "results") == before)
        out = root / "out"
        check("consensus_k wrote a prediction in the copy and not in the source", (out / "S1" / "pred_consensus_k.plasmid.fasta").is_file()
              and not (root / "results" / "S1" / "pred_consensus_k.plasmid.fasta").exists())
        check("it marks a fused prediction complete (stage 5 ignores one that is not), and a skipped one gets no marker", (out / "S1" / ".consensus_k.complete").is_file()
              and not (out / "S1" / ".consensus_mob_gplas2.complete").exists())
        rows = {r["tool"]: r for r in cev.read_tsv(str(out / "tool_status.derived.tsv"))}
        check("each method has a status row", set(rows) == {"consensus_k", "consensus_k_rules", "consensus_mob_gplas2"}, set(rows))
        check("consensus_k completed", rows["consensus_k"]["status"] == "completed", rows["consensus_k"])
        check("consensus_mob_gplas2 is skipped (no recorded gplas2_external), never completed or zero", rows["consensus_mob_gplas2"]["status"] == "skipped", rows["consensus_mob_gplas2"])
        check("the real tools' status file is the source's, with no derived row in it", "consensus" not in (out / "tool_status.tsv").read_text(encoding="utf-8"))
        check("the tier tables were written beside it", (out / "benchmark.consensus_contigs.tsv").is_file())

        print("refusals")
        try:
            run(root)
            refused = False
        except SystemExit as stop:
            refused = stop.code != 0
        check("an output folder that is not empty is refused (it never overwrites)", refused)
        try:
            run(root, out="out2", methods="consensus_k,nonsense")
            refused = False
        except SystemExit as stop:
            refused = stop.code != 0
        check("an unknown method is refused", refused)

    print("a run that is not finished")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "results").mkdir()
        (root / "sheet.tsv").write_text("sample_id\n", encoding="utf-8")
        try:
            run(root)
            refused = False
        except SystemExit as stop:
            refused = stop.code != 0
        check("a folder without tool_status.tsv is refused", refused)

    print("unchanged")
    with tempfile.TemporaryDirectory() as tmp:
        a, b = Path(tmp) / "a", Path(tmp) / "b"
        a.mkdir()
        b.mkdir()
        head = "sample\ttool\tanalysis_track\tf1\n"
        (a / "scores.tsv").write_text(head + "S1\tmob_recon\tshort_read\t0.5\nS1\tplaton\tshort_read\t0.6\n", encoding="utf-8")
        (b / "scores.tsv").write_text(head + "S1\tmob_recon\tshort_read\t0.5\nS1\tplaton\tshort_read\t0.7\n", encoding="utf-8")
        differ, missing, extra = cev.unchanged(str(a), str(b))
        check("a changed row is found, a same one is not", differ == [("S1", "platon", "short_read")] and not missing and not extra, (differ, missing, extra))

    if FAILURES:
        print(f"\nCONSENSUS-EVALUATE TESTS FAILED: {FAILURES}")
        return 1
    print("\nALL CONSENSUS-EVALUATE TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
