# External benchmark panels and submissions

This guide describes PlasBench's versioned panel and submission-contract tools. They provide traceable inputs and file/provenance validation; a valid submission is **not** by itself a scientifically valid result or eligible leaderboard entry.

## Panel releases

Panel releases live below `cohorts/panels/<panel-id>/<release>/`. Each `panel.json` points at an existing cohort sheet, declares the benchmark task and analysis track, names the source population and evaluable cohort size, records citation and limitations, and identifies supported cohort strata. Sample-level truth and provenance stay in the existing cohort sheet.

PlasBench distinguishes:

- **`public_regression`**: public data used to reproduce a known result or catch regressions. It cannot establish blind independent performance.
- **`candidate`**: a cohort under curation; not a released comparison panel.
- **`private_holdout`**: not supported inside a public checkout. A truly blind panel needs controlled storage, access logs, a steward, and leakage review. PlasBench currently refuses private-holdout manifests in the repository.
- **`retired`**: retained for history but not suitable for new claims.

The shipped Teixeira 2025 release is a public regression panel. Its source paper reports 250 isolates across 31 species, while the current PlasBench-evaluable cohort sheet has five isolates with resolved deposited complete assemblies. The panel manifest preserves both counts and warns that the available subset is not the full study or a representative sample. The PlasEval 53-isolate panel is a separate public replication release with its single-species and same-read truth limitations. Neither is a blind holdout.

### Inspect and validate panels

```text
plasbench panels list
plasbench panels validate
plasbench panels validate cohorts/panels/teixeira2025-detection/1.0.1/panel.json
```

Validation checks the manifest vocabulary, task/track, citation, source/evaluable counts, cohort sheet rows, unique sample IDs, declared strata columns, and release lock. For a candidate only, `plasbench panels validate path/to/panel.json --no-lock` allows an unlocked draft to be inspected. It does not make that draft publishable.

After curation review, create the lock once:

```text
plasbench panels lock cohorts/panels/teixeira2025-detection/1.0.1/panel.json
plasbench panels validate
```

The lock records SHA-256 digests for `panel.json`, the cohort sheet, and every file listed in `source_files` (repository-relative paths to the evidence behind the release, such as cohort locks, published source tables, or bin files). A release without `source_files` is accepted with a warning. The lock command refuses to overwrite a differing lock. To change a public release, create a new release directory, update the manifest, then lock the new release. Do not edit a locked release in place.

### Run with panel provenance

```text
plasbench run --cohort pub-teixeira2025 --panel-manifest cohorts/panels/teixeira2025-detection/1.0.1/panel.json --threads 8
```

`--panel-manifest` requires a valid locked `public_regression` panel, checks that the run sheet contains only samples from that release, and runs the panel's analysis track. The run manifest records the panel ID/release, lock digest, source and evaluated populations, selected sample IDs, subset rule, and sample-sheet digest. If you use `--max-isolates` or `--independent-truth-only`, the selected IDs are recorded so the exact evaluated subset is recoverable. Re-running the report or resuming into the same results folder keeps the declaration while the sample sheet is unchanged (`benchmark_panel.carried_forward` is then true). With the Docker runtime, the panel release must also exist in the image. The report's metadata shows the panel identity, validation state, lock digest, and selection rule, with a collapsible composition table for each declared stratum. It shows the run-subset denominator, includes missing values as `(unknown)`, and lists up to 20 levels before combining the remainder.

Panel metadata identifies the intended evaluation task. `--panel-manifest` restricts the analysis track but does not filter the pipeline to a single scoring task; choose the report task/track explicitly when interpreting results. The panel's public status is a disclosure of data visibility, not a claim of independence.

## Submission contract 1.0

The machine-readable contracts are [`benchmark-submission/panel.schema.json`](benchmark-submission/panel.schema.json) and [`benchmark-submission/submission.schema.json`](benchmark-submission/submission.schema.json). The validator is standard-library-only and also performs checks JSON Schema cannot perform alone: panel coverage, filesystem containment, symlink and unlisted-file rejection, output SHA-256 and size, and output format.

