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
| PlasBench states whether the assembly graph is this assembly's graph (by sequence, not by name, since SPAdes names segments and contigs differently), places graph segments inside the contigs, and leaves a tool out of the agreement tables when its graph is not usable | `software_only` | [test/test_consensus_evidence.py](../test/test_consensus_evidence.py) | Checked on constructed assemblies, including a graph that shares names but not sequences, and by hand on one real SPAdes assembly (E. coli EcPF14: 97.9 % of segment bases placed; gplas2_mob's bin landed on the plasmid contig). Not run in a full benchmark. |
| PlasBench gives each plasmid contig a tier from independent evidence families, MOB-recon's replicon and relaxase, depth and AMR or IS loci, with the rule and reason on every row, and flags bins that look merged or fragmented | `software_only` | [test/test_consensus_tiers.py](../test/test_consensus_tiers.py) | Checked on constructed tables, one test per rule, and by hand on one real SPAdes isolate. The thresholds are judgment calls fixed in config/consensus_rules.tsv; no cohort has shown that tier 1 contigs are more often right than tier 2 or 3, so no tier is a finding yet. |
| PlasBench reports, for each pair of tools, whether they are right and wrong together (Yule's Q, Cohen's kappa) and how much plasmid sequence only one of them found, with an interval resampled over isolates | `software_only` | [test/test_consensus_evidence.py](../test/test_consensus_evidence.py) | Checked on constructed labels with known answers. It has not been run on a cohort, so no number from it is a finding yet. |
| Tools give the same answer when contig order, strand, names or threads change | `software_only` | [docs/METHODS.md](METHODS.md) | The audit is tested with stub tools; it has not been run on a real tool |
| For a prediction of an isolate without a reference, PlasBench states which of six claims the reads and the graph support, contradict or leave open, with the evidence families behind each state | `software_only` | [test/test_pefr_audit.py](../test/test_pefr_audit.py) | Checked on hand-built evidence whose answer is known and on the oracle graph's identifiability; no real isolate, no hidden-reference check; thresholds are the maintainer's and uncalibrated |
| The reference sampler's likelihood-equivalence entropy marks the pairings a graph and its depth cannot settle | `software_only` | [docs/POSTERIOR_GRAPH.md](POSTERIOR_GRAPH.md) | Shown on the same hand-built graph and one synthetic scale run; not shown on real assembly graphs; the sampler bounds its candidate walks and abstains everywhere when they are cut short |
| A tool's junction probabilities and abstentions can be scored for calibration and selective accuracy, stratified by whether the truth makes a switch repeat-ambiguous | `software_only` | [test/test_posterior_graph.py](../test/test_posterior_graph.py) | Checked on a hand-built graph whose answer is known by construction and on seeded random graphs; no real isolate, no cohort; truth walks must be supplied |
| Rank posteriors say how likely each tool is to be best | `software_only` | [docs/METHODS.md](METHODS.md) | Calibrated by simulation only; exploratory, never inferential |
| The scorers return the documented values on hand-built cases | `software_only` | [docs/METHODS.md](METHODS.md) | Many tests on fixtures and demo data; the full suite has not been run on the current main with conda |
| A blind hold-out set scores tools on truth no developer has seen | `untested` | [docs/EXTERNAL_BENCHMARK_PROTOCOL.md](EXTERNAL_BENCHMARK_PROTOCOL.md) | holdout_operational is no |
| The evidence families in config/tool_families.tsv separate tools that repeat each other's evidence from tools that do not, so that agreement counts independent support | `untested` | [config/tool_families.tsv](../config/tool_families.tsv) | The assignments come from each tool's documentation. No cohort has shown that tools in different families make more different mistakes than tools in one family; the diversity table is how that will be tested. |
| The audit's states are calibrated: a state of supported is right more often than not, and contradicted is wrong less often than not | `untested` | [config/pefr_rules.tsv](../config/pefr_rules.tsv) | No hidden-reference calibration, ablation on held-out cohorts or synthetic repeat panel has been run; the states are not probabilities |
| The abstention gate values (0.5, 0.5, 0.2) are calibrated | `untested` | [config/posterior_graph_gates.tsv](../config/posterior_graph_gates.tsv) | They are the maintainer's proposals and are marked experimental and non-gating until a synthetic insertion-sequence-swap panel and a holdout calibration have been run |
| Structural differences between a reconstruction and the truth are real | `untested` | [docs/METHODS.md](METHODS.md) | Alignment-derived calls are not validated against reads or graphs |
| A comparison between two tools is an inferential result | `not_supported` | [docs/decisions/2026-12-28-inferential-claims.md](decisions/2026-12-28-inferential-claims.md) | No result meets all seven conditions; the registered cohort has not been run |
| Mobile element and repeat measures are registered endpoints | `not_supported` | [docs/decisions/2026-12-28-inferential-claims.md](decisions/2026-12-28-inferential-claims.md) | They stay descriptive until reviewed and run on real assembler output |
| One plasmid tool is better than another | `not_supported` | [docs/RESEARCH_QUESTION.md](RESEARCH_QUESTION.md) | The research question states PlasBench does not yet hold a benchmark result that supports a comparison between tools |
| Results extend to archaeal plasmids, giant-virus episomes and engineered vectors | `out_of_scope` | [docs/GOLD_STANDARD_PLAN.md](GOLD_STANDARD_PLAN.md) | Declared out of scope until a real sequence set exists |

Counts: validated 0, provisional 2, software_only 10, untested 5, not_supported 3, out_of_scope 1.
