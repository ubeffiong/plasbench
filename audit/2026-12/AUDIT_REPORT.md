# PlasBench audit and remediation, December 2026

Branch `audit/comprehensive-2026-12`, from `main` at 7bcc209 (v0.6.3 plus 114 commits). It was merged into `main` on 16 December 2026 as pull request #288; no CI run was used (local runs only).
Findings are in [ISSUE_REGISTER.tsv](ISSUE_REGISTER.tsv), the checklist in [REMEDIATION_TRACKER.md](REMEDIATION_TRACKER.md). Security findings are
handled outside tracked files (`SECURITY.md`).

## A. Executive summary

68 findings were registered and all are fixed. Three were scientific rules (PB-002, PB-007, PB-049) that the owner decided during the audit;
they make this scoring version 3.0. The one remaining choice (PB-013) was decided on 20 December: no change.

The most serious defects were in what a user would read or reuse, not in the core base-level arithmetic:

* the summary table printed a literal `{tool}` in every report since v0.6.0 (PB-001);
* re-scoring could keep binning and complete-reconstruction values of an earlier run (PB-003);
* running a subset of isolates dropped other isolates' failed runs from the ranking (PB-004);
* resumed runs counted every isolate as not completed (PB-005);
* rank stability ignored failures and could name a different leader than the leaderboard (PB-006);
* several paths reused stale long-read results, truth, references or labels (PB-015, PB-029, PB-030, PB-041, PB-064).

**Release readiness: conditionally release-ready.** See section I.

## B. Architecture and integration

One pipeline, one command line, one window and one report over shared tab-separated tables.

| Layer | Where | Role |
|---|---|---|
| Command line | `plasbench/cli.py`, `plasbench/cmd_*.py` (155 command paths) | Validates, then calls the stage scripts and Python modules |
| Window | `plasbench/webui.py` | The same commands as jobs |
| Stages | `scripts/00`-`08`, `run_all.sh`, `lib.sh` | Setup, download, truth, assembly, tools, scoring, aggregation, long reads, operational reconstruction |
| Tools | `adapters/`, `tools.d/`, `python/user_tools.py` | Each tool's output to predicted FASTA and bins |
| Science | `python/` (scorers, statistics, recommender) | Per-isolate scores, aggregation, recommendation |
| Report | `python/build_html_report.py`, `python/report_*.py`, `assets/report/` | One offline HTML file |

Integration failures found were mostly at hand-offs: a status one side wrote and another did not know (`reused`), side files surviving a rerun,
files whose names a reader expected differently, and documented options the command line did not forward.

## C. Defect register

[ISSUE_REGISTER.tsv](ISSUE_REGISTER.tsv): priority, severity, location, finding, remediation, whether numbers change, evidence, status and test.

## D. Remediation summary

* **Numbers that can change on a re-run** are listed in [CHANGELOG.md](../../CHANGELOG.md) under Unreleased. No metric definition or ranking rule was changed except the three below.
* **Scoring version 3.0, approved by the owner** ([SCORING_CHANGES.md](../../docs/SCORING_CHANGES.md)):
  * PB-002: query coverage (0.20) is judged over all of a record's alignments to one reference sequence. With minimap2 on a constructed 10 kb plasmid rotated
    1900 bp, the old code recovers 8100 bp and the new code 10000.
  * PB-007: a failed run counts as 0 in recommendations (F1, recall, plasmid recall). Eligibility and coverage still count scored runs only.
  * PB-049: recommendation validation is made per task; the recommender evaluation and leave-taxon-out use the recommended task's tools.
* **Feature freeze** was lifted for repair, wiring and report gaps only (`docs/FEATURE_FREEZE.md`). Behaviour added: three cohort command options the documentation
  already used; a damaged prediction is rerun; a changed accession's old reference is set aside; `--log-dir` for the report.
* **Auto-repair today:** `setup --fix`, `check --yes`, resume with input fingerprints, takeover of a dead batch or submission-intake lock and removal of its
  unfinished staging, recovery of an interrupted run's temporary files, resumed downloads, completion markers on databases, rerun of damaged or stale results.
  Raw data, truth, manifests and scored results are never edited by a repair.
* **Duplication:** merged where it caused a defect (the "tool finished" states, failure classification, the batch lock now also used by intake). No wider
  consolidation was done; several contamination and matching definitions across scorers, noted on 17 November, were not re-examined.
* **Performance:** stage 6 on cohort 1 (10 isolates) took 46 s, 26 s of it writing the run manifest: tools and support tools were asked for their version one
  after another. Probing up to eight at a time takes `write_manifest.py` from 22.7 s to 8.8 s (three runs each) with an identical manifest. Nothing else stood
  out; no larger cohort was profiled.

### Decisions left to the owner

1. **PB-013 (decided 20 December).** Kept: a user tool that writes no output is "skipped" with the reason; a built-in that does so is "failed" (scored 0). Written into the user guide. No scoring change.
   **PB-056 (decided 20 December).** No public advisory: it needs the user to add a hostile archive themselves, in a single-user local tool. Fixed, with a general line in the changelog; details stay out of tracked files.