A submission bundle contains:

```text
submission-bundle/
  submission.json
  outputs/
    sample-001.tsv
    sample-002.tsv
```

Required manifest content:

- the contract version, panel ID and release, task, and analysis track;
- a selection rule and a sample-ID list naming **every sample of the panel**, with one result record for each. A sample that was not run is listed as `skipped` or `not_applicable` with a reason; `failed` also needs a reason;
- tool ID, version, output unit, and an immutable source: `commit:<hex hash, at least 7 characters>`, `release:<version tag containing a digit>`, or `container:<image>@sha256:<digest>`. Moving names such as `release:latest` and plain URLs are rejected;
- parameters (`{}` when none), database IDs, versions and SHA-256 values (`[]` when none), runtime OS and Python plus a container image or digest (`"host"` as the image for a host run), and a timezone-qualified submission time;
- optionally `citation`, `contact` and `license`.

Each output lists its relative `path`, `role`, `media_type`, `producer`, lowercase `sha256` and `size_bytes`. A completed result needs at least one output whose role matches the declared output unit, and a file may be referenced only once. For a built-in tool the validator also checks task, track and output unit against `config/tool_capabilities.tsv`.

File rules:

- A bundle is closed. Every file in it must be listed, apart from the manifest, `validation.json` at the bundle root, and the `--out` file.
- An empty output is rejected unless it declares `"empty_prediction": true`, which says the tool ran and predicted nothing.
- TSV and CSV outputs need a header with unique, non-blank names, the same number of columns on every row, and no `nan` or `inf` cells. A header with no rows is accepted. FASTA records need unique names and nucleotide sequence. JSON must be strict. Other formats, including compressed files, are hashed but their content is not checked, and the report warns about each one. These are format checks only; they do not check a tool's required columns or sample identifiers.
- JSON manifests with duplicate keys, `NaN`, `Infinity` or overflowing numbers are rejected.

The JSON report lists each problem twice: as text in `errors` and as `{"code", "message", "fix"}` in `issues`. Codes (`SUB_CHECKSUM`, `SUB_FILE_CONTENT`, `SUB_SAMPLE_UNACCOUNTED`, and so on) stay the same when wording changes; [`SUBMISSION_TROUBLESHOOTING.md`](SUBMISSION_TROUBLESHOOTING.md) explains every code. [`benchmark-submission/fixtures/`](benchmark-submission/fixtures/) holds one valid bundle and one invalid bundle per example code, named for the code each one triggers.

Validate the bundle against a panel release:

```text
plasbench submission validate submission-bundle/submission.json \
  --panel cohorts/panels/teixeira2025-detection/1.0.1/panel.json \
  --out submission-bundle/validation.json
```

The command prints the verdict, each problem with its fix, and any warnings; `--json` prints the JSON report instead. Exit code `0` means the bundle passed these structural, provenance, membership, and checksum checks, `3` means it was rejected, and `2` means the command itself was written wrongly. The validation result explicitly sets `ranking_eligible` to `false`: an adapter must still interpret and validate the output format, PlasBench must recompute supported scores from appropriate evidence, and any external metric mapping must be reviewed before comparisons.

The validator does not execute submitted software, fetch tools/databases, score biological outputs, harmonize paper metrics, or publish results (publishing is the separate, confirmed `submit` step below). It preserves the submitted files in place and writes a validation record; the caller is responsible for making a read-only, content-addressed archive before accepting or sharing a submission. Do not place confidential results or blind-panel outputs in a public repository, CI artifact, or public report.

## From a finished run to a submission

The **Submit results** page of the setup window (`plasbench ui`) does the same steps with a panel picker, the verdict with its fixes, and a publication preview.

