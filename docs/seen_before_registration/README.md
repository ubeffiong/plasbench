# Results seen before registration, besides cohort 1

Score and status tables of the project's other real-data runs, copied on 5 December 2026 from the project lead's study folders, so that everything seen before
registration is on record. Columns that held local file paths were removed; nothing else was changed. [Cohort 1](../../results_real_cohort1/README.md) is separate.

| Study (run) | Isolates with completed tool runs |
|---|---|
| `Public-v4-3runs` (21 November 2026) | `escherichia_coli_samn50713113` |
| `5-cohort-v4` (21 and 22 November 2026) | that one, `klebsiella_pneumoniae_samn53300893`, `salmonella_enterica_samn51024918`, `staphylococcus_aureus_samea122657418` |
| `public-v4` (3 December 2026) | `escherichia_coli_samn50713113`, `klebsiella_pneumoniae_samn53300893` |

Tools: MOB-recon, Platon, plasmidSPAdes and the coverage baseline.

* **None of these four isolates is in the registered cohort or the negative controls.** One, `salmonella_enterica_samn51024918`, comes from a BioProject that also
  has isolates in them.
* A `negative-controls-v1` run was started on 21 November 2026: four negative-control isolates were downloaded and pre-processed, one assembly is recorded as
  failed, and **no tool was run** on any of them.
* These runs are small, partial and not a tool comparison. They are exploratory.

## 6 December 2026: every installed tool on one isolate

To find out which tools failed on real data, every tool that can run was run on `escherichia_coli_samn50713113` (an isolate from the runs above; not in the registered
cohort or the negative controls). Tables: [scores](all-tools-2026-12-06.scores.tsv), [status](all-tools-2026-12-06.tool_status.tsv). Local file paths were removed.

* Tools run: MOB-recon, Platon, plasmidSPAdes, gplas2 (seeded from MOB-recon), geNomad, RFPlasmid, PlasmidHunter, PlaScope, PlasmidEC, plASgraph2 and the coverage and
  replicon baselines. gplas2 with an external classifier, Flye and Trycycler (circular truth) and the reference baseline (reference set not built) were skipped.
* The run exposed and led to the fixing of failures in gplas2 (seed names, `-c extract` and `-c predict`, SPAdes 4 depth tags), geNomad (memory), PlasmidEC (a thread option
  its script does not take), RFPlasmid (CheckM data, pandas version), PlaScope (an option it does not accept) and plASgraph2 (read the contigs, not the graph).
  Details: [decision record](../decisions/2026-12-06-gplas2-seed.md) and the changelog.
* Base-level F1 on this one isolate, as the report gave it (rounded; recomputed independently with minimap2 within about one point): PlaScope 0.97, PlasmidEC 0.97, RFPlasmid 0.97,
  MOB-recon 0.94, Platon 0.94, PlasmidHunter 0.90, gplas2 0.89, replicon baseline 0.70, plasmidSPAdes 0.45, coverage baseline 0.45, plASgraph2 0.45, geNomad 0.40.
* **This is one isolate and a check that tools run, not a tool comparison.** Nothing is concluded from the order, and the configurations were changed during the work
  (see the changelog), so they are not the registered ones. PlasmidHunter had also been run on this isolate before; its earlier result was reused in an intermediate run.

## 8 December 2026: replicon types of the Evaluation Study reference plasmids

The 5,527 reference plasmid sequences of `evaluation-study-v1` were typed with MOB-typer (replicon and relaxase types): [tables, scripts and limits](../evaluation_study_replicon_types/README.md). Only reference sequences were typed. No reads were run, no tool was scored, and no isolate of the registered cohort or negative controls is in that sheet.

## 20 December 2026: eleven tools on a second isolate of the Evaluation Study

`klebsiella_pneumoniae_samn61880625` (GCF_062052460.1, SRR39775178, 3 reference plasmids; in `evaluation-study-v1`, in neither registered set) was run with 11 tools to check the mobile element tables and the hand check on a second real
isolate: [scores](klebsiella-samn61880625-2026-12-20.scores.tsv), [status](klebsiella-samn61880625-2026-12-20.tool_status.tsv). Local file paths were removed. The run was interrupted twice and resumed from finished work, so most
rows read `reused`; plasmidEC failed once and was re-run.

* Tools run: MOB-recon, Platon, plasmidSPAdes, gplas2 (seeded from MOB-recon), geNomad, RFPlasmid, PlasmidHunter, PlaScope, PlasmidEC, plASgraph2 and the coverage baseline. The reference baseline was skipped (reference set not built); the replicon baseline did not appear in the run.
* **One isolate and a check of the mobile element outputs, not a tool comparison.** Nothing is concluded from the scores. The hand check on it is in [../curated/klebsiella-samn61880625-v0/](../curated/klebsiella-samn61880625-v0/README.md).

