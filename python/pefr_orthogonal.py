#!/usr/bin/env python3
"""
pefr_orthogonal.py -- orthogonal evidence for PEFR stage 3: long reads that span a repeat, and Hi-C contacts (docs/PEFR.md).

Short reads cannot say which molecule owns a repeat longer than the insert. Two kinds of data that the assembly was NOT built from can:

* Long reads. Each read is mapped onto the assembly's contigs (minimap2 -x map-ont, PAF). The read's alignments, in query order, are a chain of oriented contigs. Where a middle contig is
  covered by the read for at least SPAN_COVER of its length and has an aligned contig on both sides, the read shows that those two flanks are on one molecule through that contig: a BRIDGE
  (previous, contig, next). Bridges are counted per oriented triple (benchmark.pefr_bridges.tsv, source long_reads) and read by pefr_graph.py as the pairing of a repeat's entrances and exits.
  A bridge needs MIN_ALIGNED bases of alignment on each flank (a flank that is only a few bases proves nothing) and a read whose chain is ambiguous (alignments overlapping in the read by
  more than half the shorter one) is not used.
* Hi-C. Read pairs mapped to different contigs are contacts. For each pair of contigs (i, j) of one tool's bin, with l the contig lengths, C the total contacts and the denominator the sum of
  l_a l_b over all contig pairs:

      expected_ij   = C * l_i l_j / sum_{a<b} l_a l_b                       (contacts proportional to the product of lengths)
      enrichment_ij = (observed_ij + 0.5) / (expected_ij + 0.5)

  The bin's value is the WEAKEST pair (pairs expected to have fewer than MIN_EXPECTED contacts say nothing and are skipped). A bin of one molecule has every pair in contact; a bin that joins two
  molecules through a shared repeat has a pair (a piece of each) with no more contact than chance, although each piece touches the repeat, which is why the weakest pair and not the average is
  read. Hi-C contacts also arise between unrelated molecules in one cell, so the value is read against a threshold, never as proof.

Both data are separate from the reads the assembly was built from, so their families are `separate_data`: only these can make a closure or membership claim independent of the assembly.
Nothing is read unless the files are in the isolate's data folder (long_reads.fastq[.gz] or *long*/*ont*/*nanopore* fastq; hic_R1.fastq[.gz] and hic_R2.fastq[.gz]).
"""
import re
import subprocess
from pathlib import Path

SPAN_COVER = 0.90
MIN_ALIGNED = 200
MIN_MAPQ = 1
OVERLAP_DROP = 0.5
LONG_PATTERNS = ("long_reads.fastq", "long_reads.fastq.gz", "*long*.fastq", "*long*.fastq.gz", "*ont*.fastq", "*ont*.fastq.gz", "*nanopore*.fastq", "*nanopore*.fastq.gz")
HIC_PATTERNS = (("hic_R1.fastq", "hic_R2.fastq"), ("hic_R1.fastq.gz", "hic_R2.fastq.gz"))      # not hic_1 / hic_2: those would also match the short-read finder
BRIDGE_FIELDS = ["sample", "prev", "node", "next", "support", "source"]
HIC_FIELDS = ["sample", "contig_a", "contig_b", "contacts", "expected_share_weight"]


def find_long_reads(sample_dir):
    folder = Path(sample_dir)
    for pattern in LONG_PATTERNS:
        for path in sorted(folder.glob(pattern)):
            if path.is_file() and path.stat().st_size:
                return path
    return None


def find_hic(sample_dir):
    folder = Path(sample_dir)
    for a, b in HIC_PATTERNS:
        if (folder / a).is_file() and (folder / b).is_file() and (folder / a).stat().st_size:
            return folder / a, folder / b
    return None


def parse_paf(lines):
    """{read: [(qstart, qend, strand, target, tstart, tend, tlen, mapq)]} from PAF lines (primary alignments only)."""
    out = {}
    for line in lines:
        f = line.rstrip("\n").split("\t")
        if len(f) < 12:
            continue
        if any(t == "tp:A:S" or t == "tp:A:I" for t in f[12:]):         # secondary or inferior alignment
            continue
        try:
            hit = (int(f[2]), int(f[3]), f[4], f[5], int(f[7]), int(f[8]), int(f[6]), int(f[11]))
        except ValueError:
            continue                                             # a garbled or truncated line
        out.setdefault(f[0], []).append(hit)
    return out