1. **Create** a bundle from a results folder. PlasBench copies one tool's predictions for every panel sample, writes checksums, sizes, tool version and run environment, lists samples the run did not complete as `failed` or `skipped` with the reason (local paths removed), and validates the result. It never overwrites a folder that has content.

   ```text
   plasbench submission create --panel cohorts/panels/teixeira2025-detection/1.0.1/panel.json \
     --results-dir results --tool mob_recon --tool-source release:v3.1.9 --license CC-BY-4.0
   ```

   For binning panels the main output is `pred_<tool>.bins.tsv`; otherwise it is `pred_<tool>.plasmid.fasta`. A tool you added yourself also needs `--output-unit`. Databases are not filled in for you, because a run records no content checksum for them: add `--database ID=version=SHA256`.

   Each completed sample also carries `run_metrics.tsv` (role `run_metrics`): run time, peak memory, and the number and total length of predicted records.
   Numbers only. The website shows them on the tool's page; hardware differs between submitters, so they are not comparable.

2. **Package** it as a zip, if you want to send it by hand. Only an accepted bundle is packaged, and nothing is sent.

   ```text
   plasbench submission package submissions/<bundle>/submission.json --panel <panel.json>
   ```

3. **Submit** it as a GitHub pull request (optional). Set the repository with `--repo owner/name`, or `PLASBENCH_SUBMISSION_REPO` in the environment or `config/local.env`. It needs git, the GitHub CLI signed in (`gh auth login`), and a license in the bundle.

   ```text
   plasbench submission submit submissions/<bundle>/submission.json --panel <panel.json> --repo owner/name --dry-run
   ```

   Without `--dry-run` it shows the same summary and asks you to type `submit`; `--yes` skips the question. Exit code `21` means nothing was sent because it was not confirmed. Publication is refused when a file holds a local path or an e-mail address other than the declared contact, or is over 50 MiB. This screen is a safety net, not a privacy review: read the files yourself. A pull request is public, shows your GitHub account and commit e-mail, and should be treated as permanent. When you do not own the repository, a fork under your account is used.

**After a run, automatically.** Save the options in a JSON profile and name it on the run. The profile is checked before the run starts. After a successful run PlasBench creates the bundle, shows what would be public and asks; add `--submit-yes` only for an unattended run whose publication you have already decided.

```json
{"tool": "mob_recon", "tool_source": "release:v3.1.9", "license": "CC-BY-4.0"}
```

```text
plasbench run --cohort pub-teixeira2025 \
  --panel-manifest cohorts/panels/teixeira2025-detection/1.0.1/panel.json \
  --submit-profile my_submission.json
```

**The project's submissions repository is [`ubeffiong/plasbench-submissions`](https://github.com/ubeffiong/plasbench-submissions)** (`--repo ubeffiong/plasbench-submissions`). Its `RULES.md` sets the accepted licences, the size limit and the permission to publish, and its intake check validates each pull request with a pinned PlasBench commit and never runs submitted code. Without a GitHub account, use `package` and send the archive or a Zenodo version DOI.

## Intake and scoring

For whoever receives a submission. Both are on the **Submit results** page once a bundle is accepted.

```text
plasbench submission ingest received.zip --panel cohorts/panels/teixeira2025-detection/1.0.1/panel.json
plasbench run 1 2 --cohort pub-teixeira2025
plasbench submission score submissions/<bundle>/submission.json --panel <panel.json>
```

**Ingest** verifies a bundle or zip (unsafe file names, links and oversized archives are refused), ignores any verdict the sender included, and stores a read-only copy under `submissions/archive/<panel>/<release>/<content digest>/` with an `index.tsv` row. The same content is not stored twice. A reused submission ID with different content, or the same output files under another ID, is refused. Read-only file permissions guard against accidents, not against someone who controls the computer.

**Score** lays the predicted FASTA files (and bins, for a binning panel) out as results and runs stage 5 against the `reference.fna` and `truth.tsv` in your data folder; stages 1 and 2 make those. It writes `score_summary.json` with one entry per panel sample, scored or not, and the reason. Limits:

