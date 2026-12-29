# Plan: evidence for a gold-standard plasmid benchmark

Status: adopted 28 December 2026. This is a plan, not a result. Nothing in it is validated, and "novel" means "not found in the searches made", not "proven absent".

## Principle

PlasBench is further ahead in software than in evidence (see [the research question](RESEARCH_QUESTION.md) and [the feature freeze](FEATURE_FREEZE.md)). What would make it a standard is that other groups must accept its result: the **truth is trusted**, the **statistics are honest at small n**, the **test data are blind**, and the **metrics predict what users need**. So the order is fixed:

1. The pending independent-truth cohort run, the cluster rerun and an external reproduction come first.
2. Packages that add a new number come after, and each adds a **new column or table beside, never inside, the registered scores**. `config/prereg.tsv` and its lock do not change. A change that could move a registered number follows the scoring-change rules in the feature freeze.
3. Every result from the two evaluation-study isolates stays labelled exploratory.

## Work packages

How each analysis below runs (in stage 6 through `plan-analyses`, or on request and why) is in [PLAN_WIRING.md](PLAN_WIRING.md); what the ones that stay commands need, with templates for their input tables, is in [MANUAL_ANALYSES.md](MANUAL_ANALYSES.md); the outbreak truth table is described in [OUTBREAK_LINKAGE.md](OUTBREAK_LINKAGE.md); each analysis's claim level is in [CLAIM_TIERS.md](CLAIM_TIERS.md).

