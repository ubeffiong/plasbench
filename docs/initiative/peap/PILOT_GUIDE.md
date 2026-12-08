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

**The exact commands for every task are in the Appendix at the end of this guide.** Use them in order.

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

## Appendix. The commands, task by task

Read this once from top to bottom before you start. Commands are for **Linux, WSL2 (Ubuntu) or a cluster login shell**; they are written so you can copy them. Anything in `<angle brackets>` you replace. **The study name `pilot` is used below; keep the same name throughout.** Write the time you start and finish each task in your notes.

`PKG` means the folder you unzipped this package into, for example `~/plasbench-peap-0.6.3`.

### Before T1: what you need

* **conda** (Miniconda or Miniforge). If `conda --version` prints nothing, install it first: [INSTALL, section 1](https://github.com/ubeffiong/plasbench/blob/main/INSTALL.md).
* About **50 GB of free disk** is a safe starting point for T3 (the guide's tool and database downloads are several GB and the reads and assemblies add more). Nobody has measured it yet; your run tables will. Check yours: `df -h ~`.
* Internet for T1 and T3. A cluster login node is fine for the downloads.
* Do **not** run any of this as an administrator.

### T1. Install PlasBench and run the demo

Install **the release in this package**, not the newest from the internet, so that everyone tests the same files. The command below is the documented install-from-a-downloaded-file route ([INSTALL, section 0](https://github.com/ubeffiong/plasbench/blob/main/INSTALL.md)).

```bash
cd ~
cp "$PKG"/release/plasbench-0.6.3.tar.gz "$PKG"/release/plasbench-0.6.3.tar.gz.sha256 .
sha256sum -c plasbench-0.6.3.tar.gz.sha256          # must print: plasbench-0.6.3.tar.gz: OK
tar -xzOf plasbench-0.6.3.tar.gz plasbench-0.6.3/scripts/install_latest.sh > install_latest.sh
bash install_latest.sh --archive "$PWD/plasbench-0.6.3.tar.gz" --tools
```

If it asks you to open a new terminal, do so. Then:

```bash
conda activate plasbench        # skip if your prompt already shows (plasbench)
plasbench --version             # must print: plasbench 0.6.3
plasbench demo
```

The demo is offline and uses synthetic data. **It prints the path of the report** (a line starting `Report file :`; it is inside the install folder, usually `~/PlasBench/results_demo/`). Open that `benchmark.report.html` in a browser. On WSL2 you can run `plasbench open-report --report <that path>`, or open it from Windows in `\\wsl$\Ubuntu\home\<you>\PlasBench\results_demo`.

**Pass:** the report opens within one hour of starting. **If it fails:** section 5 of this guide.

### T2. Read the demo report

Open the report. In `note`, write in your own words what it shows and what it does not show, and **say whether the data are real**. Do not look anything up from the developer. Mark pass if you name that the data are synthetic.

### T3. Run `public-v1`

```bash
plasbench cohorts info public-v1          # read it: where the isolates came from and what they can show
plasbench install-tools core --yes        # MOB-suite, Platon, plasmidSPAdes and their databases: several GB, can take an hour or more
plasbench check                           # every core tool should show OK; if one says BROKEN, see section 5
plasbench run --cohort public-v1 --study pilot --threads 8
```

* Use `--threads` = your number of cores minus one or two (`nproc` prints it), and **write that number in `threads_setting` in the survey**.
* The run downloads public reads, so it needs internet. On a cluster, use the [HPC guide](https://github.com/ubeffiong/plasbench/blob/main/docs/HPC.md): downloads on the login node, the run on the nodes.
* Allow **hours**. Check it from a second terminal without disturbing it:

  ```bash
  plasbench status --study pilot            # what is running, for how long, and plain hints if it looks stuck
  plasbench status --study pilot --watch 30 # refresh every 30 seconds (Ctrl+C stops watching, not the run)
  plasbench logs --study pilot --follow
  ```
* Where the results are: `plasbench study path pilot` prints the study folder. The files you need are in its **`results/`** folder. Go there now: `cd "$(plasbench study path pilot)/results"` (if that does not work, `plasbench status --study pilot` names the folder).
* If the run stops for any reason, or the terminal closes: run the **same command again**. It resumes and finished work is reused.
* If a tool fails (`plasbench explain --last` says why), that is a finding, not your mistake: open a Bug report (section 5) and carry on.

**Pass:** the run finishes, or resumes to the end. A tool that fails for one isolate does not stop the run; the failures are listed as warnings.

### T4. Read the result

In the study's `results/` folder, read in this order:

| File | Question it answers |
|---|---|
| `benchmark.output_validation.tsv` | Are the numbers possible at all? An `error` row means stop and report it |
| `benchmark.evidence_status.md` | **Which statements may you make from this run?** Only those marked `yes` |
| `benchmark.leaderboard.md` | Ranks, with warnings. A ranking marked *provisional* is not a result |
| `benchmark.report.html` | Per-isolate detail and figures |

Answer in `note`: which tool is best, **and whether the run supports saying so**. Mark pass if you correctly say whether any claim is supported (it may be that none is).

### T5. Stop a run partway and resume it

The cheapest way is to do this **during T3**, once the run has finished at least one isolate (`plasbench status --study pilot` shows progress):

1. In the terminal where the run is going, press **Ctrl+C** once. Wait for it to stop. (Exit code 130 means you interrupted it.)
2. Note what had finished: `plasbench status --study pilot`.
3. Run the **same command as in T3** again:

   ```bash
   plasbench run --cohort public-v1 --study pilot --threads 8
   ```

   (Or `plasbench study resume pilot`.)
4. Watch the start of the output and `plasbench logs --study pilot`: the isolates that had finished are **reused, not run again**.

**Pass:** no finished work is repeated. If you already finished T3, interrupt a run in a new study instead: use `--study pilot-t5`; the reads you have already downloaded are reused, so it starts quickly. If you cannot tell whether work was repeated, say so in `note` and mark it `fail`: that is useful.

### T6. Rebuild the archived run

You need the **manifest digest**: 64 letters and digits, sent to you in a **separate message** (it is not in this package). Python 3.9 or later is all this needs; no tools, databases or reads.

```bash
mkdir -p ~/t6 && cd ~/t6
unzip "$PKG"/t6_archive/run-archive.zip                  # makes ./run-archive
tar -xzf "$PKG"/release/plasbench-0.6.3.tar.gz           # makes ./plasbench-0.6.3
bash plasbench-0.6.3/docs/registration/outside_rebuild.sh run-archive <the digest you were sent>
```

It prints the result and writes **`rebuild_report.tsv`** and **`rebuild_report.txt`** in the folder you ran it from. **Pass:** it says `reproduced=32, different=0` and `manifest anchored`. If you have no `unzip`: `python3 -m zipfile -e "$PKG"/t6_archive/run-archive.zip .`. If you did not receive the digest, mark T6 `blocked` and say so. Keep both report files for your return zip.

### W1 (wave 2 only). Bring a tool

The developer will contact you before wave 2 with the details. In outline: follow the [submission guide](https://github.com/ubeffiong/plasbench/blob/main/docs/BENCHMARK_PANELS_AND_SUBMISSIONS.md), then check your bundle with `plasbench submission validate MANIFEST --panel PANEL --bundle-dir DIR` (the guide gives the manifest, the panel and the folder for your tool; `plasbench submission validate --help` lists every option). **Pass:** the validator accepts it.

### When you finish

Section 6 of this guide and `RETURN_FILE_SPEC.md` say what to send. The commands that copy your run tables are in `RETURN_FILE_SPEC.md`, section 4; run them from the study's `results/` folder (`cd "$(plasbench study path pilot)/results"`).
