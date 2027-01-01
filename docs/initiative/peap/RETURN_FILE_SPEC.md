# PEAP return file specification

**Proposed · December 2026 · part of the [PEAP charter](../PEAP_CHARTER.md)**

What a participant sends back at the end of the PlasBench Early Access Pilot, how it is made, where it goes, and what happens to it. It is small on purpose: versions, timings, pass or fail, and your own words. **No genomes, no run folders, no names or e-mail addresses.**

## 1. What you send: one zip

**The easy way:** `plasbench peap pack --participant P__ --study pilot` makes this zip for you, and puts in the study's **full** `results/` and `logs/` folders as well (redacted, with the path columns dropped; a manifest inside lists every file and what was done to it). The rest of this page describes the files, and the manual route.

`peap_return_<ID>.zip` (for example `peap_return_P03.zip`), holding the files below. Made by hand it is at most 5 MiB; made by `plasbench peap pack` it also holds the full results and logs and can be larger (a file over 25 MB cannot be attached to an issue and is sent privately):

| File | Required | What it is |
|---|---|---|
| `peap_return.tsv` | yes | One row per task: result, time, whether you needed help, where you got stuck ([section 2](#2-peap_returntsv)) |
| `peap_survey.tsv` | yes | Six short answers ([section 3](#3-peap_surveytsv)) |
| `peap_environment.md` | yes | Your computer and PlasBench version, made by one command ([section 4](#4-peap_environmentmd-and-the-run-tables)) |
| `peap_tool_status.tsv` | if you did T3 | Time and memory each tool used, made from the run's `tool_status.tsv` with the path columns removed ([section 4](#4-peap_environmentmd-and-the-run-tables)) |
| `peap_disk_usage.tsv` | if you did T3 | The disk the run used, copied unchanged from the run's `disk_usage.tsv` |
| `peap_resources.tsv` | made by `plasbench peap pack` | What the computer is and what the run was given, measured (operating system, cores, memory, disk type and free space, threads used): the survey's storage and thread answers come from it |
| `peap_hardware.tsv` | if you did T3 | The CPUs and memory the run was allowed to use, and the scheduler, taken from the run's own record. This is what lets the pilot relate time and memory to the computer ([section 9](#9-what-the-returns-can-and-cannot-show)) |
| `peap_scores_core.tsv` | if you did T3 | The run's per-isolate, per-tool scores, copied unchanged from `benchmark.scores.core.tsv`. Used only to compare scores across computers ([section 9](#9-what-the-returns-can-and-cannot-show)) |
| `rebuild_report.tsv` and `rebuild_report.txt` | if you did task T6 | The two files the rebuild script writes, unchanged |

By hand, nothing else goes in the zip. `plasbench peap pack` adds `results/`, `logs/`, `study.json`, `PACK_MANIFEST.tsv` and `README_PACK.txt`, and nothing else. Templates for the two TSV files are in the Pilot Package: [`peap_return.tsv`](https://github.com/ubeffiong/plasbench/blob/main/docs/initiative/peap/return_template/peap_return.tsv) and [`peap_survey.tsv`](https://github.com/ubeffiong/plasbench/blob/main/docs/initiative/peap/return_template/peap_survey.tsv).

Your **participant ID** (`P` and two digits) is given to you when you are accepted. Use it in every file and in the zip's name, not your name.

## 2. `peap_return.tsv`

UTF-8, tab-separated, one header line, these columns in this order. Keep the template's rows: T1 to T6, and W1 if you took part in wave 2 (add a T7 row if you did the optional draw). `plasbench peap pack` writes the file for you from what the study shows and your answers.

| Column | Meaning | Allowed values |
|---|---|---|
| `participant_id` | Your ID | `P` and two digits, the same on every row |
| `task` | The task | `T1` to `T6`, `W1` |
| `status` | What happened | `pass`, `partial`, `fail`, `blocked`, `not_attempted` |
| `minutes` | Your own working time on the task, not time spent waiting for a run | Whole number, blank if `not_attempted` or `blocked` |
| `needed_help` | Did you go outside the guide to get past it: ask anyone, search the web for the fix, or open an issue | `yes` or `no` |
| `stuck_at` | Where you got stuck, in your own words | Up to 300 characters, blank if you did not |
| `issue` | The number of the GitHub issue you opened for it | Numbers separated by commas, blank if none |
| `note` | Anything else about the task | Up to 300 characters |

**Tasks and what "pass" means** (the six tasks of [EXTERNAL_PILOT.md](https://github.com/ubeffiong/plasbench/blob/main/docs/EXTERNAL_PILOT.md)):

| Task | What you did | Pass |
|---|---|---|
| T1 | Installed PlasBench and ran the demo | The report opened within one hour |
| T2 | Said what the demo report shows and does not show | You named that the data are synthetic |
| T3 | Ran `public-v1` with the core tools | The run finished, or resumed to the end |
| T4 | Read `benchmark.evidence_status.md` and said which tool is best | You correctly said whether any claim is supported |
| T5 | Interrupted a run and resumed it | No finished work was repeated |
| T6 | Rebuilt an archived run (a digest is optional; without one the report says "not anchored") | `rebuild` reported every row reproduced |
| T7 | (optional) Ran your own draw of 3 to 10 isolates from the pool the owner sent (`plasbench peap draw`) | The run finished, or resumed to the end |
| W1 | (wave 2) Built a submission bundle for your tool | `plasbench submission validate` accepted it |

`blocked` means the task could not be done for a reason outside you, for example the archive for T6 did not exist. Say why in `note`.

**Finished unaided** (the pilot's 80% measure): T1 to T5 are all `pass` with `needed_help` = `no`. T6 and W1 are reported separately. *This counting rule was confirmed by the developer on 8 December 2026 (the specification does not define it).*

## 3. `peap_survey.tsv`

Two columns, `key` and `value`, UTF-8, tab-separated, one answer per row, these nine keys:

| key | value |
|---|---|
| `participant_id` | Your ID |
| `total_hours` | Whole hours you spent in all, as best you remember |
| `would_use_again` | `yes`, `maybe` or `no`: would you run PlasBench again on your own data |
| `clearest` | What was clearest (up to 300 characters) |
| `most_confusing` | What was most confusing (up to 300 characters) |
| `storage_type` | Where the study folder was: `local_ssd`, `local_hdd`, `network_or_shared` or `not_sure` |
| `internet_mbps` | Roughly how fast your internet was while T3 downloaded reads, in megabits per second, or `not_sure` |
| `threads_setting` | The `--threads` value if you set one, otherwise `default` |
| `may_be_asked_for_support` | `yes` or `no`: may the developer ask you for a written statement of support. Saying yes is not that statement; you are asked separately, and you decide then. |

## 4. `peap_environment.md` and the run tables

**`peap_environment.md`** is made by PlasBench itself, so you do not type it:

```bash
plasbench issue-report --out peap_environment.md
```

It records the PlasBench version, your computer, and tool versions, and removes tokens, e-mail and IP addresses and your user name. **Read it once before you send it** and delete anything else you do not want shared.

**The run tables** are how the pilot measures time, memory and disk. The run writes them itself; you copy two of them from the study folder after T3 (the folder `plasbench status` names; the files are in its `results/` folder):

```bash
cut -f1,2,3,6,7 results/tool_status.tsv > peap_tool_status.tsv   # sample, tool, status, runtime_seconds, peak_rss_kb
cp results/disk_usage.tsv peap_disk_usage.tsv
cp results/benchmark.scores.core.tsv peap_scores_core.tsv
python3 -c "import json;h=json.load(open('results/run_manifest.json'))['platform']['hardware'];print('key	value');[print(k+'	'+str(v)) for k,v in h.items()]" > peap_hardware.tsv
```

The `cut` leaves out the columns that hold file paths (and so your user name) and the free-text reason. Open both files once to check. `disk_usage.tsv` has sizes in kilobytes and holds no paths. `benchmark.scores.core.tsv` holds isolate accessions and scores, no paths. `peap_hardware.tsv` holds only the numbers the run recorded about the computer it used (`cpus`, `memory_mb`, `scheduler` and where each figure came from): on a cluster these are what the job was given, not the whole node. These are copies of the run's own records, not a benchmark submission: wave 1 does **not** use `plasbench submission`. Only wave 2 does, for the tool a participant brings (task W1).

## 5. Checks before you send

* The zip has exactly the files in the table (the run tables only if you did T3), and the TSV files open with the right headers (the templates do).
* No cell contains a tab or a line break, or more than 300 characters.
* No names, e-mail addresses, phone numbers, patient information, tokens or passwords anywhere, including in `note` and `stuck_at`.
* No genome, read, assembly or run folder.
* The participant ID is the same in every file.

## 6. Where and how you send it

1. Open a [PEAP return](https://github.com/ubeffiong/plasbench/issues/new?template=peap-return.yml) issue.
2. Fill in the form and drag `peap_return_<ID>.zip` into the box.
3. Submit. The issue is **public**, so the checks above matter.

Problems with the software are not sent this way. Open a **Bug report** (title starting `PEAP:`) when it happens, and put its number in the `issue` column. The guide says how.

If you cannot or would rather not post publicly, send the zip privately to Ubokobong Effiong at ubokobongokon@gmail.com or ueffiong@ihvnigeria.org. A private return is counted the same way and is not published.

## 7. What the developer does with it

1. Checks the files against section 5 and notes any rule that was broken. A file that breaks it is not published; the participant is asked to resend.
2. Records the result of each task and the counts for the success measures in the charter (finished unaided, reproduced, time to first report, problems found and fixed, tools brought, willing to give support).
3. Writes the pilot report from these numbers, with every failure, and **without names** unless a participant has agreed to be named for that use.
4. Keeps the returned files with the issue (or privately, for a private return). They are not copied into the repository, and genomes are never requested.

A participant's words are quoted only if they ticked that box on the form, and without their name.

## 8. If a tool failed

A failed tool is a result, not a mistake. Because the reason column is left out of `peap_tool_status.tsv`, **open a Bug report** (title starting `PEAP:`) for each failure you are willing to look into, and put its number in the `issue` column of T3. Without it the pilot knows only that the tool failed, not why.

## 9. What the returns can and cannot show

**They can show** (descriptive, for this group only): how many participants finished unaided, which tasks failed and where people got stuck, which problems were found and fixed, the range of time, memory and disk a run used **next to the computer it ran on** (CPUs, memory, storage, internet speed and thread setting, so that a slow run can be read against a small machine), and whether the same isolates gave the same scores on different computers.

**They cannot show:**

* **Which tool is better.** `peap_scores_core.tsv` is used to compare *computers*, never tools. The pilot report does not rank tools from it.
* **A formula for time or memory.** With 6 to 8 runs on different computers the pilot can show ranges and rough patterns (for example, runs on fewer CPUs took longer), not a fitted prediction. Download time is mixed into T3, so `internet_mbps` is recorded to let it be set aside.
* **How usable PlasBench is in general.** The group is 6 to 8 people who were invited and chose to join, so it is small and not random.
* **Anything precise from a percentage.** With so few people, report the counts and the range. For example 5 of 6 finishing unaided is 83%, but the plausible range is roughly 44% to 97% (a 95% Wilson interval). Counts are stated first, the percentage second, and the range with it.

Differences in scores between computers are expected for some tools (assembly can depend on threads and versions). They are reported as measured, with the versions from `peap_environment.md`, and are not read as errors by either side.

## 10. Not yet built

There is no command that makes or checks these files. During the [feature freeze](https://github.com/ubeffiong/plasbench/blob/main/docs/FEATURE_FREEZE.md) only documentation, tests and fixes change, so the files are filled in by hand from the templates and checked with the list in section 5. A `plasbench` command that collects the timings and checks the files, and a script that turns the returns into a one-page summary of totals (no names), are candidates for after the freeze, if the pilot shows they are wanted.
