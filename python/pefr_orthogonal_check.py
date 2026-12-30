#!/usr/bin/env python3
"""
pefr_orthogonal_check.py -- do the long-read bridges (pefr_orthogonal.py) join contigs of one molecule? A check on a REAL isolate that has a closed truth assembly (docs/PEFR.md).

The long-read arm turns each read that crosses a middle contig, with aligned contigs on both sides, into a bridge (previous, contig, next). This command asks of every bridge: do the
three contigs sit on the same replicon of the closed assembly? It is a check of the evidence on real data, not a score and not a calibration: it reads the contigs, the long reads and the
closed assembly, and writes one table.

  1. Each contig is placed on the closed assembly (minimap2 -x asm5): the replicon that holds the most of its aligned bases, if those bases are at least PLACE_SHARE of the contig's length;
     otherwise the contig is `unplaced` (a repeat that sits on several replicons is `multi` when no replicon holds PLACE_SHARE of it alone).
  2. The long reads are mapped to the contigs and chained into bridges exactly as the audit reads them (pefr_orthogonal.bridges), and each bridge is judged:
       same_molecule   all three contigs are placed on one replicon
       crosses         two placed contigs lie on different replicons: the read joins molecules the truth keeps apart (a chimeric read, or a repeat the contig stands for)
       not_judged      a contig of the bridge is unplaced or multi, so the truth cannot say
  3. Rows: bridges and the reads behind them by verdict, the share of judged bridges that are right, the same for bridges with at least MIN_READS reads, and how many plasmid contigs have a bridge
     to another contig of the same plasmid.

What it cannot say: with a few bridges the share is a count, not a rate; a closed assembly built from the same long reads is not independent of them (the trial's truth is a hybrid assembly that
used these reads), so agreement here shows the bridges are real joins of the molecules the reads came from, not that they were found without the reads the truth used.

  pefr_orthogonal_check.py --contigs contigs.fasta --long-reads ont.fastq.gz --truth truth.fasta --out-prefix out/benchmark
"""
import argparse
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pefr_guard import guarded  # noqa: E402
import pefr_orthogonal as orth  # noqa: E402
from reference_free_checks import read_fasta  # noqa: E402

PLACE_SHARE = 0.80
MIN_READS = 2
FIELDS = ["scope", "metric", "value", "n", "note"]


def place_contigs(contigs, truth, threads=4):
    """{contig: replicon | 'unplaced' | 'multi'} from a minimap2 -x asm5 alignment of the contigs onto the closed assembly."""
    lengths = {name: len(seq) for name, seq in read_fasta(contigs).items()}
    process = subprocess.run(["minimap2", "-x", "asm5", "--secondary=no", "-t", str(threads), str(truth), str(contigs)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if process.returncode != 0:
        raise RuntimeError("minimap2 failed placing the contigs on the closed assembly")
    covered = defaultdict(lambda: defaultdict(int))
    for line in process.stdout.splitlines():
        f = line.split("\t")
        if len(f) < 12:
            continue
        try:
            covered[f[0]][f[5]] += int(f[3]) - int(f[2])
        except ValueError:
            continue
    placed = {}
    for contig, length in lengths.items():
        by = covered.get(contig, {})
        total = sum(by.values())
        if not length or not by:
            placed[contig] = "unplaced"
            continue
        replicon, bases = max(by.items(), key=lambda kv: kv[1])
        if bases >= PLACE_SHARE * length:
            placed[contig] = replicon
        elif total >= PLACE_SHARE * length:
            placed[contig] = "multi"
        else:
            placed[contig] = "unplaced"
    return placed


def judge(bridge, placed):
    names = [part[:-1] for part in bridge]
    where = [placed.get(n, "unplaced") for n in names]
    if any(w in ("unplaced", "multi") for w in where):
        return "not_judged"
    return "same_molecule" if len(set(where)) == 1 else "crosses"


def check(contigs, long_reads, truth, threads=4, paf_lines=None, placed=None):
    """(rows, bridges {bridge: (reads, verdict)})."""
    placed = placed if placed is not None else place_contigs(contigs, truth, threads)
    lines = paf_lines if paf_lines is not None else orth.run_long(contigs, long_reads, threads)
    counts = orth.bridges(orth.parse_paf(lines))
    judged = {b: (n, judge(b, placed)) for b, n in counts.items()}
    verdicts = defaultdict(lambda: [0, 0])
    for _, (n, verdict) in judged.items():
        verdicts[verdict][0] += 1
        verdicts[verdict][1] += n
    rows = [{"scope": "contigs", "metric": "placed_on_one_replicon", "value": str(sum(1 for v in placed.values() if v not in ("unplaced", "multi"))), "n": len(placed), "note": "of the contigs"},
            {"scope": "contigs", "metric": "unplaced_or_multi", "value": str(sum(1 for v in placed.values() if v in ("unplaced", "multi"))), "n": len(placed), "note": "no replicon holds the contig alone"}]
    for verdict in ("same_molecule", "crosses", "not_judged"):
        rows.append({"scope": "bridges", "metric": verdict, "value": str(verdicts[verdict][0]), "n": verdicts[verdict][1], "note": "distinct bridges; n is the reads behind them"})
    right, wrong = verdicts["same_molecule"][0], verdicts["crosses"][0]
    rows.append({"scope": "bridges", "metric": "share_same_molecule", "value": "" if right + wrong == 0 else f"{right / (right + wrong):.4f}", "n": right + wrong, "note": "of the judged bridges"})
    strong = [(b, v) for b, (n, v) in judged.items() if n >= MIN_READS and v in ("same_molecule", "crosses")]
    good = sum(1 for _, v in strong if v == "same_molecule")
    rows.append({"scope": "bridges", "metric": f"share_same_molecule_min{MIN_READS}_reads", "value": "" if not strong else f"{good / len(strong):.4f}", "n": len(strong),
                 "note": f"judged bridges with at least {MIN_READS} reads"})
    return rows, judged, placed


@guarded
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--contigs", required=True)
    parser.add_argument("--long-reads", required=True)
    parser.add_argument("--truth", required=True, help="the closed assembly (FASTA, one record per replicon)")
    parser.add_argument("--out-prefix", required=True)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args(argv)
    for label, path in (("contigs", args.contigs), ("long reads", args.long_reads), ("truth", args.truth)):
        if not Path(path).is_file():
            print(f"error: the {label} file {path} does not exist", file=sys.stderr)
            return 2
    try:
        rows, judged, _ = check(args.contigs, args.long_reads, args.truth, max(1, args.threads))
    except (OSError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    from evidence_coverage import write_tsv
    write_tsv(args.out_prefix + ".pefr_orthogonal_check.tsv", FIELDS, rows)
    shares = {r["metric"]: r["value"] for r in rows}
    print(f"pefr_orthogonal_check: {len(judged)} bridge(s); share on one molecule {shares.get('share_same_molecule') or 'not defined'} -> {args.out_prefix}.pefr_orthogonal_check.tsv", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
