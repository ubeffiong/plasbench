# PlasBench Releases

This guide explains what a PlasBench release is, what users should download,
and what maintainers must verify before publishing one.

## For users

### Choose a distribution

| Need | Recommended distribution | What it includes |
| --- | --- | --- |
| A normal Linux/WSL installation | The checksum-verified GitHub release archive | Source, scripts, documentation, tests, and the CLI installer |
| A reproducible/container run | A versioned GHCR image | The packaged runtime environment; mount data and results from the host |
| A development or audit checkout | A signed/tagged Git commit | Source history and full project context |

PlasBench does not publish to PyPI. An earlier PyPI Trusted Publishing step
was removed after it never actually succeeded (`invalid-publisher`
on every attempt; the project was never reachable at
pypi.org/project/plasbench) -- see `RELEASING.md` for the history and how to
re-add it if a maintainer sets up a working trusted publisher.

Start with the latest verified release installer in [README.md](../README.md).
To reproduce a past analysis, replace `latest` with the exact release version
and retain the run manifest, cohort lock, tool/database versions, and command.

### Verify before installing

Every GitHub release contains these two assets:

```text
plasbench-<version>.tar.gz
plasbench-<version>.tar.gz.sha256
```

Download both and run `sha256sum -c plasbench-<version>.tar.gz.sha256`. It
must report `OK` before extraction. A checksum verifies transport integrity;
it does not make a benchmark result biologically validated.

For containers, prefer the immutable tag:

```bash
docker pull ghcr.io/ubeffiong/plasbench:v<version>
docker run --rm ghcr.io/ubeffiong/plasbench:v<version> plasbench --version
```

`latest` is convenient for exploration but may change. Do not cite it in a
protocol or publication.

### Upgrade and rollback

Run `plasbench upgrade` from an installed release to fetch and verify the
latest published archive. The shared data directory is outside the versioned
program directory, so databases, cohorts, and downloaded reads are reused.
The previous release directory is left untouched; switch back to it if a
newer version does not suit an existing study. See the upgrade section in
[README.md](../README.md#upgrade-an-existing-installation) for commands and
data-transfer guidance.

### What a release does not guarantee

A release validates the distribution and its documented automated tests. It
does **not** certify that any reconstructed sequence is closed, that one tool
is universally best, or that a synthetic demo represents a real cohort. Read
the report’s run manifest, cohort scope, tool execution health, and selection
confidence before using output downstream.

## Release contents

Each release is expected to publish:

1. A GitHub Release with a human-readable summary, comparison notes, known
   limitations, and links to installation, documentation, and the issue
   tracker.
2. A source archive and SHA-256 checksum.
3. A versioned GHCR container image and `latest` tag.
4. A source tag whose version matches `pyproject.toml`.
5. When configured, a Zenodo software archive and separately versioned cohort
   deposition.

The GitHub release page is the source of distribution assets. The changelog is
the concise version history; [RELEASING.md](../RELEASING.md) is the maintainer
procedure.

## For maintainers

### Before tagging

1. Set the same version in `pyproject.toml` and `plasbench/__init__.py`.
2. Add user-facing notes under `CHANGELOG.md`; describe scientific limits and
   compatibility changes, not only code files.
3. Run `bash test/run_tests.sh`, `bash scripts/make_release.sh`, and the
   container/demo checks in [RELEASING.md](../RELEASING.md).
4. Confirm `plasbench install-tools validate` reports full registry coverage.
5. Confirm the release archive excludes data, result folders, credentials, and
   local configuration.

### After publishing

1. Check that the GitHub Release contains both archive assets and that the
   checksum validates.
2. Check the versioned GHCR image is pullable.
3. Replace generic auto-generated release notes with a concise release summary
   when needed; include changes, upgrade guidance, known limitations, and
   links to `CHANGELOG.md` and `RELEASES.md`.
4. Record any Zenodo DOI only after Zenodo has actually published it.
5. Never modify a released source archive or silently move a release tag. Issue
   a patch release for source changes.

## Databases the release gate does not pin

The gate checks pins only for the databases of the release-supported tools (MOB-suite, Platon; plasmidSPAdes has none). These databases stay
**unpinned** on purpose, because no verified hash exists for them and none is invented (config/download_checksums.tsv, status `unpinned`): PLSDB
(no trusted default URL), geNomad, PLASMe, Plassembler, Bakta, Plasmer (no pinned source) and AMRFinderPlus (updated in place by `amrfinder -u`).
Results from those tools do not record which bytes the database held; `PLASBENCH_REQUIRE_CHECKSUMS=1` refuses them.

## Release gate details

- A real-run record must carry `database.source_archive_evidence.verified = true` (MOB-suite, Platon), a `plasbench_revision` that is the commit being
  released or an ancestor of it at most 150 commits earlier (`MAX_COMMITS_BEHIND` in `python/release_gate.py`), and measured values at or above their floors.
- `plasmidspades` is **smoke only** (`standard` column of `test/real_tools/expected.tsv`): on the CI fixture it recovered 0.099 of the plasmid, so its 0.05
  floor shows that the tool ran and returned part of the input, not that it is accurate. The gate prints it as such.
- A tag ending in `-alpha`, `-beta` or `-rc` (optionally followed by digits) publishes a GitHub pre-release and an image tagged with the version only, never `:latest`.
- Every waiver in `config/release_waivers.tsv` that is in force is written into the release body from the gate output (`release_gate.py --release-notes`).
- `zenodo-upload.yml` runs the gate on the released commit and its upload job needs it.
- Each release carries `plasbench-<version>.sbom.cdx.json` (CycloneDX-style, `python/make_sbom.py`) from the conda lock, the installed Python distributions and the workflow actions.
  **Open:** build provenance attestation (a signed statement of where and how the artifacts were built) is not produced; it needs a pinned attestation action
  whose commit SHA has been verified, or the platform's attestation service.

