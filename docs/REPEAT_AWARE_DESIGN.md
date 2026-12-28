# Repeat-aware and MGE-aware reconstruction evaluation: design

Status: in implementation (17 December 2026), under the insertion sequence plan ([INSERTION_SEQUENCE_PLAN.md](INSERTION_SEQUENCE_PLAN.md); the feature freeze exception of 16 December 2026 covers it).
It evaluates the existing reconstruction tools against reference truth. It does not benchmark detectors, adds no composite score and changes no primary score or ranking.
Implementation proceeds in the pull requests listed under Delivery; each is merged only when the maintainer asks.


## Why this exists

The brief asks for a module that shows how insertion-sequence (IS) repeat complexity affects plasmid reconstruction: copy recovery and collapse, fragmentation around IS windows, ARG recovery and ARG-MGE linkage, strata by repeat burden, and short-read ambiguity, with an HTML report. It is inside the approved IS plan (freeze exception 16 Dec 2026) and the repo's scope rule (MGE metrics evaluate reconstruction tools, no detector benchmark). It must change no primary score or rank.

**Much of it already exists** (found by reading the code). The user chose: add **one module on top**, **stdlib-only statistics**, **six PRs in the brief's priority order**.

### Already in the repo (reuse unchanged)
| Brief item | Exists as |
|---|---|
| Reference feature catalogue (IS, ARG, composites) | `benchmark.truth_mge_features.tsv` (is_retention.py), `truth_features.tsv`, `truth_mobile_elements.tsv`; curation in `cohorts/curation/`, `docs/MOBILE_ELEMENT_CURATION.md` |
| Per-copy recovery outcome, flank continuity, boundaries, placement | `is_retention.py`: `Prediction.copy_outcome` (joined, one_side_joined, unjoined, truncated, unplaceable, missed), `benchmark.mge_recovery/mge_boundaries/mge_placement.tsv`; config `config/is_retention.tsv` |
| Alignment chains, circular wrap, reverse strand, multi-block | `is_retention.chains`, `covered`, `best_chain`, `read_paf_rows`, `plasbench_common.iter_paf` |
| ARG within 1 kb of IS and linkage (linked, rearranged, same_bin_not_joined, different_bins, separate_records, unplaceable, unrecovered) | `is_retention.linkage`, `benchmark.is_linkage.tsv`, `arg_mge_preservation.tsv` |
| Curated structure preservation | `is_context.py` -> `benchmark.mge_structural_preservation.tsv` |
| Density strata, paired permutation tests, bootstrap CIs, Holm | `is_retention.stratification/compare`, `resampling.py`, `aggregate_results.holm_adjust` |
| Linear comparison maps | `benchmark.mge_map_blocks.tsv` |
| Report surface registry, advisory job, test registry | `python/report_surfaces.py`, `scripts/06_aggregate.sh` (`job_is_retention`), `test/run_tests.sh`, `test/shard_weights.tsv` |

### Real gaps (what this plan builds)
1. **Copy-aware matching and collapse vs ambiguity.** Today a record's primary alignment credits one reference copy; other identical copies show as `unplaceable` or `missed`. No reference copy-groups, no reconstructed-vs-reference group counts, no "demonstrated collapse" vs "ambiguous" call.
2. **IS-window fragmentation:** contigs per window at 1/5/10 kb, break position vs IS, break not due to the IS (comparison with matched non-IS windows).
3. **ARG recovery as its own table**, and ARG-MGE proximity tiers 1/5/10 kb, in-composite, exact distance/orientation, replicon assignment.
4. **Repeat-complexity profile** per plasmid: IS count, families, density, repeated-family burden, identical-copy burden by sequence similarity (not family label), ARG-associated IS count, composites.
5. **Repeat-resolution ambiguity** per copy-group (uniquely_resolved ... not_evaluable).
6. **Stats** against existing scores (accuracy, completeness, replicon assignment), isolate-clustered, descriptive where underpowered.
7. **Report panels A-E** with denominators.

## Design

