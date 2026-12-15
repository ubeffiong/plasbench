#!/usr/bin/env python3
"""Evidence coverage for an isolate without a reference (python/evidence_coverage.py): within, partial or outside, with a reason per dimension."""
import csv
import gzip
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import evidence_coverage as ec  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", restval="")
        writer.writeheader()
        writer.writerows(rows)


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def scored(sample, size, organism="Escherichia coli", gram="Gram-negative", track="short_read", parent=""):
    return {"sample": sample, "parent_sample": parent, "analysis_track": track, "organism": organism, "gram_group": gram, "input_assembly_size_bp": str(size),
            "input_contig_count": "100", "input_n50": "50000", "input_gc_percent": "50", "read_depth_x": "80"}


def states(result):
    return {d["dimension"]: d["state"] for d in result[1]}


DOMAIN = [scored(f"s{i}", 5_000_000 + i * 100_000) for i in range(5)]
SAMPLE = {"organism": "Escherichia coli", "gram_group": "Gram-negative", "input_assembly_size_bp": "5200000", "input_contig_count": "100",
          "input_n50": "50000", "input_gc_percent": "50", "read_depth_x": "80"}


def rules():
    got = ec.assess(DOMAIN, SAMPLE, "short_read", 5)
    check("an isolate like the scored ones is within", got[0] == "within" and set(states(got).values()) == {"within"}, got)
    got = ec.assess(DOMAIN, dict(SAMPLE, input_assembly_size_bp="9000000"), "short_read", 5)
    check("a size outside the scored range is partial and says the range", got[0] == "partial" and states(got)["input_assembly_size_bp"] == "outside"
          and "5e+06 to 5.4e+06" in next(d["reason"] for d in got[1] if d["dimension"] == "input_assembly_size_bp"), got)
    got = ec.assess(DOMAIN, dict(SAMPLE, organism="Klebsiella pneumoniae"), "short_read", 5)
    check("an unseen organism in a covered Gram group is partial", got[0] == "partial" and states(got)["organism"] == "outside", got)
    check("an unseen Gram group is outside", ec.assess(DOMAIN, dict(SAMPLE, gram_group="Gram-positive"), "short_read", 5)[0] == "outside")
    check("a platform nothing was scored on is outside", ec.assess(DOMAIN, SAMPLE, "long_read", 5)[0] == "outside")
    got = ec.assess(DOMAIN, dict(SAMPLE, organism="", read_depth_x=""), "short_read", 5)
    check("what is not known is not_assessed, so the isolate cannot be within", got[0] == "partial" and states(got)["organism"] == "not_assessed"
          and states(got)["read_depth_x"] == "not_assessed", got)
    got = ec.assess(DOMAIN[:3], SAMPLE, "short_read", 5)
    check("too few scored isolates: partial counts, no ranges", got[0] == "partial" and states(got)["platform"] == "partial" and states(got)["input_n50"] == "not_assessed", got)
    derived = DOMAIN[:1] + [scored(f"d{i}", 5_000_000, parent="s0") for i in range(6)]
    got = ec.assess(derived, SAMPLE, "short_read", 5)
    check("depth-ladder points count once, as their parent", next(d["scored_isolates"] for d in got[1] if d["dimension"] == "platform") == 1, got)
    check("nothing scored at all is outside", ec.assess([], SAMPLE, "short_read", 5)[0] == "outside")


def fasta(folder, length):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "contigs.fasta").write_text(">c1\n" + "ACGT" * (length // 4) + "\n", encoding="utf-8")


def reads(folder, run, n):
    for mate in (1, 2):
        with gzip.open(folder / f"{run}_{mate}.fastq.gz", "wt", encoding="utf-8") as handle:
            handle.write("@r\n" + "A" * n + "\n+\n" + "I" * n + "\n")


def files():
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        sheet, data = [], t / "data"
        for i in range(5):
            name = f"s{i}"
            fasta(data / name, 4000 + 400 * i)
            write(data / name / "observed_depth.tsv", ["reference_bp", "read_bases", "observed_depth_x"],
                  [{"reference_bp": "1", "read_bases": str((4000 + 400 * i) * 50 + i * 4000), "observed_depth_x": "999999"}])
            sheet.append({"sample_id": name, "assembly_accession": "GCF_1", "sra_run": "R", "organism": "Escherichia coli", "gram_group": "Gram-negative"})
        fasta(data / "new", 4800)
        reads(data / "new", "R9", 4800 * 30)      # two mates: 60x of its own assembly
        sheet.append({"sample_id": "new", "assembly_accession": "NA", "sra_run": "R9", "organism": "Escherichia coli", "gram_group": "Gram-negative"})
        write(t / "samples.tsv", list(sheet[0]), sheet)
        write(t / "scores.tsv", ["sample", "tool", "analysis_track"], [{"sample": f"s{i}", "tool": tool, "analysis_track": "short_read"} for i in range(5) for tool in "ab"])
        ec.main(["cohort", "--scores", str(t / "scores.tsv"), "--sample-sheet", str(t / "samples.tsv"), "--data-dir", str(data), "--out-prefix", str(t / "benchmark")])
        domain = read(t / "benchmark.evidence_domain.tsv")
        check("one domain row per scored isolate, depth from the read bases over its own assembly", len(domain) == 5 and domain[0]["read_depth_x"] == "50.0000", domain[:1])
        rows = read(t / "benchmark.evidence_coverage.tsv")
        by = {r["dimension"]: r for r in rows}
        check("only the reads-only isolate is assessed", {r["sample"] for r in rows} == {"new"}, rows[:1])
        check("its depth is counted from its reads the same way", by["read_depth_x"]["value"] == "60.0000" and by["read_depth_x"]["state"] == "outside", by["read_depth_x"])
        check("its own assembly is measured", by["input_assembly_size_bp"]["value"] == "4800" and by["input_assembly_size_bp"]["state"] == "within", by["input_assembly_size_bp"])

        report = t / "selection_report.json"
        for domain_file, expected in ((t / "benchmark.evidence_domain.tsv", "partial"), (t / "absent.tsv", "not_assessed")):
            report.write_text(json.dumps({"analysis_track": "short_read", "organism": "Escherichia coli", "gram_group": "Gram-negative", "selected_tool": "a"}), encoding="utf-8")
            done = subprocess.run([sys.executable, str(ROOT / "python" / "evidence_coverage.py"), "isolate", "--domain", str(domain_file), "--data-dir", str(data),
                                   "--sample", "new", "--run", "R9", "--report", str(report)], capture_output=True, text=True)
            got = json.loads(report.read_text(encoding="utf-8"))
            check(f"the selection report gains the coverage ({expected}) and keeps the rest", done.returncode == 0 and got["selected_tool"] == "a"
                  and got["evidence_coverage"]["state"] == expected and "does not say" in got["evidence_coverage"]["note"], (done.stderr[-300:], got))


rules()
files()
if FAILURES:
    print("EVIDENCE COVERAGE TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL EVIDENCE COVERAGE TESTS PASSED")
