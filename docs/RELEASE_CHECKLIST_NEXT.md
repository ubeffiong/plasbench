# Release checklist: the next release after v0.6.3

A working checklist, to be copied into the release's own tracking issue and ticked there. It adds to [RELEASE_CHECKLIST_EXTERNAL.md](RELEASE_CHECKLIST_EXTERNAL.md) (the gate and rehearsal) and [RELEASING.md](../RELEASING.md) (tagging, Zenodo), and does not replace them. `<VERSION>` stands for the number chosen in section 1.

**Why a release is wanted.** v0.6.3 (6 December 2026, DOI 10.5281/zenodo.24899585) is 243 commits behind `main`. Since then: fixes that matter to pilot tasks (a resumed run counted every isolate as not completed; SPAdes and plasmidSPAdes were not given more memory when they stopped at their limit; the whole-repository audit and the review of the changes since v0.6.3), a test that failed over SSH on a cluster, and large additions (repeat-aware and mobile-element evaluation, the census, the cluster diagnostics). `main` still reports 0.6.3, so a report from `main` and one from the release cannot be told apart except by commit.

**No release is published until the tag is pushed.** The tag is the point of no return: a published GitHub Release, a GHCR image and a Zenodo DOI cannot be taken back. Everything before section 7 can be done, and redone, on your own computer.

## 1. Decisions that are the owner's (settle first)

| # | Decision | Notes | Decided |
|---|---|---|---|
| 1.1 | **The number.** | The project's standing rule is serial patch numbering (0.6.1, 0.6.2, 0.6.3, so **0.6.4**) unless the owner says otherwise. This release carries features and a scoring-version change, so 0.7.0 would also be defensible. Pick one and use it everywhere below. | |
| 1.2 | **The feature freeze** ([FEATURE_FREEZE.md](FEATURE_FREEZE.md)). | It is in force and forbids new analyses and report sections, which `main` now has. Either record a dated decision to lift it (and say what replaces it), or state in the release notes which additions are outside the freeze's meaning and why. Do not release silently across it. | |
| 1.3 | **Is this the pilot release?** | If yes, the PEAP package is rebuilt on it (section 8) and the pilot's own rule applies: after the freeze of the pilot release, only fixes, tests and documentation change. | |
| 1.4 | **Is this the registered commit?** | The registration plan says to register against scoring version 3.0 with the commit named. If this release is that commit, section 9 applies and nothing may change between the tag and the registration. | |
| 1.5 | **Actions minutes.** | Pushing a `v*` tag starts `release.yml` (release gate and rehearsal, image build, GitHub Release, cohort-data deposit, WorkflowHub). The monthly limit was nearly used up in December. Confirm there is room before section 7, or choose a date after the limit resets. Do not run workflows by hand to test. | |
| 1.6 | **The date.** | `CITATION.cff` and `codemeta.json` carry a release date; use the tag's date. | |

## 2. What goes in, and the state of `main`

