# External review: what is fixed and what is open

The review of 1 December 2026 examined commit `9b294f2` (AI-assisted, not peer review). This page tracks its findings.
**Done** means implemented with a test. **Partly** means code or a document exists but the review's success measure is not
met. **Open** needs work or people that code cannot replace.

## P0: before any scientific claim

| Item | Status | What exists | What is still needed | Who |
|---|---|---|---|---|
| P0.1 Score multi-mapping bases; report bounds | Done | `repeat_resolution.py`; `*_resolved_lower`, `_upper`, `_strict` columns; simulated truth; [decision of 4 December 2026](decisions/2026-12-04-repeat-scoring.md): the headline is unchanged | | |
| P0.2 Unscored sequence must affect the headline or require strict agreement | Done (strict agreement) | A leader also has to be separated by the paired test under strict scoring | | |
| P0.3 Validate headline metrics on simulated truth | Done | `test_simulated_truth.py`; published table `validation/simulated_truth.tsv` | Add inversions and depth variation | Maintainer |
| P0.4 Per-organism configuration; database records | Done | RFPlasmid model per organism; MOB-suite record and date corrected; consistency test; developer relationships declared | Tool authors' review | Tool authors |
| P0.5 Re-freeze and register externally | Partly | [Registration plan](REGISTRATION_PLAN.md), cohort verification lock, bundle with no blocker | The trial run (run 1 on 28 December 2026, not clean: [record](registration/trial-run-1-2026-12-28.md); runs 2 and 3 on 28 to 30 December, one failed tool run of 24: [record](registration/trial-run-2-2026-12-29.md); a clean run is still needed; [OSF wording](registration/osf-trial-paragraph.md)), then the deposit on OSF and Zenodo | Owner |
| P0.6 Real-run records, pins, locks; pass the gate | Partly | `plasbench benchmark gate` passes without a waiver (plasmidSPAdes is a smoke test only); the five registered tools and the geNomad database are locked | Review and commit the 4 December records; run the real-tool checks inside the locks | Owner |
| P0.7 Independent-truth cohort with 5 or more tools and negative controls | Partly | [Run instructions](COHORT_RUN.md), panels, 140 isolates and 136 negative controls | The run itself, after registration; an external evaluation of about 2,000 isolates is separate and has not started (its cohort sheet is prepared) | Whoever runs it |
| P0.8 Archive and one-command rebuild | Partly | `archive-run create`, `verify`, `rebuild`; [instructions for an outside rebuild](OUTSIDE_REBUILD.md) | A real archive with a DOI, rebuilt by an outsider | Owner, outsider |
| P0.9 Correct documentation contradictions | Done | Three conflicts fixed; `test_review_documentation.py` | | |

## P1 to P3

| Item | Status | What exists | Still needed |
|---|---|---|---|
| External pilot | Open | `EXTERNAL_PILOT.md` | 3 to 5 participants |
| Quick start and result summary | Partly | `QUICKSTART.md`; `benchmark.evidence_status.md` | A new user's timing |
| Curated AMR truth | Open | `AMR_CURATION.md` | Two curators |
| Safeguard ablation | Done (code) | `benchmark.safeguard_ablation.tsv`, hypothesis outcomes | Real data |
| Depth, assembler, copy-number strata | Partly | Depth ladder, assembler sensitivity and copy-number tables existed already | Pre-specified stratified analysis on real data |
| Co-maintainer and domain curator | Open | Rule in `GOVERNANCE.md` | People |
| Split large files; lint, types, coverage | Partly | Lint for undefined names and syntax errors; debt listed in `ARCHITECTURE.md` | File splitting, type checks, coverage. Deferred by the feature freeze |
| Tier settings | Done | `SETTINGS.md` (generated) | |
| Scorers as a library with schemas | Partly | `validate-outputs` checks result tables | A packaged library and published schemas |
| Slurm and Apptainer proof | Open | Script generation | A cluster run with recovery |
| Slimmer report | Open | | |
| Results site, community submissions, long-read and metagenomic results, cloud | Open (deferred) | | After the core result |

## Other review findings

