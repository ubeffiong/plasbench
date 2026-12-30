#!/usr/bin/env python3
"""
report_evidence_plasmid.py -- the plasmid-level panels of the evidence view: how far each plasmid was reconstructed and why not, where the resistance genes
ended up, and whether the relationships between plasmids survive. Every plasmid named links to it on the plasmid map viewer.

Counts drawn here are counts of rows or of columns the tables already hold; nothing is scored. Standard library only.
"""
from collections import Counter

import report_common as rc
import report_evidence_charts as ch
import report_evidence_panels as panels

RECONSTRUCTION_ID, AMR_ID, EPI_ID = "ev-reconstruction", "ev-amr", "ev-epidemiology"
LEVELS = ("L0", "L1", "L2", "L3", "L4")
PLACEMENT = ("correct plasmid", "wrong plasmid", "shared contig", "unassigned", "not recovered")
GRID_LIMIT, SCATTER_LIMIT, BAR_LIMIT = 60, 600, 40
num, thin, map_link = panels.num, panels.thin, panels.map_link


def reconstruction_section(ctx):
    def funnel(part, key):
        bars = [{"label": r["tool"], "tool": r["tool"], "counts": {level: num(r, level) for level in LEVELS}} for r in part]
        return ch.stacked_chart("Plasmids by the highest level reached", bars, LEVELS, "share of truth plasmids")

    def grid(part, key):
        names = sorted({r["plasmid"] for r in part})[:GRID_LIMIT]
        tools = sorted({r["tool"] for r in part})
        cells = {(r["plasmid"], r["tool"]): {"text": r["level"], "link": map_link(r["plasmid"]),
                                             "title": f"{r['plasmid']}, {r['tool']}: {r['level']}, {r.get('error_class') or 'no error class'}"} for r in part}
        more = f" First {GRID_LIMIT} plasmids; the table lists all." if len({r["plasmid"] for r in part}) > GRID_LIMIT else ""
        return ch.level_grid("Level reached for each plasmid by each tool", names, tools, cells, LEVELS,
                             "L0 lowest to L4 highest; an empty cell has no row. Select a cell to open the plasmid map." + more)

    def cause_shares(part, key):
        bars = [{"label": f"{r['tool']}: {r['cause'].replace('_', ' ')}", "tool": r["tool"], "value": num(r, "share_of_tool_failures"),
                 "note": f"({r.get('plasmids')} plasmids)"} for r in part]
        return ch.bar_chart("Share of each tool's failures that carry a cause", bars[:BAR_LIMIT], "share of the tool's failures (causes can overlap)", hi=1.0)

    def combinations(part, key):
        counted = Counter((r["tool"], r.get("causes") or "no cause tagged") for r in part)
        bars = [{"label": f"{tool}: {causes.replace('_', ' ').replace(',', ' + ')}", "tool": tool, "value": float(n), "note": "plasmids"}
                for (tool, causes), n in sorted(counted.items(), key=lambda kv: (-kv[1], kv[0]))[:BAR_LIMIT]]
        return ch.bar_chart("Which causes occur together", bars, "plasmids with exactly this combination")

    def payload(part, key):
        rows = [{"label": f"{r['tool']}: {r['plasmid']}", "tool": r["tool"], "value": num(r, "recovery_unweighted"),
                 "low": num(r, "recovery_weighted_min"), "high": num(r, "recovery_weighted_max")}
                for r in part if num(r, "recovery_weighted_min") is not None and num(r, "recovery_weighted_min") != num(r, "recovery_weighted_max")]
        return ch.interval_chart("Recovery when replicon, mobility and resistance regions weigh more", rows[:BAR_LIMIT],
                                 "recovery: point unweighted, range over the payload weights")

    ladder_columns = [("Plasmid", "plasmid"), ("Tool", "tool"), ("Level", "level"), ("Error class", "error_class"), ("Chimeric with", "chimeric_with"),
                      ("Coverage, all records", "coverage_union"), ("Coverage, best record", "coverage_best_record"), ("Records", "records_touching")]
    body = [panels.filters(ctx, ("ladder", "failure_causes")),
            panels.panel(ctx, "ev-ladder-funnel", "How far does each tool get with its plasmids?", "ladder_summary", "ladder",
                         [("Tool", "tool"), ("Plasmids", "plasmids"), *((x, x) for x in LEVELS), ("Missing", "missing"), ("Chimera", "chimera"), ("Split", "split"),
                          ("OK", "ok"), ("Extra records", "extra_records")], funnel),
            panels.panel(ctx, "ev-ladder-grid", "Which plasmids does each tool reconstruct?", "ladder", "ladder", ladder_columns, grid),
            panels.panel(ctx, "ev-payload", "Does weighting the biologically important regions change the picture?", "ladder", "ladder",
                         [("Plasmid", "plasmid"), ("Tool", "tool"), ("Unweighted", "recovery_unweighted"), ("Weighted, lowest", "recovery_weighted_min"),
                          ("Weighted, highest", "recovery_weighted_max")], payload, "Only plasmids where the weighting moves the value are drawn."),
            panels.panel(ctx, "ev-cause-share", "Why do reconstructions fail?", "failure_causes_summary", "failure-causes",
                         [("Tool", "tool"), ("Cause", "cause"), ("Plasmids", "plasmids"), ("Share of failures", "share_of_tool_failures")], cause_shares,
                         "A cause is tagged only when its evidence is there; an untagged failure has no known cause."),
            panels.panel(ctx, "ev-cause-combos", "Which causes come together?", "failure_causes", "failure-causes",
                         [("Plasmid", "plasmid"), ("Tool", "tool"), ("Outcome", "outcome"), ("Causes", "causes"), ("Evidence", "evidence")], combinations)]
    def no_answer(r):
        return r["status"].replace("_", " ") if r.get("status") in ("withheld", "infeasible") else ""

    body += [panels.panel(ctx, "ev-repeat-copies", "How many copies of a repeat does the read depth support?", "repeat_multiplicity", "repeat-depth",
                          [("Isolate", "sample"), ("Tool", "tool"), ("Repeat", "repeat"), ("Depth", "depth"), ("Status", "status"), ("Feasible ranges", "feasible_ranges"),
                           ("One assignment", "representative"), ("Alternatives", "alternatives"), ("Tool's own placement", "tool_assignment_status"), ("Reason", "reason")],
                          None, "When a repeat is underdetermined, the assignment shown is one of several that the depth supports equally well.",
                          hidden_when_thin=("representative",), why_thin=no_answer),
             panels.panel(ctx, "ev-repeat-alternatives", "Which other copy assignments fit the depth?", "repeat_alternatives", "repeat-depth",
                          [("Isolate", "sample"), ("Tool", "tool"), ("Repeat", "repeat"), ("Rank", "rank"), ("Assignment", "assignment"), ("Misfit", "misfit_z"),
                           ("Relative likelihood", "relative_likelihood")], None)]
    lead = "How far was each plasmid reconstructed, and where did it go wrong? Select a plasmid to open it on the map with its alignments."
    return rc.section(RECONSTRUCTION_ID, "Reconstruction: how far, and why not further?", lead, "".join(body))