New module `python/repeat_aware.py` (standard library only). It imports `is_retention` (chains, Prediction, filters, readers), `is_census`, `stratify_recovery`, `resampling`, `plasbench_common`; it does **not** edit them. Every new table is `benchmark.<name>.tsv`, written only when an isolate has annotated IS (as is_retention does), with the shared identifiers `study_id, isolate_id, reference_replicon_id, tool_id, feature_id, event_id` and a documented coordinate convention (0-based half-open, as the existing tables). Settings go in a new `config/repeat_aware.tsv` (windows 1/5/10 kb, similarity and coverage thresholds, strata 0 / 1-4 / 5+) with thresholds fixed before results; a sensitivity table repeats key rates at alternative thresholds. Cache key = inputs + `ALGORITHM_REVISION` constant; results never overwrite existing tables. Missing is never zero: blank/`not_evaluable` plus a denominator column.

Key algorithms
- **Copy-groups:** cluster reference IS copies of one plasmid (and shared with chromosome) by pairwise identity and coverage (k-mer prefilter + banded identity via existing alignment readers; families are only a label). Group id, size, min/max identity.
- **Copy-aware matching:** candidate (reference copy, record, alignment) edges from the retained and all-placements PAFs; deterministic one-to-one assignment by maximum-weight bipartite matching (Hungarian on small groups, stdlib) only for unambiguous edges; ambiguous groups are kept as ambiguous. Classification precedence and flags: fully_recovered, partially_recovered, split_across_contigs, ambiguous_copy_assignment, potentially_collapsed (requires reconstructed group count < reference group count **and** flank evidence from distinct flanks), unplaced, missed. *Measured limit:* on simulated SPAdes assemblies the collapse call fired on none of 103 collapsed or broken repeats, while "any copy not fully recovered" flagged 79 % of them with no false alarm; treat collapse rates as lower bounds ([docs/validation/REPEAT_COLLAPSE.md](validation/REPEAT_COLLAPSE.md)).
- **Fragmentation:** per IS window (circular wrap), count records/chains covering it, contiguity, whether a record end lies in the IS or the flank, same bin vs different bins, plus a control: the same measure on length-matched windows centred on non-IS positions to avoid attributing every break to IS.
- **ARG recovery:** by chain coverage of the reference gene interval (not annotation names); full/partial/split/unplaced/missed/not_evaluable. Linkage reuses `is_retention.linkage` and adds tiers, orientation, distance tolerance and replicon assignment; `same_bin_not_linked` is never "physical".
- **Ambiguity table:** per copy-group, from group identity, whether flanks (>= flank_bp unique) place each copy, continuity, residual plausible placements -> six classes; never labels ambiguity as tool failure.
- **Statistics (stdlib):** paired permutation (existing), isolate-cluster bootstrap CIs, small IRLS logistic regression with cluster-robust errors for binary outcomes, rank/permutation for counts and continuous; every result carries n isolates/plasmids/loci/groups/associations and an `exploratory` flag when below the underpowered rule (MIN_PLASMIDS = 5 as in is_retention). No causal wording.

## Delivery: six PRs, in order (each merged on the maintainer's word)