| Finding | Status |
|---|---|
| Chromosome bases merged across chromosome sequences (found while fixing) | Done |
| Repeat diagnostics removed multi-mappers (found while fixing) | Done |
| MOB-suite database dated three years early (found while fixing) | Done; re-screen earlier results |
| Weak output validation | Done (`validate_outputs.py`) |
| No run or scoring version | Done (`run_id`, `scoring_version`) |
| Releases published without tests | Done (workflow runs the suite) |
| Unpinned actions; unchecked databases | Done for workflow actions touched and four databases; PLSDB stays unpinned |
| Optional analyses ending in tracebacks | Done for the two seen |
| Host-dependent tests; release-archive test failure | Done |
| User manifests run silently | Done: command and checksum printed (no sandbox) |
| Dependency and container scanning | Open |
| Native Windows, macOS, cloud, web | Open, unsupported |
| Monitoring and alerting | Open |

## Readiness gates

| Gate | Review | Now | Why |
|---|---|---|---|
| 1 Functional | Partly | Partly | No current-version real run |
| 2 Scientific validation | Failed | Partly | Blind spots measured, charged and validated on simulated truth; metric code checked on published predictions. No independent review of the fixes |
| 3 Quality assurance | Partly | Partly | More tests; no real-tool or scale evidence |
| 4 Reproducibility | Failed | Failed | No real archived and outside-rebuilt result |
| 5 Installation | Partly | Partly | No clean-machine or outside install |
| 6 Reliability | Failed / partly | Partly | Silent scoring cases now reported; no long-run evidence |
| 7 Scalability | Failed | Failed | No new scale evidence |
| 8 Documentation | Partly | Partly | Short path added; untested by users |
| 9 Release | Partly | Partly | Gate and tests wired in; gate blocked until records exist |
| 10 Operational | Failed | Failed | Runbooks written; one maintainer |

The maturity level stays **Level 4, Alpha**: no gate that depends on external evidence has changed.


## Framework review of 1 December 2026 (benchmarking, standards and evolution)

A second AI-assisted review, sections 19 and 20 of its brief, measured the framework as a benchmark and as software. Its 25 recommendations are below. The same assistant
wrote the earlier fixes, so this is not independent of them. **Done** means implemented with a test; CI has the last word on the test suite, which was not run
as a whole after these changes.

| # | Recommendation | Status | What exists | What is still needed |
|---|---|---|---|---|
| 1 | Platon download test fails against the pin | Done | The test gives its stand-in a digest and now also proves the shipped pin refuses another archive | CI to confirm on three Python versions |
| 2 | Docker test times out in CI | Done | Runs on one Python version; one retry only for a diagnosed engine timeout; the retry rule is tested without Docker | CI to confirm |
| 3 | Register the protocol | Partly | `registration_bundle.py`: reproducible zip and a list of blockers | The owner's decisions (hypotheses, developer relationships), a verification lock per cohort, the public deposit |
| 4 | Real-run records, gate | Open | Gate and pins as before | Run the workflow, read each record, commit it |
| 5 | Independent-truth result | Open | Cohorts and tools exist | Compute; an outside evaluation is separate |
| 6 | Archive with DOI, outsider rebuild | Open | `archive-run create, verify, rebuild` | A real archive and an outsider |
| 7 | Developer relationships, author review | Partly | Shown on the decision page; a registration blocker | Someone declares them; authors review |
| 8 | Recovery by size in the headline view | Done | Decision page, from the existing bands (under 10 kb, 10 to 50 kb, over 50 kb) | The review asked for under 20 kb; the bands are registered, not changed |
| 9 | Strict versus permissive endpoint | Open | Strict value beside every score; leader needs strict agreement | A cohort result, then a registered rule |
| 10 | PlasEval equivalence | Open | Own implementation | Permission to run the original |
| 11 | Truth quality fields | Done | Base QV, long-read depth, who validated it; the review was wrong that circularity evidence, read support, structural integrity and independent validation were missing (they were recorded per isolate) | Per-replicon circularity evidence is not recorded |
| 12 | Lock secondary environments | Partly | Locks for MOB-suite, geNomad and gplas2 (linux-64) | The other optional tools |  |
| 13 | Filter sweeps for the binning headline | Done | `headline:<setting>` rows | Real data |
| 14 | Decision page | Done | `benchmark.decision.md/.tsv` | A new user's timing |
| 15 | Pilot | Open | `EXTERNAL_PILOT.md` | 3 to 5 people |
| 16 | Static checks, silent handlers | Partly | A type check of 12 scoring and ranking modules; lint also gates repeated keys and redefinitions; the 40 silent handlers were each read (none in a deciding module; ratchet test) | Unused imports (88) and variables (26) are not gated; most code is untyped |
| 17 | Second maintainer | Open | Code of conduct, `codemeta.json` | A person |
| 18 | Annotation cost | Open | Annotations are cached by reference checksum | The timing experiment before any annotator is made opt-in |
| 19 | Composite out of the default view | Partly | The five-dimension composite is opt-in | The report's grade card and 18-metric scorecard are still shown; an owner decision |
| 20 | Table contracts | Done | Five tables; append only for code, by name for older runs | Golden values from a real run |
| 21 | Pareto and performance profile | Done | Pareto column and profile table in the decision summary | No plots |
| 22 | Bill of materials, attestations | Done | `make_sbom.py`; release attests the archive and the bill | Not yet exercised by a release; no vulnerability scan |
| 23 | Split large functions, package scorers | Open | Debt listed in `ARCHITECTURE.md` | After the first result, as the review says |
| 24 | Robustness ladders on real data | Open | Depth and read-quality ladders | Compute |
| 25 | Community submissions | Open | Submission contract | Items 5, 6 and 17 |