- A sample is scored only from a predicted FASTA. A submission with only tables, such as contig labels without sequences, is not scorable here.
- Contig-level metrics, bin agreement and copy number are not computed, because they need the submitter's own assembly.
- Scores say how the submitted files compare with your truth. They do not show that the named tool produced them. Nothing is ranked, and unscored samples are not counted as zero.

## Archive states and public listing

An archived submission has a hash-chained history: `received`, then `schema_valid` or `provenance_incomplete` (no license, no contact or citation, or no
database identity for a tool that uses one). A curator moves it on, always with a name and a reason:

```text
plasbench submission state <submission_id> --to scored_private --actor "Name" --reason "scored on the shared truth"
plasbench submission list
plasbench submission list --write-doc
plasbench submission export <submission_id> --out moved.zip
```

`published` is reachable only from `scored_private` and only with complete provenance. `--write-doc` writes `LISTING.md` in the archive with published
submissions only. A sender's history is ignored on intake unless you pass `--trust-history` for an export of your own archive. A refused intake leaves a
record under `archive/rejected/` (what arrived and why, never its content). Bundles made with `create` are listed in the run folder's `submissions.json`
and in `run_manifest.json`.

Main outputs must meet `config/output_contracts.tsv`. A classification submitted as a table is scorable when it also carries its contigs as an output with
role `assembly_contigs`.

## The public submissions repository and its listing

[`submissions-repo-template/`](submissions-repo-template/README.md) holds the repository's rules, pull request and withdrawal templates, and a
read-only intake check. Write a ready-to-push copy, pinned to one PlasBench commit and one curator:

```text
plasbench benchmark submissions-repo --out ../plasbench-submissions --plasbench-ref <40-character commit> --curator <github user> --repository <owner/name>
```

It prints the steps that create it on GitHub; nothing is sent for you. `--submissions-address` publishes where people without GitHub send a zip.

**Contributors without GitHub** run `create` and `package`, then give the curator the zip (for example by e-mail) or the DOI of a Zenodo record holding
it, with written permission to publish. The curator adds it:

```text
plasbench submission add received.zip --received-via email --checkout ../plasbench-submissions --submitter "Contributor name" --permission-confirmed --open-pr
plasbench submission add 10.5281/zenodo.1234567 --checkout ../plasbench-submissions --submitter "Contributor name" --permission-confirmed --open-pr
```

`add` downloads only from Zenodo, checks the file against the record's size and checksum, verifies it as `ingest` does, writes the folder and an
`origins/` record, runs the repository's check, and opens a pull request only after confirmation. Without `--open-pr` it just writes the files. The
listing's Source column shows the DOI. Use the DOI of one version, not the "all versions" DOI. Once the repository variable `PLASBENCH_SUBMISSION_REPO` is set in PlasBench, the
**Sync external submissions** workflow re-validates every accepted folder each week and opens a pull request updating
[`EXTERNAL_SUBMISSIONS.md`](EXTERNAL_SUBMISSIONS.md); a maintainer merges it, and it ships with the next release. Run the same step by hand with
`plasbench benchmark sync-submissions --checkout <repository checkout> --repository <owner/name>`. A folder that no longer validates, is withdrawn or
repeats another is left out and named in the report. The rules are proposals until the curator confirms them.

## Panel releases: lifecycle

`plasbench panels draft <panel.json> 1.1.0` starts a candidate with counted strata. Before it can be locked it states a curator, rights, a selection report
and limitations, holds no TODO, local path or e-mail address, and its lock is then recorded in `cohorts/panels/releases.tsv`. A recorded release whose lock
is removed or replaced is invalid and cannot be relocked. `plasbench panels validate --online` also asks the cited sources whether they answer.

## Baselines, holdouts, gate and rehearsal