def chain(hits):
    """The read's alignments in query order, with alignments that mostly overlap a longer one in the read dropped: [(target, sign, aligned bases, covered share)]. None when the chain is ambiguous."""
    good = [h for h in hits if h[7] >= MIN_MAPQ and h[5] - h[4] >= 1]
    good.sort(key=lambda h: (h[0], -(h[1] - h[0])))
    kept = []
    for h in good:
        span = h[1] - h[0]
        if any(min(h[1], k[1]) - max(h[0], k[0]) > OVERLAP_DROP * min(span, k[1] - k[0]) for k in kept):
            continue
        kept.append(h)
    kept.sort(key=lambda h: h[0])
    return [(h[3], "+" if h[2] == "+" else "-", h[5] - h[4], (h[5] - h[4]) / h[6] if h[6] else 0.0) for h in kept]


def bridges(reads):
    """{(prev, node, next): reads} counting each read once per triple; oriented as `name+` or `name-` strings. The middle contig must be covered for SPAN_COVER and both flanks aligned for MIN_ALIGNED."""
    counts = {}
    for hits in reads.values():
        c = chain(hits)
        for i in range(1, len(c) - 1):
            p, m, s = c[i - 1], c[i], c[i + 1]
            if m[3] < SPAN_COVER or p[2] < MIN_ALIGNED or s[2] < MIN_ALIGNED:
                continue
            key = (p[0] + p[1], m[0] + m[1], s[0] + s[1])
            counts[key] = counts.get(key, 0) + 1
    return counts


def run_long(contigs, reads, threads=4):
    """PAF lines of the long reads mapped onto the contigs. Raises OSError when minimap2 is missing and RuntimeError when it fails. Replaced by the tests."""
    process = subprocess.Popen(["minimap2", "-x", "map-ont", "--secondary=no", "-t", str(max(1, int(threads))), str(contigs), str(reads)],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
    lines = process.stdout.read().splitlines()
    if process.wait() != 0:
        raise RuntimeError("minimap2 failed")
    return lines


def run_hic(contigs, mate1, mate2, threads=4):
    """SAM lines of the Hi-C pairs mapped onto the contigs (single-end style per mate, so a pair can map to two contigs)."""
    out = []
    for mate in (mate1, mate2):
        process = subprocess.Popen(["minimap2", "-ax", "sr", "--secondary=no", "-t", str(max(1, int(threads))), str(contigs), str(mate)],
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
        out.append(process.stdout.read().splitlines())
        if process.wait() != 0:
            raise RuntimeError("minimap2 failed")
    return out


def contacts(sam_mates):
    """{(contig a, contig b): pairs} for pairs whose two mates map (MAPQ >= MIN_MAPQ) to different contigs. sam_mates: the SAM lines of mate 1 and mate 2, each mapped alone."""
    where = [{}, {}]
    for i, lines in enumerate(sam_mates):
        for line in lines:
            if not line or line[0] == "@":
                continue
            f = line.split("\t", 6)
            if len(f) < 5:
                continue
            try:
                flag, mapq = int(f[1]), int(f[4])
            except ValueError:
                continue
            if flag & 0x904 or mapq < MIN_MAPQ:
                continue
            where[i][re.sub(r"/[12]$", "", f[0])] = f[2]
    out = {}
    for name, a in where[0].items():
        b = where[1].get(name)
        if b and a != b:
            key = tuple(sorted((a, b)))
            out[key] = out.get(key, 0) + 1
    return out


MIN_EXPECTED = 3.0


def min_pair_enrichment(members, lengths, counts):
    """The weakest pair of a bin: min over pairs (i, j) of members of (observed_ij + 0.5) / (expected_ij + 0.5), with expected_ij = C * l_i l_j / sum over ALL contig pairs a < b of l_a l_b, C the
    total contacts. Pairs whose expected count is under MIN_EXPECTED say nothing and are skipped. Returns (enrichment, pairs read) or None when no pair can be read. A bin whose pieces are one
    molecule has every pair in contact; a bin that joins two molecules through a shared repeat has pairs (one piece from each) with no more contact than chance, even though each reaches the repeat."""
    members = [m for m in members if lengths.get(m)]
    total = sum(counts.values())
    if len(members) < 2 or not total:
        return None
    names = [n for n in lengths if lengths[n]]
    denominator = sum(lengths[a] * lengths[b] for i, a in enumerate(names) for b in names[i + 1:])
    if not denominator:
        return None
    best, read = None, 0
    for i, a in enumerate(members):
        for b in members[i + 1:]:
            expected = total * lengths[a] * lengths[b] / denominator
            if expected < MIN_EXPECTED:
                continue
            observed = counts.get(tuple(sorted((a, b))), 0)
            value = (observed + 0.5) / (expected + 0.5)
            best = value if best is None else min(best, value)
            read += 1
    return (best, read) if read else None
