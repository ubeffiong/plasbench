# PlasBench Early Access Pilot: guide for participants

**Proposed · December 2026 · the main file of the Pilot Package · the pilot starts on 15 December 2026 · [pilot page](https://ubeffiong.github.io/plasbench/peap.html)**

Thank you for taking part. This guide says what to do, how to ask for help, and what to send back. Your participant ID is **P__** (given when you were accepted). Use it, not your name, in every file.

## 1. What you are testing

Whether a person outside the project can install PlasBench, run it, reproduce a result and (in wave 2) bring a tool. **You are testing the software, not yourself.** Every place you get stuck is useful, so write it down.

PEAP is **not a validation** of PlasBench or of any tool, and nothing from it is for clinical or public-health decisions. The full terms are in `PEAP_CHARTER.md` in this package.

## 2. Rules

* **Public data only.** Use the demo, `public-v1`, and the archive in this package. **Never run the reserved data**: the registered study isolates and any holdout. The package does not contain them; if anyone gives you them, do not run them.
* **Try on your own first.** Read this guide, the quick start and the troubleshooting pages. If you still cannot continue, ask (section 5). Asking is fine: it is recorded as "needed help", which is exactly the information the pilot wants.
* **Nothing patient-identifying or restricted**, anywhere: not in files, issues or notes.
* **Your data stays on your computer.** You are not asked to upload genomes.

## 3. Before you start

* A computer you will use for all the tasks. How much disk space and time the tasks need has **not been measured yet**: the run tables you send back (section 6) are how it will be.
* The PlasBench **pilot release** named in `PACKAGE_MANIFEST.md`. Check the file against its `.sha256` before you install it.
* Install from the [quick start](https://github.com/ubeffiong/plasbench/blob/main/docs/QUICKSTART.md). On a cluster, follow the [HPC guide](https://github.com/ubeffiong/plasbench/blob/main/docs/HPC.md) instead.
* Make a note of the time when you start each task. The return file asks for your own working time, not time spent waiting for a run.

## 4. The tasks

Do them in order. Each has what counts as a pass. Record the result as you go in `peap_return.tsv` (the template is in `return_template/`).

| Task | Do | Pass |
|---|---|---|
| **T1** | Install PlasBench and run the demo (`plasbench demo`). | The report opens within one hour |
| **T2** | Say what the demo report shows and does not show. | You name that the data are synthetic |
| **T3** | Run `public-v1` with the core tools: `plasbench run --cohort public-v1`. It downloads public reads, so it needs internet; a cluster login node can do that step ([HPC guide](https://github.com/ubeffiong/plasbench/blob/main/docs/HPC.md)). Keep the run's own tables for section 6: they hold the time, memory and disk it used. | The run finishes, or resumes to the end |
| **T4** | Open `benchmark.evidence_status.md` from the run and say which tool is best. | You correctly say whether any claim is supported (it may be that none is) |
| **T5** | Interrupt a run partway, then resume it. See the [run guide](https://github.com/ubeffiong/plasbench/blob/main/docs/RUN_GUIDE.md). | No finished work is repeated |
| **T6** | Rebuild the archived run in this package ([outside rebuild](https://github.com/ubeffiong/plasbench/blob/main/docs/OUTSIDE_REBUILD.md)). | The rebuild reports every row reproduced |
| **W1** | *Wave 2 only.* Bring one tool through the submission contract ([guide](https://github.com/ubeffiong/plasbench/blob/main/docs/BENCHMARK_PANELS_AND_SUBMISSIONS.md)); finish with `plasbench submission validate`. | The validator accepts your bundle |

**T6 uses the archive in this package**: a rebuild of the PlasBench **demo run** (synthetic data), made for the pilot. It shows that you can rebuild scores from archived files with the manifest digest you are sent separately. It is not the registered study. If `PACKAGE_MANIFEST.md` says the archive is not yet available, mark T6 `blocked` and carry on.

**T2 and T4 are questions, not commands.** Write your answer in `note` and mark pass or fail honestly; do not look up the answer from the developer.

## 5. When something goes wrong

Problems are reported as **GitHub issues**, so the developer, and you, can see them in one place.

1. **Try first:** `plasbench explain --last` and the [troubleshooting page](https://github.com/ubeffiong/plasbench/blob/main/docs/TROUBLESHOOTING.md).
2. **Search** the [existing issues](https://github.com/ubeffiong/plasbench/issues?q=is%3Aissue) for a word from your error.
3. **Open a [Bug report](https://github.com/ubeffiong/plasbench/issues/new?template=bug_report.yml)** with the title starting **`PEAP:`**, for example `PEAP: demo fails with "no space left" on WSL2`. The form asks for the exact command, the complete error text and the output of `plasbench issue-report`, which removes secrets for you. One problem per issue.
4. For a **question** or something confusing that is not a bug, use the [Question](https://github.com/ubeffiong/plasbench/issues/new?template=question.yml) form, also starting `PEAP:`.
5. **Put the issue number in your return file**, in the `issue` column of the task, and mark `needed_help` as `yes`.

Issues are **public**. Never paste tokens, passwords, patient data or genomes. Do not write your name or e-mail in the text.

The developer answers as time allows and promises no response time. If you wait, write that in `note`. If you are blocked for more than a few days, say so in the issue and carry on with the next task.

## 6. Sending your results

When you have done what you can (you need not finish everything):

1. Fill in `peap_return.tsv` and `peap_survey.tsv`.
2. Make `peap_environment.md`: `plasbench issue-report --out peap_environment.md`, and read it once.
3. If you did T3, copy the run's own time, memory and disk tables from the study folder's `results/` (the exact commands are in `RETURN_FILE_SPEC.md`, section 4): `peap_tool_status.tsv`, `peap_disk_usage.tsv`, `peap_scores_core.tsv` and `peap_hardware.tsv`. If a tool failed, open a Bug report for it so the reason is on record.
4. Zip the files as `peap_return_<ID>.zip`.
5. Open a [PEAP return](https://github.com/ubeffiong/plasbench/issues/new?template=peap-return.yml) issue and drag the zip in.

Exact columns, allowed values, the checks to do before sending and how to send privately are in `RETURN_FILE_SPEC.md`.

## 7. What happens next

The developer counts the results (how many finished unaided, how many reproduced a result, what broke and what was fixed) and writes a **pilot report that includes every failure**. You are named only if you agree, for each use. You may be asked, and you may refuse, for a written statement of support. Anything you report that is a bug and is fixed is credited in the release notes if you agree.

If you find a problem the developer must fix, you may be asked to run the affected task again on the fixed release.

## 8. Contact

Problems and questions: the GitHub issue forms above. Anything private: Ubokobong Effiong, ubokobongokon@gmail.com or ueffiong@uhvnigeria.org.
