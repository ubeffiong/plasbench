# Registering the protocol, running the cohort, archiving it and having it rebuilt

**Status on 4 December 2026: not registered.** The [registration plan](REGISTRATION_PLAN.md) is prepared. `config/prereg.tsv` is frozen inside the repository, confirmed by the project
owner. That is a lock, not an external registration. Nothing in this page has been submitted anywhere.

## Decisions to make before registering

Only the project owner (with any panel) can make these. Record each with `plasbench analysis prereg`.

| Decision | Options | Note |
|---|---|---|
| Headline treatment of repeats and filtered sequence | Keep the registered endpoint with resolved values beside it; or make `*_resolved_lower` or `*_resolved_strict` the headline | The registered endpoint ignores this sequence (shown by `test/test_simulated_truth.py`). Changing it after seeing results is exploratory |
| Hypotheses H1 to H7 and their thresholds (H8 to H10 are `proposed` and need your confirmation first) | Confirm, change or drop | `config/research_hypotheses.tsv`; draft text in [HYPOTHESES_REGISTRATION_DRAFT.md](HYPOTHESES_REGISTRATION_DRAFT.md) |
| Tool set and each tool's configuration | Confirm `config/tool_config_provenance.tsv`; declare developer relationships; invite author review | |
| Cohort and exclusion rules | Independent-truth subset, species targets, negative controls | `plasbench run --independent-truth-only` |
| Time and memory budget | One declared budget per hardware profile | Decided on 2 December 2026: 172800 s (two days) per tool per isolate by default (`config/prereg_decisions.tsv`); memory is not limited |
| Scorer version | The commit the cohort is scored with | The multi-chromosome fix and added columns are listed in the changelog |

## A run already examined: cohort 1

Cohort 1, the first real-data run: 10 public isolates, run by the IHVN Bioinformatics Team with PlasBench 0.2.3 on 14 November 2026 (MOB-recon, Platon, plasmidSPAdes and a coverage baseline) was examined before any registration ([results](../results_real_cohort1/README.md)). It is exploratory, informed the
[decision on repeats](decisions/2026-12-04-repeat-scoring.md), and shares no isolate or study with the proposed cohort or the negative controls. Declare it in the registration.

## An evaluation already under way

An external evaluation started before registration is **not confirmatory** for anything chosen after its data were seen. State
its start date, what had been inspected, and the PlasBench commit it uses. Do not change its software mid-run. Its results
can be re-scored afterwards from the retained alignments, and both versions reported.

## Steps

1. Freeze: `plasbench analysis freeze-prereg --write`, then `--verify`.
2. Deposit `config/prereg.tsv`, `config/prereg.lock.json`, `config/research_hypotheses.tsv`, the sample sheet with its lock,
   `config/tool_capabilities.tsv`, `config/tool_config_provenance.tsv` and the commit identifier in a public registry that
   timestamps (for example OSF Registries). Put the registration link here.
3. Pass the release gate for the tools you will report (below) and tag the version.
4. Run the cohort. Keep predictions, alignments, truth tables and contig labels.
5. Archive and check:

   ```bash
   plasbench analysis archive-run create --results-dir results --data-dir data --sample-sheet samples.tsv --out run-archive
   plasbench analysis archive-run rebuild run-archive --manifest-sha256 <digest printed by create> --report rebuild_report.tsv
   ```

6. Deposit the archive with a DOI (for example Zenodo).
7. Ask someone outside the project to download it, install only Python and this version, and run:

   ```bash
   python python/archive_run.py rebuild run-archive --report rebuild_report.tsv
   ```

   They send back the report, their name and affiliation, the date and the machine. Add it to
   `docs/EXTERNAL_REVIEW_LOG.md` with their consent.

A rebuild shows that the scores follow from the archived files. It does not show that reads regenerate those files or that
the truth is right. A second level, re-running the tools from reads on another machine, is stronger and separate.

## The release gate

`python python/release_gate.py` blocks until each release-supported tool has a reviewed real-run record and pinned databases.

* Records: run the *Real tools* workflow, **read** each record, then commit it under `test/real_tools/records/`.
* Databases: enter a SHA-256 in `config/download_checksums.tsv` only for a download you verified.
* Waivers in `config/release_waivers.tsv` name who approved them. They are not a way to pass the gate quietly.