Also done: hardware in the run manifest; per-script timing of stage 6; scorer property tests on 250 random isolates; a 500-isolate scale guard; a duplicated key and two
redefinitions fixed; release candidates and a withdrawal procedure in `RELEASING.md`. Corrections to that review: CPU seconds per tool were already recorded
(`tool_run_resources.tsv`); disk use is not.


### Follow-up on the performance, capabilities and reporting section (2 December 2026)

| Item | Status | What exists | What is still needed |
|---|---|---|---|
| Five reporting figures (paired differences, trade-off, size and species grid, outcome bars, evidence profile) | Done | `fig-decision` section, `report_fig_decision.py`; each drawing repeats its numbers; a missing input is said, never drawn as zero | Looking at it on a real cohort |
| Tool complementarity | Done | `benchmark.tool_complementarity.tsv` and `benchmark.complementarity_summary.tsv`: who recovered each plasmid, who alone, pair overlaps, and the bounds (best tool, union, best tool per isolate) with a verdict | A real run with several tools; any combination still needs a development panel and held-out isolates |
| Metric registry as the single list | Done for the endpoints | `config/task_endpoints.tsv` is read by `headline_design.py` (task endpoint and label), checked against `config/metrics.tsv` and the output validator | Other scorer constants (column lists in the validator) are still written in code |
| Dataset card per released panel | Done | `docs/panel_cards/<panel>-<release>.md`, generated, checked current; locked release folders untouched | |
| Disk high-water mark | Done | `results/disk_usage.tsv` at the start and end of every stage; `RECORD_DISK_USAGE=0` turns it off | It is a lower bound: the peak inside a stage is not seen |
| Leaderboard split | Done | `benchmark.leaderboard.core.tsv` and `...detail.<group>.tsv` written by name from `config/leaderboard_groups.tsv`; the full leaderboard is unchanged | Readers of the old table are not forced to move |
| Run profiles under 20 settings | Checked | Fast sets 9 settings and thorough 5; each has a measured or "not measured" basis in `config/run_profiles.tsv` | Most "not measured" bases need a real run |
| Duplicated readers | Checked, guarded | No reader of 8 or more lines is copied; the remaining identical copies are 2 to 6 line wrappers (13 groups, ratchet test) | Folding the wrappers into the shared readers |
| Radar charts out of ranking contexts | Already so, now tested | The fingerprint figure sits in Figures, not in Overview or the ranking, and says it ranks nothing | |
| Supplementary metrics folded | Done | The leaderboard table fold shows the headline columns and keeps nine supplementary metrics behind one switch (all shown without scripts and in print) | |
| Reproducibility benchmarking | Exists | `plasbench analysis compare-runs` compares repeated runs | Repeated real runs |
| HyAsP registration | Not done, on purpose | Adapter in `tools.d/available/hyasp` | A real run first, as the review says |
| Proven cluster run, robustness ladders on real data | Open | Scripts, ladders and generators exist | Cluster time and real isolates |
| Community submissions | Later | Submission contract | Outside users and a second maintainer |