def amr_section(ctx):
    def placement(part, key):
        bars = []
        for r in part:
            if r.get("gene_class") != "all":
                continue
            copies, recovered = num(r, "n_gene_copies"), num(r, "n_recovered")
            bars.append({"label": r["tool"], "tool": r["tool"], "counts": {
                "correct plasmid": num(r, "n_correct_plasmid"), "wrong plasmid": num(r, "n_wrong_plasmid"), "shared contig": num(r, "n_shared_contig"),
                "unassigned": num(r, "n_unassigned_contig"), "not recovered": None if copies is None or recovered is None else copies - recovered}})
        return ch.stacked_chart("Where each tool puts the resistance genes of plasmids", bars, PLACEMENT, "share of true resistance gene copies")

    def classes(part, key):
        bars = [{"label": f"{r['tool']}: {r['gene_class']}", "tool": r["tool"], "value": num(r, "correct_plasmid_rate"),
                 "note": f"({r.get('n_correct_plasmid')} of {r.get('n_recovered')} recovered)"} for r in part if r.get("gene_class") != "all"]
        return ch.bar_chart("Correct plasmid rate by resistance gene class", bars[:BAR_LIMIT], "share of recovered copies on the correct plasmid", hi=1.0)

    body = [panels.filters(ctx, ("amr_placement",)),
            panels.panel(ctx, "ev-amr-placement", "Where do the resistance genes end up?", "amr_placement", "amr-placement",
                         [("Tool", "tool"), ("Gene class", "gene_class"), ("Copies", "n_gene_copies"), ("Recovered", "n_recovered"), ("Correct plasmid", "n_correct_plasmid"),
                          ("Wrong plasmid", "n_wrong_plasmid"), ("Shared contig", "n_shared_contig"), ("Unassigned", "n_unassigned_contig")], placement,
                         "This shows how a tool classified the sequence, not a movement of DNA."),
            panels.panel(ctx, "ev-amr-classes", "Does placement differ by gene class?", "amr_placement", "amr-placement",
                         [("Tool", "tool"), ("Gene class", "gene_class"), ("Recovered", "n_recovered"), ("Correct plasmid rate", "correct_plasmid_rate"),
                          ("Co-located pairs", "n_colocalised_pairs"), ("Pairs", "n_pairs"), ("Flank context kept", "flank_context_rate"),
                          ("Draft truth copies", "draft_truth_copies")], classes, "Co-location and flanking context are stronger claims than recovery.")]
    lead = "Were the resistance genes found, put on the right plasmid and kept with their surroundings? Each step is a separate, stronger claim."
    return rc.section(AMR_ID, "Resistance genes: found, placed and kept in context?", lead, "".join(body))


