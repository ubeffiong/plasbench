# Metagenomic standards: definitions, thresholds, reporting and upkeep

The machine-readable registry is `config/metagenomic_standards.tsv`: every threshold and metric with its definition, source, version and date last reviewed.
The code reads thresholds from it, and each run records the ones it used in `metagenomics.run_manifest.json`. Guide: [METAGENOMICS.md](METAGENOMICS.md).

## Thresholds

| id | value | Where it comes from |
|---|---|---|
| `nc_min_precision`, `nc_min_recall` | 0.95, 0.90 | Near-complete bins, [PlasMAAG preprint](https://www.biorxiv.org/content/10.1101/2025.02.26.640269v2) |
| `mq_min_precision`, `mq_min_recall` | 0.90, 0.50 | Medium quality, same source |
| `truth_min_identity`, `truth_min_query_coverage` | 0.97, 0.90 | Same source, **from a summary of its Methods; confirm against the paper before citing** |
| `plasmid_bin_min_score` | 0.75 | Same source, cluster-level geNomad score |
| `length_small_max`, `length_large_min` | 10 kb, 50 kb | PlasBench (the isolate leaderboard's cuts) |
| `abundance_low_max`, `abundance_high_min` | 0.01, 0.10 | PlasBench |
| `copy_low_max`, `copy_high_min` | 2, 10 | PlasBench |
| `depth_low_max`, `depth_high_min` | 10x, 50x | PlasBench |
| `min_communities_interval`, `min_communities_test` | 5, 6 | PlasBench ([STATS_VALIDATION.md](STATS_VALIDATION.md)) |

The preprint was read; the journal version was not. PlasBench's own choices are conventions, not community standards.

## Reconstruction metrics

Let a bin's contigs be matched one-to-one to truth plasmids by maximum overlap.

* `bin_precision`: matched true plasmid contigs / all binned contigs. `bin_recall`: matched / all truth plasmid contig memberships. `bin_f1`: their harmonic
  mean; 0 when truth exists and nothing is predicted.
* `bp_precision`, `bp_recall`, `bp_f1`: the same weighted by length, with their own matching. Blank unless every needed contig length is known
  (`length_basis`).
* Quality tier per truth plasmid, from its matched bin: near-complete, medium quality, partial, missed. `quality_basis` says bp or contig count.
* `amber_purity_bp`, `amber_completeness_bp`, `ari_bp` follow the formulas of [AMBER](https://github.com/CAMI-challenge/AMBER) 2.0.8, read from its source and
  reimplemented: bin purity against the bin's majority genome, averaged over bins; for each genome the largest share found in one bin; the bp-weighted adjusted
  Rand index. **Difference:** completeness here is averaged over truth plasmids only, not every genome, because the task is plasmid recovery.
* `split_truth_bins`: plasmids whose unshared contigs are in more than one bin. `merge_predicted_bins`: bins no single plasmid explains.
* `false_positive_contig_rate` (and `_bp_rate`): chromosome and virus truth contigs placed in any plasmid bin / all of them. This is the measure of a
  plasmid-free community.

* `nmi_bp`: normalised mutual information of bins against genomes (arithmetic mean of the entropies), bp-weighted.
* `split_cost`, `merge_cost`, `plaseval_dissimilarity`: PlasEval's definitions from `python/bin_agreement.py` (length^0.5, repeat-aware), over truth and
  predicted plasmid bins; 0 is identical. The two costs name the **repair**: `split_cost` is high when bins mix plasmids, `merge_cost` when a
  plasmid is fragmented (the opposite way round from the counts `split_truth_bins` and `merge_predicted_bins`).
* `circular_claims_confirmed`: of the bins a tool claims circular that can be judged, how many are near-complete for a plasmid the references say is circular.
* Cross-check: `amber_purity_bp`, `amber_completeness_bp` and `ari_bp` agreed with AMBER 2.0.8 to within 5e-7 on eight random fixtures (2026-12-03;
  completeness compared on plasmid-only fixtures, where the two definitions coincide).

## Classification metrics

Per class precision, recall, F1 over contigs of known class (`unknown` and unlabelled contigs are left out; `unlabelled_calls` counts them). `macro_f1` over the
classes the tool declares and the truth contains. `plasmid_mcc`: plasmid against everything else. `plasmid_auprc`: average precision of `plasmid_probability`;
a contig the tool did not report scores 0.

## Statistics

Per tool, within one information regime, truth status, comparison group and evaluation type: the mean over scored communities, with a 95% interval from
`python/resampling.py` (the isolate track's code) over independent units (`reference_cluster_id`, else community). Pairs of tools are compared on the
communities both scored, by sign-flip permutation with Holm adjustment within the group; the Wilcoxon p-value is shown beside it, unadjusted. Missing and failed
runs are counted and never silently dropped. No overall ranking is produced.

## Minimum reporting checklist

A checklist PlasBench proposes for itself. We found no formal plasmid-specific community standard (search of 2026-12-03).

1. Community source, environment, read technology, depth, and whether it is synthetic, mock or real.
2. How truth was made: references, their versions and checksums, alignment thresholds, plasmids absent from the assembly.
3. Assembler, version and parameters; whether samples were co-assembled.
4. Every tool's version, parameters, database release and any overlap between that database and the truth.
5. Coverage per tool: communities scored, missing, failed.
6. Precision and recall (by count and bp), quality tiers, false positives on plasmid-free material.
7. Intervals, or the statement that there were too few independent units.
8. Environment strata; do not generalise from one environment.
9. Circularity and host linkage claims, with the independent evidence for each, or none.
10. The run manifest.

## Keeping this current

* **Review yearly.** Entries carry `last_reviewed`. When reviewing, re-read the source, update `value` and `definition`, raise `version`, set the date, and note the
  change in `CHANGELOG.md` with the earlier results it affects.
* **Add a metric:** implement it in `python/meta_score.py`, add its registry entry (the test `test/test_metagenomic_hardening.py` fails without one), define it
  here, add a test with a hand-computed value.
* **Add a tool:** record it in `config/metagenomic_ecosystem_intake.tsv` (licence, output contract, database overlap), write
  `adapters/adapt_meta_<tool>.sh`, add it to `--meta-tools`, and mark it as not run on real software until it has been.
* **Add a dataset:** pin accessions and checksums, record licence and truth construction, and set `reference_cluster_id` from an ANI dereplication.
* **Published numbers from other studies are cited, never merged into PlasBench results.**