0. **Baseline + architecture note** (docs/REPEAT_AWARE_DESIGN.md: reuse map above, schemas, thresholds). Capture current `scores.tsv`, rankings and every existing `benchmark.*` table of the demo and test cohorts as a golden snapshot test (`test/test_repeat_aware_baseline.py`) so later PRs prove "unchanged".
1. **Priority 1: IS copy recovery.** `repeat_aware.py copies`: copy-groups, matching, classifications, `benchmark.reference_repeat_groups.tsv`, `benchmark.is_copy_recovery.tsv` (spec columns), metrics (copy recovery, copy-number difference, collapse rate, missing rate, family vs copy recovery). Tests 12.1 (ten cases) on constructed PAFs.
2. **Priority 2: fragmentation + structure.** `benchmark.is_region_fragmentation.tsv` with null-window control; extend structural preservation by reading `mge_structural_preservation` (no rewrite) plus order/orientation columns where curated. Tests 12.2.
3. **Priority 3: ARG recovery and linkage.** `benchmark.arg_recovery.tsv`, `benchmark.arg_mge_linkage.tsv`, tiers. Tests 12.3.
4. **Priority 4: repeat-complexity + ambiguity.** `benchmark.repeat_complexity.tsv`, `benchmark.reference_mge_features.tsv` (reuses truth_mge_features), `benchmark.repeat_resolution_ambiguity.tsv`, `benchmark.repeat_complexity_performance.tsv`, stats and sensitivity table.
5. **Priority 5: wiring and report.** (full checklist above) CLI `plasbench analysis repeat-aware` (+ `ANALYSES`, window hint, capabilities row, command docs, support of `06_aggregate.sh` as an advisory job after `job_is_retention`), `report_surfaces.py` entries, `build_html_report.py` panels A-E (denominators visible, zero vs missing vs ambiguous distinct, no composite score), METHODS/QUICKSTART/FAQ/INSERTION_SEQUENCES/CHANGELOG, regenerate generated docs and AI index.

Panels reuse the existing map block table for panel E; no new drawing library.

## End-to-end wiring checklist (every PR touches its own rows; PR 5 completes and tests the whole chain)

UI and commands
- `plasbench/cli.py` `ANALYSES["repeat-aware"]` (subcommands `copies`, `fragmentation`, `arg`, `complexity`, `all`) so the window's All-commands analysis form runs it; `ANALYSIS_USAGE` hint in `plasbench/data/ui.html`; `test/test_is_window_hints.py` name list.
- Settings the window shows and the AI can set: `config/config.sh` (`REPEAT_AWARE=auto|0|1`, windows, thresholds), `config/ai_settable.tsv`, `config/workflow_steps.tsv` (stage 6 row with the measure), `config/repeat_aware.tsv` (fixed thresholds), `docs/SETTINGS.md` and the scientific-guide settings table.
- `config/capabilities.tsv` rows per module, `docs/CAPABILITIES.md`, `docs/IMPLEMENTATION_CATALOGUE.md`, `docs/COMMANDS.md`, `docs/RUN_GUIDE.md`, `docs/TOOL_COMMANDS.md`; AI knowledge base `plasbench/data/ai_kb.json.gz`; FAQ (+ bank), QUICKSTART, METHODS, INSERTION_SEQUENCES.md, CHANGELOG.
- Run chain: `scripts/06_aggregate.sh` advisory job `job_repeat_aware` after `job_is_retention` (runs only when IS is annotated; never fails the run), `config/report_inputs.tsv` rows for every new `benchmark.*.tsv`, `python/report_surfaces.py` entries (shown / partly / downloads), run-profile and tool-status handling of failed runs as in is_retention.
- Cohort card / results listing: new tables appear in the window's results list through report_surfaces; a one-line summary in the cohort "About" card only if the census data exist (no invented numbers).

