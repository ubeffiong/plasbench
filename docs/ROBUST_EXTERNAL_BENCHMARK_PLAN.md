# Robust external benchmark implementation plan

**Status:** phased implementation in progress; see “Current implementation status” below  
**Scope:** versioned external panels, submission/provenance contract, real-tool release checks, metric audit, and consistent reports  
**Planning basis:** current PlasBench architecture and registries, the project audit status, the 2025 plasmid benchmark and CAMI portal papers, the 2026 bin-metric critique, and QUAST's modular reporting model.

## Current implementation status

The program's code exists for every phase and is covered by offline tests; the exit criteria of most phases are **not** met, because they need
decisions, an independent reviewer, controlled storage, verified database downloads or real runs. See the phase status table at the end, the
[protocol](EXTERNAL_BENCHMARK_PROTOCOL.md) (draft), and `plasbench benchmark rehearsal`, which lists what it cannot show. No blind-holdout claim,
ratified decision, metric sign-off, real-data baseline or real-tool record exists.

## 1. Goal and design rules

Make external benchmark results reproducible, reviewable, and hard to overstate. A reviewer should be able to identify exactly which panel release, sample subset, tool build, parameters, reference database, metric definitions, and report generator produced a result, then validate the submitted files without guessing.

Keep the implementation inside existing PlasBench concepts:

1. **Registries define supported behavior.** Follow `config/tool_capabilities.tsv`, `config/metrics.tsv`, `config/report_inputs.tsv`, and `config/download_checksums.tsv`; validate them with shared readers and fail clearly on invalid rows.
2. **Immutable releases are named and locked.** Follow cohort sheet plus metadata plus SHA-256 lock patterns. A changed panel is a new release, never an in-place edit to an already-cited panel.
3. **Raw evidence and native scores stay distinct.** Follow `python/import_external_benchmark.py`: preserve a source result and its provenance, and only compare scores after a reviewed mapping establishes comparable task, truth, unit, and metric definitions.
4. **Task and analysis track stay explicit.** Do not combine isolate detection, sequence reconstruction, binning, or metagenomic community evaluation into one leaderboard or scalar.
5. **Verification states describe evidence.** Adapter fixtures, real-binary checks, and full-panel benchmark runs are different claims and must remain visibly separate.
6. **A benchmark report carries its limitations.** Cohort composition, reference independence, missing outcomes, tool failures, metric scope, and database exposure are first-class output, not footnotes hidden in documentation.

## 2. Current foundations and gaps to preserve

### Existing extension points

- Cohort handling is centered on `python/cohort_schema.py`, `python/validate_cohort.py`, cohort TSVs, sidecar metadata, and `.lock.json` files. `cohorts/README.md` already distinguishes seed, broad, publication, negative-control, and replication cohorts, and states the limitations of each.
- Publication cohort builders and `python/import_external_benchmark.py` preserve published evidence without silently making it native PlasBench evidence. The Teixeira 2025 published cohort currently resolves only a subset of the study's isolates to deposited complete assemblies; the paper's outcome table and resolved reference cohort are separate artifacts.
- Runs already emit `run_manifest.json` through `python/write_manifest.py`, with PlasBench version, tool versions, input/output checksums, database provenance, execution environment, selected user tools, and warnings. `python/database_provenance.py` enriches registry data with the database identity seen by a specific run.
- `config/metrics.tsv`, `config/prereg.tsv`, `config/prereg_decisions.tsv`, `python/metric_registry.py`, `python/headline_design.py`, and `python/resampling.py` provide places to declare metric meaning, rankability, limitations, inference design, and pre-registration.
- Report wiring is registry-backed through `python/report_surfaces.py` and `python/report_inputs.py`; report artifacts are discoverable separately from which report panels display them. `test/fixtures/report_feature_manifest.tsv` and corresponding tests encode report feature continuity.
- Tool validation has explicit levels in `config/tool_capabilities.tsv` and `adapters/REGISTRY.md`. Stand-in outputs are exercised in ordinary tests; `.github/workflows/real-tools.yml` runs a small weekly/manual real-binary matrix; `test/real_tools/check_real_tool.py` validates generated outputs.