### Follow-up on the design and metrics tab (2 December 2026)

| Item | Status | What exists | What is still needed |
|---|---|---|---|
| Configuration ID beside each tool in the leaderboard | Done | `configuration_id` column (core table), the markdown leaderboard prints `tool [id]`, the report's table fold shows it; one id per configuration, `mixed (n)` when isolates differ | |
| Per-plasmid results with isolate-clustered intervals | Done | The size and species grid's numbers carry a 95 percent interval that resamples whole isolates (from 5 isolates, seeded) | The drawing itself shows shares only |
| Fourth reference field: circularity per replicon | Done | `circularity_by_replicon` and `circularity_recorded` in truth provenance, from `truth_circularity.tsv` or the curated `truth_circular.tsv` | Curated per-plasmid files for real cohorts |
| Metric audit | Evidence recorded; not reviewed | `repository_evidence` per metric (what the tests cover for each checklist item, and what they do not), `docs/METRIC_REVIEW_BRIEF.md` for a reviewer | An independent reviewer; every status is still `review_pending` |
| VI and ARI out of the core view | Done | Neither is in the core leaderboard table; VI sits behind the supplementary switch in the table fold and in the binning detail table | |
| Identity, mismatch and indel only for reassembly | Done | The accuracy section says "not applicable" for tools that select contigs, and the comparison grid is fed only by sequence-writing tools | |
| Letter grade and weighted scorecard out of the default report | Done | `REPORT_COMPOSITES=1` shows them; by default the summary shows the four components side by side | Owner may prefer the old default |
| Score columns | Done | `benchmark.scores.core.tsv` and `...detail.<group>.tsv` from `config/scores_groups.tsv`; `scores.tsv` unchanged | |
| Small plasmids under 20 kb | Done in the decision figures | Size classes under 10 kb, 10 to 20 kb, 20 to 50 kb and over 50 kb, so "small" is the first two | The registered stratified table keeps its three bands |
| 20 independent clusters per reported stratum | Done for reference groups | `reference_group_statement` claims in the evidence status, beside the species rule | Other strata a person adds |
| Peak disk per tool | Partly | The decision summary gives the disk each tool KEEPS per isolate; stages record the disk held at their boundaries | The peak while a tool runs is not measured |
| Copy-number-aware recall | Done (code) | `copy_number_recall.py` writes `benchmark.copy_number_recall.tsv`: recall weighted by each truth plasmid's copy number (depth over the chromosome median), beside the plain recall over the same plasmids, with the known share | Real runs with long-read depth tables; a decision on whether the headline reports it (it is descriptive and changes no rank) |
| Still open (needs data or people) | Open | | Hypotheses, author review, wall-time and leakage defaults (owner), real cohort runs, PlasEval rerun, outsider rebuild |

### Decisions and checks of 2 December 2026

