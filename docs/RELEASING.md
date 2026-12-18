# Releasing PlasBench

This repository contains the files needed to publish PlasBench, but publishing
requires maintainer-owned accounts and cannot be performed from a source checkout.
The committed Linux lock is generated from the pinned
`mambaorg/micromamba@sha256:e3797091302382ea841498bc93a7b0a50f7c1448333d5e946d2d1608d0c5f43d`
base image; update it only through `env/lock_environment.sh`.

## One-time setup

1. The canonical source repository is `ubeffiong/plasbench`.
2. Create a Quay repository or use the GitHub Container Registry image published by the
   release workflow; replace `YOUR_QUAY_NAMESPACE` in `galaxy/plasbench_score.xml`.
3. Fork `bioconda-recipes`, copy `recipes/bioconda/` to `recipes/plasbench/` there, set the version and the SHA256 of the release archive
   (the value in `plasbench-<version>.tar.gz.sha256` on the GitHub Release), then open the Bioconda pull request.
   BioContainers builds and publishes the container (quay.io/biocontainers/plasbench) from that recipe automatically once it is merged.
4. Create a Galaxy Tool Shed account, copy `galaxy/.shed.yml.example` to `.shed.yml`,
   replace all placeholders, and publish after Planemo tests pass.

PlasBench does not publish to PyPI (removed after PyPI Trusted Publishing
never actually succeeded -- see `RELEASING.md` at the repo root for why).
The GitHub Release archive is the Python-package distribution.

## Channels: release candidates and stable releases

A tag `v<version>-rc<N>` (for example `v0.6.0-rc1`) is a release candidate: the same workflow runs, and the GitHub Release should be marked as a pre-release.
Use a candidate for every release that changes scoring (`SCORING_VERSION`, `docs/SCORING_CHANGES.md`) or a registered setting, give outside users and the external
evaluator the candidate for at least a week, and tag the stable release from the same commit only if no defect was reported. A stable tag is never moved.
The package version in `pyproject.toml` stays the plain `x.y.z`; the suffix lives in the tag only.

## What each release carries

* `plasbench-<version>.tar.gz` and its SHA-256.
* `plasbench-<version>.sbom.cdx.json`: the CycloneDX bill of materials of the pinned environment and base image (`python/make_sbom.py`). It is not a vulnerability scan.
* A signed provenance attestation for both files. Check one with `gh attestation verify plasbench-<version>.tar.gz --repo ubeffiong/plasbench`; it names
  the commit and workflow that built it.

## Withdrawing a release (rollback)

1. Say so first: edit the GitHub Release text to start with "Withdrawn: <reason>, use <version>" and mark it as a pre-release so it stops being "latest".
2. Never delete the tag or the archive: results already cite their checksum, and a deleted file cannot be checked. A Zenodo version stays and gets a note.
3. Cut a fixed patch release the normal way (candidate first when scoring is affected). If scoring was wrong, add a section to `docs/SCORING_CHANGES.md` naming the
   affected versions and which results must be re-scored (`plasbench analysis archive-run rebuild` re-scores an archive from its own files).
4. If a database or tool pin was wrong, correct `config/download_checksums.tsv` or `config/tool_database_releases.tsv` in the same patch release and record the earlier value in the changelog.

## Release sequence

1. Update `plasbench/__init__.py` and `pyproject.toml` to the same version.
   Then run `python3 python/sync_publishing_versions.py` (bio.tools entry, the CWL workflow's image tags and the Galaxy version token);
   `test/test_publishing.py` fails if any of them names another version.
2. When dependencies change, regenerate and review the committed explicit lock:
   `bash env/lock_environment.sh`. Docker builds consume this lock and do not
   solve `environment.yml` at build time.
3. Run `python -m pip install --no-deps .`, `plasbench test`, and `plasbench demo`.
4. Build locally with `docker build -t plasbench:<version> .`.
5. Commit, tag `v<version>`, and push the tag. The GitHub release workflow builds and
   pushes the GHCR image, then publishes the GitHub Release.
6. Zenodo, Bioconda (after the first recipe is merged), bio.tools and the Galaxy Tool Shed then update as described in
   [Automatic updates](publishing/README.md#automatic-updates). The first submissions are made from that immutable tag.
   Put the release archive's SHA-256 (`plasbench-<version>.tar.gz.sha256` on the GitHub Release) into `recipes/bioconda/meta.yaml`, rebuild the WorkflowHub package with
   `python3 python/make_workflow_crate.py` (writes `dist/plasbench-score.crate.zip`) and update the bio.tools entry from `docs/publishing/biotools.json`.
   Each platform, what is ready and what only the maintainer can do: `docs/publishing/README.md`.
7. Connect this GitHub repository to Zenodo, create a GitHub release from the
   verified cohort tag, and archive it. Zenodo reads `.zenodo.json` and mints
   the DOI; record that DOI in the release notes and cohort README. Do not add
   a placeholder DOI to scientific output.

## Docker use

```bash
docker build -t plasbench:local .
scripts/docker_run.sh plasbench demo
docker run --rm -v "$PWD/config:/work/config:ro" -v "$PWD/data:/work/data" \
  -v "$PWD/logs:/work/logs" -v "$PWD/results:/work/results" plasbench:local \
  plasbench --project-root /opt/plasbench run --samples /work/config/accessions.tsv
```

For a provenance-bearing run, use `scripts/docker_run.sh` in place of the
plain `docker run` command (add the same bind mounts before the image). It
passes the locally inspected immutable image digest into `run_manifest.json`.

The final command needs the Platon database mounted under `/work/data/db/platon/db`
when Platon is enabled. The image does not embed this large mutable database.