### Current constraints that shape sequencing

- `public-v4` is a large, openly available validation cohort with known study, species, truth-strategy, recency, and database-exposure structure. Since it is public, it must be a regression/benchmark panel and cannot support an independent blind-performance claim by itself.
- The real-tool workflow presently covers only a small set of tools, is scheduled/manual rather than a normal PR gate, and uses unpinned/partly unverified database downloads. The record README says no committed real-tool records currently exist; a registry tier must not be inferred from fixture coverage.
- The audit records partial checksum enforcement and parser consolidation, among other limits. This plan must not promise universal reproducibility until those items are measured and closed for the supported release scope.
- The 2026 binning metric critique identifies credible distortions in clustering-based measures under length imbalance, large chromosome/background groups, and repeated units. Existing metrics can remain available while independently audited; affected measures should not be a primary ranking basis until their behavior is documented and accepted.
- Reports already contain many panels and artifact types. The aim is a coherent report contract and information architecture, not another independent report generator.

## 3. Target end-to-end workflow

The target workflow is:

```text
source studies / assemblies / truth evidence
        -> candidate ledger and provenance review
        -> panel manifest + schema validation + release lock
        -> input preflight and tool/database identity capture
        -> tool execution or standardized result import
        -> result-contract validation (before scoring)
        -> metric validation and registered scoring
        -> cohort/stratum summaries with uncertainty and failure accounting
        -> report, machine-readable bundle, and provenance manifest
        -> release archive / publication record, with panel visibility status
```

The same stages should apply whether PlasBench runs tools itself or imports a compatible submission. An import must never bypass schema, provenance, task, or panel checks.

## 4. Data model and versioning contract

### 4.1 Panel identity

Introduce a panel release object under a dedicated area such as `cohorts/panels/<panel-id>/<release>/`, while retaining the existing cohort-sheet format as the sample-level source. A release should contain:

- `panel.json`: `schema_version`, stable `panel_id`, immutable `release`, title, description, status (`candidate`, `public_regression`, `private_holdout`, `retired`), supported task/track, release date, curator, citation/rights, source-study list, and human-readable intended use.
- `samples.tsv`: sample IDs and the existing cohort columns, plus only panel-specific selection fields that cannot be derived from existing metadata.
- `panel.lock.json`: SHA-256 of the manifest, sample sheet, truth files, and any required fixed metadata/input files; record checksum algorithm and lock format version.
- `strata.tsv` or manifest-defined strata: declared bins for species/taxon, study/BioProject cluster, geographic/source metadata when available, truth technology/assembly strategy, release era, reference independence, and other pre-registered factors. Missing/unknown must be a distinct value, not silently dropped.
- `selection.json` or a selection report: candidate counts, filters, inclusion/exclusion reasons, cap/balance procedure, and selection seed or deterministic ordering rule.
- `limitations.md`: evidence tier and known ascertainment, coverage, truth, or comparability limits.

The panel manifest is the authority for panel-level identity; the current cohort sheet remains the authority for sample-level provenance. Do not duplicate sample truth fields into a second registry. Add a schema validator rather than teaching each importer its own column list. Define a stable panel ID distinct from the release, for example `external-plasmid-detection` plus `1.0.0`.

### 4.2 Public regression versus independent holdout

Use three explicit visibility/evidence classes:

| Class | Contents | Allowed claim |
|---|---|---|
| Public regression | Published cohorts, public-v4, paper replication sets, public controls | Reproducibility, regression, comparison on named public data |
| Private evaluation | Results held private for submitter/curator review; data may be public | Private result handling and draft comparisons; not automatically an independent test |
| Blind holdout | Restricted sample identities and/or outcomes with leakage controls | Independent evaluation only while access, reference/database exposure, and release history support that claim |

