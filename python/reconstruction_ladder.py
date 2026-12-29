#!/usr/bin/env python3
"""A named ladder of correctness for each truth plasmid, with chimera and rotation-invariant exactness.

Base-level F1 says how many bases matched. It does not say whether a plasmid came back as ONE molecule,
whether that molecule is mixed with another plasmid or the chromosome, or whether it is the right circle.
For each truth plasmid and tool this reports the highest level reached:

  L0 detected       at least --detect (0.10) of the plasmid is present in the tool's records
  L1 membership     at least --whole (0.90) is present, spread over any number of records
  L2 one clean bin  one record carries at least --whole of it and that record is not chimeric
  L3 order          that record is co-linear with the plasmid: same order and orientation, up to the choice of
                    start and strand (a circle read from another point or the other way still passes)
  L4 exact circle   that record is the plasmid's exact sequence, up to rotation and reverse complement

and an error class, in this order: `missing` (below L0), `chimera` (a record that holds at least --detect of this
plasmid also draws at least --chimera of its own k-mers from another truth plasmid or the chromosome), `split` (no
single record reaches --whole but together they do not either, or only together they do), `ok`. A predicted record
that matches no truth sequence is `extra` and is counted per tool.

Presence is exact k-mer sharing (k = --k, canonical, so strand does not matter), not alignment. It needs no
aligner and cannot be fooled by a different start point, but it also sees nothing that k-mers do not: a plasmid
differing from the truth by scattered point errors loses coverage in proportion, and an inversion shorter than k
is invisible. Every molecule is read as a circle: a linear plasmid read from its other end, or with its ends joined,
is reported as equal, which is wrong for a linear molecule.

Optional --payload (plasmid, start, end, kind; 1-based inclusive) marks regions that matter more (replicon,
relaxase, oriT, resistance cassettes with their IS junctions). Recovery is then also reported with those bases
counted --weights times (default 1, 5, 20); the table gives the lowest and highest. The weights are a proposal, a
sensitivity range and never a ranking. Descriptive; no registered score or rank changes. Standard library only.
"""
import argparse
import csv
import sys
from collections import defaultdict

COMP = str.maketrans("ACGT", "TGCA")
LADDER = ("none", "L0", "L1", "L2", "L3", "L4")
FIELDS = ("tool", "plasmid", "length", "coverage_union", "coverage_best_record", "records_touching", "level", "error_class", "chimeric_with",
          "recovery_unweighted", "recovery_weighted_min", "recovery_weighted_max")
SUMMARY_FIELDS = ("tool", "plasmids", "L0", "L1", "L2", "L3", "L4", "missing", "chimera", "split", "ok", "extra_records")


def read_fasta(path):
    records, name, parts = {}, None, []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.rstrip("\n")
            if line.startswith(">"):
                if name is not None:
                    records[name] = "".join(parts).upper()
                name, parts = line[1:].split()[0], []
            elif name is not None:
                parts.append(line.strip())
    if name is not None:
        records[name] = "".join(parts).upper()
    return records


def revcomp(seq):
    return seq.translate(COMP)[::-1]


def kmer_positions(seq, k):
    """[(canonical_kmer, position, forward_is_canonical)] for every k-mer made only of ACGT, read round the circle (the first k-1 bases are
    appended), so a molecule written from another start has the same k-mers. A linear record gains k-1 junction k-mers that match nothing."""
    if len(seq) >= k:
        seq = seq + seq[:k - 1]
    out = []
    for i in range(len(seq) - k + 1):
        w = seq[i:i + k]
        if set(w) <= set("ACGT"):
            rc = revcomp(w)
            out.append((w, i, True) if w <= rc else (rc, i, False))
    return out


def circular_equal(a, b):
    """Same sequence up to rotation and reverse complement."""
    if len(a) != len(b) or not a:
        return False
    doubled = a + a
    return b in doubled or revcomp(b) in doubled


