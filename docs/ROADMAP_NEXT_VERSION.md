# Roadmap for the next version: long reads, web tools and independent truth

**Status:** handover plan. Phase 0 is done except the hold-out-genus acceptance test (not found in `test/`, checked 28 December 2026). Phase 1 is implemented (see below). Phases 2 to 6 are not started. Since this page was written (6 December 2026, v0.6.3) the insertion sequence work, the census and the repeat-aware module were added under a freeze exception; none of it is a phase of this plan. The four-isolate trial was still running on 28 December 2026. They are written for a version released after the [feature freeze](FEATURE_FREEZE.md) lifts: anything started before then needs a dated exception line on that page, with who approved it and why.

**Why this exists.** The question "does PlasBench take long reads from a sequencing platform, and results from reconstruction tools such as web tools, and benchmark them next to the others?" has a yes answer ([LONG_READS_AND_WEB_TOOLS.md](LONG_READS_AND_WEB_TOOLS.md)), but the evidence behind a published ranking is thinner than the software:

* the independent-truth cohort is proposed, not run ([PROPOSED_INDEPENDENT_COHORT.md](PROPOSED_INDEPENDENT_COHORT.md)); confidence intervals under-cover with few studies ([INDEPENDENT_VERIFICATION.md](INDEPENDENT_VERIFICATION.md), finding 7);
* no published long-read or hybrid panel exists, and the long-read tools are `adapter_tested` or `untested`, not checked against real binaries (`config/tool_capabilities.tsv`);
* an imported result records only a checksum, not the tool version, settings or date.

Working rules for whoever picks this up: the repository's `CLAUDE.md` and [CONTRIBUTING.md](../CONTRIBUTING.md) apply (no AI co-author lines); GitHub Actions minutes are limited, so work locally, batch pushes and do not poll CI; a change that can alter a number in `scores.tsv` or a rank needs a changelog entry that says so, a test, and a statement of which earlier results it affects.

## Phase 0: close what is in flight

* ~~Merge `fix/reads-only-accounting`~~: done; the branch is in `main` and `test/test_reads_only_wall.py` and `test/test_stage2_reads_only.sh` pass in the suite (checked 21 December 2026).
* Add a hold-out-genus acceptance test: a sample from a genus left out of the scored cohort is flagged outside the evidence and gets no confident recommendation.

## Phase 1: documentation, command and window coverage (implemented)

* [LONG_READS_AND_WEB_TOOLS.md](LONG_READS_AND_WEB_TOOLS.md): the corrected recipe for long reads and for imported web-tool results, including the rule to run a web tool on PlasBench's own `contigs.fasta` and never on the reference.
* `plasbench init-local --long-reads FILE [--truth-independent-of-long-reads]` places `long_reads.fastq.gz` and writes the independence column; tested in `test/test_local_inputs.py`.
* The "files not used" notices in `intake` and `scan-isolates` and in the window now name that command; the window's *Add your own tool* page, the manifest template and ADDING_TOOLS.md carry the import warning.
* **Left for Phase 1b:** `intake scan/stage` and the window's *Your own isolates* page do not yet detect and place a long-read FASTQ themselves (they report it and point to `init-local --long-reads`). Needs a rule for telling long reads from unpaired short reads (read length, file name hints) and the independence question in the window.

## Phase 2: more independent truth (highest priority)

1. Run `cohorts/proposed-independent-v1.tsv` (140 isolates, 82 studies, 3 species) with `--independent-truth-only --batch-size 20`, locally or on HPC, and archive it with a DOI. This closes a freeze exit condition.
2. Before the run, add about five Salmonella studies from `public-v4`: the species sits exactly at the 20-study minimum, so one failed download makes it unassessable.
3. Fill `config/tool_database_releases.tsv` and register the protocol ([PROTOCOL_REGISTRATION.md](PROTOCOL_REGISTRATION.md)) first.
4. Survey `public-v4` and newer NCBI releases for any further species with 20 independent studies, including under-sampled regions, and record the answer either way.
5. Decide the interval method (percentile cluster bootstrap under-covers at 5 to 20 clusters; cluster-t did too in the independent check) and record it in [SCORING_CHANGES.md](SCORING_CHANGES.md). Show the caveat beside every interval until then.

