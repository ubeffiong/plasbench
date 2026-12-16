#!/usr/bin/env python3
"""The original-gplas add-on (tools.d/available/gplas): classifier choice, the adapter and the runner's guards, on stand-in files.
The tool was not run by this test; it proves the wiring, not the tool."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "tools.d" / "available" / "gplas"
sys.path.insert(0, str(FOLDER))
import choose  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


print("classifier choice")
check("Klebsiella pneumoniae gets mlplasmids", choose.choose("Klebsiella pneumoniae subsp. pneumoniae")[:2] == ("mlplasmids", "Klebsiella pneumoniae"))
check("matching ignores case and underscores", choose.choose("escherichia_COLI K-12")[:2] == ("mlplasmids", "Escherichia coli"))
check("all four mlplasmids species are recognised", all(choose.choose(n)[0] == "mlplasmids" for n in choose.MLPLASMIDS))
c, s, reason = choose.choose("Serratia marcescens")
check("another organism gets PlasFlow and the reason names it", (c, s) == ("plasflow", "Other species") and "Serratia marcescens" in reason, reason)
check("a blank organism gets PlasFlow, not a guess", choose.choose("")[0] == "plasflow")

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    sheet = tmp / "sheet.tsv"
    sheet.write_text("sample_id\torganism\ns1\tKlebsiella pneumoniae\ns2\tSerratia marcescens\n", encoding="utf-8")
    env = dict(os.environ, SAMPLE_SHEET=str(sheet))
    out = tmp / "choice.txt"
    done = subprocess.run([sys.executable, str(FOLDER / "choose.py"), "s1", str(out)], env=env, capture_output=True, text=True)
    check("choose.py writes classifier, species and reason", done.returncode == 0 and out.read_text().splitlines()[:2] == ["mlplasmids", "Klebsiella pneumoniae"], done.stderr)
    done = subprocess.run([sys.executable, str(FOLDER / "choose.py"), "nope", str(out)], env=env, capture_output=True, text=True)
    check("a sample missing from the sheet is an error", done.returncode == 2)

    print("adapter")
    results = tmp / "results"
    results.mkdir()
    (results / "s1_results.tab").write_text("number\tContig_name\tProb_Chromosome\tProb_Plasmid\tPrediction\tlength\tcoverage\tBin\n")
    (results / "s1_bin_1.fasta").write_text(">S18_LN:i:54155_dp:f:1.05\nACGT\n>S31_LN:i:21202_dp:f:1.19\nGGCC\n")
    (results / "s1_bin_2.fasta").write_text(">S31_LN:i:21202_dp:f:1.19\nGGCC\n>S50_LN:i:4993_dp:f:1.17\nTTAA\n")
    pred = tmp / "pred.plasmid.fasta"
    done = subprocess.run([sys.executable, str(FOLDER / "adapt.py"), str(results), str(tmp / "contigs.fa"), str(pred)], capture_output=True, text=True)
    bins = (tmp / "pred.bins.tsv").read_text().splitlines()
    check("adapter exits 0", done.returncode == 0, done.stderr)
    check("each bin file is one bin, a repeated node keeps its first bin", bins == ["bin_id\tsequence_id", "bin_1\tS18_LN:i:54155_dp:f:1.05", "bin_1\tS31_LN:i:21202_dp:f:1.19", "bin_2\tS50_LN:i:4993_dp:f:1.17"], bins)
    empty = tmp / "empty"
    empty.mkdir()
    done = subprocess.run([sys.executable, str(FOLDER / "adapt.py"), str(empty), str(tmp / "contigs.fa"), str(tmp / "p2.plasmid.fasta")], capture_output=True, text=True)
    check("a run with no result files is a failed run (exit 3), not an empty prediction", done.returncode == 3)
    (empty / "s1_results.tab").write_text("number\tContig_name\n")
    done = subprocess.run([sys.executable, str(FOLDER / "adapt.py"), str(empty), str(tmp / "contigs.fa"), str(tmp / "p3.plasmid.fasta")], capture_output=True, text=True)
    check("result tables without any bin file are an empty prediction (exit 0)", done.returncode == 0 and (tmp / "p3.plasmid.fasta").stat().st_size == 0)

print("manifest and runner")
ini = (FOLDER / "plasbench-tool.ini").read_text(encoding="utf-8")
check("the source is pinned to the 0.7.0 commit", "ref = 793c952b2d93c0b243b23fbaecbadff2051b5802" in ini)
check("the manifest says it is a pipeline and the limits are stated", "method_class = pipeline" in ini and "no database release date" in ini)
runner = (FOLDER / "run.sh").read_text(encoding="utf-8")
check("the runner takes a lock so two samples never share the folder", "flock" in runner)
check("a missing conda is an error (exit 4)", "exit 4" in runner)
print("assembly graph")
import graph  # noqa: E402
spades = graph.convert("S\t7\tACGT\tDP:f:12.9\tKC:i:2236895\n")
check("a SPAdes segment loses DP:f, so KC is where gplas looks for it", spades == "S\t7\tACGT\tKC:i:2236895\n", spades)
check("a segment without KC (Unicycler) is untouched", graph.convert("S\t7\tACGT\tLN:i:4\tDP:f:1.0\n") == "S\t7\tACGT\tLN:i:4\tDP:f:1.0\n")
check("links are untouched", graph.convert("L\t7\t+\t8\t-\t55M\n") == "L\t7\t+\t8\t-\t55M\n")
check("the runner gives gplas the converted graph", "graph.py" in runner and 'GRAPH=$(cd "$OUT" && pwd)/graph_for_gplas.gfa' in runner)
if FAILURES:
    print("FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("GPLAS ADD-ON TESTS PASSED")
