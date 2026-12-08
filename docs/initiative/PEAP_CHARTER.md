# PlasBench Early Access Pilot (PEAP): charter and terms

**Proposed · 8 December 2026 · run by the PlasBench developer · part of [OPBI](README.md), not a separate initiative**

PEAP is the small, invitation-only first stage of the Open Plasmid Benchmarking Initiative. OPBI is the larger, funded programme that needs many people; PEAP is the part one developer can run now, and the evidence it produces is what that larger programme is asked to rest on. It follows the shape of a closed software beta: an invitation, a short registration, free use while it lasts, local running, and feedback expected in return.

The name is written out ("PlasBench Early Access Pilot") in anything public, because the bare acronym also names an unrelated network-authentication protocol and will not be found by search.

## 1. What PEAP is, and is not

| PEAP is | PEAP is not |
|---|---|
| A test of whether people outside the project can install, run, reproduce and extend PlasBench | A validation of PlasBench's science or of any tool it compares |
| Early access to software that may still change | Production-ready software, or software for clinical or public-health decisions |
| The first run of the [external pilot](https://github.com/ubeffiong/plasbench/blob/main/docs/EXTERNAL_PILOT.md) and the [outside rebuild](https://github.com/ubeffiong/plasbench/blob/main/docs/OUTSIDE_REBUILD.md) already in the specification | Independent assessment: the developer runs it and is not independent of PlasBench |
| No fee to take part; participants are not paid | A promise of authorship, hosting, support or ranking |
| An invitation to give feedback | A partnership, endorsement or collaboration agreement |

Joining PEAP does not make anyone an OPBI partner, collaborator or co-developer. That needs a separate, written agreement.

## 2. Size and shape

* **People:** enrol 6 to 8 in wave 1, so that at least 5 finish. The specification's target of 3 to 5 ([objective O3](README.md#5-objectives)) counts people who *complete*; with only 3 to 5 enrolled, a single drop-out decides the 80% gate (4 of 5 passes, 2 of 3 does not). The expected drop-out rate is an assumption to be measured, not a known figure. A hard cap of 10 people in total, forwarded invitations included. There is one maintainer, so the limit is support time, not recruitment.
* **Length:** about 8 to 12 weeks from the first invitation, once the preconditions in section 3 are met. No dates are set until then.
* **Wave 1, reproduce.** Each participant does the six tasks of [EXTERNAL_PILOT.md](https://github.com/ubeffiong/plasbench/blob/main/docs/EXTERNAL_PILOT.md) without help from the developer (install and run the demo, read the report, run `public-v1` with the core tools, read the evidence status, interrupt and resume, rebuild an archived run) and notes every point where help would have been needed.
* **Wave 2, contribute.** Up to three wave-1 participants bring one tool through the [submission contract](https://github.com/ubeffiong/plasbench/blob/main/docs/BENCHMARK_PANELS_AND_SUBMISSIONS.md) (the "send predictions" or "plug it in" route, see [section 8](README.md#8-bring-your-own-tool)). This is a test of the contract, not an invitation to be ranked.
* **Who:** the mix [EXTERNAL_PILOT.md](https://github.com/ubeffiong/plasbench/blob/main/docs/EXTERNAL_PILOT.md) asks for: an experienced bioinformatician, an early-career user, a microbiologist or AMR researcher; at least one on a cluster and one on a machine that has never had PlasBench. Include at least one sceptic or tool author, so the pilot is not only friends.

## 3. Preconditions (before the first invitation)

1. **One pilot release is frozen** and archived with a DOI. Under the [feature freeze](https://github.com/ubeffiong/plasbench/blob/main/docs/FEATURE_FREEZE.md) only fixes, tests and documentation change. A blocking problem is fixed in a patch release with a test, and the participant who met it re-runs the task (the exit rule of [EXTERNAL_PILOT.md](https://github.com/ubeffiong/plasbench/blob/main/docs/EXTERNAL_PILOT.md)).
2. **The study protocol is registered externally** (OSF; see the [registration plan](https://github.com/ubeffiong/plasbench/blob/main/docs/REGISTRATION_PLAN.md)). It is not registered yet.
3. **Participants never touch registered or held-out data.** They use public data only: `public-v1` as the pilot tasks say, or OPBI-Toy once it exists. The registered isolates and any holdout stay out of the pilot, so that nothing a participant sees or runs can contaminate the study.
4. **The return file, sign-up form and Pilot Package are ready:** the [return file specification](https://github.com/ubeffiong/plasbench/blob/main/docs/initiative/peap/RETURN_FILE_SPEC.md), the [sign-up form](https://github.com/ubeffiong/plasbench/blob/main/.github/ISSUE_TEMPLATE/peap-signup.yml) and the [package](https://github.com/ubeffiong/plasbench/blob/main/docs/initiative/peap/PACKAGE.md) (written; the package still has to be assembled from the frozen release).
5. **A named place for problems exists** (a GitHub issue template and an email address), and the developer has set aside support hours for the pilot weeks.

## 4. Terms for participants

* **Cost:** none. PlasBench is open source, there is no fee, and taking part is unpaid on both sides. Nothing is promised about authorship, hosting, support or ranking.
* **Your data stays with you.** PlasBench runs on your own computer or cluster. Nobody is asked to upload genomes, and nothing patient-identifying or restricted is used.
* **What comes back to the project is small and opt-in:** a *pilot-return file* with PlasBench version and commit, operating system, per-task minutes, pass or fail, tool status and errors (as `plasbench issue-report` collects them), plus where you got stuck in your own words and a short survey, sent as one zip attached to a GitHub issue (or privately, if you prefer). The files and checks are in the [return file specification](https://github.com/ubeffiong/plasbench/blob/main/docs/initiative/peap/RETURN_FILE_SPEC.md).
* **Naming:** nobody is named in a report, funding application or list of partners without their written consent, asked separately for each use.
* **Credit:** acknowledgement by consent. Authorship only under criteria published in advance, never for taking part alone.
* **Publishing about the pilot:** the developer publishes the pilot report, including failures. A participant may publish their own experience; they are asked to share the text first, as a courtesy, not a veto.
* **Your own tool:** a wave-2 participant keeps all rights to their tool. Submissions follow the submissions' licence and rights rules (CC0-1.0 or CC-BY-4.0 for the files, the right to publish), and "accepted" means complete and traceable, not correct or ranked.
* **No clinical use.** Results from the pilot must not be used for clinical, public-health or accreditation decisions.

## 5. Interests, independence and bias

* The developer wrote PlasBench and runs the pilot, so the pilot cannot show that PlasBench is independently validated. It can show that outsiders can use it and where it breaks.
* The developer declares any interest in a benchmarked tool, and asks participants to do the same.
* Every participant's route in (personal invitation, forwarded invitation, public call) is recorded, so that friendly selection is visible in the report.
* The pilot report states the number invited, enrolled, active and finished, including those who dropped out and why.

## 6. How people are invited

Modelled on a closed-beta programme, within what one person can support:

1. A personal invitation to people the developer knows, with one link to a short sign-up form.
2. The form asks: name, institution and country, role, computer or cluster available, what they would use it for, interests to declare, and consent to the terms above.
3. Each invitee may forward the invitation to **one** contact, so growth stays within capacity.
4. Invitations go out in batches of about three, never faster than the developer can support; the next batch waits until the previous one has finished wave-1 task 3.

## 7. Success measures

Recorded from the first day and published at the end, including misses. The first two repeat targets already in the [specification](README.md#4-theory-of-change-and-results-framework) (the second is its "pilot or training" target, counted here for the pilot only).

| Measure | Target | Source |
|---|---|---|
| Participants finishing the demo and the pilot tasks unaided | At least 80% | Pilot-return file |
| People completing the pilot (first results-framework target) | 5 | Pilot records |
| Share reproducing an archived run (`rebuild`) | Reported, no target set | Task 6 |
| Median time from install to first report | Reported | Pilot-return file |
| Time, memory and disk used by the T3 run, per tool | Range reported | Run tables in the return |
| Whether the same isolates gave the same scores on different computers | Reported as measured, no target | `peap_scores_core.tsv` |
| Blocking problems found, fixed with a test, and confirmed by a second participant | All | Review log |
| Tools brought through the submission contract (wave 2) | 2 to 3 attempted | Submissions |
| Participants willing to give a written statement of support, if asked, with consent | Reported | Survey |
| Written go/no-go outcome for the next stage | One, including what failed | Pilot report |

**What these can and cannot show.** With 6 to 8 invited participants the results are descriptive for this group only. They cannot show which tool is better (scores are compared across computers, never across tools) or how usable PlasBench is in general. Counts are reported first, with the plausible range beside any percentage (for example 5 of 6 is 83%, range roughly 44% to 97%). Details are in the [return file specification](https://github.com/ubeffiong/plasbench/blob/main/docs/initiative/peap/RETURN_FILE_SPEC.md).

## 8. What PEAP gives OPBI

| PEAP output | Feeds |
|---|---|
| Pilot report with every failure | D2.1, the WP2 exit gate of [section 9](README.md#9-work-packages) |
| Reproduction by people outside the project | D0.4 (outside rebuild) and the "nobody outside the project has rebuilt it" condition of the [feature freeze](https://github.com/ubeffiong/plasbench/blob/main/docs/FEATURE_FREEZE.md) |
| First submissions through the contract | D2.2 and D2.3 |
| Measured support effort and install problems | The resource figures that [section 15](README.md#15-resources) says a pilot should replace |
| Participants' consented statements | The funding case, as evidence of demand |

If funding is small, the specification already advises funding WP0 and WP2 only; PEAP is the unfunded version of that, so a funder sees what has been done and what it cost.

## 9. Pilot materials

| Material | Where |
|---|---|
| Invitation | [`INVITATION.md`](https://github.com/ubeffiong/plasbench/blob/main/docs/initiative/peap/INVITATION.md) |
| Sign-up form (a GitHub issue form) | [`peap-signup.yml`](https://github.com/ubeffiong/plasbench/blob/main/.github/ISSUE_TEMPLATE/peap-signup.yml) |
| Pilot Package and how it is given out | [`PACKAGE.md`](https://github.com/ubeffiong/plasbench/blob/main/docs/initiative/peap/PACKAGE.md) |
| Participant guide | [`PILOT_GUIDE.md`](https://github.com/ubeffiong/plasbench/blob/main/docs/initiative/peap/PILOT_GUIDE.md) |
| Return file specification and templates | [`RETURN_FILE_SPEC.md`](https://github.com/ubeffiong/plasbench/blob/main/docs/initiative/peap/RETURN_FILE_SPEC.md) |
| Return form (a GitHub issue form) | [`peap-return.yml`](https://github.com/ubeffiong/plasbench/blob/main/.github/ISSUE_TEMPLATE/peap-return.yml) |

Problems found during the pilot are reported as GitHub issues with the existing Bug report form, with the title starting "PEAP:".

## 10. Open items

1. The date of the OSF registration, which sets when PEAP can start.
2. The contact address, the labels (`peap` and its variants) and where the participant-ID list is kept privately.
3. The final wave sizes, once the developer's support time is known.
4. Whether any participant sits on a host institution's ethics or data-sharing rules that change the terms.
5. Authorship criteria for the pilot report, to be published before the first invitation.

Everything here is a proposal for review, in the same sense as the specification it belongs to.