2. **Older items from 17 November, still design choices:** headline binning and classification endpoints ignore unaligned bases and duplicates (MA-003, MA-004);
   the CPRR threshold sweep ranks binners and reassemblers together (MA-027).

## E. Test report

| Check | Result |
|---|---|
| Baseline, untouched `main` | 635 tests, 5 failures, all fixed on the branch (PB-055, PB-058 to PB-061); demo exit 0; pyflakes gated classes and mypy clean, shellcheck warnings in one test file |
| Branch, every registered test | 657 tests in WSL: 656 passed. The one failure (the demo report call lacked stage 6's `--log-dir`) is fixed and passes. 31 tests whose JavaScript checks had skipped for lack of node were rerun with it: all pass; 2 skips remain (no PlasEval checkout; a Git server feature) |
| Demo | scores, leaderboard and recommendations identical to the baseline; rank stability, leave-one-out, recommendation validation and recommender evaluation differ as intended; the other differences are timing and disk records |
| Stage 6 on a copy of real cohort 1, `main` against the branch | 102 tables identical. Differences: the recommendation validation gained its `task` column, the recommender evaluation counts 1 tool of the recommended task instead of 4 (still `not_assessed`: one study), and stage timing |
| Old against new coverage rule on 95 saved real alignments (read-only) | 7 move, on two isolates of the cohort v4 study: 6 up (at most 0.0135 in F1), 1 down by 0.0004. 22 alignments without a prediction file were not compared |
| pyflakes (the gated classes), mypy (CI list, Python 3.9), shellcheck `-S warning` | clean |
| Python 3.9 | every file compiles; 545 of 547 Python test files pass. The two others: the `--log-dir` one above (fixed since that clone), and one timing check in `test_docker_extras.py` that failed once under load and passed 3 of 3 alone |
| `--help` of all 155 command paths | no failure |
| Documented commands | 1285 parse |
| Report in headless Chrome | no unfilled placeholders, no dead anchors, 51 tables sort correctly, deep link opens its view, no sideways scroll at 390 px (after PB-068), no console errors |
| Window in headless Chrome | every page loads, no console errors, no unlabelled controls, no sideways scroll at 390 px |
| Real tools | MOB-recon 3.1.9 and Platon 1.7 on pBR322 (NCBI J01749.1): both pass through their adapters |
| Real isolate, end to end | *E. coli* EcPF14 (SRR11905452, GCF_013372385.1), stages 1 to 6, exit 0: Platon F1 1.00, MOB-recon 0.72, coverage baseline 0.40; reference baseline skipped (no reference set). One isolate, not a result about the tools |

**Not exercised:** Docker and Apptainer runtimes on a real engine, a real scheduler, macOS, native Windows runs, long-read and hybrid tools on real reads, the other
installed tools, the add-on database installer (970 MB), and the GitHub workflows.

## F. Scientific validity

* Base-level precision, recall and F1, strict scoring and the statistics match their stated definitions in the constructed cases checked.
* Truth independence: the long-read circularity guard holds; a changed accession or truth scheme can no longer leave an older truth in use.
* Track separation: descriptive tables and the "Which tool" section no longer pool tracks; simulated isolates stay out of headline, fallback rankings,
  recommendations and training when real isolates exist.
* Not changed by PB-002: a chromosomal tail under 20% of a chimeric record is still not charged, because pieces on different sequences are not added up.
* The limits in item 2 above mean a padded or duplicated output can score high on the headline endpoints; the strict columns show it.

## G. Report and window

Fixed: unfilled placeholders, column sorting, blank F1 shown as 0, plasmid-map links, a dead link, mixed tracks and mislabelled evidence, a runner-up claimed for a
single tool, wrong log and data folders, console errors from the download check, sideways scrolling on narrow screens in the report and the window.
Screen-reader use and print output were not tested by hand.

## H. Documentation

Updated: CHANGELOG, METHODS (excluded contigs, repeat handling), commands the parser refused, the independent review ledger's line numbers, the implementation
catalogue, command dictionary and offline help index. Added: [RECONNAISSANCE.md](RECONNAISSANCE.md).

## I. Release readiness

**Conditionally release-ready** as a maintenance release, if:

1. results to be compared are all scored with version 3.0, and any registration is made against it;
2. the changelog's list of changed numbers accompanies the release, and published results are re-scored from stage 5 where it applies;
3. CI passes once minutes are available (it was not used here);
4. the real-tool records the release gate requires are produced by the workflow as usual.

## J. Git summary

Branch `audit/comprehensive-2026-12`, not pushed by this audit. `git log main..` lists the commits. No AI attribution lines. The checks in section E apply up to
237c0be. Later commits on the branch (insertion sequence work and a merge of `main`) come from separate work and were not verified by this audit. Next steps: review the branch, then push and let CI run.