def colinear(record_kmers, plasmid_unique):
    """True when the k-mers shared by a record and a plasmid appear in the same cyclic order and a single orientation."""
    pairs = []
    for kmer, rpos, r_fwd in record_kmers:
        hit = plasmid_unique.get(kmer)
        if hit is not None:
            ppos, p_fwd = hit
            pairs.append((rpos, ppos, r_fwd == p_fwd))
    if len(pairs) < 3:
        return False
    same = sum(1 for _, _, s in pairs if s)
    forward = same >= len(pairs) - same
    pairs = [(r, p) for r, p, s in pairs if s == forward]
    if len(pairs) < 3:
        return False
    pairs.sort()
    ppos = [p for _, p in pairs]
    cyclic = list(zip(ppos, ppos[1:])) + [(ppos[-1], ppos[0])]       # the closing pair makes this an order round a circle
    descents = sum(1 for a, b in cyclic if (b < a if forward else b > a))
    return descents <= 1


def analyse(truth, chromosome, preds, k=21, detect=0.10, whole=0.90, chimera=0.20, payload=None, weights=(1, 5, 20)):
    sources = dict(truth)
    sources.update({f"chromosome:{n}": s for n, s in (chromosome or {}).items()})
    index = {}                                  # canonical k-mer -> {source}
    plasmid_unique, plasmid_positions = {}, {}
    for name, seq in sources.items():
        kp = kmer_positions(seq, k)
        counts = defaultdict(int)
        for kmer, _, _ in kp:
            counts[kmer] += 1
            index.setdefault(kmer, set()).add(name)
        plasmid_positions[name] = kp
        if name in truth:
            plasmid_unique[name] = {kmer: (pos, fwd) for kmer, pos, fwd in kp if counts[kmer] == 1}
    rows, summary = [], []
    for tool, records in sorted(preds.items()):
        rec_kmers = {rn: kmer_positions(s, k) for rn, s in records.items()}
        rec_sets = {rn: {kmer for kmer, _, _ in kp} for rn, kp in rec_kmers.items()}
        # which sources each record draws on, as a share of its own k-mers
        draws = {}
        extra = 0
        for rn, kp in rec_kmers.items():
            tally, unattributed = defaultdict(int), 0
            for kmer, _, _ in kp:
                srcs = index.get(kmer)
                if srcs:
                    for s in srcs:
                        tally[s] += 1
                else:
                    unattributed += 1
            total = max(1, len(kp))
            draws[rn] = {s: n / total for s, n in tally.items()}
            if not tally:
                extra += 1
        counts = defaultdict(int)
        for pname, pseq in sorted(truth.items()):
            kp = plasmid_positions[pname]
            if not kp:
                continue
            n = len(kp)
            covered_union = [False] * n
            best_cov, best_rec, touching, chimeric_with = 0.0, None, 0, set()
            for rn, rset in rec_sets.items():
                hits = [kmer in rset for kmer, _, _ in kp]
                cov = sum(hits) / n
                if cov >= detect:
                    touching += 1
                    others = {s for s, share in draws[rn].items() if s != pname and share >= chimera}
                    chimeric_with |= others
                for i, h in enumerate(hits):
                    covered_union[i] = covered_union[i] or h
                if cov > best_cov:
                    best_cov, best_rec = cov, rn
            union = sum(covered_union) / n
            best_chimeric = bool(best_rec) and any(s != pname and share >= chimera for s, share in draws[best_rec].items())
            level = "none"
            if union >= detect:
                level = "L0"
            if union >= whole:
                level = "L1"
            if best_cov >= whole and not best_chimeric:
                level = "L2"
                if colinear(rec_kmers[best_rec], plasmid_unique[pname]):
                    level = "L3"
                    if circular_equal(pseq, records[best_rec]):
                        level = "L4"
            if level == "none":
                cls = "missing"
            elif chimeric_with:
                cls = "chimera"
            elif best_cov < whole:
                cls = "split" if touching > 1 or union > best_cov else "ok"
            else:
                cls = "ok"
            # payload-weighted recovery: bases of each k-mer window counted, regions weighted
            base_cov = [0] * len(pseq)
            for (kmer, pos, _), hit in zip(kp, covered_union):
                if hit:
                    for j in range(pos, pos + k):
                        base_cov[j % len(pseq)] = 1
            unweighted = sum(base_cov) / len(pseq)
            wmin = wmax = ""
            regions = (payload or {}).get(pname)
            if regions:
                marked = [False] * len(pseq)
                for start, end in regions:
                    for j in range(max(0, start - 1), min(len(pseq), end)):
                        marked[j] = True
                vals = []
                for w in weights:
                    num = sum((w if marked[j] else 1) * base_cov[j] for j in range(len(pseq)))
                    den = sum((w if marked[j] else 1) for j in range(len(pseq)))
                    vals.append(num / den)
                wmin, wmax = f"{min(vals):.4f}", f"{max(vals):.4f}"
            counts[level] += 1
            counts[cls] += 1
            rows.append({"tool": tool, "plasmid": pname, "length": len(pseq), "coverage_union": f"{union:.4f}", "coverage_best_record": f"{best_cov:.4f}",
                         "records_touching": touching, "level": level, "error_class": cls, "chimeric_with": ",".join(sorted(chimeric_with)),
                         "recovery_unweighted": f"{unweighted:.4f}", "recovery_weighted_min": wmin, "recovery_weighted_max": wmax})
        # cumulative: a plasmid at L3 has also reached L0 to L2
        order = LADDER[1:]
        cum = {lv: sum(counts[x] for x in order[order.index(lv):]) for lv in order}
        summary.append({"tool": tool, "plasmids": len(truth), **{lv: cum[lv] for lv in order}, "missing": counts["missing"], "chimera": counts["chimera"],
                        "split": counts["split"], "ok": counts["ok"], "extra_records": extra})
    return rows, summary