| Id | Package | Needs | State |
|---|---|---|---|
| A1 | Metamorphic and determinism audit: reorder, reverse-complement, rename, subsample, thread and seed invariance, assembler swap | code | done for contig order, strand, names, threads and reruns (`metamorphic-audit`); read subsampling and assembler swap are supplied to `compare` |
| A2 | Truth under uncertainty: score against a set of plausible truths, identification interval, rank stability, confident-truth tiers | code | `truth-region` (interval and pairwise stability over the variants `rank_sensitivity.py` already scores) and `truth-uncertainty` (confident core, inside and outside, and every reading of the contested replicons from the truth ledger) done; repeat-copy placement as a reading and the truth-incompleteness estimate are not built; the scorer itself still does not read the ledger |
| A3 | Difficulty-aware inference: item-response ranking posteriors, plasmid-lineage resampling, feature-based difficulty model, calibration test | code | `irt-rank` (rank posteriors, isolate difficulty, simulated calibration), `plasmid-lineage` (lineage clusters the resampling can read), `difficulty-model` (a leave-one-sample-out difficulty model, advisory only when its AUC is at least 0.65), `irt-calibration` (interval coverage at 5, 10 and 20 clusters against the cluster bootstrap) and `adaptive-design` (candidate isolates ranked by predicted gap on the uncertain pairs) and `cluster-sensitivity` (the same intervals under study and under lineage clusters) done; the lineage clusters enter the registered resampling only as an opt-in (`--cluster-file` / `CLUSTER_FILE`), never by default, until the registration decides the unit |
| A4 | Calibration and abstention endpoints | code | done (`selective-prediction`: log score, risk-coverage, coverage at 95% and 99% precision; Brier and ECE already shipped) |
| A5 | Evidence housekeeping: located study recorded, external sources listed | docs | done in this change |
| A6 | Truth evidence ledger: three separate truth questions per replicon, ambiguity flags, reviewer history | code | done (`truth-ledger`: tiers, alternatives, kappa; `ledger-readings` re-scores every tool through the unchanged scorer under each reading of the contested replicons); the registered scorer itself does not read the ledger, and no real ledger has been filled in |
| A7 | Claim tiers and a generated claims ledger | code | ledger done ([CLAIMS_LEDGER.md](CLAIMS_LEDGER.md)); a claim tier and evidence per analysis done ([CLAIM_TIERS.md](CLAIM_TIERS.md), `claim-tiers`); the tiers are not yet attached to individual numbers in the report |
| A8 | Graph oracle ceiling, consensus analysis row, trivial baseline | code | done (`trivial-baseline`; the oracle ceiling is in `graph-eval`; consensus rows exist in `tool-complementarity`; `baseline-skill` gives each tool's skill over the best baseline on each sample) |
| B1 | Epidemiological fidelity: distance preservation, class agreement, AMR placement | code | distance preservation and nearest-neighbour agreement (`epi-fidelity`) and replicon and mobility class agreement (`class-agreement`) done; outbreak linkage (`outbreak-linkage`) built and waiting for a dated outbreak set with known links; AMR placement is in `amr-placement` |
| B2 | Digital twins: simulated against real gap per tool | code | comparator done (`arm-gap`); twin builder done (`digital-twin`: the isolate's own reference and truth, measured depth, read length and plasmid copy numbers; reads need InSilicoSeq); it has not been run on real isolates |
| B3 | Boundary classes: phage-plasmid, chromid, ICE, cointegrate, REVIEW | code | done (`boundary-classes` lists them; `boundary-stratum` scores each class and the whole boundary stratum beside the headline); no real ledger has been filled in, so there is nothing to score yet |
| B4 | Metric axioms as executable property tests | code, theory | done for NMI, VI, ARI; [findings](METRIC_AXIOMS.md); the optimal-transport distance (`plasmid-transport`) built as an experimental prototype: exact minimum-cost flow, a metric on the raw cost (triangle inequality checked on random instances), never used for a ranking |
| B5 | Cost axis: dollars, carbon, laptop mode | code | done (`cost-estimate`, with assumed rates; per-run temporary disk and I/O not measured) |
| B6 | Defect injection: merged, split, chimeric, dropped, contaminant contigs | code | done (`defect-injection`: contained or collateral; tool warnings and correctness of the damaged call not assessed) |
| B7 | New hypotheses H8 to H10 and stress knobs (shared IS, mixed strain, copy number above 100x) | code | `mixed_strain` and copy numbers above 100x done in `simulate-stress` (the chromosome depth is lowered so no plasmid passes `--max-plasmid-depth`, keeping the ratio asked for); hypotheses H8 to H10 are in `config/research_hypotheses.tsv` as `proposed` (variant `hypothesis_tests`, judged by `hypothesis-tests`); the owner must confirm their wording and thresholds before registration, and the registration bundle has to be regenerated |
| B8 | Graph-native evaluation (experimental) | code | done (`graph-eval`, experimental; segment truth must be supplied, no variation-graph evaluation) |
| B9 | Chimera class, rotation-invariant circular scoring, payload-weighted sensitivity column, correctness ladder, ARI and VI | code | done (`ladder`: levels, chimera and split classes, rotation-invariant exactness, payload sensitivity range; ARI and VI already ship in the bin scores; k-mer based, not alignment, and read as circles) |
| B10 | Failure attribution as inferred root-cause tags | code | done (`failure-causes`: five tags from the multiplicity table; graph-tip, database-bias and depth causes not tagged) |
| B11 | Reference-database ablation | code, tool support | comparator done (`arm-gap`); per-tool database switching is not built |
| B12 | Practical-equivalence ties, macro and micro views, selector regret | code | ties and macro-versus-micro done (`rank-equivalence`); selector regret with leave-one-study-out ships in `evaluate_recommender.py` and leave-taxon-out ships as `leave-taxon-out` (genus, then phylum; the holdout is evaluated once) |
| C1 | Hold-out governance: steward, access log, exposure audit, freeze-before-sequencing | owner decisions | procedure written ([HOLDOUT_OPERATION.md](HOLDOUT_OPERATION.md)) and access log built (`holdout`); the steward and first hold-out set are not named |
| C2 | Blind scoring with a canary isolate and an adaptive-overfitting guard | code | done (`holdout`, `blind-release`: frozen version, submission cap, aggregate-only release, canary check); the private re-test on a fresh slice stays a procedure; no hold-out is operating |
| C3 | Time-split and generalisation curve | code | generalisation curve done (`generalisation-curve`); deposition-date split done (`deposition-split`, against each tool's database release date or one common cutoff; it dates the genome, not each plasmid) |
| C4 | Blinded multi-reviewer truth audit | code, people | packet generator and kappa analysis done (`holdout audit-packet`, `truth-ledger`); the reviews themselves need people |
| D1 | Reference-material design and validator | docs, laboratory partner | design and validator written (`validate-reference-materials`, from the schema, not from a real submission); needs a laboratory partner |
| D2 | Tool cards, attestations, data version, Omnibenchmark export | code | attestation, tool cards and `data_version` done; a plain interchange export done (`export-definition`), not validated against Omnibenchmark or OpenEBench |
| D3 | Smoke test for tool authors, reproduction check, citation block, retirement policy | code, docs | done (`reproduce-check`, `smoke`, `cite`; neutrality statement and retirement policy in `GOVERNANCE.md`); the right-of-reply round (`right-of-reply`: hash-chained reply log, per-tool packets, deadline, a publication check) is built but still proposed policy, not adopted |
| E | Multi-sample panel | after the first blind round | design written ([MULTI_SAMPLE_DESIGN.md](MULTI_SAMPLE_DESIGN.md)); not built |

## Hypotheses proposed after the plan (not registered)

These are now rows of `config/research_hypotheses.tsv` with status `proposed` (variant `hypothesis_tests`), judged by `plasbench analysis hypothesis-tests`. They are exploratory until the owner confirms their wording and thresholds and they are registered; adding them changed the registration bundle, which has to be regenerated before registration.

- **H8.** Tools merge plasmids that share an identical insertion sequence or transposon more often than plasmids that do not (needs the `inserted_repeats` knob to place one element in different plasmids only).
- **H9.** Learned classifiers generalise worse to taxa far from their training data (needs the training set declared on the tool card; `generalisation-curve` is the first look).
- **H10.** Mixed-strain samples (two strains of one species with different plasmid sets) degrade binners more than classifiers (the `mixed_strain` knob of `simulate_stress.py` is built).

## Not done, on purpose

- No composite score. Use rank posteriors and ties.
- No leaderboard before A3 and a blind round exist.
- No claim of "gold standard" before one blind round has run.
- The registered cohorts (`proposed-independent-v1`, `negative-controls-v1`) are not touched.
- Archaeal plasmids, giant-virus episomes and engineered vectors are declared out of scope until a real sequence set exists.

## Limits

This plan comes from reading the repository, five written reviews of the plan, and a small set of public sources. The numbers quoted in the reviews for tools such as plsMD, PlasChain and PlasMAAG were not verified and are not repeated here.
