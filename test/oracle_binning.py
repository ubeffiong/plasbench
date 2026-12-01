"""A second implementation of the length-weighted binning scores, written from the metric card (config/metric_cards.tsv), not from score_bins.py.

It is deliberately naive: it counts individual reference positions and tries every one-to-one assignment, so it shares no interval merging, no
matching algorithm and no code with the scorer it checks. Small cases only.

An alignment is (bin, replicon, start, end). `plasmids` and `chromosomes` map a replicon name to its length.
"""
from itertools import permutations


def covered(alignments, plasmids, chromosomes):
    """{(bin, replicon): set of positions}."""
    found = {}
    for bin_id, replicon, start, end in alignments:
        length = plasmids.get(replicon, chromosomes.get(replicon))
        if length is None:
            continue
        found.setdefault((bin_id, replicon), set()).update(range(max(0, start), min(length, end)))
    return found


def best_assignment(bins, plasmids, overlap):
    """The largest total overlap of a one-to-one assignment of bins to plasmids."""
    names = sorted(plasmids)
    slots = names + [None] * len(bins)
    best = 0
    for choice in set(permutations(slots, len(bins))):
        best = max(best, sum(overlap.get((bin_id, plasmid), 0) for bin_id, plasmid in zip(bins, choice) if plasmid))
    return best


def length_weighted(bins, alignments, plasmids, chromosomes):
    """{"precision", "recall", "f1"}; None where the card says the value is undefined."""
    positions = covered(alignments, plasmids, chromosomes)
    mapped = sum(len(found) for found in positions.values())
    overlap = {key: len(found) for key, found in positions.items() if key[1] in plasmids}
    truth = sum(plasmids.values())
    if not truth:
        return {"precision": 0.0 if mapped else None, "recall": None, "f1": None}
    correct = best_assignment(sorted(bins), plasmids, overlap)
    precision = correct / mapped if mapped else 0.0
    recall = correct / truth
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}