Treat the Teixeira-derived panel and other already-published datasets as public regression data. A held-out panel must have its own access policy, steward, audit log, release cadence, and incident process. Store no raw truth or per-sample result files for a blind holdout in public git history, CI artifacts, public report assets, or public logs. Run the holdout on a controlled service or curator-controlled local bundle. If that infrastructure is not available, mark the panel proposal `private_holdout` as not yet operational and do not publish independent-performance claims.

For independence, calculate and report overlap across at least sample/accession, BioSample, BioProject/study, assembly accessions, truth construction, tool-training disclosures, and the relevant reference database snapshot. Apply leakage checks to both the test panel and tool/reference databases, and report `independent`, `partially_independent`, `overlap_detected`, or `unknown` with explicit rules. A newer publication date alone does not prove independence.

### 4.3 Submission envelope

Define and publish a versioned submission contract in `docs/benchmark-submission/` with machine-readable JSON Schemas and small valid/invalid fixtures. Initial envelope fields:

- `schema_version`, `submission_id`, `panel_id`, `panel_release`, `task`, `analysis_track`, `sample_id`, `tool_id`, `tool_version`, `tool_source` (release/commit/container digest), `parameters`, `database_ids` and immutable database versions/digests, `runtime_environment`, `submitted_at`, and optional citation/contact/license fields.
- One result record per declared unit (for example sample/task/output unit); the declared output unit must agree with `config/tool_capabilities.tsv`.
- File inventory with relative path, media/format, byte count, SHA-256, producer, and role. Reject path traversal, duplicate paths/IDs, unlisted files where the schema is closed, empty required outputs, malformed rows, invalid non-finite numbers, and unsupported schema versions.
- Result status for every expected sample: completed, failed, skipped, or not-applicable with a reason. Missing rows are validation errors, not implicit failures or exclusions.
- A `validation.json` written by PlasBench that records validator version, schema version, pass/fail and machine-readable issues. A schema-valid submission is not necessarily scientifically valid or eligible for ranking.

Support schema version migration explicitly: readers may support a declared range, writers emit only the current version, and breaking contract changes increment the major version. Keep a submitted source bundle unchanged and checksum it before normalization. Normalized PlasBench files are derived artifacts and refer to source file hashes.

Provenance should extend `run_manifest.json` rather than create an unrelated manifest. Add explicit fields for panel release and lock digest, selection/subset rule, input digest(s), submission contract version, result bundle digest, exact PlasBench source revision, environment/container digest, tool version evidence, parameter set, database identity, schema validator result, and report generator version. Record unavailable values as an explicit unknown with a reason; do not silently omit or invent identity.

### 4.4 External result harmonization

Keep the external importer’s current principle: archive original files and source schema, record immutable source URL/repository/revision/citation and hashes, then produce a reviewed mapping. A harmonization record must state source metric, target metric, units, denominator, truth definition, task, sample matching rule, exclusions, transformation, reviewer, date, and limitations. Never derive a native score solely from similar-looking column names. Store source-reported and PlasBench-recomputed outcomes separately.

## 5. Implementation phases

Phases are ordered by dependency. Every phase ends in a documented acceptance review; later phases should not silently change the meaning of an earlier release.

### Phase 0 — Protocol and release governance

**Touchpoints:** new `docs/EXTERNAL_BENCHMARK_PROTOCOL.md`; `docs/ROBUST_EXTERNAL_BENCHMARK_PLAN.md`; update `cohorts/README.md` after decisions are ratified; existing `config/prereg*.tsv` and `docs/PUBLICATION_COMPARISON.md`.

