# External benchmark protocol

**Status: draft, awaiting review.** Every decision below is a proposed default. PlasBench applies the values in
[`config/external_benchmark_policy.tsv`](../config/external_benchmark_policy.tsv) until a person changes a row to `ratified` with their name and the
date. `plasbench benchmark policy` lists them; `--require-ratified` fails while any is undecided. This document adds no metric and changes no ranking.

## 1. Scope

| Task | Track | Public panel today | Submission and rescoring |
|---|---|---|---|
| Classification | short read | yes | yes |
| Sequence reassembly | short read | yes | yes |
| Binning reconstruction | short read | yes | yes |
| Any task | long read, hybrid | no | contract accepts them; no public panel |
| Metagenomics | separate track | no | outside this protocol |

Tasks and tracks are never combined into one ranking.

## 2. Words used, and what each permits

| Class | Contents | Allowed claim |
|---|---|---|
| `candidate` | A release being curated | none |
| `public_regression` | Published data and cohorts | reproducibility and comparison on named public data |
| `private_holdout` | Restricted identities or outcomes, kept outside this repository | independent evaluation, only while section 6 holds |
| `retired` | Superseded or compromised | historical record only |

A newer date, a new release number or a private copy of public data does not make a result independent.

## 3. Roles

One person may hold several roles, except that the metric reviewer must not be the author of the metric implementation.

| Role | Responsibility | Assigned |
|---|---|---|
| Maintainer | Releases, protocol changes | _unassigned_ |
| Panel curator | Selection, provenance, rights, limitations of a release | _unassigned_ |
| Intake curator | Accepts, rejects and withdraws submissions | _unassigned_ |
| Metric reviewer | Signs off metric cards and the oracle | _unassigned_ |
| Holdout steward | Custody, access log, incidents of a blind panel | _unassigned_ |

## 4. Releases

- Identity is `panel_id` plus a semantic `release`. A locked release never changes. Its lock digest is also recorded in
  `cohorts/panels/releases.tsv`, so deleting a lock file does not allow relocking.
- A change in any locked file makes a new release: patch for corrected metadata, minor for added evidence, major for a changed sample set or task.
- Before a new release is locked it states a curator, rights, a selection report and limitations (decision `data_rights_review`).
- Releases locked before this protocol (1.0.0 and 1.0.1) are recorded as they are and do not carry those fields.

## 5. Sample provenance

Sample-level truth and provenance stay in the cohort sheet; a panel never copies them. The fields map to the existing cohort columns:

| Protocol need | Cohort column |
|---|---|
| Sample identity | `sample_id`, `biosample`, `assembly_accession`, `sra_run` |
| Study cluster | `bioproject`, `source_study` |
| Taxon and geography | `species`, `taxid`, `country` |
| Truth construction and independence | `truth_quality_tier`, `truth_technology`, `truth_assembly_method`, `truth_independence` |
| Recency | `release_date` |

A column the sheet lacks is reported as unknown, never filled in.

## 6. Holdout and leakage policy

A blind claim needs all of: storage outside any public repository or CI; a named steward; an access log; an exposure audit
(`plasbench benchmark exposure`) against public cohorts and registered database snapshots with a curator's disposition of every overlap; and no known
publication of identities or outcomes. Exposure is reported as `independent`, `partially_independent`, `overlap_detected` or `unknown`. `unknown`
is the answer whenever a required list was not supplied. A confirmed leak retires the release. Today `holdout_operational` is `no`: no blind claim
may be made.

The procedure that meets these requirements, and the commands that support it (an access log, a canary leak check, a blind audit packet and an aggregate-only release),
are in [HOLDOUT_OPERATION.md](HOLDOUT_OPERATION.md). The tooling does not satisfy the requirements by itself: the steward is still unassigned and no hold-out exists.

## 7. Submissions

Contract 1.0 ([guide](BENCHMARK_PANELS_AND_SUBMISSIONS.md)). Intake is local or curator-mediated. States and who may change them are in the guide.
Publication needs a license, a rights statement the submitter stands behind, no patient-identifying data and no local paths. Accepted means complete
and traceable, not correct and not ranked.

## 8. Strata and reporting

Report by study cluster, species, truth tier and independence, assembly strategy and release era where the cohort records them. Unknown is its own
stratum. A mean over fewer than `min_stratum_size` isolates is withheld; its denominator is still shown. Failures and skipped samples are counted.

## 9. Metrics

A metric is promoted to primary only with a metric card, an independently written oracle that agrees on the edge cases, and a signed review
(`config/metric_audit.tsv`). A changed definition gets a new metric ID and a migration note.

## 10. Review record

| Date | Reviewer | Outcome |
|---|---|---|
| | | _not yet reviewed_ |
