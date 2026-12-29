#!/usr/bin/env python3
"""Locus slices: the reads touching a locus are tabled and classified as the spanning check classifies them, capped, with the unspanned loci first."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import truth_locus_slices as tls  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("  PASS " if ok else "  FAIL ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


def paf(read, qlen, qs, qe, tname, tlen, ts, te, mapq=60, strand="+"):
    return "\t".join(map(str, [read, qlen, qs, qe, strand, tname, tlen, ts, te, qe - qs, qe - qs, mapq]))


def tsv(path, header, rows):
    with open(path, "w", newline="") as h:
        w = csv.writer(h, delimiter="\t", lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def read_tsv(path):
    with open(path, newline="") as h:
        return list(csv.DictReader((line for line in h if not line.startswith("#")), delimiter="\t"))


check("slice names carry nothing a path could misuse", tls.safe("a/b c:d") == "a_b_c_d")
order = tls.pick_loci([{"sequence_id": "p", "start": "100", "status": "spanned"}, {"sequence_id": "p", "start": "50", "status": "unspanned"},
                       {"sequence_id": "p", "start": "10", "status": "not_assessed"}], 5)
check("loci that are not spanned come first and unassessed ones are left out", [r["start"] for r in order] == ["50", "100"], order)
check("the number of loci is capped", len(tls.pick_loci([{"sequence_id": "p", "start": str(i), "status": "spanned"} for i in range(9)], 4)) == 4)

with tempfile.TemporaryDirectory() as tmp:
    plasmid_len = 20000
    lines = []
    for i in range(3):   # clean spanning reads: cover the locus (8000-8600) and 1000 bp of flank each side
        lines.append(paf(f"clean{i}", 12000, 0, 12000, "p1", plasmid_len, 6500, 18500 - 500))
    lines.append(paf("short", 2500, 0, 2500, "p1", plasmid_len, 7500, 10000))                      # touches the locus, no flank on the left
    lines.append(paf("chim", 12000, 0, 6000, "p1", plasmid_len, 6500, 12500))                        # one half of a chimera ...
    lines.append(paf("chim", 12000, 6100, 12000, "other", 50000, 100, 6000))                        # ... the rest is elsewhere
    lines.append(paf("far", 4000, 0, 4000, "p1", plasmid_len, 15000, 19000))                         # does not touch the locus
    open(os.path.join(tmp, "x.paf"), "w").write("\n".join(lines) + "\n")
    tsv(os.path.join(tmp, "truth.tsv"), ["sequence_id", "molecule_type", "length"], [["p1", "PLASMID", plasmid_len], ["other", "CHROMOSOME", 50000]])
    tsv(os.path.join(tmp, "loci.tsv"), ["sequence_id", "start", "end", "feature_type", "label", "status"],
        [["p1", 8000, 8600, "amr", "blaX", "unspanned"], ["p1", 100, 200, "is", "IS26", "near_replicon_end"]])
    out = os.path.join(tmp, "slices")
    run = subprocess.run([sys.executable, os.path.join(ROOT, "python", "truth_locus_slices.py"), "--paf", os.path.join(tmp, "x.paf"), "--truth",
                          os.path.join(tmp, "truth.tsv"), "--loci", os.path.join(tmp, "loci.tsv"), "--out-dir", out, "--bam", "all.bam"],
                         capture_output=True, text=True)
    check("the script runs", run.returncode == 0, run.stderr)
    manifest = read_tsv(os.path.join(out, "manifest.tsv"))
    check("one slice is written, the locus near the replicon end is not", len(manifest) == 1 and manifest[0]["label"] == "blaX", manifest)
    m = manifest[0] if manifest else {}
    check("the manifest gives a region to type into a viewer", m.get("region") == "p1:7001-9600", m)
    check("the manifest gives the command that cuts the same region from a BAM", "samtools view -b all.bam p1:7001-9600" in m.get("bam_command", ""), m)
    reads = read_tsv(os.path.join(out, m.get("slice", "none") + ".reads.tsv"))
    classes = {r["read"]: r["class"] for r in reads}
    check("clean spanning reads are classified clean", all(classes.get(f"clean{i}") == "clean" for i in range(3)), classes)
    check("a read without the flank is touching", classes.get("short") == "touching", classes)
    check("a read half of which aligns elsewhere is chimeric", classes.get("chim") == "chimeric", classes)
    check("a read that does not reach the locus is not listed", "far" not in classes, classes)
    check("clean reads come before chimeric ones, and those before the rest", [r["class"] for r in reads] == sorted([r["class"] for r in reads], key=lambda c: tls.ORDER[c]),
          [r["class"] for r in reads])
    paf_slice = open(os.path.join(out, m["slice"] + ".paf")).read().splitlines()
    check("the PAF slice holds only the listed reads", {line.split("\t")[0] for line in paf_slice} == set(classes), paf_slice)

    # the cap on reads
    many = [paf(f"r{i}", 12000, 0, 12000, "p1", plasmid_len, 6500, 18000) for i in range(30)]
    open(os.path.join(tmp, "m.paf"), "w").write("\n".join(many) + "\n")
    out2 = os.path.join(tmp, "slices2")
    subprocess.run([sys.executable, os.path.join(ROOT, "python", "truth_locus_slices.py"), "--paf", os.path.join(tmp, "m.paf"), "--truth", os.path.join(tmp, "truth.tsv"),
                    "--loci", os.path.join(tmp, "loci.tsv"), "--out-dir", out2, "--max-reads", "5"], capture_output=True, text=True)
    m2 = read_tsv(os.path.join(out2, "manifest.tsv"))[0]
    check("the number of reads written is capped and the rest is counted", m2["reads_written"] == "5" and m2["reads_not_written"] == "25", m2)
    # a region over the size cap gets no slice and says why
    out3 = os.path.join(tmp, "slices3")
    subprocess.run([sys.executable, os.path.join(ROOT, "python", "truth_locus_slices.py"), "--paf", os.path.join(tmp, "m.paf"), "--truth", os.path.join(tmp, "truth.tsv"),
                    "--loci", os.path.join(tmp, "loci.tsv"), "--out-dir", out3, "--max-region-bp", "1000"], capture_output=True, text=True)
    m3 = read_tsv(os.path.join(out3, "manifest.tsv"))[0]
    check("a region over the size cap gets no slice and the manifest says why", "no slice" in m3["status"] and m3["reads_written"] == "0", m3)

print()
if failures:
    print("FAILED:", failures)
    sys.exit(1)
print("all passed")