Decide supported task/track matrix, public/holdout terminology, curation roles, data rights, leakage policy, minimum strata/reporting, visibility states, release naming, and metric promotion process. Write a decision record for every scientific or policy choice. Set a strict rule that public panels support public regression claims, and reserve blind claims for controlled holdout releases with a documented exposure review.

**Exit criteria:** protocol reviewed; sample-level provenance fields mapped to the existing cohort schema; panel status vocabulary and release policy fixed; no existing metric or ranking changes bundled into this protocol phase.

### Phase 1 — Panel manifest, validator, and lock lifecycle

**Touchpoints:** `python/cohort_schema.py`, `python/validate_cohort.py`, new `python/panel_schema.py` / `python/validate_panel.py`, `plasbench/cli.py`, cohort lock writer patterns, `test/test_cohort_validation.py`, `test/test_validate_cohort_ledger.py`, new panel fixtures/tests, `test/run_tests.sh` and CI shard registration.

Add strict panel validation for required manifest keys, semantic version/release, declared task/track, sample uniqueness and row coverage, stratum definitions, citation/source records, file inventory, status-specific restrictions, and lock hashes. Reuse cohort validation rather than copy its checks. Validation should support offline structural checks and online source-evidence checks, with clear distinction in output. Add inspect/list/validate CLI surfaces through current CLI dispatch rather than a separate executable. A published release is immutable; changing any locked file creates a new release.

**Exit criteria:** malformed metadata and changed locked content fail; unknown optional values survive round trips; schema drift cannot discard populated fields; status-specific validators prevent private content entering public package commands.

### Phase 2 — Public external panel releases and regression baselines

**Touchpoints:** `cohorts/published/`, `cohorts/candidates/`, `python/build_publication_cohorts.py`, `python/import_external_benchmark.py`, `docs/PUBLICATION_COMPARISON.md`, cohort README and panel manifest tools.

Register existing publication cohorts as explicit public regression panel releases, without moving or mutating already locked sample sheets. Begin with the Teixeira 2025 study as two linked evidence products: (a) paper-reported outcomes and source data (including full published cohort), and (b) the subset whose inputs/truth can be evaluated under PlasBench’s supported input contract. Preserve the 250-isolate paper population versus resolved subset distinction in every report. Consider the PlasEval 53 pack a paper-replication panel with its stated same-read truth limitation, not an external independent leaderboard. Mark public-v4 as broad public regression only.

Add deterministic baseline snapshots only for a specified PlasBench version, panel lock, tool/database identities, and metric registry revision. Snapshot score files and manifest; do not check in large raw inputs or redefine the tool as “best” because it has a published result. Keep source-reported paper metrics outside native rankings until reviewed harmonization exists.

**Exit criteria:** all included panel releases validate offline; cited source and source file digests are recoverable; every subset is labeled; a public regression rebuild produces a manifest that points to the immutable panel release and scoring definitions.

### Phase 3 — Holdout readiness and leakage controls

**Touchpoints:** new `python/panel_exposure_audit.py` and access-control/run wrapper only if controlled storage exists; `python/database_provenance.py`; `python/write_manifest.py`; new protocol and threat model docs; CI artifact/log policies.

Create an exposure audit that compares holdout metadata against public cohorts and registered database snapshots, emits counts and overlap reasons, and requires curator disposition. Hash/redact sample identifiers in reports available to tool developers when that is necessary to preserve blind status. Keep per-sample truth, detailed exclusion rows, and raw predictions access-controlled. Log accesses and invalidate the blind claim after accidental publication or confirmed leakage. Maintain public regression and blind holdout release lineages independently.

**Exit criteria:** access-control and key custody are demonstrated; public workflows cannot package or print holdout content; exposure audit is reproducible; release protocol defines how to retire compromised holdouts. Until these criteria pass, there is no holdout performance claim.

### Phase 4 — Submission intake and provenance validation

