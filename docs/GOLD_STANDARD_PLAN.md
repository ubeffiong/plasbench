# Plan: evidence for a gold-standard plasmid benchmark

Status: adopted 28 December 2026. This is a plan, not a result. Nothing in it is validated, and "novel" means "not found in the searches made", not "proven absent".

## Principle

PlasBench is further ahead in software than in evidence (see [the research question](RESEARCH_QUESTION.md) and [the feature freeze](FEATURE_FREEZE.md)). What would make it a standard is that other groups must accept its result: the **truth is trusted**, the **statistics are honest at small n**, the **test data are blind**, and the **metrics predict what users need**. So the order is fixed:

1. The pending independent-truth cohort run, the cluster rerun and an external reproduction come first.
2. Packages that add a new number come after, and each adds a **new column or table beside, never inside, the registered scores**. `config/prereg.tsv` and its lock do not change. A change that could move a registered number follows the scoring-change rules in the feature freeze.
3. Every result from the two evaluation-study isolates stays labelled exploratory.

## Work packages

| Id | Package | Needs | State |
|---|---|---|---|
| A1 | Metamorphic and determinism audit: reorder, reverse-complement, rename, subsample, thread and seed invariance, assembler swap | code | done for contig order, strand, names, threads and reruns (`metamorphic-audit`); read subsampling and assembler swap are supplied to `compare` |
| A2 | Truth under uncertainty: score against a set of plausible truths, identification interval, rank stability, confident-truth tiers | code | first part done (`truth-region`: interval and pairwise stability over the variants `rank_sensitivity.py` already scores); new plausible truths (REVIEW replicons, repeat placement), confident tiers and the incompleteness estimate not built |
| A3 | Difficulty-aware inference: item-response ranking posteriors, plasmid-lineage resampling, feature-based difficulty model, calibration test | code | first part done (`irt-rank`: rank posteriors, isolate difficulty, simulated calibration); lineage resampling, the feature-based difficulty model and adaptive isolate choice not built |
| A4 | Calibration and abstention endpoints | code | done (`selective-prediction`: log score, risk-coverage, coverage at 95% and 99% precision; Brier and ECE already shipped) |
| A5 | Evidence housekeeping: located study recorded, external sources listed | docs | done in this change |
| A6 | Truth evidence ledger: three separate truth questions per replicon, ambiguity flags, reviewer history | code | done (`truth-ledger`: tiers, alternatives, kappa); no real ledger has been filled in and the scorer does not yet read the alternatives |
| A7 | Claim tiers and a generated claims ledger | code | ledger done ([CLAIMS_LEDGER.md](CLAIMS_LEDGER.md), `config/claims_ledger.tsv`, `python/claims_ledger.py`); the four claim tiers are not yet attached to individual reported numbers |
| A8 | Graph oracle ceiling, consensus analysis row, trivial baseline | code | trivial baselines done (`trivial-baseline`); consensus rows exist in `tool-complementarity`; graph oracle not built |
| B1 | Epidemiological fidelity: distance preservation, class agreement, AMR placement | code | planned |
| B2 | Digital twins: simulated against real gap per tool | code | comparator done (`arm-gap`); twin read generation reuses the existing simulators and has not been run on real isolates |
| B3 | Boundary classes: phage-plasmid, chromid, ICE, cointegrate, REVIEW | code | list done (`boundary-classes`); a separate scored boundary stratum is not built |
| B4 | Metric axioms as executable property tests | code, theory | done for NMI, VI, ARI; [findings](METRIC_AXIOMS.md); optimal transport not built |
| B5 | Cost axis: dollars, carbon, laptop mode | code | planned |
| B6 | Defect injection: merged, split, chimeric, dropped, contaminant contigs | code | done (`defect-injection`: contained or collateral; tool warnings and correctness of the damaged call not assessed) |
| B7 | New hypotheses H8 to H10 and stress knobs (shared IS, mixed strain, copy number above 100x) | code | planned |
| B8 | Graph-native evaluation (experimental) | code | planned |
| B9 | Chimera class, rotation-invariant circular scoring, payload-weighted sensitivity column, correctness ladder, ARI and VI | code | planned |
| B10 | Failure attribution as inferred root-cause tags | code | planned |
| B11 | Reference-database ablation | code, tool support | comparator done (`arm-gap`); per-tool database switching is not built |
| B12 | Practical-equivalence ties, macro and micro views, selector regret | code | ties and macro-versus-micro done (`rank-equivalence`); selector regret not built |
| C1 | Hold-out governance: steward, access log, exposure audit, freeze-before-sequencing | owner decisions | planned |
| C2 | Blind scoring with a canary isolate and an adaptive-overfitting guard | code | planned |
| C3 | Time-split and generalisation curve | code | generalisation curve done (`generalisation-curve`); the deposition-date split is not built |
| C4 | Blinded multi-reviewer truth audit | code, people | planned |
| D1 | Reference-material design and validator | docs, laboratory partner | planned |
| D2 | Tool cards, attestations, data version, Omnibenchmark export | code | attestation done (`attest`); tool cards, data version and the export not built |
| D3 | Smoke test for tool authors, reproduction check, citation block, retirement policy | code, docs | planned |
| D2 | Tool cards, attestations, data version, Omnibenchmark export | code | attestation done (`attest`); tool cards, data version and the export not built |
| D3 | Smoke test for tool authors, reproduction check, citation block, retirement policy | code, docs | reproduction check done (`reproduce-check`); smoke test, citation block and retirement policy not built |
| E | Multi-sample panel | after the first blind round | planned |

## Not done, on purpose

- No composite score. Use rank posteriors and ties.
- No leaderboard before A3 and a blind round exist.
- No claim of "gold standard" before one blind round has run.
- The registered cohorts (`proposed-independent-v1`, `negative-controls-v1`) are not touched.
- Archaeal plasmids, giant-virus episomes and engineered vectors are declared out of scope until a real sequence set exists.

## Limits

This plan comes from reading the repository, five written reviews of the plan, and a small set of public sources. The numbers quoted in the reviews for tools such as plsMD, PlasChain and PlasMAAG were not verified and are not repeated here.
