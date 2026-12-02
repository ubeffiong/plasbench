#!/usr/bin/env python3
"""
reproduce_teixeira_reconstruction.py -- run PlasBench's contig-clustering code on a published benchmark's own predictions.

Input is data/predictions.xlsx of github.com/broadinstitute/plasmid-detection-benchmark (MIT; Teixeira et al. 2025,
doi 10.1093/bib/bbaf589): per short-read contig, the hybrid replicon it belongs to and each reconstruction tool's bin. No
tool is run. This checks PlasBench's implementation and shows whether the published ordering holds under the variants of
the 2026 response (doi 10.1093/bib/bbag317).

The authors' conventions, taken from scripts/reconstruction.metrics.py and utils/metrics.py:
  * only isolates with a complete hybrid assembly; Enterobacterales and Enterococcus separately;
  * every hybrid replicon and every bin is a label made unique to its isolate; an empty tool cell means "chromosome";
  * a contig with several labels contributes every (truth, predicted) combination, each counted once;
  * for Enterococcus, PlasBin-Flow is taken from the "best detector" sheet;
  * percentile bootstrap over isolates (an isolate drawn twice keeps its labels, so its contigs are counted twice).
Their random generator is NumPy's, so bootstrap bounds agree only approximately; point estimates use every isolate once.

Variants written: weighting count or length; scope all_contigs, or plasmid_involved (without contigs chromosomal in truth
and unbinned). Standard library only.

Usage: python python/reproduce_teixeira_reconstruction.py --xlsx predictions.xlsx --out cohorts/published/teixeira2025.reconstruction.tsv
"""

import argparse
import hashlib
import itertools
import os
import random
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import contig_clustering as cc  # noqa: E402
import run_inputs  # noqa: E402

EXPECTED_SHA256 = "db558a6775f473662369fb1c358f28530f85883ea3767beb807d031d2646e091"
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
TAXA = ("Enterobacterales", "Enterococcus")
FIELDS = ["taxon", "tool", "scope", "weighting", "n_isolates", "contigs", "homogeneity", "completeness", "nmi", "nmi_boot_median",
          "nmi_ci_low", "nmi_ci_high", "rank_nmi"]


def sheets(path):
    """{sheet name: [row dicts keyed by the first row]} of an .xlsx."""
    result = {}
    with zipfile.ZipFile(path) as archive:
        strings = ["".join(t.text or "" for t in item.iter(NS + "t"))
                   for item in ET.fromstring(archive.read("xl/sharedStrings.xml")).findall(NS + "si")]
        targets = {r.get("Id"): r.get("Target") for r in ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))}
        for sheet in ET.fromstring(archive.read("xl/workbook.xml")).iter(NS + "sheet"):
            member = "xl/" + targets[sheet.get(REL)].lstrip("/").removeprefix("xl/")
            table = []
            for row in ET.fromstring(archive.read(member)).iter(NS + "row"):
                cells = {}
                for cell in row.findall(NS + "c"):
                    column = re.match(r"[A-Z]+", cell.get("r")).group(0)
                    value = cell.find(NS + "v")
                    text = value.text if value is not None else ""
                    cells[column] = strings[int(text)] if cell.get("t") == "s" and text else text
                table.append(cells)
            header = table[0]
            result[sheet.get("name")] = [{name: row.get(column, "") for column, name in header.items()} for row in table[1:]]
    return result


def labels(text):
    return [part.strip() for part in str(text).split(";") if part.strip()]


