"""Score one community's reconstruction (bins) or classification table against its contig truth. Every step is linear in the number of contigs.

Definitions are declared in config/metagenomic_standards.tsv and explained in docs/METAGENOMIC_STANDARDS.md. A metric that is undefined is an empty
string, never 0."""
from __future__ import annotations

import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bin_agreement import dissimilarity  # noqa: E402  (PlasEval's definition, shared with the isolate track)
from matching import max_weight_matching  # noqa: E402
from meta_common import thresholds, truth_labels  # noqa: E402


def r6(value):
    return "" if value is None else round(value, 6)


def ratio(top, bottom):
    return top / bottom if bottom else None


def harmonic(precision, recall):
    """F1. Truth present and nothing predicted is 0; no truth at all is undefined."""
    if recall is None:
        return None
    if precision is None:
        return 0.0
    return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def hungarian_max(weights: list[list[float]]) -> list[tuple[int, int]]:
    """Maximum-weight one-to-one matching of matrix rows (bins) to columns (plasmids), by the shared rectangular solver (matching.py)."""
    if not weights or not weights[0]:
        return []
    edges = {(i, j): value for i, row in enumerate(weights) for j, value in enumerate(row) if value > 0}
    return [(i, j) for i, j, _ in max_weight_matching(edges, range(len(weights)), range(len(weights[0])))]


def _match(overlap, bin_ids, plasmids) -> dict:
    edges = {key: value for key, value in overlap.items() if value > 0}
    return {b: p for b, p, _ in max_weight_matching(edges, bin_ids, plasmids)} if edges else {}


def _adjusted_rand(cells) -> float | None:
    """ARI from a (bin, genome) -> bp table, as AMBER computes it."""
    pairs = math.comb(sum(cells.values()), 2)
    if not pairs:
        return None
    by_bin: Counter = Counter()
    by_genome: Counter = Counter()
    for (b, g), value in cells.items():
        by_bin[b] += value
        by_genome[g] += value
    both = sum(math.comb(v, 2) for v in cells.values())
    a = sum(math.comb(v, 2) for v in by_bin.values())
    c = sum(math.comb(v, 2) for v in by_genome.values())
    expected = a * c / pairs
    denominator = (a + c) / 2 - expected
    return (both - expected) / denominator if denominator else 1.0


def _nmi(cells) -> float | None:
    """Normalised mutual information (arithmetic mean of the entropies) from a (bin, genome) -> bp table."""
    total = sum(cells.values())
    if not total:
        return None
    by_bin: Counter = Counter()
    by_genome: Counter = Counter()
    for (b, g), value in cells.items():
        by_bin[b] += value
        by_genome[g] += value

    def entropy(counts):
        return -sum(v / total * math.log(v / total) for v in counts.values() if v)

    mutual = sum(v / total * math.log(v * total / (by_bin[b] * by_genome[g])) for (b, g), v in cells.items() if v)
    mean = (entropy(by_bin) + entropy(by_genome)) / 2
    return max(0.0, min(1.0, mutual / mean)) if mean else 1.0


def contig_lengths(truth, assembly=None) -> dict[str, int]:
    lengths = dict(assembly or {})
    for contig, row in truth.items():
        if row.get("length") and contig not in lengths:
            lengths[contig] = int(float(row["length"]))
    return lengths


