# Governance and Cohort Releases

## Purpose

PlasBench is a neutral evaluation framework. Tool authors, database providers,
and cohort contributors can contribute evidence, but no contributor's method
receives a privileged score, default rank, or unreviewed operational claim.

## Release requirements

A public cohort release must include a versioned TSV, NCBI verification lock,
accession ledger, cohort card, tool/database versions, complete run manifest,
and rendered report. It must state sample count, species/source/geography
balance, BioProject dependence, truth technology, known exclusions, and whether
results are synthetic, mock, or real. Demo output is never release evidence.

At least two reviewers are required for a public cohort release: a maintainer
for reproducibility and a domain curator for isolate identity, study context,
and truth suitability. A conflict of interest with a benchmarked method must
be declared in the release notes.

## Refresh and retirement

Review adapters, containers, databases, and documentation at least annually.
New tools require a pinned runtime, input/output provenance contract, smoke
test, and regression fixture. Deprecate an adapter rather than silently
changing its semantics. Frozen cohort releases are never edited; corrections
ship as a new version with a migration note.

## Tool retirement

A tool that can no longer be installed or run, or whose authors withdraw it, stays in historical results with its release and the date it stopped working, and is never listed as a current recommendation. Its adapter is marked deprecated, not deleted, so old runs stay reproducible. A tool is not retired for scoring badly.

## Smoke test for tool authors

Before opening a pull request, run `plasbench analysis smoke --tool <tool>`, which runs `plasbench tools validate <tool>` (every problem in the manifest with its fix) and `plasbench demo` (the offline synthetic scoring and report), with PASS or FAIL and the time of each step. It takes minutes and needs no cohort. A full cohort run is a separate, release-time step.

## Citing PlasBench

Cite the software release and its cohort: the Zenodo concept DOI in `CITATION.cff` always resolves to the latest archived release; give the release version and the cohort lock (`cohorts/` checksum) used. Developers may run their own tools, and the protocol is published before results. Proposed, not yet adopted: a right-of-reply round in which a developer sees their own tool's rows before a leaderboard goes public.

## Right of reply (proposed)

Before a ranking is published, the developers of each ranked tool could be shown their own rows and given a fixed window to accept, dispute, supply a corrected output or ask not to be listed. `plasbench analysis right-of-reply` keeps the record: per-tool packets, the SHA-256 of the results file the round opened with, a hash-chained reply log, and a `check` that blocks publication while a dispute is unresolved or the results changed. A tool that does not answer by the deadline is published as "no reply". **This is proposed policy, not adopted:** no release waits for it until the owners adopt it, and it does not decide who answers for a tool or what counts as a valid dispute.

## Biosecurity

See `docs/HOLDOUT_OPERATION.md` for how resistance and virulence cargo and non-public data are shared.

## Contributions and representation

Contributions are welcome from clinical, veterinary, food, environmental, and
community surveillance programmes. Geographic representation is an explicit
cohort attribute, not an eligibility criterion. Contributors retain appropriate
credit through cohort metadata, citations, and release notes. Raw patient-level
or restricted sequence data must not be committed; use accessions and approved
controlled-access procedures instead.

## Advisory review

For public releases, seek review from microbiology, genomic epidemiology,
bioinformatics, AMR, and data-governance expertise. This is a practical review
standard, not a claim that a formal board already exists.

## Current evidence boundary

The repository's synthetic demo is engineering evidence, not a public
performance claim. A citable real-cohort release becomes appropriate only when
the release requirements above are met and its independently reproducible run
artifacts are published alongside the cohort lock.
