#!/usr/bin/env python3
"""
pefr_orthogonal_check.py -- do the long-read bridges (pefr_orthogonal.py) join contigs of one molecule? A check on a REAL isolate that has a closed truth assembly (docs/PEFR.md).

The long-read arm turns each read that crosses a middle contig, with aligned contigs on both sides, into a bridge (previous, contig, next). This command asks of every bridge: do the
three contigs sit on the same replicon of the closed assembly? It is a check of the evidence on real data, not a score and not a calibration: it reads the contigs, the long reads and the
closed assembly, and writes one table.

  1. Each contig is placed on the closed assembly (minimap2 -x asm5, secondary alignments kept): its set of replicons is every replicon whose alignments cover at least PLACE_SHARE of the
     contig on their own, so a repeat (an insertion sequence) found whole on the chromosome and on a plasmid has both. `mosaic` is a contig no single replicon covers but several do together;
     `unplaced` is one not found in the closed assembly.
  2. The long reads are mapped to the contigs and chained into bridges exactly as the audit reads them (pefr_orthogonal.bridges), and each bridge is judged:
       same_molecule   one replicon is in the sets of all three contigs
       crosses         every contig is placed and no replicon holds all three: the read joins molecules the truth keeps apart (a chimeric read, or a mis-mapped repeat)
       not_judged      a contig of the bridge is unplaced or mosaic, so the truth cannot say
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


def _union(intervals):
    total, end = 0, -1
    for start, stop in sorted(intervals):
        if stop <= end:
            continue
        total += stop - max(start, end)
        end = stop
    return total


def place_contigs(contigs, truth, threads=4):
    """{contig: frozenset of replicons | 'mosaic' | 'unplaced'} from a minimap2 -x asm5 alignment (secondary alignments kept) of the contigs onto the closed assembly. A replicon is in a
    contig's set when its alignments cover at least PLACE_SHARE of the contig on their own, so a repeat that sits on several replicons has several. `mosaic`: no replicon covers
    PLACE_SHARE alone but together they do (a contig that joins pieces of different replicons). `unplaced`: the contig is not found in the closed assembly."""
    lengths = {name: len(seq) for name, seq in read_fasta(contigs).items()}
    process = subprocess.run(["minimap2", "-x", "asm5", "-N", "50", "-p", "0.5", "-t", str(threads), str(truth), str(contigs)], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if process.returncode != 0:
        raise RuntimeError("minimap2 failed placing the contigs on the closed assembly")
    spans = defaultdict(lambda: defaultdict(list))
    for line in process.stdout.splitlines():
        f = line.split("\t")
        if len(f) < 12:
            continue
        try:
            spans[f[0]][f[5]].append((int(f[2]), int(f[3])))
        except ValueError:
            continue
    placed = {}
    for contig, length in lengths.items():
        by = spans.get(contig, {})
        if not length or not by:
            placed[contig] = "unplaced"
            continue
        sets = frozenset(r for r, iv in by.items() if _union(iv) >= PLACE_SHARE * length)
        if sets:
            placed[contig] = sets
        elif _union([iv for ivs in by.values() for iv in ivs]) >= PLACE_SHARE * length:
            placed[contig] = "mosaic"
        else:
            placed[contig] = "unplaced"
    return placed


def _sets(bridge, placed):
    out = []
    for part in bridge:
        where = placed.get(part[:-1], "unplaced")
        if isinstance(where, str):
            where = frozenset() if where in ("unplaced", "mosaic") else frozenset((where,))
        out.append(frozenset(where))
    return out


def judge(bridge, placed):
    """same_molecule: one replicon holds all three contigs (a repeat contig on several replicons counts for each, so a read through a repeat joins the flanks that share a replicon);
    crosses: every contig is found in the closed assembly and no replicon holds all three; not_judged: a contig is unplaced or mosaic, so the truth cannot say."""
    sets = _sets(bridge, placed)
    if any(not s for s in sets):
        return "not_judged"
    return "same_molecule" if sets[0] & sets[1] & sets[2] else "crosses"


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
    found = [v for v in placed.values() if not isinstance(v, str)]
    rows = [{"scope": "contigs", "metric": "on_one_replicon", "value": str(sum(1 for v in found if len(v) == 1)), "n": len(placed), "note": "of the contigs"},
            {"scope": "contigs", "metric": "repeat_on_several_replicons", "value": str(sum(1 for v in found if len(v) > 1)), "n": len(placed), "note": "a contig found whole on two or more replicons"},
            {"scope": "contigs", "metric": "unplaced_or_mosaic", "value": str(sum(1 for v in placed.values() if isinstance(v, str))), "n": len(placed), "note": "not found whole on any replicon"}]
    for verdict in ("same_molecule", "crosses", "not_judged"):
        rows.append({"scope": "bridges", "metric": verdict, "value": str(verdicts[verdict][0]), "n": verdicts[verdict][1], "note": "distinct bridges; n is the reads behind them"})
    bridged = defaultdict(set)                                   # replicon -> contigs that sit in a same-molecule bridge on it
    inside = defaultdict(int)
    for bridge, (n, verdict) in judged.items():
        if verdict == "same_molecule":
            sets = _sets(bridge, placed)
            for replicon in sets[0] & sets[1] & sets[2]:
                inside[replicon] += 1
                bridged[replicon].update(part[:-1] for part in bridge)
    held = defaultdict(int)
    for contig, where in placed.items():
        if not isinstance(where, str) and len(where) == 1:
            held[next(iter(where))] += 1
    for replicon in sorted(held):
        rows.append({"scope": "replicon:" + replicon, "metric": "contigs_in_a_bridge", "value": str(len(bridged[replicon] & {c for c, w in placed.items() if not isinstance(w, str) and w == frozenset((replicon,))})), "n": held[replicon],
                     "note": f"of the contigs found only here; {inside[replicon]} same-molecule bridge(s) on it"})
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
