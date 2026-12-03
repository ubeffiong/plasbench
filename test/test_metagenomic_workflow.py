#!/usr/bin/env python3
"""The metagenomic workflow end to end through `plasbench run --mode meta`, with stand-in tools on PATH: stages, resume, a failing tool, and the
user's own predictions beside it. Needs bash; the stand-ins prove the orchestration, not the real tools (see docs/METAGENOMICS.md, adapter status)."""
import csv
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

STUB_SPADES = r"""#!/usr/bin/env bash
[[ "$1" == "--version" ]] && { echo "SPAdes 4.0.0"; exit 0; }
out=""; meta=0; plasmid=0
while [[ $# -gt 0 ]]; do case "$1" in -o) out="$2"; shift ;; --meta) meta=1 ;; --metaplasmid) plasmid=1 ;; esac; shift; done
echo run >> "$STUB_LOG.spades"
mkdir -p "$out"
if [[ "$plasmid" == 1 ]]; then echo "boom" >&2; exit 1; fi
printf '>NODE_1 x\nAAAAAAAAAACCCCCCCCCC\n>NODE_2\nGGGGGGGGGGTTTTTTTTTT\n' > "$out/contigs.fasta"
printf 'fastg\n' > "$out/assembly_graph.fastg"
"""
STUB_MINIMAP2 = r"""#!/usr/bin/env bash
exit 0
"""
STUB_METABAT_BROKEN = r"""#!/usr/bin/env bash
# exits 0 but writes nothing, as when an output name is not what was expected
exit 0
"""
STUB_METABAT = r"""#!/usr/bin/env bash
out=""
while [[ $# -gt 0 ]]; do [[ "$1" == "-o" ]] && out="$2"; shift; done
[[ -n "$out" ]] || exit 0
printf 'ContigName	ClusterId
NODE_1	1
NODE_2	0
' > "$out.MemberMatrix.txt"
"""
STUB_GENOMAD = r"""#!/usr/bin/env bash
# genomad end-to-end [options] <assembly> <out> <db>
args=("$@"); n=${#args[@]}; out="${args[$((n-2))]}"
[[ "${args[$((n-1))]}" == */genomad_db && -d "${args[$((n-1))]}" ]] || { echo "not a geNomad database" >&2; exit 1; }
mkdir -p "$out/assembly_aggregated_classification"
printf 'seq_name\tchromosome_score\tplasmid_score\tvirus_score\nNODE_1\t0.05\t0.9\t0.05\nNODE_2\t0.9\t0.05\t0.05\n' \
    > "$out/assembly_aggregated_classification/assembly_aggregated_classification.tsv"
"""