```text
plasbench benchmark baseline create --panel <panel.json> --results-dir results --name v0.5.8
plasbench benchmark baseline compare old.json new.json
plasbench benchmark exposure audit --holdout /secure/holdout.tsv --panel name@1.0.0 --key-file /secure/key --database db=accessions.txt --log /secure/access.jsonl --actor "Steward" --out /secure/audit.json
plasbench benchmark policy
plasbench benchmark metric-cards
plasbench benchmark gate
plasbench benchmark rehearsal --out rehearsal.json
```

- A baseline records the identities a result depends on; `compare` sorts differences into input, tool, database, metric and code, and flags a change none explains.
- The exposure audit reads a holdout kept outside the PlasBench folder, redacts sample identities, and answers `unknown` when a list is missing. It is not access control, and no blind holdout exists.
- A run with a declared public panel writes `benchmark.panel_summary.tsv` and `benchmark.panel_bundle.json`, shown in the report with denominators; means over small strata are withheld.
- The release gate and rehearsal are described in [`RELEASE_CHECKLIST_EXTERNAL.md`](RELEASE_CHECKLIST_EXTERNAL.md); metric definitions in [`METRIC_CARDS.md`](METRIC_CARDS.md); decisions in [`EXTERNAL_BENCHMARK_PROTOCOL.md`](EXTERNAL_BENCHMARK_PROTOCOL.md).

## Reading the evidence correctly

- A locked panel proves the recorded files match those digests. It does not prove representativeness, truth quality, independence, or rights to redistribute the data.
- `public_regression` results are reproducibility evidence on named public data. They do not become independent because a new panel version was assigned.
- A valid submission proves the declared bundle is structurally consistent with the supplied public panel and its hashes. It does not prove the tool produced those outputs or that a metric is comparable.
- Adapter fixture checks and real-binary checks are separate evidence. A stand-in fixture must never be described as a real-tool run.
- The real-tool workflow covers `mob_recon`, `platon`, and `plasmidspades` weekly, on request, and on version tags. On a tag, the database-backed checks fail while the MOB-suite and Platon database digests remain unpinned. The release workflow's gate requires current passing records, reviewed and committed, and pinned database digests for the release-supported tools, so no release publishes until they exist or a named, time-bounded waiver covers them. Other integrations still lack real-binary coverage; see [`test/real_tools/records/README.md`](../test/real_tools/records/README.md).
- Cohort strata must include denominators and unknown values. Do not remove samples with missing metadata without a documented rule.
- Keep isolate tracks, binning, sequence reassembly, classification, and metagenomics as distinct tasks in any comparison or summary.
- Binning metric status is tracked separately from formula/rankability in [`METRIC_AUDIT.md`](METRIC_AUDIT.md); use `plasbench metric-audit list` before interpreting clustering diagnostics.

## Current releases and limitations

| Panel ID | Release | Status | Task | Evaluable / source population | Intended interpretation |
|---|---:|---|---|---:|---|
| `teixeira2025-detection` | 1.0.1 | public regression | classification | 5 / 250 | Public paper comparison subset |
| `teixeira2025-reconstruction` | 1.0.1 | public regression | sequence reassembly | 5 / 250 | Separate task panel, same evaluable samples |
| `plaseval-ecoli53-binning` | 1.0.1 | public regression | binning reconstruction | 53 / 53 | Single-species paper replication |
| `opbi-independent-classification` | 1.0.0 | public regression | classification | 140 / 140 | OPBI cohort, truth independent of the reads |
| `opbi-independent-binning` | 1.0.0 | public regression | binning reconstruction | 140 / 140 | Same isolates |
| `opbi-independent-reassembly` | 1.0.0 | public regression | sequence reassembly | 140 / 140 | Same isolates |
| `opbi-negative-controls` | 1.0.0 | public regression | classification | 136 / 136 | Plasmid-free controls; false positives |

Each panel also keeps its locked 1.0.0 release, which covers only the manifest and cohort sheet. Use 1.0.1, which also locks the listed evidence files; the samples are the same.

There is no operational blind holdout in this release, no hosted portal and no access-control service. The exposure audit, access log and submission states are local checks and records; storage, custody and stewardship are people's decisions.