**Touchpoints:** new schemas/fixtures under `docs/benchmark-submission/` or `schemas/`; `python/import_external_benchmark.py` (keep source evidence ingest); new `python/validate_submission.py`, `python/normalize_submission.py`; `python/write_manifest.py`; `python/database_provenance.py`; `plasbench/cli.py`; test fixture/test registry.

Build the validator before adding portal/UI work. Intake should be atomic: copy/archive source bundle, compute hashes, validate path and file safety, validate envelope and per-sample coverage, validate provenance completeness, then normalize into internal files. A failed validation leaves an auditable rejected intake record and never reaches scoring. Offer private local submission storage first; a public/private hosted portal is a separate infrastructure project.

Submission states should be distinct: `received`, `schema_valid`, `provenance_incomplete`, `scientifically_ineligible`, `scored_private`, `published`. State changes record actor/time/reason. A private result is never emitted into public summaries. Build schema conformance into tests and document one versioned contract for PlasBench-produced and external results.

**Exit criteria:** valid fixtures round-trip; invalid schemas, missing versions, malformed outcomes and checksum mismatches fail with stable machine-readable errors; provenance is linked from the run manifest; duplicate submission is idempotent by content digest; private/public state survives export/import.

### Phase 5 — Independent metric review and invariant suite

**Touchpoints:** `config/metrics.tsv`, `python/metric_registry.py`, binning score implementations (`python/score_bins.py`, `python/bin_quality.py`, related aggregation code), `config/prereg*.tsv`, `test/test_metric_rubric.py`, `test/test_metric_registry.py`, new independent reference/oracle fixtures, `docs/PLASEVAL_REPLICATION.md` where relevant.

For every clustering-based binning measure, produce a metric card specifying input unit, contig/sample weighting, chromosome/background handling, repeat handling, omitted/unassigned contigs, empty bins, zero denominators, and interpretation. Independently implement or hand-calculate a small reference oracle for the edge cases raised by the 2026 critique: length imbalance, a large chromosome/background group, repeat expansion, missing/unassigned contigs, and exact/permuted labels. Add metamorphic properties: label permutation invariance; duplicated row behavior declared and tested; empty input returns a defined status rather than a misleading perfect value; length scaling behaves according to the metric's stated weighting; adding unrelated chromosome background cannot improve plasmid-only quality without an explicit reason.

Review metric implementation and oracle separately. Record the intended relationship of each metric to truth and sample weighting. Keep challenged measures available as supplemental diagnostics during review; disable them as primary/rankable through the metric registry until the review passes. Do not silently change a metric formula under the same metric ID: a changed definition gets a new version/ID, a migration note, and parallel historical interpretation where feasible. Do not create a new composite score in this phase.

**Exit criteria:** independent reviewer signs off metric cards and oracle; adversarial edge fixtures pass; registry says exactly which metrics are primary, supplemental, deprecated, or experimental; reports carry the status and limitations.

### Phase 6 — Real-tool and database release gate

**Touchpoints:** `.github/workflows/real-tools.yml`, `test/real_tools/check_real_tool.py`, `test/real_tools/expected.tsv`, `test/real_tools/records/`, `config/tool_capabilities.tsv`, `config/download_checksums.tsv`, `python/database_provenance.py`, `adapters/REGISTRY.md`, `docs/TOOL_INSTALL_AUDIT.md` generator, `test/test_real_tool_checks.py`, `test/test_tool_validation_tiers.py`.

Expand real checks by declared support tier and risk rather than pretending all integrations have identical prerequisites. Each supported integration needs a minimal real invocation on a small, known, redistributable or fetchable fixture and its required database (if applicable); record exact tool version, source/build, environment/container digest, fixture digest, database version/digest, command/configuration, execution date, exit status, output validation, and validator version. Separate statuses in the generated record and report:

- `adapter_fixture_passed`: adapter accepts a controlled stand-in output.
- `real_tool_run_passed`: real supported binary executed and its output passed contract validation.
- `benchmark_smoke_passed`: real binary completed a tiny versioned benchmark sample and scoring/report pipeline.
- `full_panel_run`: named panel release has a complete run record; this is evidence about that run, not a compatibility tier.