HTML report (`python/build_html_report.py`, new section "Repeat complexity and reconstruction", after the existing insertion sequence section and sharing its link/download helpers)
- **Panel A** repeat complexity vs performance: scatter/strip of IS density and IS count against the existing accuracy, completeness and replicon-assignment metrics per tool, with isolate-clustered bootstrap bands; stratum table (0 / 1-4 / 5+) with n isolates/plasmids/loci, effect, 95% CI, test, missingness, and an `exploratory` badge.
- **Panel B** copy recovery: reference vs reconstructed copy counts per copy-group, stacked outcome bars per tool (fully, partial, split, ambiguous, collapsed, unplaced, missed), copy-level and family-level rates side by side, collapse and missing-copy rates with CIs and denominators.
- **Panel C** fragmentation: contigs per IS window by window size, continuous vs fragmented, break position relative to IS, flank co-recovery, with the matched non-IS control windows shown next to it (so IS is not blamed for every break), composite structure preservation.
- **Panel D** ARG: ARG recovery by tool, linkage classes by proximity tier (1/5/10 kb, in composite), disruption and recover-one-lose-other counts, same-bin-not-linked kept visibly separate from physical linkage, replicon assignment of ARG-associated MGEs.
- **Panel E** reference vs reconstruction maps (reuses `mge_map_blocks.tsv`), ambiguous and unplaced blocks styled differently.
- **Robust analytics layer** (computed in `repeat_aware.py`, shown with the panels): paired tool comparisons with Holm adjustment, cluster bootstrap CIs, logistic effect (odds ratio per +1 IS per 10 kb) with cluster-robust SE, threshold-sensitivity table, ambiguity breakdown (repeat_ambiguous vs demonstrated loss), power note listing denominators, exclusions and missingness. Every chart carries its denominator; zero, missing, ambiguous and not-evaluable are different symbols; no composite MGE score; no causal wording; a "How to read this" note and limits.
- Report degrades cleanly: with no IS truth, or a missing optional table, the section is omitted or shows which input is missing (tested).
- Report tests: section present/absent cases in `test/test_build_html_report*.py` style tests, snapshot of denominators, accessibility and offline-size checks the report already has.

## Verification