- [ ] No open pull request that belongs in the release (`gh pr list --state open`). Branches that are committed but unpushed are named and either merged or left out on purpose (at the time of writing: `feat/hpc-diagnostics`, the test-runner header, keep-going mode and issue-report Cluster section).
- [ ] Local `main` equals `origin/main` (`git fetch && git status`), and the working tree is clean.
- [ ] Work that belongs to other sessions or branches (`feat/is-phase5`, `stress-sheet-fix`) is not swept in by accident.
- [ ] `[Unreleased]` in [CHANGELOG.md](../CHANGELOG.md) names every user-visible change, every contract, metric and report change, and every change to a number in `scores.tsv` or a rank, with the earlier results it affects (the freeze's rule for scoring changes). The recovery figures moved by `lost_below` are in it.

## 3. Test evidence (nothing is ticked on a green push alone)

The full suite did not run on `main` after #300 (several merges were pushed with the hook skipped by decision). It has to run now.

- [ ] **Full suite on `main`, in WSL or Linux, from a clean clone** with `PB_KEEP_GOING=1 PB_STATUS_FILE=... PB_LOG_FILE=... bash test/run_tests.sh` (this needs the cluster-diagnostics branch merged). Keep the log: its first lines name the commit. Every failure is fixed or explained in writing; a failure explained as flaky must be shown to pass alone (`test_job_survival.py` failed once under load and passed alone). `test_shard_selection.py` fails on native Windows only (it needs bash).
- [ ] **The same on the cluster that found the SSH bug**, as a job, as in [HPC_DIAGNOSTICS.md](HPC_DIAGNOSTICS.md). The 468 tests that never ran there have to run. Attach `pb_tests.log` and the status table.
- [ ] `REQUIRE_NO_SKIPS=1` with the expected skips listed (`REQUIRE_NO_SKIPS_EXCEPT`), as CI does: a missing `node` or `minimap2` must not hide a test.
- [ ] The demo end to end (`plasbench demo`) and its golden test pass; the report opens.

## 4. The release gate ([RELEASE_CHECKLIST_EXTERNAL.md](RELEASE_CHECKLIST_EXTERNAL.md))

Run each locally before tagging; `release.yml` runs the gate and rehearsal again and publishes nothing if either fails.

- [ ] `plasbench benchmark rehearsal --out rehearsal.json` passes.
- [ ] `plasbench benchmark gate` passes, or every exception is a visible waiver in `config/release_waivers.tsv` (reason, approver, expiry within 90 days); the gate prints each one, and each goes into the release notes.
- [ ] `plasbench panels validate` passes; `plasbench panels validate --online` is run and its result recorded (it does not block).
- [ ] Real-run records under `test/real_tools/records/` are not older than `real_record_max_age_days`. Check whether records exist for the tools whose failures on a real run were fixed in December (gplas2, geNomad, RFPlasmid, PlasmidEC); if not, say so in the release notes.
- [ ] `docs/AUDIT_2026_11_17_STATUS.md` and [REVIEW_STATUS.md](REVIEW_STATUS.md) are current, with an owner for what remains.
- [ ] The release notes say what is **provisional**: the mobile-element recovery, linkage, placement and map figures (two hand checks, 30 of 30 on the first isolate after the check's rules were adjusted, 25 of 30 on the second with the rules unchanged; no person has filled in `person_agree`; no second *E. coli*), and the three census replicons still labelled REVIEW.

## 5. Bump the version (one commit, `[skip ci]`)

`pyproject.toml` is the source; `test/test_doc_versions.py` fails when the others disagree. Change each of these from 0.6.3 to `<VERSION>`:

| File | What |
|---|---|
| `pyproject.toml` | `version` |
| `plasbench/__init__.py` | `__version__` |
| `CITATION.cff` | `version`, and `date-released` to the tag's date |
| `codemeta.json` | `version` and `dateModified` |
| `galaxy/macros.xml` | `@TOOL_VERSION@` |
| `workflows/cwl/aggregate.cwl`, `concat_scores.cwl`, `metagenomics-score.cwl`, `score.cwl` | the `dockerPull` tag (`ghcr.io/ubeffiong/plasbench:v<VERSION>`) and, in `aggregate.cwl` and `score.cwl`, the `version` list |
| `recipes/bioconda/meta.yaml` | `version`; its `sha256` only **after** the release archive exists (section 7), in a follow-up commit |
| `CHANGELOG.md` | rename `[Unreleased]` to `[<VERSION>] - <date>` and open a fresh empty `[Unreleased]`; the test requires an entry for the version |
| `docs/SCIENTIFIC_GUIDE.md` | the version it names |
| Issue templates (`.github/ISSUE_TEMPLATE/*.yml`) | the `plasbench 0.6.3` placeholder (cosmetic) |
| `.github/workflows/workflowhub-upload.yml` | the example tag in the input description (cosmetic) |
| `docs/publishing/f1000research-software-tool-article.md` | the version and DOI it describes (the DOI is known only after section 7) |

After editing: `git grep -n "0\.6\.3"` and read every remaining hit; some are rightly historical (the changelog, `docs/seen_before_registration/`, `audit/`, `env/gplas2.pip.txt` is an unrelated `pycosat` pin). Then regenerate what depends on the version: `python python/build_implementation_catalogue.py`, `python python/build_ai_kb.py`, `python -m plasbench commands --write docs/COMMANDS.md`, `python python/build_capabilities.py`, `python python/report_inputs.py --write-doc`, and run `test_doc_versions.py`, `test_docs_consistency.py`, `test_ai_kb.py`.

## 6. Build and try the archive locally, before the tag

- [ ] `bash scripts/make_release.sh` writes `dist/plasbench-<VERSION>.tar.gz` and its `.sha256`; `sha256sum -c` prints `OK`.
- [ ] In an empty folder, on a machine that has never had PlasBench: extract the archive, install from it (`install_latest.sh --archive ...`), `plasbench --version` prints `<VERSION>`, `plasbench demo` opens a report. This is task T1 of the pilot; do it exactly as the pilot guide says.
- [ ] `plasbench upgrade` from v0.6.3 to the new archive keeps studies, settings and databases (the data folder is outside the program folder) and the old release folder is left in place for rollback.
- [ ] If Docker is available, build the image locally and run `plasbench --version` in it. `latest` is never cited.
- [ ] The SBOM can be made (`plasbench analysis make-sbom`) and opens.

## 7. Tag (owner only)

- [ ] Decisions 1.1 to 1.6 are settled and written in the tracking issue.
- [ ] Sections 2 to 6 are ticked with their evidence attached.
- [ ] `git tag -a v<VERSION> -m "PlasBench <VERSION>"` on the commit that passed section 3, then `git push origin v<VERSION>`. Never tag a commit that was not tested. If a fix is needed after the tag is pushed, it is a new version, not a moved tag.
- [ ] Watch `release.yml` finish once, without polling: the release gate and rehearsal, the GHCR image, the GitHub Release with `plasbench-<VERSION>.tar.gz`, its `.sha256` and the SBOM, the cohort-data deposit, WorkflowHub.

## 8. After the tag: every platform got it (standing order)

A green workflow does not prove publication: a job without its secret passes and sends nothing. Read each platform's own listing, or run `python python/verify_platforms.py --version <VERSION>`, and write one line per platform: the version seen, or "not there yet" and why.

| Platform | Check | How it gets there |
|---|---|---|
| GitHub Release | the archive, `.sha256` and SBOM are attached; the checksum matches the local one | `release.yml` |
| GHCR | the tag `v<VERSION>` pulls and `plasbench --version` prints `<VERSION>` | `release.yml` |
| Zenodo software archive | a new version of the record appears with a new DOI | Zenodo's GitHub integration; if it does not, see RELEASING.md |
| Zenodo cohort data | a new version of the dataset record | `zenodo-upload.yml` (needs `ZENODO_TOKEN`) |
| Bioconda and BioContainers | the bot's version-update pull request exists; put the real `sha256` of the archive into `recipes/bioconda/meta.yaml` | Bioconda's bot, then a person |
| bio.tools | the entry shows `<VERSION>` | `publish-platforms.yml` (needs its secrets) |
| Galaxy Tool Shed | the wrappers show `<VERSION>` (they can go out only after Bioconda has the package, days later) | `publish-platforms.yml` |
| WorkflowHub | a new version of the workflow | `release.yml` (needs its token and workflow id) |

- [ ] Put the new software DOI where the old one is named: the README badge uses the concept DOI (it does not change), but `docs/publishing/f1000research-software-tool-article.md`, the PEAP package and the pilot invitation name a version DOI.
- [ ] Open an issue for any platform that is behind, and say so in the release notes.

## 9. Registration (only if this is the registered commit)

- [ ] The protocol names the tag and its commit and the scoring version (3.0, [SCORING_CHANGES.md](SCORING_CHANGES.md)).
- [ ] The note in `config/tool_config_provenance.tsv` that the registry and checksum tables name different MOB-suite database records is settled first.
- [ ] [REGISTRATION_PLAN.md](REGISTRATION_PLAN.md) "What had been seen before registration" is complete (it lists the results seen on the two evaluation-study isolates, the census, the REVIEW replicon checks and the earlier runs), and the OSF text repeats it.
- [ ] No registered or held-out isolate was run, and the cohort lock files match the commit.
- [ ] Nothing changes between the tag and the registration, except documentation that does not touch a number.

## 10. The Pilot Package (PEAP), if this is the pilot release

Nobody should hold the old package. Check that before anything else: look at the pilot sign-up issues and the access requests on the restricted Zenodo record. If anyone has the v0.6.3 package, tell them it is superseded and by what.

Files and lines that name v0.6.3 and change:

| Where | What changes |
|---|---|
| `docs/initiative/peap/PACKAGE.md` (the table rows for `PACKAGE_MANIFEST.md`, the pilot release and the T6 archive) | the release name, DOI and "built and tested" notes; the T6 archive is of the new version's demo run |
| `docs/initiative/peap/PILOT_GUIDE.md` (the `PKG` example, the install commands with `plasbench-0.6.3.tar.gz`, the `--version` check, the T6 rebuild commands) | every `0.6.3` |
| `docs/initiative/PEAP_CHARTER.md` (precondition 1 "One pilot release is frozen") and `docs/initiative/peap/INVITATION.md` | the release named and the date the pilot starts |
| the package itself (not kept in the repository) | `PACKAGE_MANIFEST.md` (release name, commit, checksum), `checksums.txt`, the release `.tar.gz`, `.sha256` and SBOM copied from the new release's assets, `t6_archive/run-archive.zip` rebuilt from the new demo run, a new version of the restricted Zenodo record |

- [ ] The T6 manifest digest is sent in a separate message and never put inside the package.
- [ ] Do the pilot as a participant would, from the zipped package only: T1 (install and demo within an hour) and T6 (the rebuild reports every row reproduced; the previous package reproduced 32 rows).
- [ ] Freeze the pilot release formally (the charter's precondition 1) and say what the freeze allows.
- [ ] The charter's other preconditions stand: the protocol registered externally before the first invitation, and participants using public data only.

## 11. After everything

- [ ] The tracking issue holds the evidence of sections 3, 4, 6, 8 and 10, with the commit, the platform table, and every waiver.
- [ ] The "Platforms behind" issue is closed or each platform has an owner.
- [ ] `main` is on `<VERSION>` plus the next `[Unreleased]`; the HPC is upgraded from the tagged release (`plasbench upgrade`, or `git checkout v<VERSION>`), not from `main`, and the suite is run there once more, as in [HPC_DIAGNOSTICS.md](HPC_DIAGNOSTICS.md).

## What this checklist cannot decide

Whether the feature freeze should be lifted, whether a release with provisional mobile-element figures is the right one to call the pilot release, and whether to wait for the second *E. coli* hand check and a person's `person_agree` before releasing. Those are the owner's; the checklist only makes them visible.
