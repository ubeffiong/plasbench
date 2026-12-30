# Feature freeze

**Lifted on 29 December 2026 by UbEffiong, until further notice** (the owner's instruction in the working session of that date; it replaces the earlier "to be frozen again after the next release"). While it is lifted, the exceptions listed below were used to add the reference-free checks, the posterior-graph track and the gold-standard plan's analyses, and further implementations are under way; the exit conditions are **not** met (the protocol is not registered, no independent-truth cohort is archived, nobody outside the project has rebuilt it), so the rules under "Allowed", "Not allowed" and "Scoring changes" return unchanged when the owner freezes again. A change that alters a number in `scores.tsv` or a rank still needs everything under "Scoring changes" while the freeze is lifted.

## Why

The software is far ahead of its evidence. New features move the target that testers, the external evaluation and any
registration depend on.

## Allowed

* Fixes for wrong, misleading or unreproducible results, each with a test that fails without the fix.
* Fixes for installation, crashes, data loss and security.
* Real-run records, database checksums, environment locks, cohorts and archived results.
* Tests and corrections to documentation.

## Not allowed

New analyses, report sections, interface or assistant features, tool integrations, cloud, web or desktop work, and new
metrics. Record ideas as issues.

## Scoring changes

A change that can alter a number in `scores.tsv` or a rank needs: a changelog entry that says so, a test, a statement of
which earlier results it affects, and, once registered, a dated protocol amendment. Do not change the software of a running
evaluation.

## Exit conditions

- [x] The headline treatment of repeats and filtered sequence is decided and recorded ([4 December 2026](decisions/2026-12-04-repeat-scoring.md))
- [x] The release gate passes for the core tools without a waiver ([records and reviewers](../test/real_tools/records/REVIEWS.tsv), 5 December 2026; the plasmidSPAdes check is smoke only)
- [x] Every environment used for the core tools is locked and database checksums are pinned (the records were produced inside the committed locks, 5 December 2026)
- [ ] The protocol is registered externally
- [ ] An independent-truth cohort is run and archived with a DOI
- [ ] Someone outside the project has rebuilt it

## Exceptions

Add a dated line here naming who approved it and why.

* **2026-12-03 — metagenomic track only — approved by UbEffiong.** A review found the track's report script did not parse, bundled sheets could not be scored, some
  inputs gave wrong scores, and it had no statistics, no plasmid-positive truth and no workflow. The exception covers new metrics, tool integrations, command line,
  window and assistant changes **for the metagenomic track**. It does not cover the isolate track: isolate scores, ranks and `scores.tsv` do not change, and the
  track stays labelled experimental until its own evidence exists.
* **2026-12-04 — gated leaderboard and expert reviews — approved by UbEffiong.** A re-scorer that reuses the existing scorer and statistics (no new metric), a
  leaderboard shown only when every gate in docs/leaderboard/README.md is met, moderated expert reviews, per-tool dashboards on the website, and run time, memory and output size in submissions. No isolate score or rank changes.
* **2026-12-04 — inviting submissions — approved by UbEffiong.** Every completed run may be offered for submission, in the window and on the command
  line (`plasbench submission offer`), with a data protection notice. It changes no score, rank or run, and nothing is sent without confirmation.
* **2026-12-05 — weekly record of usage figures — approved by UbEffiong.** A repository workflow saves public download, traffic and citation counts to a private
  repository. Nothing in a run, score or rank changes.
* **2026-12-05 — databases set up at install, including user-added tools — approved by UbEffiong.** `install-tools --yes` fetches the tool's database; a user
  tool's manifest may declare a verified download. No score, rank or run changes.
* **2026-12-05 — reuse of finished tool results — approved by UbEffiong.** Across PlasBench versions when nothing that decides a result changed, and from another
  results folder when asked. No score changes; a registered run reuses nothing produced before registration.
* **2026-12-05 — AMR truth curation with automatic pickup — approved by UbEffiong.** Drafts from several automated sources, curator tiers, a shipped store (empty) and its
  pickup by a run. Isolate precision, recall, F1 and ranks do not change, and AMR is not a registered endpoint. A matching curated entry does fill `amr_gene_recall`
  (and the other AMR columns and tables, as a user's own `truth_amr.tsv` does), which the opt-in `amr_context` decision profile reads. The store is empty, so no earlier result changes.
* **2026-12-14 — more tools as optional add-ons — approved by UbEffiong.** The tools in [the master tool registry](tool-inventory/master_tool_registry.tsv) that PlasBench does not have may be added one at a time as optional add-ons under `tools.d/available/<tool>/` (a manifest and a small adapter, installed with `plasbench tools add`), each with its own test and a real run on at least one isolate before it is called anything above `untested`. They are not on the search path, not in the registered tool set and not in the default run. No built-in tool, score, rank, metric or registered cohort changes, so the five tools of the registration are unaffected. A tool whose licence or source cannot be confirmed is not added.
* **2026-12-16 — comprehensive audit and remediation — approved by UbEffiong.** For the duration of the audit recorded in [audit/2026-12/](../audit/2026-12/), repair, wiring and report or window gaps that the audit finds may be closed even where this adds behaviour. Clear calculation errors are fixed under the scoring-change rule above; a change to a metric definition or ranking rule is written up and left to the owner. No new tool integrations or metrics.
* **2026-12-16 — insertion sequence analysis — approved by UbEffiong.** The work in [the insertion sequence plan](INSERTION_SEQUENCE_PLAN.md) may add analyses, metrics, report sections, settings and tool integrations for insertion sequences and related mobile elements. `scores.tsv`, the ranks, the registered endpoints and the registered tool set do not change. The freeze covers everything else. **Scope, narrowed 16 December 2026 by UbEffiong:** the purpose is to evaluate how well the reconstruction tools already benchmarked preserve insertion sequences and related mobile-element structure (copy recovery, boundaries, structural preservation, resistance gene to element linkage, placement), measured against complete references. Detection callers are annotation infrastructure, never the objects benchmarked. Not in scope: a tool catalogue or recommender for mobile-element tools, benchmarks of IS, prophage or ICE detection tools, and standalone screening or annotation pipelines. The new metrics are supplementary until their truth is robust enough to register.
* **2026-12-16 — cohort coverage by taxon — approved by UbEffiong.** `plasbench coverage` and `config/taxon_lineage.tsv`: a read-only count of the truth the cohorts hold per taxon, so that a conclusion is not applied to a taxon without it. No score, rank, run or registered cohort changes.
* **2026-12-28 — add-on tools at setup, native plsMD install — requested by UbEffiong in the working session; the maintainer confirms or corrects.** An opt-in setting and `plasbench check --with-addons` that install the add-on tools under `tools.d/available` and plsMD, and a native (no Docker) installer for plsMD. On 29 Dec the maintainer also chose to add plsMD to `install-tools all` (requested by UbEffiong; the maintainer confirms or corrects). It installs software only: no score, rank, run, registered tool set or endpoint changes, and an add-on is not switched on by it.
* **2026-12-28 — repeat-aware and mobile-element-aware reconstruction evaluation — approved by UbEffiong, who reports that the project team has also accessed and approved it.** The module `python/repeat_aware.py`, its tables and the report section "Repeat complexity and reconstruction", built from 17 December 2026 under the insertion sequence exception above and its narrowed scope. It changes no score, rank, endpoint or registered tool. Recorded on the owner's statement; the team's review itself is not in this repository.
* **2026-12-29 — evaluation-side models (calibration, tool error rates, repeat multiplicity, reliability) — approved by UbEffiong (approval of the plan in the session of that date; the maintainer confirms or corrects this line on merge).** New analyses, tables and a shared toolkit beside the registered scores, standard library only, each withheld below the gates in `config/model_gates.tsv`. No registered score, rank, endpoint or the `config/prereg.tsv` lock changes; a model that could move one (an exact scoring search replacing the capped one) waits for the maintainer's decision after the diff over all stored runs is shown. No consensus or reconstruction tool is added to the scoring path.

* **2026-12-29 — measured structural evidence for truth references (closure at the origin, repeat spanning with unique flank, depth class) — approved by UbEffiong with the plan of the session of that date; the maintainer confirms or corrects this line on merge.** `python/truth_read_support.py`, its thresholds in `config/truth_read_support.tsv` and the setting `RUN_TRUTH_READ_SUPPORT`. Advisory: it adds new tables and changes no score, rank, tier, registered endpoint or cohort; a test enforces that no scorer, ranking, selection or recommender reads them. Later parts of the same plan (resistance-gene linkage, a long-read-first truth route with platform-aware polishing, the report section) will be recorded here when built.
* **2026-12-28 — evidence and robustness work for a gold-standard benchmark — approved by UbEffiong (approval of the plan in the session of that date; the freeze was then lifted until further notice by the owner on 29 December 2026, so this line no longer waits for the maintainer's confirmation).** The work packages in [the gold-standard plan](GOLD_STANDARD_PLAN.md) may add analyses, tables, report sections, command-line analyses and documents, **each as a new column or table beside the registered scores**: metamorphic and determinism audit, truth-under-uncertainty scoring, difficulty-aware inference, calibration, epidemiological fidelity, defect injection, claim tiers, governance and blind-scoring machinery. No registered score, rank or the `config/prereg.tsv` lock changes; a change that could move one still needs the scoring-change rules above. The pending independent-truth cohort run, the cluster rerun and the external reproduction take priority over any package that adds a new score.

### Status of work done under the exceptions (28 December 2026)

This records what was built. The repeat-aware module is approved (line above). The other items are recorded for the maintainer to confirm or correct.

* **Under the 2026-12-16 insertion sequence exception:** the repeat-aware module and its report section, the reference catalogue of insertion sequences (`is-truth`, `is-curate`), the census of 151 isolates (148 measured, decision "go"), the two real-run hand checks of recovery outcomes (`mge-handcheck`), and the integron and conjugative element importers. None of it changes `scores.tsv`, a rank, an endpoint or the registered tool set; a test compares every existing output before and after.
* **Under "Allowed", as a fix:** reads whose quality scores were not kept (every base `?`) stopped SPAdes with "Failed to determine offset". PlasBench now passes `--phred-offset 33` for such reads and flags them in the read check. This is a crash fix with a test that fails without it.
* **The four-isolate trial** (`docs/registration/opbi_run.sh trial`) is a rehearsal of the run procedure before registration. It was still running on 28 December 2026.
* **2026-12-28 — reference-free checks of predictions — approved by UbEffiong (the freeze was later lifted until further notice).** Four further descriptive observations for isolates without a reference: the reads mapped back onto each prediction, k-mer support, universal marker genes on the prediction, and a per-contig consensus between tools ([METHODS](METHODS.md#reference-free-evidence-descriptive)). They add metrics and one table, change no score, rank, recommendation or run, and are read by no scorer. Until the hidden-reference test has shown that any of them tracks accuracy, each stays a description.
* **2026-12-29 — the posterior-graph track (the second phase of the reference-free work) — approved by UbEffiong (the freeze was later lifted until further notice).** A file contract for calibrated junction probabilities and abstention masks, a scorer with identifiability-stratified tables and abstention gates, and a reference sampler, all run as `plasbench analysis` commands. It changes no score, rank or existing output, and ranks no tool. See [the track](POSTERIOR_GRAPH.md).
* **2026-12-29 — exact dissimilarity beside the registered value, a reference arm, a cohort run kit and a reproduction kit — approved by UbEffiong (the freeze was later lifted until further notice).** `dissim_exact` is written beside `bin_dissimilarity` and does not replace it; replacing it remains a scoring change that needs its own decision. The reference arm is an optional add-on that never feeds scoring. The two kits prepare and check work and run no benchmarked tool.
* **2026-12-28 — reference-free checks of predictions — approved by UbEffiong, to be frozen again after the next release.** Four further descriptive observations for isolates without a reference: the reads mapped back onto each prediction, k-mer support, universal marker genes on the prediction, and a per-contig consensus between tools ([METHODS](METHODS.md#reference-free-evidence-descriptive)). They add metrics and one table, change no score, rank, recommendation or run, and are read by no scorer. Until the hidden-reference test has shown that any of them tracks accuracy, each stays a description.
* **2026-12-29 — per-bin biological check of predicted plasmids — requested by UbEffiong in the working session of that date, to be frozen again after the next release; the maintainer confirms or corrects this line on merge.** `python/bin_scorecard.py` and `python/bin_scorecard_validation.py`, their tables, rules and tests, and the opt-in `--mob-extended` columns of `annotate_reference.py`: descriptive and uncalibrated, read by no scorer, ranking or recommender, so no score or rank can move. It also corrects a loose gene-name match in the protein category. The same exception covers six additions of the same day, each requested by UbEffiong in that session: `python/bin_scorecard_calibrate.py` (a threshold sweep that proposes and never applies), `python/replicon_cooccurrence.py` with `config/replicon_cooccurrence.tsv`, `python/maintenance_hmm.py` with `config/maintenance_families.tsv`, long-read depth, per-bin k-mer collapse and excess, and the opt-in `--conjscan-plasmids` mode of `annotate_reference.py` with `import_conjscan.plasmid_features`.
* **2026-12-29 — the posterior-graph track (the second phase of the reference-free work) — approved by UbEffiong, to be frozen again after the next release.** A file contract for calibrated junction probabilities and abstention masks, a scorer with identifiability-stratified tables and abstention gates, and a reference sampler, all run as `plasbench analysis` commands. It changes no score, rank or existing output, and ranks no tool. See [the track](POSTERIOR_GRAPH.md).