Do not promote a tool to `real_binary_checked` from stand-in tests. Set minimum required evidence by a declared support tier (for example core/release-supported versus experimental); make release build fail if a core tool has no current passing real record or a documented, time-bounded waiver. A scheduled failure opens drift evidence but should not make unrelated PRs flaky. A required release workflow must run pinned environments and fail on missing checksums for the release-supported set. For oversized databases, verify a reproducible upstream checksum/signature or publish a controlled mirror with pinned digest; if neither is possible, disclose the trust boundary and do not label the database fully pinned.

**Exit criteria:** every claimed release-supported integration has current real-binary evidence; database identity is captured for each run; workflow artifacts and committed records are parseable and linked to capability rows; version drift and output-contract failures are visible; checksums are enforced for the gate set.

### Phase 7 — Report contract and modular presentation

**Touchpoints:** `python/report_surfaces.py`, `python/report_inputs.py`, `config/report_inputs.tsv`, `python/build_html_report.py`, report generation stages (`scripts/06_aggregate.sh`, `scripts/07_report.sh` as currently wired), report feature fixture/tests, `python/write_manifest.py`, downloadable export builders.

Use QUAST as a discipline reference: report products should be purpose-specific and navigable, not as a scoring method to copy. Preserve a clear hierarchy:

1. **Run card:** panel/release, task/track, tool/database validation state, run completeness, provenance link, and warnings.
2. **Cohort summary:** population, selection frame, truth quality/independence, missingness/failures, uncertainty, and predeclared primary metrics.
3. **Strata views:** separate panels by study cluster, species/taxon, geography/source when supported, truth strategy/independence, recency/database exposure, and input/coverage regime; show denominators and small-cell suppression rules.
4. **Per-sample evidence:** outcomes, validation state, and drill-down to evidence/artifacts for authorized/public data.
5. **Diagnostics:** metric-specific plots/tables and caveats, clearly labeled supplemental or experimental.
6. **Downloads:** normalized result tables, source result archive, submission validation report, run/panel manifests, and metric-definition/version inventory.

Every report surface and input remains registered. Add cross-checks that expected files referenced by a surface exist and carry the intended producer/version; make not-applicable/withheld distinct from missing. Add report-level metadata for public/private state and panel release. Public reports must never link to private results or leak blind sample details. Keep small-stratum denominator, uncertainty, and selection warnings visible where the number is interpreted. Avoid forced single-table summaries across incompatible tasks or tracks.

**Exit criteria:** report feature manifest covers the target surfaces and downloads; every displayed number traces to a registered output and metric; a panel report can be regenerated from its manifest; report status cannot imply real-tool validation from adapter fixtures; private content is absent from public outputs.

### Phase 8 — Release rehearsal, migration, and maintenance

**Touchpoints:** release checklist, `docs/QA_RESULT_*.md`, `docs/AUDIT_*_STATUS.md`, CI/release workflows, panel locks and published result bundles.

Run a release rehearsal on (a) a tiny synthetic fixture for contract/metric invariants, (b) a small public regression subset, and (c) each core real-tool smoke check. Preserve a known-good result bundle with exact manifests. Compare outputs with prior release and classify each difference as expected input, tool, database, metric, or code drift. Exercise schema migration from the previous supported submission version. Make clean-install, interrupted-run, resume, offline validation, and output regeneration part of the release rehearsal where supported. Record unsupported platforms and resource constraints rather than asserting coverage from unit tests.

**Exit criteria:** all release gates pass or have approved, visible waiver; release lock and manifest verify; report downloads pass checksum/schema validation; changelog identifies contract/metric/report changes; audit status is updated with evidence and owner for remaining work.

## 6. Proposed repository touchpoint map