| Item | Result |
|---|---|
| Original PlasEval rerun (criterion validity) | Done. The original program (github.com/acme92/PlasEval, commit 8238356, its pinned requirements, networkx 3.3, pandas 3.1) was run on the 53 E. coli isolates and four tools of the PlasEval paper's own published bins (212 isolate-tool pairs). It finished 211; one pair timed out at 120 s and has no original value. Over the 211, PlasBench's normalised dissimilarity and the original's differ by at most 0.0030 (median 0.0000, one pair above 0.001, none above 0.01), correlation 0.9999993. This is one dataset and one scorer family; it supports the dissimilarity implementation, not the other metrics |
| Wall-time budget | Owner decision: default 172800 s (two days) per tool per isolate, empty value means no limit (`config/prereg_decisions.tsv`). The lock must be refreshed |
| Database-leakage screen | Owner decision: `EXCLUDE_DATABASE_OVERLAP` is on by default; only a pair marked `possible_overlap` is dropped, an `unknown` pair (no database date filled in) is kept and flagged. The dates in `config/tool_database_releases.tsv` still need to be filled for each installed database, or the screen judges nothing |
| Hypotheses H1 to H7 | Draft registration text in `HYPOTHESES_REGISTRATION_DRAFT.md`; still `proposed` until the owner confirms the wording and the date |
| Real cohort runs | Preparation only; the owner runs them on suitable hardware |
| Hypotheses H1 to H7 | Confirmed by the owner on 2 December 2026 (wording, thresholds, claim boundary); `registration_status` is `confirmed`, not `registered` | Date and registry link |
| Proposed cohort | `cohorts/proposed-independent-v1.tsv`: 140 isolates, 82 studies, three species with 20 or more studies each, truth long-read-only and unpolished; `docs/PROPOSED_INDEPENDENT_COHORT.md`. Of its 96 unclassified isolation sources, a BioSample lookup classified 53 and left 43 | Owner confirmation, then the run |
| Database release dates | Not filled: the blank rows are for tools that are not installed or whose database depends on the version a user installs, and a guessed date would skew the screen | Fill each date after installing that tool and its database |


### Audit of unwired, siloed and duplicate code (2 December 2026)

| Item | Status | What exists | What is still needed |
|---|---|---|---|
| Species normalisation (ten copies, three rules) | Done | `plasbench_common.species_name`; cohort builders keep their bracket handling (`brackets=False`) so a rebuilt panel selects the same rows | Owner: whether the cohort builders should also strip brackets (would change which isolates a rebuild picks) |
| Size bands (figure facets put 50,000 bp in 10-50kb, the registered table in >50kb) | Done | `plasbench_common.size_band`, `SIZE_BAND_EDGES`, `FINE_SIZE_BAND_EDGES`; the decision figures derive their four classes from them | |
| The 20-cluster rule written as a literal in five places | Done | `resampling.MIN_SPECIES_CLUSTERS`, checked equal to `config/prereg.tsv` by `test_shared_definitions.py` | |
| Comment-skipping TSV readers (more than 30 copies, two comment rules) | Partly | `read_tsv_rows`, `tsv_reader`; 30 modules converted; ratchet at 50 remaining readers | The remaining 50 return tuples, read `.gz`, or wrap other logic |
| Numeric and hash helpers copied between modules | Partly | `number`, `finite_number`, `non_nan_number`, `sha256`, `fmt_cell`, `append_tsv_rows`, `linear_quantile`, `wilson_interval`; ratchet on copied helper bodies (15 left) | `build_html_report.number` (blank is 0.0, MA-017) is a different rule with 77 call sites |
| Unused imports and variables not gated | Partly | `test_lint_ratchet.py` keeps both counts from growing (89, 25) | Removing them |
| Tests never run; outputs no registry lists | Done | `test_demo_golden.py`, `test_report_fig_profile.py`, `test_manifest_contract.py` registered; five stage-6 outputs registered; `test_registration_complete.py` guards both, and that every module is reached | |
| Unwired python modules | None found | Every module of `python/` is imported or run by a stage, the CLI, an adapter or another module (the maintainer scripts are listed in `test_script_wiring.py`) | |
| MA-016, MA-025, MA-048, MA-049 of the November audit register | Done | `test_audit_gap_fixes.py` fails on the earlier code | |
| MA-027 (CPRR threshold sweep ranks binners and reassemblers together) | Open | | Changing the sweep's grouping adds a task column to a registered table: owner decision |
| MA-017, MA-018, MA-026, MA-028 and the web window items (MA-041, MA-042, MA-044, MA-051, MA-052) | Open, not re-verified | | Each needs reading against current code; the window items are handled under `SECURITY.md` |

## Independent review of 20 December 2026

A read-only review of the whole repository. Six of its twelve findings are fixed (#316). Six are open (R-01 to R-04, R-10, R-12): they need a process decision, real data or a separate refactor. Verdict: ready for exploratory and descriptive use; not ready for inferential comparisons or publication-level claims. Findings and status: [reviews/INDEPENDENT_REVIEW_2026-12-20.md](reviews/INDEPENDENT_REVIEW_2026-12-20.md).
