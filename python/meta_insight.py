"""What the results mean: truth evidence tiers, effect sizes, failure categories and multidimensional tool profiles.

Nothing here makes an overall score or names a winner. Every table is derived from the score tables and the workflow's own status file."""
from __future__ import annotations

import csv
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

# Strongest evidence is not "highest": the tiers answer different questions and are never pooled.
EVIDENCE_TIERS = {
    "simulated_known_truth": "Reads simulated from declared references: truth is exact for the references, and says nothing about real samples.",
    "reference_confirmed": "Declared `verified`: contig truth checked against complete references of the material that was sequenced.",
    "long_read_validated": "Truth from an independent long-read or plasmidome assembly of the same sample.",
    "mock_community": "A physical mock of known members: real sequencing, limited biological diversity.",
    "unresolved": "No truth: kept for review, never scored.",
}
STATUS_TIER = {"synthetic": "simulated_known_truth", "verified": "reference_confirmed", "long_read_validated": "long_read_validated",
               "mock": "mock_community", "unavailable": "unresolved"}
FAILURE_FIELDS = ["community_id", "tool", "evaluation_type", "category", "detail"]
PROFILE_FIELDS = ["information_regime", "truth_status", "comparability_group", "tool", "dimension", "metric", "value", "communities", "evidence",
                  "better"]
EFFECT_FIELDS = ["median_difference", "wins_a", "wins_b", "ties", "rank_biserial", "leave_one_out_low", "leave_one_out_high"]
RESOURCE_WORDS = ("memory", "killed", "oom", "timed out", "timeout", "no space", "disk")
DIMENSIONS = (
    ("detection", "reconstruction", "bin_recall", "higher"), ("reconstruction", "reconstruction", "bp_f1", "higher"),
    ("sequence recovery", "reconstruction", "bp_recall", "higher"), ("completeness", "reconstruction", "amber_completeness_bp", "higher"),
    ("purity", "reconstruction", "amber_purity_bp", "higher"), ("binning", "reconstruction", "plaseval_dissimilarity", "lower"),
    ("false positives", "reconstruction", "false_positive_contig_rate", "lower"), ("classification", "classification", "macro_f1", "higher"),
    ("ranking of calls", "classification", "plasmid_auprc", "higher"), ("false positives", "classification", "false_positive_contig_rate", "lower"))


def tier(truth_status: str) -> str:
    return ",".join(sorted({STATUS_TIER.get(s, "unresolved") for s in truth_status.split(",")}))


def evidence_strength(units: int, truth_status: str) -> str:
    """Plain words for how much a row can carry."""
    synthetic = set(truth_status.split(",")) <= {"synthetic"}
    size = "one independent unit" if units == 1 else f"{units} independent units"
    if units < 5:
        return f"anecdotal: {size}" + (", simulated only" if synthetic else "")
    return f"{size}, simulated only: not evidence about real samples" if synthetic else size


def effect_sizes(differences: list[float]) -> dict:
    """Practical size of a paired difference, beside (never instead of) its p-value."""
    if not differences:
        return {name: "" for name in EFFECT_FIELDS}
    wins = sum(d > 0 for d in differences)
    losses = sum(d < 0 for d in differences)
    ordered = sorted((abs(d), d) for d in differences if d != 0)
    plus = minus = 0.0
    index = 0
    while index < len(ordered):
        stop = index
        while stop + 1 < len(ordered) and ordered[stop + 1][0] == ordered[index][0]:
            stop += 1
        rank = (index + stop) / 2 + 1
        for _, d in ordered[index:stop + 1]:
            plus, minus = (plus + rank, minus) if d > 0 else (plus, minus + rank)
        index = stop + 1
    left_out = [(sum(differences) - d) / (len(differences) - 1) for d in differences] if len(differences) > 1 else []
    return {"median_difference": round(statistics.median(differences), 6), "wins_a": wins, "wins_b": losses,
            "ties": len(differences) - wins - losses, "rank_biserial": round((plus - minus) / (plus + minus), 6) if plus + minus else 0.0,
            "leave_one_out_low": round(min(left_out), 6) if left_out else "", "leave_one_out_high": round(max(left_out), 6) if left_out else ""}


def _number(value):
    return None if value in ("", None) else float(value)


