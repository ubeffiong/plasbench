# External pilot

**Status: not started.** The aim is 3 to 5 people outside the project, of whom at least 80% finish unaided.

## Who

At least one experienced bioinformatician, one early-career user and one microbiologist or AMR researcher. At least one on
a cluster and one on a machine that has never had PlasBench.

## Tasks (no help from the developer; note every time help would have been needed)

| # | Task | Pass |
|---|---|---|
| 1 | Install and run the demo from [QUICKSTART](QUICKSTART.md) | Report opens within one hour |
| 2 | Say what the demo report shows and does not show | Names that the data are synthetic |
| 3 | Run `public-v1` with the core tools | Run finishes or resumes to the end |
| 4 | From `benchmark.evidence_status.md`, say which tool is best | Correctly says whether any claim is supported |
| 5 | Interrupt a run and resume it | No finished work repeated |
| 6 | Rebuild an archived run | `rebuild` reports every row reproduced |

## Record per participant

Role; computer and operating system; version and commit; minutes per task; pass or fail; where they got stuck (verbatim);
errors (`plasbench issue-report`); what they would change first. Ask consent before naming anyone. Enter the review in
[EXTERNAL_REVIEW_LOG](EXTERNAL_REVIEW_LOG.md).

## Exit

Every blocking problem fixed with a test, and a second participant confirms the fix.