def read_payload(path):
    out = defaultdict(list)
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            out[row["plasmid"]].append((int(row["start"]), int(row["end"])))
    return out


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--truth-plasmids", required=True, help="FASTA of the truth plasmids")
    ap.add_argument("--chromosome", help="FASTA of the truth chromosome(s), used to recognise chimeric records")
    ap.add_argument("--pred", action="append", required=True, help="tool=FASTA of the tool's plasmid records; repeatable")
    ap.add_argument("--payload", help="TSV: plasmid, start, end, kind (1-based inclusive)")
    ap.add_argument("--weights", default="1,5,20")
    ap.add_argument("--k", type=int, default=21)
    ap.add_argument("--detect", type=float, default=0.10)
    ap.add_argument("--whole", type=float, default=0.90)
    ap.add_argument("--chimera", type=float, default=0.20)
    ap.add_argument("--out", required=True)
    ap.add_argument("--summary", required=True)
    args = ap.parse_args(argv)
    try:
        preds = {}
        for item in args.pred:
            tool, _, path = item.partition("=")
            if not path:
                raise ValueError(f"--pred expects tool=FASTA, got {item!r}")
            preds[tool] = read_fasta(path)
        truth = read_fasta(args.truth_plasmids)
        chromosome = read_fasta(args.chromosome) if args.chromosome else {}
        payload = read_payload(args.payload) if args.payload else None
        weights = tuple(float(w) for w in args.weights.split(","))
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    rows, summary = analyse(truth, chromosome, preds, args.k, args.detect, args.whole, args.chimera, payload, weights)
    write(args.out, FIELDS, rows)
    write(args.summary, SUMMARY_FIELDS, summary)
    print(f"wrote {args.out}: {len(rows)} plasmid rows over {len(preds)} tools")
    return 0


if __name__ == "__main__":
    sys.exit(main())
