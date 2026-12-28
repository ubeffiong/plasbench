# How PlasBench compares with neighbouring benchmarks (sourced)

Written 15 December 2026. Every statement about another project is a short quotation from its own page, with the link, and says what was **not** read. A capability is credited to a project only when its page says so; "not stated" means the page I read does not say, not that the project lacks it. PlasBench's own side is in [CAPABILITIES.md](CAPABILITIES.md), where each row names the command, output, report section and test.

## What was read

| Project | Pages read | Not read |
|---|---|---|
| PlasEval | [GitHub README](https://github.com/cchauve/PlasEval) | The paper (the publisher page redirected to a login), so its simulations and analyses are unverified |
| PlasmidToolBenchmarking | [GitHub README](https://github.com/C-Connor/PlasmidToolBenchmarking), its file list, and the [bioRxiv preprint](https://www.biorxiv.org/content/10.1101/2025.07.24.666686v1) (first 58% of the full text verbatim) | The rest of the preprint |
| Plassembler simulated-read benchmark | [GitHub README](https://github.com/gbouras13/plassembler) and [benchmarking_results_sim.md](https://github.com/gbouras13/plassembler/blob/main/docs/benchmarking_results_sim.md) | The real-data page, the simulation pipeline and the Zenodo record |
| "Circling in on plasmids" (Teixeira, Souque, Earl, Manson and colleagues; [Briefings in Bioinformatics 2025, doi 10.1093/bib/bbaf589](https://doi.org/10.1093/bib/bbaf589); [bioRxiv 2025.07.28.667252](https://www.biorxiv.org/content/10.1101/2025.07.28.667252)) | Located 28 December 2026. Only the abstract and search-result summaries were read; the [bioRxiv full text](https://www.biorxiv.org/content/10.1101/2025.07.28.667252.full.pdf) and the supplement were not opened | Not read: its methods in detail (assembler versions, truth-assembly selection, the contig-labelling rules) and every number beyond the abstract. It reports 12 detection and 4 reconstruction tools on 250 Enterobacterales and Enterococcus genomes with hybrid-assembly truth, and excludes incomplete references. Earlier text said "a study described to PlasBench as from the Broad Institute"; the affiliation was not checked and is not asserted. Nothing is credited to it beyond what the abstract states |

## What each project documents

| Capability | PlasEval | PlasmidToolBenchmarking (Connor et al., Melbourne and Monash) | Plassembler benchmark |
|---|---|---|---|
| What it is for | Compares plasmid bins: "from the draft assembly of a single isolate bacterial pathogen, groups of contigs" | "benchmarking several plasmid detection tools"; six tools on 568 *K. pneumoniae* complex isolates | Plassembler (with Flye and Raven) against Unicycler |
| Splits, joins, extra, missing | Yes: dissimilarity terms "Extra", "Missing", "Split", "Join", length-weighted | Not stated; true and false positives and negatives from BLAST | Counts of "Missed Plasmids" and "Incomplete/Fragmented Plasmids" |
| Repeats and copy number | "a branch-and-bound algorithm computes the pairing between repeats contigs"; "The comparison mode can account for multiple copies of a contig" | Not stated | Not stated |
| Resource use | Records "the time taken to execute the method" and a recursion cap; no benchmark numbers | "Compute time and RAM usage for each tool was recorded ... through the Nextflow trace file" (preprint) | Wall-clock time and maximum memory at 1, 8 and 16 threads |
| Stratification by plasmid features | Not stated (only a contig-length filter) | Plasmid length against performance (preprint); the pipeline also reports dead ends, coverage, k-mer sharing | Not stated |
| Simulation | Not stated | Not stated | "read sets simulated from 20 assemblies"; depth, copy number and repeats "not stated" |
| Truth | A ground-truth bin table | Complete hybrid assemblies | QUAST against ground truth |

## Where PlasBench stands, from [CAPABILITIES.md](CAPABILITIES.md)

- **Implemented and tested:** PlasEval-style decomposition, per-plasmid outcome (perfect, fragmented, merged, partial, missed), repeat-resolved bounds, stratified recovery and a multivariable drivers model, runtime and memory and CPU and scaling per tool, depth and read-quality ladders, simulated reads from a real reference, and calibration of the statistics by simulation. A check against the original PlasEval program is built in.
- **Added after this comparison was first written:** accuracy per thread-hour with a study-clustered interval and a dominance listing over accuracy, compute and memory; a record of the machine that ran the tools; one error profile (whole, fragmented, duplicated, chimeric, missed) comparable across binners and tools that write sequences.
- **Partly:** the score, reliability and speed trade-off in the decision table (no memory axis, no interval; the new cost table adds both).
- **Added later still:** strata by contig length, insertion-sequence count and chromosome similarity; stress simulation of plasmid biology (copy number, number of plasmids, similarity, inserted repeats, contamination) with failure thresholds, on simulated truth only; one report section, "Which tool, for what", reading these tables together with an evidence word on every cell and no score.
- **Not yet built:** per-run temporary disk and I/O.