def score_prediction(predictions, truth, community: str, tool: str, assembly_lengths=None, limits=None):
    """Returns (bin rows, community summary, per-truth-plasmid rows)."""
    limits = limits or thresholds()
    lengths = contig_lengths(truth, assembly_lengths)
    bins: dict[str, list] = defaultdict(list)
    for row in predictions:
        bins[row["predicted_bin_id"]].append(row)
    bin_ids = sorted(bins)
    labels_of = {c: truth_labels(r) for c, r in truth.items() if r["biological_class"] == "plasmid"}
    members: dict[str, set] = defaultdict(set)
    for contig, labels in labels_of.items():
        for label in labels:
            members[label].add(contig)
    plasmids = sorted(members)

    needed = set(labels_of) | {r["contig_id"] for r in predictions}
    weighted = bool(needed) and all(c in lengths for c in needed)

    count_overlap: Counter = Counter()
    bp_overlap: Counter = Counter()
    bins_of_contig: dict[str, set] = defaultdict(set)
    for b in bin_ids:
        for row in bins[b]:
            contig = row["contig_id"]
            bins_of_contig[contig].add(b)
            for plasmid in labels_of.get(contig, ()):
                count_overlap[b, plasmid] += 1
                if weighted:
                    bp_overlap[b, plasmid] += lengths[contig]
    matches = _match(count_overlap, bin_ids, plasmids)
    bp_matches = _match(bp_overlap, bin_ids, plasmids) if weighted else {}

    bin_rows = []
    total_tp = total_pred = bp_tp = bp_pred = 0
    for b in bin_ids:
        entries = bins[b]
        matched = matches.get(b, "")
        tp = count_overlap[b, matched] if matched else 0
        classes = Counter(truth[r["contig_id"]]["biological_class"] if r["contig_id"] in truth else "unlabelled" for r in entries)
        precision = ratio(tp, len(entries))
        recall = ratio(tp, len(members[matched])) if matched else 0.0
        total_tp += tp
        total_pred += len(entries)
        size = sum(lengths[r["contig_id"]] for r in entries) if weighted else None
        if weighted:
            bp_pred += size
            bp_tp += bp_overlap[b, bp_matches[b]] if b in bp_matches else 0
        bin_rows.append({
            "community_id": community, "tool": tool, "predicted_bin_id": b, "matched_truth_bin_id": matched or "unmatched", "contigs": len(entries),
            "bin_length": size if weighted else "", "true_plasmid_contigs": tp, "chromosome_contigs": classes["chromosome"],
            "virus_contigs": classes["virus"], "unknown_contigs": classes["unlabelled"] + classes["unknown"],
            "bin_precision": r6(precision), "bin_recall": r6(recall), "bin_f1": r6(harmonic(precision, recall)),
            "chromosome_contamination_fraction": r6(classes["chromosome"] / len(entries)),
            "virus_contamination_fraction": r6(classes["virus"] / len(entries)),
            "ambiguous_contigs": sum(r["ambiguity_status"] == "ambiguous" for r in entries),
            "abstained_contigs": sum(r["ambiguity_status"] == "abstained" for r in entries),
            "mean_path_confidence": r6(sum(float(r["path_confidence"]) for r in entries) / len(entries)),
            "declared_graph_paths": " | ".join(r["graph_path"] for r in entries if r["graph_path"]) or "not supplied"})

    memberships = sum(len(m) for m in members.values())
    precision = ratio(total_tp, total_pred)
    recall = ratio(total_tp, memberships)
    truth_bp = sum(lengths[c] for m in members.values() for c in m) if weighted else 0
    bp_precision = ratio(bp_tp, bp_pred) if weighted else None
    bp_recall = ratio(bp_tp, truth_bp) if weighted else None

    # Quality tier of every truth plasmid, from its one-to-one matched bin (by bp when all lengths are known).
    def weight(contig):
        return lengths[contig] if weighted else 1

    chosen = bp_matches if weighted else matches
    overlap = bp_overlap if weighted else count_overlap
    bin_of_plasmid = {p: b for b, p in chosen.items()}
    plasmid_rows = []
    near = medium = 0
    for plasmid in plasmids:
        b = bin_of_plasmid.get(plasmid, "")
        size = sum(weight(c) for c in members[plasmid])
        found = overlap[b, plasmid] if b else 0
        p_precision = ratio(found, sum(weight(r["contig_id"]) for r in bins[b])) if b else None
        p_recall = ratio(found, size) or 0.0
        tier = "missed"
        if b:
            if p_precision >= limits["nc_min_precision"] and p_recall >= limits["nc_min_recall"]:
                tier = "near_complete"
            elif p_precision >= limits["mq_min_precision"] and p_recall >= limits["mq_min_recall"]:
                tier = "medium_quality"
            elif found:
                tier = "partial"
        near += tier == "near_complete"
        medium += tier in ("near_complete", "medium_quality")
        optional = {}
        circles = {truth[c].get("circular", "") for c in members[plasmid]} - {""}
        novelty = {v for c in members[plasmid] if len(labels_of[c]) == 1 for v in truth[c].get("novelty", "").split("|") if v}
        optional["truth_circular"] = circles.pop() if len(circles) == 1 else ""
        optional["novelty"] = novelty.pop() if len(novelty) == 1 else ""
        for name in ("abundance", "copy_number"):
            values = [float(truth[c][name]) for c in members[plasmid] if truth[c].get(name)]
            optional[name] = r6(sum(values) / len(values)) if values else ""
        plasmid_rows.append({"community_id": community, "tool": tool, "truth_plasmid_id": plasmid, "truth_contigs": len(members[plasmid]),
                             "length": size if weighted else "", "matched_bin_id": b or "unmatched", "precision": r6(p_precision),
                             "recall": r6(p_recall), "quality_tier": tier, "quality_basis": "bp" if weighted else "contig_count", **optional})

    # A split counts only a plasmid's own contigs, so a repeat shared with another plasmid is not a split; a merge is a bin no single plasmid explains.
    split = sum(len({b for c in members[p] if len(labels_of[c]) == 1 for b in bins_of_contig.get(c, ())}) > 1 for p in plasmids)
    merge = 0
    for b in bin_ids:
        sets = [set(labels_of[r["contig_id"]]) for r in bins[b] if r["contig_id"] in labels_of]
        merge += bool(sets) and not set.intersection(*sets)

    negatives = {c for c, r in truth.items() if r["biological_class"] in ("chromosome", "virus")}
    false_contigs = negatives & set(bins_of_contig)
    negative_bp = sum(lengths[c] for c in negatives) if negatives and all(c in lengths for c in negatives) else 0

    # A circularity claim holds only when the bin is near-complete for a plasmid the references say is circular.
    claimed = [b for b in bin_ids if any(r.get("circular") == "yes" for r in bins[b])]
    by_plasmid = {row["truth_plasmid_id"]: row for row in plasmid_rows}
    judged = [b for b in claimed if not chosen.get(b) or by_plasmid[chosen[b]]["truth_circular"]]
    confirmed = sum(1 for b in judged if chosen.get(b) and by_plasmid[chosen[b]]["quality_tier"] == "near_complete"
                    and by_plasmid[chosen[b]]["truth_circular"] == "yes")

    amber_purity = amber_completeness = ari = nmi = None
    split_cost = merge_cost = dissim = None
    if weighted and plasmids:
        predicted = {b: [r["contig_id"] for r in bins[b]] for b in bin_ids}
        result = dissimilarity(predicted, {p: sorted(members[p]) for p in plasmids}, lengths)
        if result["norm"]:
            split_cost, merge_cost, dissim = result["split"] / result["norm"], result["join"] / result["norm"], result["dissim"]
    if weighted:
        cells: Counter = Counter()
        best: Counter = Counter()
        purities = []
        for b in bin_ids:
            genomes: Counter = Counter()
            labelled = 0
            for row in bins[b]:
                contig = row["contig_id"]
                if contig not in truth or truth[contig]["biological_class"] == "unknown" or contig not in lengths:
                    continue
                names = labels_of.get(contig) or [truth[contig]["truth_bin_id"] or f"contig:{contig}"]
                labelled += lengths[contig]
                cells[b, names[0]] += lengths[contig]
                for name in names:
                    genomes[name] += lengths[contig]
            if labelled:
                purities.append(max(genomes.values()) / labelled)
                for name, value in genomes.items():
                    best[name] = max(best[name], value)
        amber_purity = sum(purities) / len(purities) if purities else None
        shares = [best[p] / sum(lengths[c] for c in members[p]) for p in plasmids if sum(lengths[c] for c in members[p])]
        amber_completeness = sum(shares) / len(shares) if shares else None
        ari = _adjusted_rand(cells)
        nmi = _nmi(cells)

    summary = {
        "community_id": community, "tool": tool, "predicted_bins": len(bin_ids), "truth_plasmid_bins": len(plasmids), "matched_bins": len(matches),
        "bin_precision": r6(precision), "bin_recall": r6(recall), "bin_f1": r6(harmonic(precision, recall)),
        "length_basis": "bp" if weighted else "unavailable",
        "bp_precision": r6(bp_precision), "bp_recall": r6(bp_recall), "bp_f1": r6(harmonic(bp_precision, bp_recall)) if weighted else "",
        "amber_purity_bp": r6(amber_purity), "amber_completeness_bp": r6(amber_completeness), "ari_bp": r6(ari),
        "nc_plasmids": near if plasmids else "", "mq_plasmids": medium if plasmids else "",
        "split_truth_bins": split, "merge_predicted_bins": merge, "unmatched_predicted_bins": sum(b not in matches for b in bin_ids),
        "false_positive_contig_rate": r6(ratio(len(false_contigs), len(negatives))),
        "false_positive_bp_rate": r6(ratio(sum(lengths[c] for c in false_contigs), negative_bp)) if negative_bp else "",
        "chromosome_contamination_fraction": r6(ratio(sum(r["chromosome_contigs"] for r in bin_rows), total_pred)),
        "virus_contamination_fraction": r6(ratio(sum(r["virus_contigs"] for r in bin_rows), total_pred)),
        "ambiguous_contigs": sum(r["ambiguous_contigs"] for r in bin_rows), "abstained_contigs": sum(r["abstained_contigs"] for r in bin_rows),
        "nmi_bp": r6(nmi), "split_cost": r6(split_cost), "merge_cost": r6(merge_cost), "plaseval_dissimilarity": r6(dissim),
        "circular_claims": len(claimed), "circular_claims_judged": len(judged), "circular_claims_confirmed": confirmed if judged else ""}
    return bin_rows, summary, plasmid_rows


