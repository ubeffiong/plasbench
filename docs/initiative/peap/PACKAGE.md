# The PEAP Pilot Package, and how an accepted participant gets it

**Proposed · December 2026 · for the developer · part of the [PEAP charter](../PEAP_CHARTER.md)**

The **Pilot Package** is the one download a participant receives after they have filled in the sign-up form and been accepted. It makes the pilot repeatable: everyone works from the same release, the same instructions and the same return templates.

## 1. The flow

```text
Invitation  ->  Sign-up issue (peap-signup)  ->  Developer reads it  ->  Accepted?
                                                       |                    |
                                         waitlist / declined (said kindly)  v
                              Participant ID + Pilot Package link, as a reply on the issue
                                                       |
                       Participant works  ->  Bug reports (title "PEAP: ...")  ->  fixes
                                                       |
                              PEAP return issue + peap_return_<ID>.zip  ->  Pilot report
```

## 2. What is in the package

One folder, `plasbench-peap-<pilot release>/`, zipped as `plasbench-peap-<pilot release>.zip`.

| Item | In the package | Status today |
|---|---|---|
| `PILOT_GUIDE.md` | The participant guide | Written |
| `PEAP_CHARTER.md` | The terms (a copy of the charter at the pilot release) | Written |
| `RETURN_FILE_SPEC.md` and `return_template/` | How to return results; the two TSV templates | Written |
| `PACKAGE_MANIFEST.md` | The pilot release name, commit and checksum; what is available and what is not (`checksums.txt` holds the checksum of every other file) | **Made** for v0.6.3 on 8 December 2026 (a build record, not kept in the repository) |
| The PlasBench **pilot release** | The release `.tar.gz`, its `.sha256`, and its SBOM, copied from the release's assets | **Chosen: v0.6.3**, archive DOI 10.5281/zenodo.24899585. Freezing it formally (no changes during the pilot) still depends on the charter's other preconditions |
| The `public-v1` cohort sheet | Already in the release (10 isolates). The reads are downloaded from NCBI when the participant runs T3, so no data is shipped. | Exists |
| Archived run for T6 | `t6_archive/run-archive.zip`: the archive of the **v0.6.3 demo run** (synthetic data), made for the pilot, with its **manifest digest** sent in a separate message, never inside the package | **Built and tested**: from the packaged files, a rebuild reproduced all 32 rows and the manifest anchored. It is not the registered study (none exists yet; see [OUTSIDE_REBUILD.md](https://github.com/ubeffiong/plasbench/blob/main/docs/OUTSIDE_REBUILD.md)) |
| An optional prestaged data bundle (reads of `public-v1`) for participants with poor internet | Reads and a checksum list | **Not built**; size not measured. Decide per participant |

**Never in the package:** the registered study isolates, any holdout, any private or restricted data, any token or password, any participant's name.

## 3. Where it is hosted

Somewhere that can be downloaded without an account, with a checksum: a **Zenodo** deposit (preferred: it gives a DOI and fixes the content), or an asset on the pilot release's GitHub page. Do not publish the manifest digest for T6 with it.

**Published:** 8 December 2026 on Zenodo, as a **restricted** record (access is granted by the developer): <https://zenodo.org/records/24986012>, DOI 10.5281/zenodo.24986012. The package zip has SHA-256 `c37546b2b4a6a1b52b2f6bdf9fa8c1f484ffa8088e2a094b9469fc09de729a80`. It includes the appendix of commands in `PILOT_GUIDE.md`. The record is fixed: any change to the package means a new version and a new checksum.

Share the link and the package checksum **only in the reply to an accepted participant**, so the pilot stays invitation-based. For someone without GitHub, send the same link in your reply by message.

## 4. Making the package (developer checklist)

1. Freeze the pilot release (charter, section 3) and note its version, commit, archive DOI.
2. Make a folder `plasbench-peap-<version>/` and copy in: the files in the first rows of section 2, taken from `docs/initiative/peap/` and `docs/initiative/PEAP_CHARTER.md` at that commit, and the release assets.
3. Write `PACKAGE_MANIFEST.md`: release, commit, DOI, what is included, and "T6 archive: available / not yet available". Add the SHA-256 of every file:
   ```bash
   cd plasbench-peap-<version> && sha256sum $(find . -type f ! -name PACKAGE_MANIFEST.md | sort) > checksums.txt
   ```
4. Fill in the contact address and the time and disk estimates in `PILOT_GUIDE.md` and `INVITATION.md` **only if measured**; otherwise leave the words saying they are not.
5. Zip it, take the checksum of the zip, deposit it, and record the link.
6. Run the first two tasks yourself from the package on a clean machine, to check the instructions say what they should.

## 5. Handling a sign-up (developer checklist)

1. **Read the sign-up issue.** Check the agreement boxes are ticked and the relationship to PlasBench is stated.
2. **Decide**, within the support time you have, and add one label: `peap-accepted`, `peap-waitlist` or `peap-declined`. Aim for the mix the charter asks for (an experienced bioinformatician, an early-career user, a microbiologist or AMR researcher; one on a cluster, one on a fresh machine; at least one sceptic or tool author). Keep the cap (6 to 8 in wave 1, 10 in all).
3. **Give the participant ID** (`P01`, `P02`, ...) in a reply on the issue, and record privately which ID is which issue. Do not post a list of names and IDs.
4. **Give access to the package.** The sign-up form tells the person to request access on the Zenodo record and to give their issue number. Approve that request (Zenodo e-mails you), then reply on the issue with the participant ID, the package checksum and a pointer to `PILOT_GUIDE.md`. If they chose "arrange another way", send the file or an access link privately, never in the public issue. Send the T6 manifest digest in a separate private message.
5. **Declined or waitlisted:** say so kindly and why in one line, and that nothing about the project depends on it.
6. **Record the route** (the form asks how they heard) and the batch, so the pilot report can show how people were reached.

## 6. Labels

The forms apply these labels only if they exist. They were created on 8 December 2026. If they are ever lost:

```bash
for l in peap peap-signup peap-return peap-accepted peap-waitlist peap-declined; do gh label create "$l" --repo ubeffiong/plasbench --color 0b6e99 2>/dev/null; done
```

## 7. Open items

1. ~~Where the package is hosted~~ Done: Zenodo, restricted (section 3).
2. Measured time and disk space, for the guide: the first returns will give them.
3. ~~Confirmation of the "finished unaided" rule~~ Confirmed on 8 December 2026.
4. Where the participant-ID list is kept privately.
5. The OSF registration, which the charter lists as a precondition. The developer will file it before the 15 December start; it is not filed yet.
6. **A new package version for `plasbench peap pack` and T7.** The Zenodo record is fixed, so a guide that names the two commands is a new version with a new checksum (section 3). Until it is published, the guide in the record (v0.6.3, 8 December 2026) does not mention them; the replies to accepted participants must then carry the new checksum, or say that the commands come in the updated package.
7. **The T7 pool sheet (to prepare).** `plasbench peap draw` needs a pool the owner prepares: a sample sheet of public isolates with usable truth, from which the registered study isolates, any holdout and the evaluation-study isolates have been removed (the command removes `public-v1` itself and any sheet given with `--exclude`, by sample, assembly, BioSample and BioProject). Check the sharing terms of the source of the pool before it is sent to anyone. Not built yet.
8. **The T6 digest is optional.** The pilot guide lets a participant rebuild with `--unanchored` (no 64-character digest to receive or paste); the report says "not anchored". Send the digest only to those who want the anchored result, in a separate message as before.