| Concern | Existing source of truth | Planned additions or changes |
|---|---|---|
| Sample data and provenance | `python/cohort_schema.py`, `cohorts/*.tsv`, cohort metadata and locks | Reuse; add panel manifest/validator and panel release lock |
| Panel selection/evidence | `cohorts/candidates/`, cohort builders, publication sidecars | Add selection/exposure reports; avoid duplicate sample schema |
| Tool and task identity | `config/tool_capabilities.tsv`, adapter manifests | Add required validation tier/record linkage; keep task/track explicit |
| Submission format | `python/import_external_benchmark.py`, user-tool manifest contract | Add versioned submission JSON Schema, validator, normalized result bundle |
| Run and database identity | `python/write_manifest.py`, `python/database_provenance.py`, `config/download_checksums.tsv` | Add panel/submission contract digests; enforce release-supported checksum policy |
| Metric semantics | `config/metrics.tsv`, preregistration, metric registry | Add metric cards, audit status, versioned definitions and oracle fixtures |
| Reports | `python/report_surfaces.py`, `python/report_inputs.py`, `config/report_inputs.tsv` | Add panel-aware report surfaces, status labels, public/private safeguards, export contract |
| Release evidence | real-tool workflow, records, audit status, CI test manifest | Add evidence tiers and a release-only compatibility gate |

## 7. Cross-cutting acceptance criteria

The implementation is complete only when all applicable criteria hold:

- Panel identity is immutable and content-addressed; a report identifies exact panel release and sample selection.
- Public regression, private evaluation, and blind holdout cannot be confused in registry, CLI output, report, or downloads.
- Every sample outcome has explicit status; omitted samples and unsupported inputs are visible and accounted for.
- Submitted source files are preserved and hashed before normalization; schema and provenance validation errors are machine-readable.
- PlasBench and external submissions share the same versioned result contract and downstream validation path.
- Tool fixture tests and real-binary checks have separate evidence records and UI/report labels.
- The release-supported tool/database set has reproducible versions and pinned database identity, or a documented exclusion/waiver.
- Metric interpretations, edge-case behavior, and rankability are declared in the metric registry and report; challenged metrics stay supplemental until independently cleared.
- Stratum summaries show denominators, study clustering, uncertainty, and missingness; no unsupported cross-track aggregate ranking is produced.
- Every displayed report value traces to a versioned metric, registered artifact, panel release, tool/database identity, and run manifest.
- Public bundles contain no private submission, held-out truth, or restricted identifiers; this is checked automatically at packaging time.
- A release rehearsal can be repeated from a clean environment with documented limitations and known expected results.

## 8. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Public benchmark data leaks into models/reference databases | Keep public regression separate from controlled holdout; record database snapshots and tool exposure; audit overlap; retire compromised holdouts. |
| The full paper cohort and PlasBench-evaluable subset are conflated | Link separate evidence products and display source-paper denominator and evaluated denominator together. |
| Incomplete provenance is presented as reproducible | Validate required fields before scoring; report unknowns explicitly; gate release-supported runs on database/tool identity. |
| Real checks become flaky or too expensive | Small deterministic smoke fixtures; pinned environments; scheduled drift checks; only release-supported checks are hard release gates. |
| Database upstreams do not expose stable checksums | Verify a checksum/signature independently or use a controlled immutable mirror; otherwise mark trust gap and exclude from release gate claims. |
| Metric changes invalidate old leaderboards | Version metric definitions; preserve historical results; publish migration and parallel comparisons. |
| More report panels create another silo | Register inputs and surfaces centrally; share one normalized run/panel manifest; test report-to-artifact traceability. |
| Held-out infrastructure is unavailable | Keep the design specified but the status non-operational; make no blind evaluation claim until access controls and leakage audit pass. |

## 9. Recommended delivery order

