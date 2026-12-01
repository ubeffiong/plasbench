# External review: what is fixed and what is open

The review of 1 December 2026 examined commit `9b294f2` (AI-assisted, not peer review). This page tracks its findings.
**Done** means implemented with a test. **Partly** means code or a document exists but the review's success measure is not
met. **Open** needs work or people that code cannot replace.

## P0: before any scientific claim

| Item | Status | What exists | What is still needed | Who |
|---|---|---|---|---|
| P0.1 Score multi-mapping bases; report bounds | Done | `repeat_resolution.py`; `*_resolved_lower`, `_upper`, `_strict` columns; simulated truth | Decide whether a resolved value becomes the headline | Owner |
| P0.2 Unscored sequence must affect the headline or require strict agreement | Done (strict agreement) | Leaderboard `leader_confirmed_strict`; the claim `leader_separated` requires it; leaderboard note | The endpoint itself is unchanged by choice | Owner |
| P0.3 Validate headline metrics on simulated truth | Done | `test_simulated_truth.py`; published table `validation/simulated_truth.tsv` | Add inversions and depth variation | Maintainer |
| P0.4 Per-organism configuration; database records | Done | RFPlasmid model per organism; MOB-suite record and date corrected; consistency test; configuration provenance table | Tool authors' review; developer relationships declared | Owner, tool authors |
| P0.5 Re-freeze and register externally | Open | Steps and decisions in `PROTOCOL_REGISTRATION.md`; proposed hypotheses | Decisions, then public registration | Owner |
| P0.6 Real-run records, pins, locks; pass the gate | Partly | Four database checksums pinned; accuracy floors on real-tool checks; releases run the gate and the test suite | Real-run records (run the workflow, review, commit); locks for secondary environments. **The gate still blocks** | Owner |
| P0.7 Independent-truth cohort with 5 or more tools and negative controls | Open | Cohorts and batching exist | Compute; an external evaluation of about 2,000 isolates is separate and under way | Owner, evaluator |
| P0.8 Archive and one-command rebuild | Partly | `archive-run create`, `verify`, `rebuild` | A real archive with a DOI, rebuilt by an outsider | Owner, outsider |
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