def epidemiology_section(ctx):
    def spearman(part, key):
        bars = [{"label": r["tool"], "tool": r["tool"], "value": None if thin(r) else num(r, "distance_spearman"),
                 "note": f"({r.get('matched')} of {r.get('truth_plasmids')} matched)"} for r in part]
        return ch.bar_chart("Are distances between plasmids preserved", bars, "rank correlation of true and reconstructed distances", hi=1.0)

    def distances(part, key):
        points = [{"label": f"{r['tool']}: {r['plasmid_a']} - {r['plasmid_b']}", "tool": r["tool"], "x": num(r, "truth_distance"),
                   "y": num(r, "reconstructed_distance")} for r in part[:SCATTER_LIMIT]]
        return ch.scatter_chart("True against reconstructed distance for every compared pair", points, "distance between true plasmids",
                                "distance between reconstructions", identity=True)

    def classes(part, key):
        bars = [{"label": f"{r['tool']}: {r['kind']}", "tool": r["tool"], "value": None if thin(r) else num(r, "exact_agreement"),
                 "note": f"({r.get('matched')} of {r.get('labelled_plasmids')} matched)"} for r in part]
        return ch.bar_chart("Replicon and mobility labels kept", bars, "share of matched plasmids with exactly the true labels", hi=1.0)

    def linkage(part, key):
        bars = [{"label": r["tool"], "tool": r["tool"], "value": None if thin(r) else num(r, "f1"), "note": ""} for r in part]
        return ch.bar_chart("Outbreak links recovered", bars, "F1 of linked plasmid pairs", hi=1.0)

    body = [panels.filters(ctx, ("epi_fidelity", "class_agreement")),
            panels.panel(ctx, "ev-epi-distance", "Would a surveillance study see the same relationships?", "epi_fidelity", "epi-fidelity",
                         [("Tool", "tool"), ("Truth plasmids", "truth_plasmids"), ("Matched", "matched"), ("Pairs", "pairs"), ("Distance correlation", "distance_spearman"),
                          ("Nearest neighbour kept", "nearest_neighbour_agreement"), ("Status", "status")], spearman,
                         hidden_when_thin=("distance_spearman", "nearest_neighbour_agreement")),
            panels.panel(ctx, "ev-epi-pairs", "Which pairs move closer or further apart?", "epi_fidelity_pairs", "epi-fidelity",
                         [("Tool", "tool"), ("Plasmid A", "plasmid_a"), ("Plasmid B", "plasmid_b"), ("True distance", "truth_distance"),
                          ("Reconstructed distance", "reconstructed_distance")], distances, "A point on the dashed line kept its distance."),
            panels.panel(ctx, "ev-class-agreement", "Are replicon and mobility labels kept?", "class_agreement", "class-agreement",
                         [("Tool", "tool"), ("Kind", "kind"), ("Labelled plasmids", "labelled_plasmids"), ("Matched", "matched"), ("Exact agreement", "exact_agreement"),
                          ("Label recall", "mean_label_recall"), ("Label precision", "mean_label_precision"), ("Status", "status")], classes,
                         hidden_when_thin=("exact_agreement", "mean_label_recall", "mean_label_precision")),
            panels.panel(ctx, "ev-outbreak", "Are outbreak links recovered?", "outbreak_linkage", "outbreak-linkage",
                         [("Tool", "tool"), ("True linked pairs", "truth_linked_pairs"), ("Called", "called_pairs"), ("Precision", "precision"), ("Recall", "recall"),
                          ("F1", "f1"), ("Status", "status")], linkage, hidden_when_thin=("precision", "recall", "f1"))]
    lead = "Base-level scores do not say whether plasmids that are close in truth are still close after reconstruction. These panels do."
    return rc.section(EPI_ID, "Epidemiology: do relationships survive reconstruction?", lead, "".join(body))


def sections(results_dir, status, tiers):
    ctx = (results_dir, status, tiers)
    return [(RECONSTRUCTION_ID, "Reconstruction", str(reconstruction_section(ctx))), (AMR_ID, "Resistance genes", str(amr_section(ctx))),
            (EPI_ID, "Epidemiology", str(epidemiology_section(ctx)))]