def failures(summaries: list[dict], classifications: list[dict]) -> list[dict]:
    """One row per way a result fell short; a result may have several."""
    out = []

    def add(row, category, detail=""):
        out.append({"community_id": row["community_id"], "tool": row["tool"], "evaluation_type": row["evaluation_type"], "category": category,
                    "detail": detail})

    for row in summaries + classifications:
        reason = str(row.get("reason", ""))
        if row["status"] == "missing":
            add(row, "incomplete_workflow", reason)
        elif row["status"] == "failed":
            low = reason.lower()
            category = "reference_mismatch" if "contig_id matches" in low else "resource_exhaustion" if any(w in low for w in RESOURCE_WORDS) \
                else "tool_execution_failure"
            add(row, category, reason)
        if row["status"] != "scored":
            continue
        if _number(row.get("unmatched_contig_ids")):
            add(row, "invalid_output", f"{row['unmatched_contig_ids']} contig id(s) not in the truth or assembly")
        if row["evaluation_type"] != "reconstruction":
            if _number(row.get("false_positive_contig_rate")):
                add(row, "incorrect_plasmid_identification", f"false positive rate {row['false_positive_contig_rate']}")
            continue
        truth, bins = _number(row.get("truth_plasmid_bins")) or 0, _number(row.get("predicted_bins")) or 0
        if truth and not bins:
            add(row, "no_prediction")
            continue
        if bins and not _number(row.get("matched_bins")):
            add(row, "incorrect_plasmid_identification", "no predicted bin matches a truth plasmid")
        if truth and (_number(row.get("nc_plasmids")) or 0) < truth and _number(row.get("matched_bins")):
            add(row, "partial_reconstruction", f"{row['nc_plasmids']} of {int(truth)} plasmids near-complete")
        if _number(row.get("merge_predicted_bins")) or _number(row.get("split_truth_bins")):
            add(row, "incorrect_binning", f"{row['split_truth_bins']} split, {row['merge_predicted_bins']} merged")
        if _number(row.get("chromosome_contamination_fraction")):
            add(row, "chromosomal_contamination", f"{row['chromosome_contamination_fraction']} of binned contigs")
    return out


def read_resources(results_dir: Path) -> dict[str, dict]:
    """{tool: runtime and peak memory} from the workflow's meta_tool_status.tsv, when this folder has one."""
    path = Path(results_dir) / "meta_tool_status.tsv"
    found: dict[str, dict] = defaultdict(lambda: {"seconds": [], "peak_mb": []})
    if path.is_file():
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle, delimiter="\t"):
                if row.get("status") != "ok":
                    continue
                if _number(row.get("seconds")):
                    found[row["tool"]]["seconds"].append(float(row["seconds"]))
                if _number(row.get("peak_rss_mb")):
                    found[row["tool"]]["peak_mb"].append(float(row["peak_rss_mb"]))
    return found


def profiles(summaries: list[dict], classifications: list[dict], context: dict, results_dir: Path) -> list[dict]:
    """Each dimension on its own line, within one comparison group; no dimension is combined with another."""
    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for row in summaries + classifications:
        grouped[row["information_regime"], row["truth_status"], row["comparability_group"], row["tool"]].append(row)
    resources = read_resources(results_dir)
    out = []
    for key in sorted(grouped):
        rows = grouped[key]
        scored = [r for r in rows if r["status"] == "scored"]
        units = len({context[r["community_id"]]["cluster"] for r in scored})
        evidence = evidence_strength(units, key[1]) if units else "no scored result"
        base = dict(zip(PROFILE_FIELDS[:4], key))

        def add(dimension, metric, value, communities, better):
            out.append({**base, "dimension": dimension, "metric": metric, "value": round(value, 6), "communities": communities,
                        "evidence": evidence, "better": better})

        for dimension, kind, metric, better in DIMENSIONS:
            values = [_number(r.get(metric)) for r in scored if r["evaluation_type"] == kind]
            values = [v for v in values if v is not None]
            if values:
                add(dimension, metric, sum(values) / len(values), len(values), better)
        add("reliability", "fraction_of_results_scored", len(scored) / len(rows), len(rows), "higher")
        used = resources.get(key[3])
        if used and used["seconds"]:
            add("runtime", "median_seconds", statistics.median(used["seconds"]), len(used["seconds"]), "lower")
        if used and used["peak_mb"]:
            add("memory", "max_peak_rss_mb", max(used["peak_mb"]), len(used["peak_mb"]), "lower")
    return out


def failure_counts(rows: list[dict]) -> list[dict]:
    counts = Counter((r["tool"], r["category"]) for r in rows)
    return [{"tool": tool, "category": category, "results": n} for (tool, category), n in sorted(counts.items())]


def spearman(a: list[float], b: list[float]) -> float | None:
    """Rank correlation with tied ranks averaged."""
    if len(a) < 3 or len(a) != len(b):
        return None

    def ranks(values):
        order = sorted(range(len(values)), key=lambda i: values[i])
        out = [0.0] * len(values)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
                j += 1
            for k in range(i, j + 1):
                out[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return out

    x, y = ranks(a), ranks(b)
    mx, my = sum(x) / len(x), sum(y) / len(y)
    denominator = math.sqrt(sum((v - mx) ** 2 for v in x) * sum((v - my) ** 2 for v in y))
    return sum((p - mx) * (q - my) for p, q in zip(x, y)) / denominator if denominator else None