def table(path):
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def main():
    sys.path.insert(0, str(ROOT))
    from plasbench import cli
    bash = cli.bash_command()
    if subprocess.run([bash, "-c", "command -v python3 >/dev/null"], capture_output=True).returncode != 0:
        print("SKIP: this bash has no python3; the workflow is not run here")
        return
    with tempfile.TemporaryDirectory() as temporary:
        tmp = Path(temporary).resolve()
        stubs = tmp / "bin"
        stubs.mkdir()
        for name, body in (("spades.py", STUB_SPADES), ("genomad", STUB_GENOMAD), ("minimap2", STUB_MINIMAP2)):
            (stubs / name).write_bytes(body.encode("utf-8"))
            (stubs / name).chmod(0o755)
        (tmp / "db" / "genomad_db").mkdir(parents=True)
        (tmp / "r_1.fastq").write_text("@a\nACGT\n+\nIIII\n", encoding="utf-8")
        (tmp / "r_2.fastq").write_text("@a\nACGT\n+\nIIII\n", encoding="utf-8")
        (tmp / "sheet.tsv").write_text("community_id\tsample_id\tinformation_regime\ttruth_status\treads_1\treads_2\n"
                                       "com\ts\tsingle_sample\tunavailable\tr_1.fastq\tr_2.fastq\n", encoding="utf-8")
        env = {**os.environ, "PATH": str(stubs) + os.pathsep + os.environ["PATH"], "STUB_LOG": (tmp / "calls").as_posix(),
               "GENOMAD_DB": (tmp / "db").as_posix(), "META_QC": "0", "PLASBENCH_WORKSPACE": str(tmp / "workspace"), "HEARTBEAT_DELAY_SECONDS": "999"}
        base = [sys.executable, "-c", "from plasbench.cli import main; main()", "--project-root", str(ROOT), "run", "--mode", "meta",
                "--samples", str(tmp / "sheet.tsv"), "--results-dir", str(tmp / "results"), "--no-report-prompt"]

        def run(*extra):
            return subprocess.run(base + list(extra), cwd=ROOT, capture_output=True, text=True, env=env, timeout=600)

        results = tmp / "results"
        first = run("--meta-tools", "genomad", "genomad_contigs", "metaplasmidspades")
        assert first.returncode == 0, first.stdout[-3000:] + first.stderr[-3000:]
        status = {r["tool"]: r["status"] for r in table(results / "meta_tool_status.tsv")}
        assert status == {"genomad": "ok", "genomad_contigs": "ok", "metaplasmidspades": "failed"}, status
        assert (results / "predictions" / "metaplasmidspades" / "com.failed").is_file()
        assert not (results / "predictions" / "metaplasmidspades" / "com.bins.tsv").exists()
        assert "NODE_1" in (results / "predictions" / "genomad_contigs" / "com.bins.tsv").read_text(encoding="utf-8")
        assert (results / "metagenomics.report.html").is_file() and (results / "run_events.jsonl").is_file()
        assert "assembly.fasta" in (results / "metagenomics.run_sheet.tsv").read_text(encoding="utf-8")
        assert not (results / ".run.lock").exists()
        assert "SPAdes 4.0.0" in (results / "meta_tool_versions.tsv").read_text(encoding="utf-8")
        assert "peak_rss_mb" in (results / "meta_tool_status.tsv").read_text(encoding="utf-8").splitlines()[0]
        failures = {(r["tool"], r["category"]) for r in table(results / "metagenomics.failures.tsv")} if (results / "metagenomics.failures.tsv").is_file() else set()
        assert failures == set() or all(len(f) == 2 for f in failures)
        calls = (tmp / "calls.spades").read_text().count("run")
        again = run("--meta-tools", "genomad")
        assert again.returncode == 0 and "reusing it" in again.stdout + again.stderr, again.stdout[-2000:]
        assert (tmp / "calls.spades").read_text().count("run") == calls, "the finished assembly was made again"

        # the user's own tables are scored beside the tools run here
        own = tmp / "own" / "mine"
        own.mkdir(parents=True)
        (own / "com.bins.tsv").write_text("predicted_bin_id\tcontig_id\tgraph_path\torientation\tpath_confidence\tplasmid_score\tambiguity_status\t"
                                          "source_tool\nb\tNODE_1\t\t?\t1\t1\tresolved\tmine\n", encoding="utf-8")
        mixed = run("--meta-tools", "genomad", "-p", str(own.parent))
        assert mixed.returncode == 0 and (results / "predictions" / "mine" / "com.bins.tsv").is_file(), mixed.stderr[-2000:]

        # a step inside a tool that leaves no output is a failed run, never "no plasmids found"
        rows = [["community_id", "sample_id", "information_regime", "truth_status", "assembly_fasta"],
                ["com", "s", "single_sample", "unavailable", "results/community/com/assembly/assembly.fasta"]]
        (tmp / "none.tsv").write_text("".join(chr(9).join(r) + chr(10) for r in rows), encoding="utf-8")
        for body, expected in ((STUB_METABAT_BROKEN, "failed"), (STUB_METABAT, "ok")):
            (stubs / "metabat2").write_bytes(body.encode("utf-8"))
            (stubs / "metabat2").chmod(0o755)
            binned = [a if a != str(tmp / "sheet.tsv") else str(tmp / "none.tsv") for a in base]
            binned = [a if a != str(results) else str(tmp / "binned") for a in binned]
            subprocess.run(binned + ["--meta-tools", "metabat2_genomad"], cwd=ROOT, capture_output=True, text=True, env=env, timeout=600)
            status = {r["tool"]: r["status"] for r in table(tmp / "binned" / "meta_tool_status.tsv")}
            assert status["metabat2_genomad"] == expected, (expected, status)
            assert (tmp / "binned" / "predictions" / "metabat2_genomad" / "com.bins.tsv").is_file() == (expected == "ok")

        script = tmp / "run.sh"
        written = run("--meta-tools", "genomad", "--write-script", str(script))
        assert written.returncode == 0 and "META_TOOLS=genomad" in script.read_text(encoding="utf-8").replace("'", ""), written.stderr
        missing = subprocess.run(base + ["--meta-tools", "scapp"], cwd=ROOT, capture_output=True, text=True, env=env, timeout=600)
        if not shutil.which("scapp"):
            assert missing.returncode != 0 and "missing for the selected stages" in missing.stdout + missing.stderr
    print("METAGENOMIC WORKFLOW TEST PASSED")


if __name__ == "__main__":
    main()
