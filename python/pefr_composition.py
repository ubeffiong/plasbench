#!/usr/bin/env python3
"""
pefr_composition.py -- PEFR stage 4 evidence about a prediction's own sequence: k-mer completeness against the reads that map onto it, and GC consistency inside a bin (docs/PEFR.md).

Both are SOFT evidence, never a gate: a plasmid with an unusual GC, no replicon or a gene usually found on chromosomes is still a plasmid, so the GC row can only contradict (a guard row in
config/pefr_rules.tsv) and the k-mer row shares the reads family with the other read checks.

  kmer_read_completeness   Of the k-mers (k = 21) that occur at least solid_threshold() times among the reads that map onto the prediction along at least WHOLE_READ of their length (the solid read k-mers; a
                           single occurrence is mostly sequencing error; reads that run on past a shared repeat are left out, or the flank on the far side of the repeat would count as missing), the share found in the prediction. 1 means nothing the reads say is missing from it. The reads are the ones that mapped, so a sequence the prediction lacks entirely is
                           invisible to this number; it sees where fully mapping reads disagree with the prediction (substituted, fabricated or misjoined bases). That makes it circular by construction, and the table says so
                           (the family is same_reads, internal consistency, not independent validation). Compare Merqury, which asks the same of the whole genome with k-mers from the whole read set.
  bin_gc_spread_z          The length-weighted standard deviation of the GC fraction of a bin's contigs, in units of the standard deviation of GC among the isolate's own chromosome-like contigs
                           (copy ratio 1.5 or less, 1 kb or longer; at least 3 of them, else blank with the reason). Scale-free, so a 2x plasmid and a 100x plasmid are read alike, and it asks whether
                           a bin mixes sequence of different composition, not whether the composition looks like a plasmid.
  gc_offset_z              The distance of the bin's GC from the chromosome-like median in the same units. Reported, read by no rule: a plasmid may differ from its host or not.
"""
import statistics
from collections import Counter

K = 21
SOLID = 2             # the least count a k-mer can need to be solid (solid_threshold raises it with the depth)
SOLID_SHARE = 0.25    # a solid k-mer is seen at least this share of the k-mer depth
MIN_SOLID = 500
READ_CAP = 20000
WHOLE_READ = 0.9      # only reads aligned along at least this share of their length: a read that runs on into a shared repeat's other flank would count that flank as missing
COMP = str.maketrans("ACGT", "TGCA")
MIN_BACKGROUND = 3
BACKGROUND_RATIO = 1.5
BACKGROUND_LENGTH = 1000
SD_FLOOR = 0.01


def canonical_kmers(sequence, k=K):
    """Each canonical k-mer of a sequence containing only ACGT (windows with another letter are skipped)."""
    sequence = sequence.upper()
    for i in range(len(sequence) - k + 1):
        kmer = sequence[i:i + k]
        if "N" in kmer or not set(kmer) <= set("ACGT"):
            continue
        rc = kmer.translate(COMP)[::-1]
        yield kmer if kmer <= rc else rc


def add_read(counter, sequence):
    counter.update(canonical_kmers(sequence))


def solid_threshold(read_counts):
    """The smallest count a read k-mer needs to be called solid, read off the spectrum of the k-mers themselves.

    Sequencing errors make k-mers seen once or twice; at high depth they also repeat by chance, so a fixed cutoff of 2 lets thousands of error k-mers in (a panel plasmid at about 160x had 19324
    error k-mers seen exactly twice against 7160 real ones, and completeness read 0.23 against the true plasmid). The spectrum of a read set has an error peak at 1 that falls to a valley, then the
    peak of the real k-mers near the k-mer depth. valley = the first count c >= 2 whose number of k-mers is no more than that of c + 1 (when there is none, the depth is too low to separate
    them and SOLID applies); depth = the median count among k-mers seen at least valley times; threshold = max(SOLID, floor(SOLID_SHARE * depth)). A real k-mer is seen about depth times, so a cutoff
    of a quarter of that loses almost none of them, and an error k-mer is seen about SOLID_SHARE * depth times only by a systematic fault, which the table then shows as a low completeness."""
    spectrum = Counter(read_counts.values())
    top = max(spectrum) if spectrum else 0
    valley = next((c for c in range(2, top) if spectrum.get(c, 0) <= spectrum.get(c + 1, 0) and spectrum.get(c + 1, 0) > 0), None)
    if valley is None:
        return SOLID
    counts = sorted(c for c in read_counts.values() if c >= valley)
    depth = counts[len(counts) // 2]
    return max(SOLID, int(SOLID_SHARE * depth))


def completeness(read_counts, prediction_sequences):
    """(value, status): the share of the solid read k-mers that the prediction holds. Blank with a status when too few solid k-mers were seen to say."""
    cutoff = solid_threshold(read_counts)
    solid = [k for k, c in read_counts.items() if c >= cutoff]
    if len(solid) < MIN_SOLID:
        return "", "too_few_solid_kmers"
    held = set()
    for s in prediction_sequences:
        held.update(canonical_kmers(s))
    return sum(1 for k in solid if k in held) / len(solid), "ok"


def _wmean_sd(values):
    """Length-weighted mean and standard deviation of [(value, weight)]."""
    total = sum(w for _, w in values)
    mean = sum(v * w for v, w in values) / total
    return mean, (sum(w * (v - mean) ** 2 for v, w in values) / total) ** 0.5


def background(contigs, table):
    """(median GC, SD of GC) among the isolate's chromosome-like contigs, or (None, reason). contigs: {name: {length, gc}}; table: pefr_depth's per-contig result."""
    picked = [(c["gc"], c["length"]) for n, c in contigs.items() if n in table and table[n]["ratio"] <= BACKGROUND_RATIO and c["length"] >= BACKGROUND_LENGTH and c["gc"] is not None]
    if len(picked) < MIN_BACKGROUND:
        return None, "too_few_chromosome_like_contigs"
    return statistics.median(v for v, _ in picked), max(SD_FLOOR, _wmean_sd(picked)[1])


def gc_metrics(bins, contigs, table):
    """{metric: (value, status)} for the worst bin (largest spread) of one prediction."""
    median, sd = background(contigs, table)
    names = ("bin_gc_spread_z", "gc_offset_z")
    if median is None:
        return {m: ("", sd) for m in names}
    best = None
    for members in (bins or {}).values():
        pts = [(contigs[m]["gc"], contigs[m]["length"]) for m in members if m in contigs and contigs[m]["gc"] is not None]
        if len(pts) < 2:
            continue
        mean, spread = _wmean_sd(pts)
        cand = (spread / sd, abs(mean - median) / sd)
        if best is None or cand[0] > best[0]:
            best = cand
    if best is None:
        return {m: ("", "no_bin_of_two_contigs") for m in names}
    return {"bin_gc_spread_z": (best[0], "ok"), "gc_offset_z": (best[1], "ok")}
