# PlasBench project review — 30 November 2026

> **Snapshot.** This page records the state on its date. Later work may have changed it; see the [changelog](../CHANGELOG.md) and [REVIEW_STATUS.md](REVIEW_STATUS.md) for the current state.

## Scope

This is a broad static review of the repository's architecture, execution flow, reporting, reproducibility records, and validation coverage. It follows up the 17 November audit and the 18 November v0.5.0 QA record. It did not execute the test suite, run external tools, inspect a rendered browser session, or independently rederive the scientific metrics. The older audit and QA documents remain the evidence for checks they actually ran; this review does not upgrade those claims.

The repository is organized into these main components:

| Component | Main boundary |
| --- | --- |
| CLI and desktop window | `plasbench/`; launches and observes the pipeline and manages local study/workspace actions |
| Isolate pipeline | `scripts/00` through `scripts/08`, coordinated by `scripts/run_all.sh`; exchanges files in data and results directories |
| Analysis and reports | `python/`; scoring, aggregation, diagnostics, generated HTML, and report support modules |
| Tool integrations | `adapters/`, installer/config registries, and external executables |
| Metagenomics | A separate manifest, truth contract, scoring, and report path; its results are not interchangeable with isolate rankings |
| Hosted workflow integrations | Galaxy and CWL wrap alignment/scoring/aggregation; downloads, assembly, and reconstruction are explicitly outside their scope |
| Validation and documentation | `test/`, `.github/workflows/`, `docs/`, audit records, and release/publishing metadata |

## Findings

| Priority | Finding | State and consequence |
| --- | --- | --- |
| High | The reconstruction-truth sensitivity output was generated but omitted from the HTML report. | **Fixed in this review.** Stage 6 now passes the existing table to the report; the truth-label section renders the paired results and a download link when the file exists, and explains the limited sample/tool coverage and re-scoring scope. The output and input registries now describe it. |
| High | Real-tool and platform validation remains narrower than the number of supported integrations suggests. | **Open.** Prior records say only a small subset of tools has real-binary checks; stand-ins cannot establish compatibility with every upstream release or database. The prior QA also did not cover a current-version real cohort, fresh-machine installation, native Windows, HPC, or a rendered browser session. |
| High | Reproducibility of external data and tool environments is incomplete. | **Open.** The recorded checksum register contains unpinned databases and is not enforced by default. The project also records upstream packages without complete version pins. Consequently, a rerun may not reproduce the same external inputs or tool behavior. |
| Medium | File parsing is still distributed across many modules. | **Open.** The earlier audit documents remaining independent FASTA, PAF, and table readers after the scorers were moved to shared readers. Divergent edge-case handling remains a maintenance and consistency risk. |
| Medium | Run recovery and long-job observability have known limits. | **Open and partly intentional.** The prior audit records stale-lock edge cases and no default tool timeout. A timeout can change benchmark outcomes, so it should remain a declared run policy rather than being silently imposed. The UI has stall and recovery states, but the documented corner cases remain. |
| Medium | Some scientific and report edge cases are not independently closed. | **Open.** The prior status document marks the adversarial review ledger and binning PAF guards as partial. This review did not re-evaluate metric definitions or alter scoring behavior. Treat supplementary analyses as advisory where their own scope notes say so. |
| Medium | The current cohort result set was not rebuilt under the current package version. | **Open evidence gap.** The documented real cohort lacks the original sample sheet needed for a clean rebuild. It demonstrates a previous end-to-end run, not validation of the current release on that cohort. |
| Low | The v0.5.0 QA record can be mistaken for current-version QA if linked without context. | **Historical record, not a code defect.** Its title and opening identify the validated release candidate. Current-version evidence must come from the corresponding CI run and any later release-specific checks; this review does not claim those checks passed locally. |

## What changed in this review

The report now accepts `--truth-exclusion-reconstruction`, supplied by stage 6, and renders the available reconstruction sensitivity rows in the Truth-label audit section. It also records the artifact in `python/report_surfaces.py` and `config/report_inputs.tsv`, and updates the audit status note so it no longer says that the table is absent from the report.

This display change does not change scores, thresholds, ranks, truth labels, or tool execution. The underlying table remains a re-score from retained stage-5 files and is subject to the limits described beside it.

## Review limits and follow-up

No tests were run during this review. The report wiring change therefore needs the existing report and report-surface checks to be run before release. The scientific scoring, adapter behavior, database checksums, cross-platform behavior, and current-version cohort performance remain open validation work; no claims are made here that those areas have been fixed.
