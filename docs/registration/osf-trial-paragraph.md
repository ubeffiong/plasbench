# Trial run: the paragraph for the OSF registration

Written for the person filling in the OSF registration form (the "have you looked at the data" or "preliminary work" field). Every statement is checked against
[run 1](trial-run-1-2026-12-28.md) and [runs 2 and 3](trial-run-2-2026-12-29.md). Update the bracketed part when a later trial ends; do not register it while it is stale.

## Text to paste

> **Trial run before registration.** Four isolates chosen from a public sheet by a fixed hash of the sample identifier
> ([`docs/registration/trial-isolates.tsv`](trial-isolates.tsv)) are used to check installation, running time and disk use. The four isolates and their studies are in neither
> registered set, and their scores are not part of any registered analysis. Their truth is short-read-first, so they could not enter a headline result in any case.
>
> The trial has been run three times, on one shared computer (6 CPUs, 12 GB), and **has not yet been clean**.
> Run 1 (28 December 2026, about 11 hours): one isolate was not assembled (SPAdes ran out of memory three times) and 3 of 18 tool runs failed: two plasmidSPAdes runs for
> memory, and one gplas2 run that ended with gplas's own "no plasmid" message but was recorded as a failure.
> Runs 2 and 3 (28 to 30 December 2026, on a later commit) assembled all four isolates and left one failed tool run of 24: the same gplas2 message on the same isolate, because
> the checkout they ran on did not yet contain the correction that records it as an empty prediction. That correction is in the code; it has not yet been seen in a trial run.
> The changes made after run 1 were a memory retry for plasmidSPAdes, a flag that stops the run waiting for a keypress, and the gplas2 outcome. None was chosen or tuned on a
> score, none changes a scoring rule, and the trial's scores were not used for any decision. The console logs do print a provisional ranking, so scores were visible to whoever read them.
>
> No run has produced its time and disk measurements, because the computer was shared and one run was paused by sleep. The environments of the trial differ from the
> committed locks and the Platon and MOB-suite databases were not checked against their recorded checksums.
>
> The registered run starts only after a further trial, on environments rebuilt from the committed locks and with those two databases checked against their checksums,
> finishes with every tool run either completed or failed for an infrastructure reason (memory, a lost connection, a sleeping computer) that is named in its record. [A fourth
> trial has not been run at the time of registration. / Trial 4 ended on DATE with RESULT.] Scoring rules, cohorts and hypotheses are not changed on the basis of trial scores.

## What changed from the earlier wording, and why

| Earlier wording | Now | Reason |
|---|---|---|
| "The second trial has not been run at the time of registration." | Runs 2 and 3 were run; a further trial is needed | The study folder holds two more runs (28 to 30 December); saying it was not run is wrong |
| "both addressed without looking at scores" | The fixes were not chosen on a score, but the logs print a ranking | Saying scores were not seen cannot be checked; what can be checked is that none of the three changes depends on one |
| "3 of 18 tool runs failed" (only) | Adds run 2 and 3's 1 of 24 | A reader would otherwise think the failures ended with run 1 |
| "a gplas2 outcome that was recorded wrongly, addressed" | Corrected in the code, **not yet seen in a run** | The trial's checkout lacks the correction, so the failed row is still there |
| "about 11 hours on a shared 6-CPU, 12 GB machine" | Kept for run 1 only; runs 2 and 3 not timed | Runs 2 and 3 include sleep and other jobs |
| "a trial completes without failures that are not infrastructure failures" | "every tool run completed, or failed for a named infrastructure reason" | Same rule, stated so it can be checked against `tool_status.tsv` |
| (nothing) | Environments differ from the locks; two databases unverified | Both are true of the trial as run, and both are conditions of the registered run |