## Phase 3: a ranked long-read and hybrid track

1. Write `docs/PROPOSED_LONGREAD_COHORT.md`. Truth must come from a different run or platform than the long reads the tools use (for example Nanopore reads for the tool, a PacBio HiFi or independent hybrid assembly as truth), plus paired Illumina reads. Splitting one run in two is not independent.
2. Find candidates with `python/discover_ncbi_cohort.py` and its long-read hint. Pilot five isolates, then scale to at least 20 independent studies per species.
3. Add `flye_mob_recon`, then `trycycler_mob_recon`, `hybracter_long` and `plassembler`, to `.github/workflows/real-tools.yml` (manual dispatch only), or run `test/real_tools/check_real_tool.py` locally and commit the record under `test/real_tools/records/`.
4. Publish a long-read ranking only once a reviewed real-binary record exists (`test/real_tools/records/REVIEWS.tsv`), and move `validation_status` up only on that evidence.

## Phase 4: results from other tools: provenance and fair ranking

1. **Provenance.** Optional `[provenance]` manifest keys (`tool_version`, `settings`, `run_date`, `operator`, `url`) copied into `run_manifest.json`; the report marks such rows "imported, unverified". Code: `python/user_tools.py`, the import branch of `scripts/04_run_tools.sh`.
2. **Early check.** `plasbench tools check-import` lists, before scoring, which sample outputs name contigs the assembly lacks, so the "ran it on the wrong file" mistake is found at once. Mirror it in the window.
3. **Held-out ranking.** A blind-holdout panel whose truth the submitter never sees, scored by the maintainers, built on `submission ingest` and `submission score` ([EXTERNAL_BENCHMARK_PROTOCOL.md](EXTERNAL_BENCHMARK_PROTOCOL.md) says no blind-holdout claim exists yet). This is the only way to rank a result PlasBench did not run without trusting the submitter.
4. Keep the three routes distinct in docs and window: import mode (ranked in your own report), submission bundles (archived, not ranked), `import-external-benchmark` (archived, native ranks unchanged).

## Phase 5: the cross-track study

On the Phase 3 cohort, run short-read, long-read and hybrid tools on the same isolates against the same independent truth, and report it as its own table that answers "is long-read sequencing worth it for plasmids?". Never merge it into one leaderboard.

## Phase 6: structural additions, only after an audit

List what exists first: `python/bin_quality.py` (contamination, fused plasmids), `python/bin_agreement.py` (splits and joins), `python/score_plasmids.py` (circular truth). Add only what is missing, most likely a per-predicted-plasmid circularity flag compared with the truth. Host-to-plasmid linkage through long reads is research, not a benchmark gap.

## Order

Phases 0 and 1 first. Phase 2 starts early because it is long compute. Phase 3 needs Phase 2's tooling and feeds Phases 4 and 5 (one cohort serves both). Phase 4 provenance can run in parallel with Phase 3.

## Verification for each phase

* Phase 1: `python test/test_local_inputs.py`, `bash test/run_tests.sh` (or the shards touching `test_cli_parity`, `test_command_dictionary`, `test_ui_help`, `test_ai_kb`), and the manual walk-through in LONG_READS_AND_WEB_TOOLS.md on the demo cohort.
* Phase 2: `plasbench check` on the sheet; the archived report shows at least three species at 20 or more independent studies, with the interval caveat visible.
* Phase 3: a committed, reviewed real-tool record per long-read tool; a pilot where long-read tools are scored and none is skipped for independence.
* Phase 4: a deliberately mismatched import is flagged by `check-import`; a held-out panel scores a submission without the submitter receiving truth.