- Per PR: targeted tests (new `test_repeat_aware_*`, plus is_retention, is_context, is_loci, report_surfaces, capabilities, implementation_catalogue, ai_kb, command_dictionary, network_declared, feature_wiring, review_documentation, script_wiring), as done in this session.
- Unchanged-scores proof: the baseline snapshot test from PR 0 runs in every PR (scores.tsv, ranks, all existing benchmark tables byte-identical).
- Constructed truth with known copy counts/placements (the brief's 30 cases) for each phase.
- Real check once WSL is free: run on the 4 trial isolates and on a few census isolates with annotated IS, then manually inspect one case each of correct resolution, potential collapse, ambiguity, IS fragmentation, preserved ARG-MGE link, disrupted composite (record in docs).
- Threshold sensitivity table reviewed; missing optional annotations -> report still valid with the new panels omitted.
- Full test suite only before the final release PR if the user asks (current instruction: skip full suite).

## Risks / decisions already made
- Collapse is claimed only with flank-supported evidence; otherwise `repeat_ambiguous`.
- Shared bin is never physical linkage.
- Stdlib-only logistic regression is approximate for small data: results labelled exploratory when under-powered.
- Existing census and trial in WSL are unaffected; this work does not run them.

## Step 2 notes: structure and fragmentation

* **Window fragmentation** is `python/repeat_aware.py fragmentation` (`benchmark.is_region_fragmentation.tsv` and `..._summary.tsv`). Windows are 1, 5 and 10 kb either side of each copy
  (`config/repeat_aware.tsv`). Each tool's windows are set beside control windows of the same size centred where no IS lies, one control per copy, fixed by sample and plasmid name so every tool
  is measured on the same ones. The summary carries the IS-minus-control difference in continuity with an isolate-clustered interval; a break near an IS is never put down to the IS alone.
* **Curated structure preservation is not rewritten.** `is_context.py` already scores curated composite transposons, unit transposons, resistance islands and integrons
  (`benchmark.mge_structural_preservation.tsv`, outcomes preserved / partially_preserved / broken / unplaceable / missing). The brief's names map onto them:
  fully_preserved = preserved, partially_preserved = partially_preserved, structurally_disrupted = broken, missing = missing, unplaced = unplaceable,
  not_evaluable = a blank outcome (no all-placements alignment). One record that holds the whole element carries its order and orientation as the reference has them; no separate order or
  orientation column is written because there is nothing further a single colinear chain can show. The report names the mapping.
* **Not claimed:** no break is attributed to an IS because it is near one; `fragmented_bin_unknown` is used when no bin file exists, so no claim about bins is made.

## Step 3 notes: resistance genes

* `python/repeat_aware.py arg` writes `benchmark.arg_recovery.tsv`, `benchmark.arg_mge_linkage.tsv` and `benchmark.arg_mge_summary.tsv`. Recovery is by alignment chain over the reference gene, never by a gene name.
* Pairs are a plasmid gene and an IS copy within 10 kb (tiers 1, 5, 10 kb, cumulative in the summary; exact distance, relative orientation when both strands are recorded and the features between are kept), plus any
  curated composite transposon, unit transposon, resistance island or integron that holds the gene (`proximity_tier = in_structure`, using the outcomes of `is_context.py`).
* `same_bin_not_linked` and `separate_records` (no bin file) are kept apart from physical linkage. `correct_replicon` says whether the element's record went to its own plasmid's bin.
* Not done: orientation of an ARG relative to a curated structure (the table has no strand for it).

## Step 4 notes: repeat complexity, resolution ambiguity, performance

- `repeat_complexity` lists every reference plasmid of every isolate that has annotated IS (isolates with none are dropped, so the table never invents zeros for an unannotated run). Plasmids with no IS are the `none` stratum; 1 to 4 is `low`; 5 or more `high`. Composite counts read "not_curated" when no curated table exists, never 0.
- `repeat_complexity_sensitivity` repeats the grouping at identity 0.90, 0.95 and 0.99 so the reader sees how the repeated-group counts depend on the threshold.
- `repeat_resolution_ambiguity` classifies each repeated group per tool from the copy rows: uniquely_resolved, partially_resolved, repeat_ambiguous, replicon_ambiguous, insufficient_evidence, not_evaluable. An ambiguous group is never counted as an assembler failure.
- `repeat_complexity_performance` gives each measure with its n isolates, plasmids and groups and an `underpowered` flag; the new measures sit beside the existing completeness and recovered columns, which are read, not recomputed.
- `repeat_complexity_models` (IRLS logistic, OLS, cluster-robust errors by isolate) and `repeat_complexity_pairs` (paired permutation, Holm) are marked exploratory when clusters < 10, events < 10 or plasmids < `min_plasmids`. They report associations, not causes. A model that does not converge or has perfect separation is reported as not fitted.
- The reference-feature tables of the brief (`reference_mge_features` and friends) are not duplicated: see the reuse map.

## Checks on the finished module

**Existing outputs unchanged.** `test/test_repeat_aware_unchanged.py` builds the same constructed run twice, once with the existing stage 6 jobs only and once with `repeat_aware.py` run before and after them. Every existing file is byte-identical (timestamps masked), `scores.tsv` and the leaderboard included; the only new files are the documented repeat-aware tables; the report outside the repeat-aware section is the same page; and a second run of the module changes nothing.

**Real references, simulated tools (17 Dec 2026).** There is no real tool output on real isolates yet (the trial was stopped), so the module was run on the real reference annotation of the six census isolates with the most plasmid IS copies (48 to 87 copies each; 43 plasmids, 355 IS windows, 315 copies, 43 repeated groups). Two stand-in tools were derived from the real references: one returning each plasmid whole, one cut at every IS with a single IS record placed on all copies. This tests the module's behaviour on real repeat structure, not any real tool.
- The whole-plasmid stand-in scored 1.0 on every measure; the cut stand-in scored 0 on copy recovery with every repeated group called repeat-ambiguous and every repeated copy potentially collapsed (fewer regions than copies), and its IS windows were fragmented against continuous control windows. Both are the expected answers.
- Grouping at identity 0.90, 0.95 and 0.99 gave 47, 43 and 40 repeated groups, so the threshold matters little here.
- Group identity was checked against an independent edit-distance calculation on the sequences: a pair of IS4 copies of 1142 and 1221 bp reported at 0.9527 is 133 edits, 79 of them the length difference, giving 1 - (133 - 79) / 1142 = 0.9527 as defined; copies in different groups were not grouped.
- The run takes minutes for these six isolates, dominated by aligning IS copies in isolates with 50 to 90 copies; it is an advisory job.
- The tables have been written by a real run with 11 tools on one real isolate (*Klebsiella*, 20 December 2026) and by the earlier 12-tool *E. coli* run; neither has been inspected case by case, so the figures remain provisional.
