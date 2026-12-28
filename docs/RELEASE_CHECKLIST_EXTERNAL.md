# Release checklist: external benchmark program

Run this with the general release steps in `docs/RELEASING.md`. For the release that follows v0.6.3 (decisions, test evidence, version bump, platform check, registration and the PEAP package), use [RELEASE_CHECKLIST_NEXT.md](RELEASE_CHECKLIST_NEXT.md).

| # | Check | Command | Blocks the release |
|---|---|---|---|
| 1 | Rehearsal passes | `plasbench benchmark rehearsal --out rehearsal.json` | yes |
| 2 | Release gate passes, or every exception is a visible waiver | `plasbench benchmark gate` | yes (`release.yml`, job `gate`) |
| 3 | Panel releases and ledger | `plasbench panels validate` | yes (in the rehearsal) |
| 4 | Cited sources still answer | `plasbench panels validate --online` | no; record the result |
| 5 | Baselines compared with the last release, where real runs exist | `plasbench benchmark baseline compare OLD NEW` | unexplained change: yes |
| 6 | Decisions ratified before the protocol or a blind claim is announced | `plasbench benchmark policy --require-ratified` | for those claims |
| 7 | Changelog names contract, metric and report changes | | yes |
| 8 | Audit status updated with evidence and an owner for what remains | `docs/AUDIT_2026_11_17_STATUS.md` | yes |

## Clearing the release gate

1. Run the **Real tools** workflow. Download its record artifacts, read the summaries and logs, and commit the passing records under
   `test/real_tools/records/`. A record is evidence for one run; it expires after `real_record_max_age_days`.
2. Pin each database in `config/download_checksums.tsv` with the SHA-256 and byte count of a download you verified against the publisher.
3. If an item cannot be met, a person who may approve it adds a row to `config/release_waivers.tsv` (reason, approver, expiry within 90 days).
   The gate prints every waiver; copy it into the release notes.

## Migration notes

- **Submission contract 1.0** is the first version. Bundles from the earlier unpublished draft need: every panel sample listed, an immutable
  `tool.source`, `producer` and `size_bytes` on each output, and the columns of `config/output_contracts.tsv`.
- `plasbench submission validate` exits `3` for a rejected bundle (`2` now means a wrongly written command) and prints a summary; `--json`
  prints the report.
- Panel releases 1.0.0 and 1.0.1 are recorded as `legacy` in `cohorts/panels/releases.tsv`. A new release must state curator, rights, a selection
  report and limitations before it can be locked (`plasbench panels draft`).
- A changed contract is a new major version with a migration note here and a test that reads the previous version.
