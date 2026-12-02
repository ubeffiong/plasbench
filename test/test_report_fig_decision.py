#!/usr/bin/env python3
"""The five decision figures: numbers worked out by hand, well-formed SVG, honest empty states, no markup injection, and the section's place in the report."""
import csv
import os
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import report_fig_decision as fd  # noqa: E402
import report_figures  # noqa: E402

FAILURES = []


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({detail})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


def well_formed(svg):
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as exc:
        return False, str(exc)
    return root.tag.endswith("svg") and root.find("{http://www.w3.org/2000/svg}title") is not None, ""


def write(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


print("1 paired differences")
pairs = [{"tool_a": "a", "tool_b": "b", "mean_f1_difference": "0.10", "difference_ci_low": "0.02", "difference_ci_high": "0.18", "permutation_p_value_holm": "0.01", "paired_clusters": "9"},
         {"tool_a": "a", "tool_b": "c", "mean_f1_difference": "-0.03", "difference_ci_low": "-0.12", "difference_ci_high": "0.06", "permutation_p_value_holm": "0.6", "paired_clusters": "9"},
         {"tool_a": "b", "tool_b": "<script>x</script>", "mean_f1_difference": "0.05", "difference_ci_low": "", "difference_ci_high": "", "permutation_p_value_holm": "", "paired_clusters": "2"}]
svg = fd.forest(pairs, "t")
check("it is well-formed SVG with an accessible title", well_formed(svg)[0], well_formed(svg))
check("a pair without an interval is left out, never drawn as a point", svg.count("<circle") == 2)
check("the interval that excludes zero is blue and the other grey", svg.count(fd.GOOD) >= 2 and svg.count(fd.NEUTRAL) >= 2)
check("no interval at all gives no drawing", fd.forest(pairs[2:], "t") == "")
check("tool names are escaped", "<script>" not in fd.forest([dict(pairs[0], tool_b="<script>x</script>")], "t"))

print("2 trade-offs")
decision = [{"tool": "fast", "score": "0.80", "median_runtime_s": "50", "failure_rate": "0.0", "pareto": "yes", "is_baseline": "no"},
            {"tool": "slow", "score": "0.90", "median_runtime_s": "800", "failure_rate": "0.1", "pareto": "yes", "is_baseline": "no"},
            {"tool": "worse", "score": "0.70", "median_runtime_s": "900", "failure_rate": "0.2", "pareto": "no", "is_baseline": "no"},
            {"tool": "none", "score": "0.1", "median_runtime_s": "", "failure_rate": "0", "pareto": "", "is_baseline": "yes"}]
svg = fd.pareto_plot(decision, "t")
check("it is well-formed and draws the three tools that have a runtime", well_formed(svg)[0] and svg.count("<circle") == 3, svg.count("<circle"))
check("a tool without a runtime is not drawn", ">none<" not in svg)
check("fewer than two drawable tools gives no drawing", fd.pareto_plot(decision[:1], "t") == "")

print("3 recovery by size and species")
rows = []
for sample, species, lengths in (("s1", "Escherichia coli", (5000, 20000, 20000, 90000)), ("s2", "Klebsiella pneumoniae", (8000,)), ("s3", "Escherichia coli", (6000,))):
    for k, length in enumerate(lengths):
        rows.append({"sample": sample, "tool": "t1", "length": str(length), "recovered": str(int(k % 2 == 0))})
sheet = {"s1": "Escherichia coli", "s2": "Klebsiella pneumoniae", "s3": "Escherichia coli"}
cells, order = fd.failure_cells(rows, sheet)
check("size bands keep the registered 10 kb and 50 kb cuts and add 20 kb, so 'small' (under 20 kb) is the first two", fd.size_band(9_999) == "<10kb" and fd.size_band(10_000) == "10-20kb"
      and fd.size_band(19_999) == "10-20kb" and fd.size_band(20_000) == "20-50kb" and fd.size_band(50_000) == ">50kb")
check("E. coli small plasmids: 2 plasmids, 2 recovered", cells["t1"][("Escherichia coli", "<10kb")] == (2, 2), cells["t1"])
check("E. coli 20 to 50 kb plasmids: 2 plasmids, 1 recovered (k=1 not recovered)", cells["t1"][("Escherichia coli", "20-50kb")] == (1, 2), cells["t1"])
check("species are ordered by plasmid count", order[0] == "Escherichia coli")
svg = fd.heatmap(cells, order, ["t1"])
check("the grid is well-formed and hatches cells with fewer than five plasmids", well_formed(svg)[0] and "fd-hatch" in svg)
check("a sample missing from the sheet is 'not recorded', not dropped", fd.failure_cells([{"sample": "zz", "tool": "t", "length": "100", "recovered": "1"}], {})[1] == ["not recorded"])
check("no tools gives no drawing", fd.heatmap({}, [], []) == "")

print("isolate-clustered intervals")
many = {f"i{k}": ((1 if k % 2 else 0), 1) for k in range(20)}
low, high = fd.isolate_interval(many)
check("an interval brackets the share and is not degenerate (10 of 20 recovered)", low < 0.5 < high and 0.2 < low and high < 0.8, (low, high))
check("it is reproducible (seeded)", fd.isolate_interval(many) == (low, high))
check("fewer than five isolates give no interval", fd.isolate_interval({f"i{k}": (1, 1) for k in range(4)}) is None)
clumped = {f"i{k}": (4 if k % 2 else 0, 4) for k in range(10)}
plain = {f"i{k}": ((1 if j == 0 and k % 2 else 0), 1) for k in range(10) for j in range(1)}
wide = fd.isolate_interval(clumped)
check("plasmids that succeed or fail together with their isolate give a wide interval, as resampling isolates should", wide[1] - wide[0] > 0.3, wide)
members = fd.failure_members(rows, sheet)
check("members keep the isolate of every plasmid", members["t1"][("Escherichia coli", "<10kb")] == {"s1": (1, 1), "s3": (1, 1)}, members["t1"][("Escherichia coli", "<10kb")])
numbers = fd.failure_numbers(cells, order, members)
check("the numbers table says why a cell has no interval", "none: fewer than 5 isolates" in numbers and "isolates resampled" in numbers)
print("4 outcomes")
board = [{"tool": "binner", "analysis_track": "short_read", "task": "binning_reconstruction", "total_outcome_perfect": "6", "total_outcome_fragmented": "2", "total_outcome_merged": "1",
          "total_outcome_fragmented_and_merged": "0", "total_outcome_partial": "0", "total_outcome_missed": "1"},
         {"tool": "classifier", "analysis_track": "short_read", "task": "classification", "total_outcome_perfect": "", "total_outcome_missed": ""}]
items = fd.outcome_shares(board)
check("only tools with outcome counts are shown, and the total is the sum", len(items) == 1 and items[0][2] == 10, items)
svg = fd.outcome_bars(items)
check("the bar is well-formed and its segments are the shares of 10", well_formed(svg)[0] and svg.count("<rect") >= 4 + 6, svg.count("<rect"))
check("no outcome columns gives no drawing", fd.outcome_bars(fd.outcome_shares([board[1]])) == "")

print("5 evidence")
prov = [{"reference_group": "tier1_independent", "assembly_technology": "long_read", "circularity_evidence": "unknown", "read_support": "supported", "replicon_evidence": "markers_all",
         "structural_integrity": "unknown", "independent_validation": "pcr"},
        {"reference_group": "tier3", "assembly_technology": "unknown", "circularity_evidence": "unknown", "read_support": "unknown", "replicon_evidence": "unknown",
         "structural_integrity": "unknown", "independent_validation": "unknown"}]
groups, fields = fd.evidence_profile(prov)
check("groups are counted", groups == {"tier1_independent": 1, "tier3": 1}, groups)
check("recorded evidence is counted per field, unknown never as recorded", fields["assembly_technology"] == (1, 2) and fields["circularity_evidence"] == (0, 2) and fields["independent_validation"] == (1, 2), fields)
check("the drawing is well-formed", well_formed(fd.evidence_svg(groups, fields))[0])
check("no provenance gives no drawing", fd.evidence_svg({}, {}) == "")

print("the section")
with tempfile.TemporaryDirectory() as tmp:
    results = Path(tmp)
    check("a run with none of the tables adds no section", fd.build(str(results)) is None)
    write(results / "benchmark.decision.tsv", list(decision[0]) + ["analysis_track", "evaluation_task"], [dict(r, analysis_track="short_read", evaluation_task="classification") for r in decision])
    write(results / "benchmark.paired_comparisons.tsv", list(pairs[0]) + ["analysis_track", "task"], [dict(r, analysis_track="short_read", task="classification") for r in pairs])
    write(results / "samples.tsv", ["sample_id", "organism"], [{"sample_id": s, "organism": o} for s, o in sheet.items()])
    write(results / "s1" / "t1.per_plasmid.tsv", ["sample", "tool", "length", "recovered"], [r for r in rows if r["sample"] == "s1"])
    html = fd.build(str(results))
    check("the section holds a drawing for each table that exists and says what is missing for the rest", html.count("<svg") == 3 and "Not run" in html and html.count("The numbers") == 3, (html.count("<svg"), html.count("The numbers")))
    page = "<html><head><style></style></head><body><nav><a href='#recommendations'>Recommendations</a></nav><section id='recommendations'></section></body></html>"
    out = fd.inject(page, str(results), None, None)
    check("it is inserted before Recommendations, with a navigation link", out.index("id='fig-decision'") < out.index("id='recommendations'") and "href='#fig-decision'" in out)
    check("it is registered with the other figures", "report_fig_decision" in report_figures.FIGURE_MODULES and "fig-decision" in report_figures.FIGURE_SECTIONS)
import report_help_text, report_layout  # noqa: E402
check("it has help text and a layout place", "fig-decision" in report_help_text.HELP and "fig-decision" in " ".join(v[6] for v in report_layout.VIEWS))
radar_views = [v[0] for v in report_layout.VIEWS if "fig-radar" in v[6].split()]
check("the radar chart sits in the Figures view, not in the overview or the ranking", radar_views == ["figures"], radar_views)

if FAILURES:
    print("DECISION FIGURE TESTS FAILED")
    sys.exit(1)
print("ALL DECISION FIGURE TESTS PASSED")
