# Replicon typing of the reference plasmids of evaluation-study-v1

Part of the [Evaluation Study cohort](../EVALUATION_STUDY_COHORT.md) documentation; recorded among the things seen before registration ([plan](../REGISTRATION_PLAN.md), [list](../seen_before_registration/README.md)).

Descriptive analysis, 8 December 2026. Not part of the PlasBench pipeline, not reviewed by a person, not a benchmark result. No tool was scored.

**What was done.** The 5,527 plasmid accessions listed in the `plasmid_accessions` column of [`cohorts/evaluation-study-v1.tsv`](../../cohorts/evaluation-study-v1.tsv) were downloaded from NCBI (E-utilities, nuccore FASTA) and typed with MOB-typer 3.1.9 (`mob_typer -x`, replicon and relaxase types, from MOB-suite's own database), in batches of 100.

**Size cut-off.** To save time, the second script types only sequences of 1 Mb or less. 127 records were longer (mostly Ralstonia megaplasmids and chromosome-like contigs). 64 of them were typed anyway, because the first attempt had already finished one batch containing them before it was stopped. 63 were not typed: see `not_typed.tsv`. `skipped_over_1Mb.tsv` lists all 127 with their lengths.

**Result.** 5,464 of 5,527 sequences typed; 4,130 (75.6%) have a replicon type; 373 distinct types.

**Files**
- `mob_typer_results.tsv`: MOB-typer output, one row per sequence.
- `accessions_isolates_species_bioprojects.tsv`: accession, sample_id, species (first two words of `organism`), BioProject.
- `skipped_over_1Mb.tsv`, `not_typed.tsv`: sequences over 1 Mb, and those not typed.
- `1_download_and_type_first_attempt.sh`, `2_type_sequences_up_to_1Mb.sh`: the scripts as run (WSL, `plasbench` conda environment; the author's personal folder path was replaced by `$D`, set it to the folder that holds `all_plasmids.tsv`; the rest is as run).

**Limits.** MOB-typer reports types found in its own database; no type does not mean no replicon. Species are first-two-word labels, 62 of 315 are placeholders ("sp.") or genus-level. A type seen in one species may reflect one study. PlasmidFinder was not run.