Deliver the protocol and panel contract first, then panel validation and public regression releases; build submission validation and provenance before any hosted intake; audit binning metric semantics before promoting them; establish pinned real-tool evidence before declaring tools release-supported; then finish report surfaces and release rehearsal. This sequencing creates useful, testable artifacts at each stage and prevents presentation work from getting ahead of data/metric validity.

For the first end-to-end vertical slice, use one public external panel with clear sample-level input compatibility and an existing supported task. The slice should go from locked panel through a real-tool smoke run and versioned result bundle to a report and downloadable manifest. Keep the study's full published population and PlasBench-evaluable subset visibly distinct. Do not start with the blind holdout until a controlled stewarding and access path exists.

## 10. Decisions to resolve before implementation

1. Which task/track is the first supported external-submission slice, and which integrations are “release-supported” versus experimental?
2. Is there an owner and secure execution/storage location for a true blind panel? If not, public regression is the only operational panel class in v1.
3. What usage/licensing terms apply to source reads, assemblies, published outcomes, and redistributed fixtures?
4. Which cohort strata are mandatory in the first report, and what minimum cell-size/suppression rule is appropriate?
5. Are external submissions initially local/offline bundles, curator-mediated submissions, or eventually hosted private submissions? A portal should follow validated contract semantics, not define them.
6. Which database identities can be fully pinned for the release-supported tool set, and which integrations must remain experimental until their databases are verifiable?

## References

- Teixeira et al., 2025 plasmid detection and reconstruction benchmark: [Briefings in Bioinformatics](https://academic.oup.com/bib/article/26/6/bbaf589/8320154).
- CAMI Benchmarking Portal: [Nucleic Acids Research](https://pmc.ncbi.nlm.nih.gov/articles/PMC12230735/).
- Plasmid-binning clustering-statistics critique (2026): [Briefings in Bioinformatics](https://academic.oup.com/bib/article/27/3/bbag240/8687179).
- QUAST project and its separate assembly/reporting products: [QUAST](https://quast.sourceforge.net/).
- PlasBench's current implementation status: [2026-11-17 audit status](AUDIT_2026_11_17_STATUS.md), [cohort catalog](../cohorts/README.md), and [report input contract](REPORT_INPUTS.md).


## Phase status (1 December 2026)

"Built" means code, tests and documents exist. A phase is met only when its exit criteria are, and several need people or real runs.

| Phase | Built | Exit criteria | Still needed |
|---|---|---|---|
| 0 Protocol and governance | Draft protocol, decision registry, checks | Not met | Review; ratify the decisions; assign roles |
| 1 Panel manifest, validator, lock | Draft, release requirements, relock ledger, online source checks, private-content check | Met for new releases | The six earlier releases carry no curator or rights |
| 2 Public releases and baselines | Baseline snapshot and comparison, linked paper evidence | Not met | A real run of each panel to record a baseline |
| 3 Holdout readiness | Exposure audit, access log, retirement, repository exclusion | Not met | Controlled storage, key custody, a steward; no holdout claim |
| 4 Submission intake | Validator, column contracts, create, intake, states, export, scoring, publication, repository generator with proposed rules, intake check and weekly docs listing | Met locally | Create the repository on GitHub and confirm its rules; per-tool columns beyond the output units |
| 5 Metric review | Metric cards, independent oracle for length-weighted binning, edge and metamorphic tests | Not met | Independent reviewer sign-off; resolve the purity definition; oracles for other metrics |
| 6 Real-tool release gate | Gate in release.yml, waivers | Not met (the gate blocks) | Database digests; reviewed real records; wider tool coverage; benchmark smoke runs |
| 7 Report contract | Run card, strata with denominators and suppression, downloads with digests, withheld state | Partly | Per-sample evidence drill-down for panels; normalised source archive in downloads |
| 8 Release rehearsal | Offline rehearsal, checklist, migration notes | Partly | Rehearsal on real data and native platforms; comparison with a prior release |
