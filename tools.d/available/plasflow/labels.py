#!/usr/bin/env python3
"""PlasFlow output table -> contig, label, score.

usage: labels.py PLASFLOW_TSV OUT_TSV

PlasFlow writes one row per contig with a `label` such as `plasmid.Proteobacteria`, `chromosome.Proteobacteria` or `unclassified`, and one probability column per
class (`plasmid.<phylum>`, `chromosome.<phylum>`). A contig is a plasmid when its label starts with `plasmid`; `unclassified` (no class reached the threshold) is
written as chromosome, i.e. not called plasmid, and counted on stderr. The score is the sum of the plasmid.* probabilities. Standard library only, and written for Python 3.5 (PlasFlow's environment has no newer one): no f-strings.
"""
import csv
import sys


def main(argv):
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    source, out = argv[1:]
    with open(source, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    if not rows:
        print("labels.py: no rows in " + source + "; the PlasFlow run did not finish", file=sys.stderr)
        return 2
    needed = {"contig_name", "label"}
    missing = needed - set(rows[0])
    if missing:
        print("labels.py: missing column(s) " + ", ".join(sorted(missing)) + " in " + source, file=sys.stderr)
        return 2
    plasmid_columns = [c for c in rows[0] if c.startswith("plasmid.")]
    plasmid = unclassified = 0
    with open(out, "w", encoding="utf-8", newline="") as handle:
        handle.write("contig\tlabel\tscore\n")
        for row in rows:
            label = row["label"].strip()
            is_plasmid = label.startswith("plasmid")
            unclassified += label == "unclassified"
            plasmid += is_plasmid
            score = sum(float(row[c]) for c in plasmid_columns if row[c] not in ("", None))
            handle.write("{}\t{}\t{:.6f}\n".format(row["contig_name"], "plasmid" if is_plasmid else "chromosome", score))
    print("labels.py: {} contigs, {} plasmid, {} unclassified (written as chromosome)".format(len(rows), plasmid, unclassified), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
