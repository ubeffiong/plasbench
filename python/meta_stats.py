"""Summaries across communities. Results are only grouped within one information regime, truth status, comparison group and evaluation type.

Intervals and paired tests reuse python/resampling.py (the isolate track's own code). The units are reference clusters, so communities built from the same
references do not count as independent evidence."""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import resampling  # noqa: E402
from aggregate_results import holm_adjust, wilcoxon_signed_rank  # noqa: E402
from meta_insight import EFFECT_FIELDS, effect_sizes  # noqa: E402

PRIMARY = {"reconstruction": "bin_f1", "classification": "macro_f1"}
EXTRA = {"reconstruction": ("bp_f1", "amber_completeness_bp", "amber_purity_bp", "ari_bp", "nmi_bp", "plaseval_dissimilarity", "false_positive_contig_rate"),
         "classification": ("plasmid_mcc", "plasmid_auprc", "false_positive_contig_rate")}
GROUP_FIELDS = ["information_regime", "truth_status", "comparability_group", "evaluation_type"]
METHOD_FIELDS = GROUP_FIELDS + ["tool", "metric", "communities", "scored", "missing", "failed", "mean", "ci_low", "ci_high", "independent_units",
                                "mean_missing_as_zero", "note"]
PAIR_FIELDS = GROUP_FIELDS + ["tool_a", "tool_b", "metric", "shared_communities", "independent_units", "mean_difference", "p_value",
                              "p_value_holm", "wilcoxon_p", "note"] + EFFECT_FIELDS
STRATUM_FIELDS = ["information_regime", "truth_status", "comparability_group", "tool", "stratum_type", "stratum", "plasmids", "mean_recall",
                  "recovered_any", "near_complete", "medium_quality_or_better"]


def _number(value):
    return None if value in ("", None) else float(value)


def _group(row):
    return tuple(str(row.get(name, "")) for name in GROUP_FIELDS)


def method_summaries(rows: list[dict], context: dict[str, dict], limits: dict[str, float]) -> list[dict]:
    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[_group(row) + (row["tool"],)].append(row)
    out = []
    for key in sorted(grouped):
        members = grouped[key]
        kind = key[3]
        for metric in (PRIMARY[kind],) + EXTRA[kind]:
            pairs = [(_number(r.get(metric)), context[r["community_id"]]["cluster"]) for r in members if r["status"] == "scored"]
            pairs = [(v, c) for v, c in pairs if v is not None]
            values = [v for v, _ in pairs]
            if not values and metric != PRIMARY[kind]:
                continue
            units = len({c for _, c in pairs})
            low = high = None
            note = ""
            if units >= limits["min_communities_interval"]:
                low, high = resampling.interval(values, [c for _, c in pairs], bounds=(-1, 1) if metric in ("ari_bp", "plasmid_mcc") else (0, 1))
            else:
                note = f"no interval: {units} independent unit(s), at least {int(limits['min_communities_interval'])} needed"
            unscored = sum(r["status"] != "scored" for r in members)
            as_zero = ""
            if metric == PRIMARY[kind] and (values or unscored):
                as_zero = round(sum(values) / (len(values) + unscored), 6)
            out.append(dict(zip(GROUP_FIELDS, key[:4]), tool=key[4], metric=metric, communities=len(members),
                            scored=sum(r["status"] == "scored" for r in members), missing=sum(r["status"] == "missing" for r in members),
                            failed=sum(r["status"] == "failed" for r in members), mean=round(sum(values) / len(values), 6) if values else "",
                            ci_low="" if low is None else round(low, 6), ci_high="" if high is None else round(high, 6), independent_units=units,
                            mean_missing_as_zero=as_zero, note=note))
    return out


def paired_comparisons(rows: list[dict], context: dict[str, dict], limits: dict[str, float]) -> list[dict]:
    """Every pair of tools of a group on the communities both scored; Holm adjustment within the group."""
    grouped: dict[tuple, dict] = defaultdict(lambda: defaultdict(dict))
    for row in rows:
        value = _number(row.get(PRIMARY[row["evaluation_type"]]))
        if row["status"] == "scored" and value is not None:
            grouped[_group(row)][row["tool"]][row["community_id"]] = value
    out = []
    for key in sorted(grouped):
        tools = sorted(grouped[key])
        block = []
        for i, a in enumerate(tools):
            for b in tools[i + 1:]:
                shared = sorted(set(grouped[key][a]) & set(grouped[key][b]))
                if not shared:
                    continue
                differences = [grouped[key][a][c] - grouped[key][b][c] for c in shared]
                clusters = [context[c]["cluster"] for c in shared]
                units = len(set(clusters))
                p = w = None
                note = ""
                if units >= limits["min_communities_test"]:
                    p = resampling.paired_permutation_pvalue(differences, groups=clusters)
                    w = wilcoxon_signed_rank(differences)
                else:
                    note = f"no test: {units} independent unit(s), at least {int(limits['min_communities_test'])} needed"
                block.append(dict(zip(GROUP_FIELDS, key), tool_a=a, tool_b=b, metric=PRIMARY[key[3]], shared_communities=len(shared),
                                  independent_units=units, mean_difference=round(sum(differences) / len(differences), 6),
                                  p_value=p, wilcoxon_p="" if w is None else round(w, 6), note=note,
                                  **effect_sizes(differences)))
        for row, adjusted in zip(block, holm_adjust([r["p_value"] for r in block])):
            row["p_value_holm"] = "" if adjusted is None else round(adjusted, 6)
            row["p_value"] = "" if row["p_value"] is None else round(row["p_value"], 6)
        out.extend(block)
    return out


def _band(value, low, high, low_inclusive=False):
    if value is None:
        return None
    if value < low or (low_inclusive and value == low):
        return "low"
    return "high" if value > high else "medium"


def strata(plasmid_rows: list[dict], context: dict[str, dict], limits: dict[str, float]) -> list[dict]:
    grouped: dict[tuple, list[dict]] = defaultdict(list)
    for row in plasmid_rows:
        info = context[row["community_id"]]
        base = (info["information_regime"], info["truth_status"], info["comparability_group"], row["tool"])
        length = _number(row["length"])
        values = {
            "length": None if length is None else "small" if length < limits["length_small_max"] else "large" if length > limits["length_large_min"]
            else "medium",
            "abundance": _band(_number(row.get("abundance")), limits["abundance_low_max"], limits["abundance_high_min"]),
            "copy_number": _band(_number(row.get("copy_number")), limits["copy_low_max"], limits["copy_high_min"], low_inclusive=True),
        }
        depth = _number(info.get("read_depth_x"))
        values["depth"] = _band(depth, limits["depth_low_max"], limits["depth_high_min"])
        values["database_novelty"] = row.get("novelty") or None
        for name in ("community_complexity", "phage_burden", "contamination_level", "source_environment"):
            values[name] = info.get(name) or None
        for name, value in values.items():
            if value:
                grouped[base + (name, value)].append(row)
    out = []
    for key in sorted(grouped):
        members = grouped[key]
        recalls = [_number(r["recall"]) or 0.0 for r in members]
        out.append(dict(zip(STRATUM_FIELDS[:6], key), plasmids=len(members), mean_recall=round(sum(recalls) / len(recalls), 6),
                        recovered_any=sum(v > 0 for v in recalls), near_complete=sum(r["quality_tier"] == "near_complete" for r in members),
                        medium_quality_or_better=sum(r["quality_tier"] in ("near_complete", "medium_quality") for r in members)))
    return out
