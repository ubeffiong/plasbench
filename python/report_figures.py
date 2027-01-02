#!/usr/bin/env python3
"""
report_figures.py -- the figure modules of the report, injected in one place.

Each module below exposes inject(page, results_dir, data_dir, scores_path) and adds its own section(s) (ids listed in FIGURE_SECTIONS)
before Recommendations. A module that is not installed is skipped by name, so a partial checkout still builds; a module that is installed
but raises is NOT hidden: the exception propagates and fails the build, because a silent figure would look like "nothing to show".

  fig-ladder        report_fig_ladder         the reconstruction ladder: contigs, binning, ordering and orientation, reconstruction,
                                              reference validation, and which score layer judges which step
  fig-landscape     report_fig_landscape      3D scatter: accuracy, completeness and structural fidelity (an illustrative projection of metrics)
  fig-heatmap       report_fig_heatmap        tools by metrics heatmap with clustering
  fig-distributions report_fig_stats          CPRR distributions (box / violin with isolates) by tool and species
  fig-forest        report_fig_stats          forest plot of CPRR differences by species, plasmid size and reference tier
  fig-pr            report_fig_pr             interactive precision-recall plot
  fig-radar         report_fig_radar          radar fingerprint of each tool per track (a view over the heatmap's data)
  fig-complexity    report_fig_complexity     F1 of each tool on each isolate against the isolate characteristics (dataset features)
  fig-facets        report_fig_facets         small-multiples heatmaps: tools by stratum, one panel per metric, click a cell for its isolates or plasmids
  fig-presence      report_fig_presence       clustered presence/absence matrix of truth plasmids and features, prevalence bars, tool outcome overlay
  fig-decision      report_fig_decision       choosing a tool: paired differences, endpoint against runtime and failures, recovery by size and species, outcomes, evidence

Standard library only.
"""
import importlib

FIGURE_MODULES = ["report_fig_ladder", "report_fig_landscape", "report_fig_heatmap", "report_fig_stats", "report_fig_pr", "report_fig_radar", "report_fig_complexity", "report_fig_facets", "report_fig_presence", "report_fig_decision", "report_atlas", "report_bins_view", "report_models_view", "report_workbench"]
FIGURE_SECTIONS = ["fig-ladder", "fig-landscape", "fig-heatmap", "fig-distributions", "fig-forest", "fig-pr", "fig-radar", "fig-complexity", "fig-facets", "fig-presence", "fig-decision", "atlas", "atlas-mge", "atlas-consensus", "bins", "bins-truth", "bins-thresholds", "bins-provenance", "rel-overview", "rel-calibration", "rel-conformal", "rel-consensus", "rel-repeats", "rel-ablation", "rel-features", "rel-exact", "rel-cards", "wb-overview"]


def inject(page, results_dir, data_dir, scores_path):
    for name in FIGURE_MODULES:
        try:
            module = importlib.import_module(name)
        except ModuleNotFoundError as exc:
            if exc.name != name:      # a missing dependency of an installed module is a real error
                raise
            continue
        page = module.inject(page, results_dir, data_dir, scores_path)
    return page