def items_by_isolate(book, taxon, tool, scope):
    """{isolate: [(truth, predicted, 1, contig length)]} under the authors' conventions."""
    key = lambda r: (r["Sample ID"], r["SR contig ID"])
    main = {key(r): r for r in book["Plasmid Reconstruction"]}
    best = {key(r): r for r in book["Plasmid Reconst. (Best Det.)"]}
    result = defaultdict(list)
    for truth_row in book["Ground-truth"]:
        if truth_row["Taxon"] != taxon or str(truth_row["Has complete hybrid assembly?"]).strip().lower() not in ("1", "true"):
            continue
        row = best[key(truth_row)] if tool == "PlasBin-Flow" and taxon == "Enterococcus" else main.get(key(truth_row))
        if row is None:
            continue
        truth, predicted = labels(truth_row["Hybrid contig ID"]), labels(row.get(tool, "")) or ["chromosome"]
        if not truth:
            continue
        chromosomal = str(truth_row["Ground-truth class"]).strip().lower() == "chromosome"
        if scope == "plasmid_involved" and chromosomal and [p.lower() for p in predicted] == ["chromosome"]:
            continue
        isolate = truth_row["Sample ID"]
        length = float(truth_row["SR contig length"] or 0)
        result[isolate].extend((t, p, 1.0, length) for t, p in itertools.product(truth, predicted))
    return result


def pooled(per_isolate, weighting, draws):
    """Metrics of isolates drawn with multiplicity `draws`, labels kept (a repeated isolate doubles its counts)."""
    total, truth, predicted, joint = 0.0, 0.0, 0.0, 0.0
    index = 2 if weighting == "count" else 3
    for isolate, times in draws.items():
        a, b, c = defaultdict(float), defaultdict(float), defaultdict(float)
        for item in per_isolate[isolate]:
            weight = item[index] * times
            a[item[0]] += weight
            b[item[1]] += weight
            c[(item[0], item[1])] += weight
        total += sum(a.values())
        truth += cc._xlogx(a.values())
        predicted += cc._xlogx(b.values())
        joint += cc._xlogx(c.values())
    return cc.metrics_of((total, truth, predicted, joint))


def analyse(book, iterations, seed):
    tools = [c for c in book["Plasmid Reconstruction"][0] if c not in ("Sample ID", "SR contig ID")]
    rows = []
    for taxon in TAXA:
        for scope in cc.SCOPES:
            for weighting in cc.WEIGHTINGS:
                block = []
                for tool in tools:
                    data = items_by_isolate(book, taxon, tool, scope)
                    isolates = sorted(data)
                    point = pooled(data, weighting, dict.fromkeys(isolates, 1))
                    rng, values = random.Random(seed), []
                    for _ in range(iterations):
                        draws = defaultdict(int)
                        for _ in isolates:
                            draws[isolates[rng.randrange(len(isolates))]] += 1
                        values.append(pooled(data, weighting, draws)["nmi"])
                    values.sort()
                    row = {"taxon": taxon, "tool": tool, "scope": scope, "weighting": weighting, "n_isolates": len(isolates),
                           "contigs": sum(len(v) for v in data.values()),
                           **{m: f"{point[m]:.4f}" for m in cc.METRICS}}
                    if values:
                        row.update(nmi_boot_median=f"{values[len(values) // 2]:.4f}", nmi_ci_low=f"{values[int(0.025 * (len(values) - 1))]:.4f}",
                                   nmi_ci_high=f"{values[int(0.975 * (len(values) - 1))]:.4f}")
                    block.append((point["nmi"], tool, row))
                for rank, (_, _, row) in enumerate(sorted(block, key=lambda b: (-b[0], b[1])), 1):
                    row["rank_nmi"] = rank
                    rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--xlsx", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--bootstrap", type=int, default=200)
    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--allow-other-file", action="store_true", help="analyse a workbook whose checksum differs from the recorded one")
    args = parser.parse_args(argv)
    with open(args.xlsx, "rb") as handle:
        digest = hashlib.sha256(handle.read()).hexdigest()
    if digest != EXPECTED_SHA256 and not args.allow_other_file:
        raise SystemExit(f"ERROR: {args.xlsx} has SHA-256 {digest}, expected {EXPECTED_SHA256} (--allow-other-file to analyse it anyway)")
    rows = analyse(sheets(args.xlsx), args.bootstrap, args.seed)
    run_inputs.write_table(args.out, FIELDS, rows)
    for row in rows:
        if row["rank_nmi"] == 1:
            print(f"{row['taxon']:<17} {row['scope']:<17} {row['weighting']:<7} leader by NMI: {row['tool']} ({row['nmi']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