def average_precision(scored) -> float | None:
    """Area under the precision-recall curve (average precision); equal scores are one step."""
    positives = sum(label for _, label in scored)
    if not positives:
        return None
    area = 0.0
    tp = previous = 0
    ordered = sorted(scored, key=lambda item: -item[0])
    for index, (score, label) in enumerate(ordered):
        tp += label
        if index + 1 == len(ordered) or ordered[index + 1][0] != score:
            area += (tp - previous) / positives * (tp / (index + 1))
            previous = tp
    return area


def pr_points(scored, limit: int = 101) -> list:
    """(recall, precision) at every distinct score, thinned to about `limit` points."""
    positives = sum(label for _, label in scored)
    if not positives:
        return []
    points = []
    tp = 0
    ordered = sorted(scored, key=lambda item: -item[0])
    for index, (score, label) in enumerate(ordered):
        tp += label
        if index + 1 == len(ordered) or ordered[index + 1][0] != score:
            points.append([round(tp / positives, 4), round(tp / (index + 1), 4)])
    step = max(1, len(points) // limit)
    thinned = points[::step]
    if thinned[-1] != points[-1]:
        thinned.append(points[-1])
    return thinned


def matthews(tp, fp, tn, fn):
    denominator = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    return (tp * tn - fp * fn) / denominator if denominator else None


def classification_scores(predictions, truth) -> list:
    """(plasmid_probability, is plasmid) for every contig of known class; a contig the tool did not report scores 0."""
    calls = {row["contig_id"]: row for row in predictions}
    return [(float(calls[c]["plasmid_probability"]) if c in calls else 0.0, r["biological_class"] == "plasmid")
            for c, r in truth.items() if r["biological_class"] != "unknown"]


def score_classification(predictions, truth, community: str, tool: str) -> dict:
    """Three biological classes. Contigs whose class is not known are left out of precision and recall; uncertain calls stay visible."""
    classes = ("plasmid", "chromosome", "virus")
    supported = set(filter(None, (predictions[0].get("supported_classes") or "|".join(classes)).split("|"))) if predictions else set(classes)
    known = {c: r["biological_class"] for c, r in truth.items() if r["biological_class"] != "unknown"}
    sizes = Counter(known.values())
    assessed = [label for label in classes if label in supported and sizes[label]]
    uncertain = sum(r["predicted_class"] == "uncertain" or r["uncertainty_status"] != "resolved" for r in predictions)
    result = {"community_id": community, "tool": tool, "supported_classes": "|".join(sorted(supported)),
              "assessed_classes": "|".join(assessed) or "none", "classified_contigs": len(predictions),
              "unlabelled_calls": sum(r["contig_id"] not in known for r in predictions), "uncertain_calls": uncertain,
              "uncertain_call_fraction": r6(ratio(uncertain, len(predictions)))}
    called: Counter = Counter()
    correct: Counter = Counter()
    for row in predictions:
        actual = known.get(row["contig_id"])
        if actual is None:
            continue
        called[row["predicted_class"]] += 1
        if row["predicted_class"] == actual:
            correct[actual] += 1
    f1s = []
    for label in classes:
        precision = ratio(correct[label], called[label])
        recall = ratio(correct[label], sizes[label])
        f1 = harmonic(precision, recall)
        result.update({f"{label}_precision": r6(precision), f"{label}_recall": r6(recall), f"{label}_f1": r6(f1),
                       f"{label}_truth_contigs": sizes[label]})
        if label in assessed:
            f1s.append(f1)
    result["macro_f1"] = r6(sum(f1s) / len(f1s)) if f1s else ""
    tp = correct["plasmid"]
    fp = called["plasmid"] - tp
    fn = sizes["plasmid"] - tp
    result["plasmid_mcc"] = r6(matthews(tp, fp, len(known) - tp - fp - fn, fn)) if sizes["plasmid"] else ""
    result["plasmid_auprc"] = r6(average_precision(classification_scores(predictions, truth)))
    result["false_positive_contig_rate"] = r6(ratio(fp, len(known) - sizes["plasmid"]))
    return result
