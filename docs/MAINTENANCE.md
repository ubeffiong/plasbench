# Maintenance, releases and operations

## Release channels

| Channel | Tag | Entry condition |
|---|---|---|
| Development | none | Any commit on a branch |
| Alpha | `vX.Y.Z-alpha.N` | CI green |
| Release candidate | `vX.Y.Z-rc.N` | Feature freeze met for the scope; release gate passes |
| Stable | `vX.Y.Z` | Candidate unchanged for one cycle; clean-machine install; an archived run rebuilt by someone else |

No stable release has been made yet. The release workflow runs the release gate and the whole CI suite before publishing.

## Compatibility and deprecation

* Tools, tracks, evidence tiers and databases: [COMPATIBILITY](COMPATIBILITY.md).
* A tool, setting or column is deprecated in one minor release (with a notice) and removed no earlier than the next.
* A deprecated adapter is never silently changed in meaning; a new behaviour gets a new name.
* Scoring: [SCORING_CHANGES](SCORING_CHANGES.md).

## Runbooks

| Event | Steps |
|---|---|
| A tool releases a new version | Run the *Real tools* workflow; read the record; update pins, the registry and [COMPATIBILITY](COMPATIBILITY.md) in one commit |
| A database releases a new version | Download; verify against the publisher's checksum; update `config/download_checksums.tsv` and `tool_database_releases.tsv` (date, record, version); run `test_database_record_consistency.py` |
| A tool disappears or stops installing | Keep its record and pins; mark it unsupported in the registry; do not delete published results |
| A dependency breaks an environment | Install from the lock (`env/environment.lock.yml`); change the lock only with a passing real-tool record |
| The weekly installation proof fails | Open an issue the same week; a release waits until it passes |
| A scoring defect is found | Stop quoting affected results; fix with a failing test; follow [SCORING_CHANGES](SCORING_CHANGES.md); tell running evaluators |
| A run is interrupted | Repeat the same command; finished work is reused by fingerprint |
| Disk or memory exhaustion | `plasbench diagnose`, `disk-usage`, `clean`; resource failures are classified and reported |

## Monitoring

Runs write heartbeats and an event stream (`run_events.jsonl`); `plasbench status` reads them. Scheduled workflows check
real tools and installation weekly. There is no alerting service; the maintainer reads the workflow results.

## Support and ownership

One maintainer. Issues on GitHub; security reports as in [SECURITY](../SECURITY.md). A second maintainer and a domain
curator are **open**: [GOVERNANCE](GOVERNANCE.md) requires two reviewers for a public cohort release, so none can be made
until then.

## Trust model

PlasBench runs external programs and user manifests with your permissions. Add a user tool only from a source you trust;
its command and manifest checksum are printed before it runs. Do not use it for patient-linked data without your
institution's approval, and keep the AI help off where data may not leave the machine.
