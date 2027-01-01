# Release checklist: the next release after v0.6.3

A working checklist, to be copied into the release's own tracking issue and ticked there. It adds to [RELEASE_CHECKLIST_EXTERNAL.md](RELEASE_CHECKLIST_EXTERNAL.md) (the gate and rehearsal) and [RELEASING.md](../RELEASING.md) (tagging, Zenodo), and does not replace them. `<VERSION>` stands for the number chosen in section 1.

**Why a release is wanted.** v0.6.3 (6 December 2026, DOI 10.5281/zenodo.24899585) is 243 commits behind `main`. Since then: fixes that matter to pilot tasks (a resumed run counted every isolate as not completed; SPAdes and plasmidSPAdes were not given more memory when they stopped at their limit; the whole-repository audit and the review of the changes since v0.6.3), a test that failed over SSH on a cluster, and large additions (repeat-aware and mobile-element evaluation, the census, the cluster diagnostics). `main` still reports 0.6.3, so a report from `main` and one from the release cannot be told apart except by commit.

**No release is published until the tag is pushed.** The tag is the point of no return: a published GitHub Release, a GHCR image and a Zenodo DOI cannot be taken back. Everything before section 7 can be done, and redone, on your own computer.

## 1. Decisions that are the owner's (settle first)

| # | Decision | Notes | Decided |
|---|---|---|---|
| 1.1 | **The number.** | The standing rule is serial patch numbering, so **0.6.4**. | **Owner, 28 December 2026: first `v0.6.4-beta`, then changed to a stable release: tag `v0.6.4`.** The tag, the package version and the image tag are all `0.6.4` (`v0.6.4` for the tag and image). No suffix anywhere. |
| 1.2 | **The feature freeze** ([FEATURE_FREEZE.md](FEATURE_FREEZE.md)). | It is in force and forbids new analyses and report sections, which `main` now has. | **Owner, 28 December 2026: yes, freeze.** Recorded as: this release is frozen as the pilot release, and what is in it up to the tag (every change since v0.6.3, decision 2.0) is accepted as it stands; from the tag on only fixes, tests and documentation change, and a change to a number in `scores.tsv` or a rank needs the freeze's changelog entry and, once registered, a dated amendment. *This is my reading of "yes freeze"; the owner should correct it if "freeze" meant something else.* The release notes say plainly that the mobile-element and repeat-aware evaluation, the census and the cluster diagnostics were added after the freeze was written. |
| 1.3 | **Is this the pilot release?** | If yes, the PEAP package is rebuilt on it (section 10) and the pilot's own rule applies. | **Owner: yes.** A pilot release must be archived with a DOI (charter, precondition 1): see 1.7. |
| 1.4 | **Is this the registered commit?** | The registration plan says to register against scoring version 3.0 with the commit named. | **Recommended, not yet decided by the owner: yes.** Register on OSF after the tag and the trial run, before the first invitation (the charter requires it), naming this tag's commit and scoring 3.0. A later patch that changes no number needs no amendment; one that does needs a dated amendment. Section 9 lists what must be true first. |
| 1.5 | **Actions minutes.** | Pushing a `v*` tag starts `release.yml` (release gate and rehearsal, image build, GitHub Release). The monthly limit was nearly used up in December. | **Recommended: confirm the minutes are available (or that the month has reset) before section 7.** Do not run workflows by hand to test. |
| 1.6 | **The date.** | `CITATION.cff` and `codemeta.json` carry a release date. | **Use the tag's date.** |
| 1.7 | **Stable, not a beta (and the DOI).** | A beta tag would have made a GitHub pre-release with no cohort-data deposit and no platform updates, and whether Zenodo archives a pre-release is not settled ([Zenodo's GitHub integration help](https://support.zenodo.org/help/en-gb/24-github-integration), [one guide](https://dev.to/dmytronasyrov/github-release-to-zenodo-doi-265f) and [a Zenodo issue thread](https://github.com/tdwg/dwc/issues/48) disagree). | **Owner, 28 December 2026: make it a stable release.** `v0.6.4` is a normal release: the Zenodo software record gets a new version with a DOI (the pilot charter needs one), the cohort-data deposit and the daily platform checks apply, and `plasbench upgrade` offers it. **Because it is stable, it is also the latest release that everyone gets**, so anything not ready for general users has to be judged before the tag, not after. |

## 2. What goes in, and the state of `main`

**Decided (owner, 28 December 2026): everything merged after v0.6.3, nothing left out.** `[Unreleased]` in the changelog is the release's content.

- [ ] No open pull request that belongs in the release (`gh pr list --state open`). Branches that are committed but unpushed are named and either merged or left out on purpose (at the time of writing: `feat/hpc-diagnostics`, the test-runner header, keep-going mode and issue-report Cluster section).
- [ ] Local `main` equals `origin/main` (`git fetch && git status`), and the working tree is clean.
- [ ] Work that belongs to other sessions or branches (`feat/is-phase5`, `stress-sheet-fix`) is not swept in by accident.
- [ ] The draft notes [releases/v0.6.4.md](releases/v0.6.4.md) match `[Unreleased]` and say what is provisional; its status line is replaced by the date at the tag.
- [ ] `[Unreleased]` in [CHANGELOG.md](../CHANGELOG.md) names every user-visible change, every contract, metric and report change, and every change to a number in `scores.tsv` or a rank, with the earlier results it affects (the freeze's rule for scoring changes). The recovery figures moved by `lost_below` are in it.

## 3. Test evidence (nothing is ticked on a green push alone)

**Decided (owner, 28 December 2026): yes, a clean full-suite run on `main` and a rerun on the cluster as a job.** The full suite did not run on `main` after #300 (several merges were pushed with the hook skipped by decision). It has to run now.

- [ ] **Full suite on `main`, in WSL or Linux, from a clean clone** with `PB_KEEP_GOING=1 PB_STATUS_FILE=... PB_LOG_FILE=... bash test/run_tests.sh` (this needs the cluster-diagnostics branch merged). Keep the log: its first lines name the commit. Every failure is fixed or explained in writing; a failure explained as flaky must be shown to pass alone (`test_job_survival.py` failed once under load and passed alone). `test_shard_selection.py` fails on native Windows only (it needs bash).
- [ ] **The same on the cluster that found the SSH bug**, as a job, as in [HPC_DIAGNOSTICS.md](HPC_DIAGNOSTICS.md). The 468 tests that never ran there have to run. Attach `pb_tests.log` and the status table.
- [ ] `REQUIRE_NO_SKIPS=1` with the expected skips listed (`REQUIRE_NO_SKIPS_EXCEPT`), as CI does: a missing `node` or `minimap2` must not hide a test.
- [ ] The demo end to end (`plasbench demo`) and its golden test pass; the report opens.

## 4. The release gate ([RELEASE_CHECKLIST_EXTERNAL.md](RELEASE_CHECKLIST_EXTERNAL.md))

Run each locally before tagging; `release.yml` runs the gate and rehearsal again and publishes nothing if either fails.

- [ ] `plasbench benchmark rehearsal --out rehearsal.json` passes.
- [ ] `plasbench benchmark gate` passes, or every exception is a visible waiver in `config/release_waivers.tsv` (reason, approver, expiry within 90 days); the gate prints each one, and each goes into the release notes.
- [ ] `plasbench panels validate` passes; `plasbench panels validate --online` is run and its result recorded (it does not block).
- [ ] Real-run records under `test/real_tools/records/` are not older than `real_record_max_age_days`. Records now exist, from local runs on 29 December 2026 and awaiting a person's review (`REVIEWS.tsv`), for gplas2_mob, geNomad, RFPlasmid and PlasmidEC, and for PlasmidHunter, PlaScope, plASgraph2 and gplas2_external; the first gplas2_external record failed because stage 4 gave gplas the raw SPAdes graph; that is fixed and the rerun record passes. Say in the release notes which of these were reviewed and that none is in the weekly workflow.
- [ ] `docs/AUDIT_2026_11_17_STATUS.md` and [REVIEW_STATUS.md](REVIEW_STATUS.md) are current, with an owner for what remains.
- [ ] The release notes say what is **provisional**: the mobile-element recovery, linkage, placement and map figures (two hand checks, 30 of 30 on the first isolate after the check's rules were adjusted, 25 of 30 on the second with the rules unchanged; no person has filled in `person_agree`; no second *E. coli*), and the three census replicons still labelled REVIEW.

## 5. Bump the version (one commit, `[skip ci]`)

`pyproject.toml` is the source; `test/test_doc_versions.py` fails when the others disagree. The tag is `v0.6.4`, so the package version is `0.6.4` in every file. Change each of these from 0.6.3 to `0.6.4`:

| File | What |
|---|---|
| `pyproject.toml` | `version` |
| `plasbench/__init__.py` | `__version__` |
| `CITATION.cff` | `version`, and `date-released` to the tag's date |
| `codemeta.json` | `version` and `dateModified` |
| `galaxy/macros.xml` | `@TOOL_VERSION@` |
| `workflows/cwl/aggregate.cwl`, `concat_scores.cwl`, `metagenomics-score.cwl`, `score.cwl` | the `dockerPull` tag (`ghcr.io/ubeffiong/plasbench:v0.6.4`) and, in `aggregate.cwl` and `score.cwl`, the `version` list (`0.6.4`) |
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

A green workflow does not prove publication: a job without its secret passes and sends nothing. Read each platform's own listing, or run `python python/verify_platforms.py --version 0.6.4`, and write one line per platform: the version seen, or "not there yet" and why.

**This is a stable release, so every platform is expected to show 0.6.4**, including the Zenodo software record (new DOI), the cohort-data deposit, GHCR (`v0.6.4`; `latest` is still never cited), GitHub Release assets, Bioconda/BioContainers, bio.tools, the Galaxy Tool Shed and WorkflowHub. Your standing order applies: a platform with no 0.6.4 gets a written reason and a plan, not a pass.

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

## 9. Registration on OSF (recommended: yes, in this order)

Should the owner register on OSF? **Yes: the pilot cannot invite anyone until the protocol is registered** (charter, precondition 2), and the project's own order is "set up, trial run, send back the measurements, register, and only then run the cohort and the negative controls" ([COHORT_RUN.md](COHORT_RUN.md)). But not yet: what is still missing, from [REGISTRATION_PLAN.md](REGISTRATION_PLAN.md) and [REVIEW_STATUS.md](REVIEW_STATUS.md):

- [ ] **The trial run** of four isolates (`docs/registration/trial-isolates.tsv`): run 1 (28 December 2026, [record](registration/trial-run-1-2026-12-28.md)) was not clean (one isolate not assembled, three of 18 tool runs failed). Runs 2 and 3 (28 to 30 December, [record](registration/trial-run-2-2026-12-29.md)) assembled all four isolates and left one failed tool run of 24, the gplas2 "no plasmid" message, whose correction is in the code but not yet seen in a run. A clean run on rebuilt environments and verified databases, with its time and disk measurements recorded, is still needed (P0.5, P0.6). The OSF wording is in [osf-trial-paragraph.md](registration/osf-trial-paragraph.md).
- [ ] The note in `config/tool_config_provenance.tsv` that the registry and checksum tables name different MOB-suite database records is settled.
- [ ] The gplas2 seed decision is confirmed with the gplas2 author, as the plan says.
- [ ] The tag `v0.6.4` exists, so its commit can be named.

Then register:

- [ ] The protocol names the tag and its commit and the scoring version (3.0, [SCORING_CHANGES.md](SCORING_CHANGES.md)); the registered tool set (Platon, geNomad, MOB-recon, gplas2, plasmidSPAdes) and the cohort lock files match that commit.
- [ ] The mobile-element and repeat-aware results stay **exploratory and outside the registration**: they were designed and first seen on two evaluation-study isolates before registration, with check rules adjusted after the first. Say so in the protocol and do not list them as registered hypotheses or endpoints.
- [ ] [REGISTRATION_PLAN.md](REGISTRATION_PLAN.md) "What had been seen before registration" is complete (the two evaluation-study isolates, the census, the REVIEW replicon checks and the earlier runs), and the OSF text repeats it.
- [ ] No registered or held-out isolate was run.
- [ ] Record the OSF and Zenodo links in [PROTOCOL_REGISTRATION.md](PROTOCOL_REGISTRATION.md); only then do the hypotheses change from `confirmed` to `registered`.
- [ ] After registration nothing changes between the tag and the cohort run except documentation that does not touch a number; a scoring change needs a dated amendment.

Why not register before the tag: the protocol would name a commit that does not exist. Why not wait for the pilot to finish: the charter requires registration before the first invitation, so that nothing a participant sees can shape the protocol.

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
