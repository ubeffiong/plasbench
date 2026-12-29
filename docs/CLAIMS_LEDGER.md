# Claims ledger

What PlasBench may be read as claiming, and how far the evidence goes. Written by `python/claims_ledger.py` from `config/claims_ledger.tsv`; do not edit by hand.

| Level | Meaning |
|---|---|
| `validated` | shown on real data and independently checked |
| `provisional` | shown on real data or hand-checked on few isolates; not independently confirmed |
| `software_only` | the code does what it says on fixtures and stubs; not shown on real tools |
| `untested` | built or planned, not run |
| `not_supported` | the repository states this claim is not supported |
| `out_of_scope` | declared not claimed |

| Claim | Level | Evidence | Note |
|---|---|---|---|
| The pipeline runs from reads to scores on real public isolates | `provisional` | [results_real_cohort1/README.md](../results_real_cohort1/README.md) | Ten public isolates; shows the pipeline works end to end, not that any tool is better |
| Repeat-aware outcomes for insertion sequences are right on real assemblies | `provisional` | [docs/MGE_HANDCHECK.md](MGE_HANDCHECK.md) | Hand-checked on two real runs; a person has not yet agreed in the tables |
| NMI, VI and ARI keep eight sensible properties of a binning metric | `software_only` | [docs/METRIC_AXIOMS.md](METRIC_AXIOMS.md) | Random-trial search with counterexamples; one property (rag bag) fails for all three |
| Tools give the same answer when contig order, strand, names or threads change | `software_only` | [docs/METHODS.md](METHODS.md) | The audit is tested with stub tools; it has not been run on a real tool |
| For a prediction of an isolate without a reference, PlasBench states which of six claims the reads and the graph support, contradict or leave open, with the evidence families behind each state | `software_only` | [test/test_pefr_audit.py](../test/test_pefr_audit.py) | Checked on hand-built evidence whose answer is known and on the oracle graph's identifiability; no real isolate, no hidden-reference check; thresholds are the maintainer's and uncalibrated |
| PlasBench computes GC-corrected depth and copy-number classes, per-junction likelihoods with sequence masks, cross-isolate recurrence and a five-explanation posterior with abstention for predictions of isolates without a reference | `software_only` | [test/test_pefr_stage2.py](../test/test_pefr_stage2.py) | Checked on hand-built depth, read pairs and sketches whose answer is known and on a seeded synthetic isolate; the values in the tables are not accuracy and no real isolate has been through the hidden-reference test; priors, emissions and thresholds are the maintainer's |
| The reference sampler's likelihood-equivalence entropy marks the pairings a graph and its depth cannot settle | `software_only` | [docs/POSTERIOR_GRAPH.md](POSTERIOR_GRAPH.md) | Shown on the same hand-built graph and one synthetic scale run; not shown on real assembly graphs; the sampler bounds its candidate walks and abstains everywhere when they are cut short |
| A tool's junction probabilities and abstentions can be scored for calibration and selective accuracy, stratified by whether the truth makes a switch repeat-ambiguous | `software_only` | [test/test_posterior_graph.py](../test/test_posterior_graph.py) | Checked on a hand-built graph whose answer is known by construction and on seeded random graphs; no real isolate, no cohort; truth walks must be supplied |
| Rank posteriors say how likely each tool is to be best | `software_only` | [docs/METHODS.md](METHODS.md) | Calibrated by simulation only; exploratory, never inferential |
| The scorers return the documented values on hand-built cases | `software_only` | [docs/METHODS.md](METHODS.md) | Many tests on fixtures and demo data; the full suite has not been run on the current main with conda |
| A blind hold-out set scores tools on truth no developer has seen | `untested` | [docs/EXTERNAL_BENCHMARK_PROTOCOL.md](EXTERNAL_BENCHMARK_PROTOCOL.md) | holdout_operational is no |
| The audit's states are calibrated: a state of supported is right more often than not, and contradicted is wrong less often than not | `untested` | [config/pefr_rules.tsv](../config/pefr_rules.tsv) | No hidden-reference calibration, ablation on held-out cohorts or synthetic repeat panel has been run; the states are not probabilities |
| On a graph whose repeat is shared by the chromosome and two plasmids, the posterior-graph track abstains at the repeat | `untested` | [docs/PEFR.md](PEFR.md) | The synthetic panel counts the isolates the audit calls structurally resolved while the repeat is shared; some are, so the default abstention is not enough on that graph; simulated by the maintainer, not a real isolate |
| The posterior's probabilities are calibrated: a prediction given probability p of an explanation has it about p of the time | `untested` | [docs/PEFR.md](PEFR.md) | On the maintainer's own synthetic panel the held-out gate was not passed (calibration error above the limit); no real cohort has been run and the real isolates available are too few; every probability is labelled uncalibrated |
| The abstention gate values (0.5, 0.5, 0.2) are calibrated | `untested` | [config/posterior_graph_gates.tsv](../config/posterior_graph_gates.tsv) | They are the maintainer's proposals and are marked experimental and non-gating until a synthetic insertion-sequence-swap panel and a holdout calibration have been run |
| Structural differences between a reconstruction and the truth are real | `untested` | [docs/METHODS.md](METHODS.md) | Alignment-derived calls are not validated against reads or graphs |
| A comparison between two tools is an inferential result | `not_supported` | [docs/decisions/2026-12-28-inferential-claims.md](decisions/2026-12-28-inferential-claims.md) | No result meets all seven conditions; the registered cohort has not been run |
| Mobile element and repeat measures are registered endpoints | `not_supported` | [docs/decisions/2026-12-28-inferential-claims.md](decisions/2026-12-28-inferential-claims.md) | They stay descriptive until reviewed and run on real assembler output |
| One plasmid tool is better than another | `not_supported` | [docs/RESEARCH_QUESTION.md](RESEARCH_QUESTION.md) | The research question states PlasBench does not yet hold a benchmark result that supports a comparison between tools |
| Results extend to archaeal plasmids, giant-virus episomes and engineered vectors | `out_of_scope` | [docs/GOLD_STANDARD_PLAN.md](GOLD_STANDARD_PLAN.md) | Declared out of scope until a real sequence set exists |

Counts: validated 0, provisional 2, software_only 8, untested 6, not_supported 3, out_of_scope 1.
