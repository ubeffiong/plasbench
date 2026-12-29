# Metagenomic track: scientific validation, fairness and statistics

Status: **experimental**. This page records what has been checked, how, and what has not. It is not a validation by anyone independent of the developer.
Guide: [METAGENOMICS.md](METAGENOMICS.md); thresholds: [METAGENOMIC_STANDARDS.md](METAGENOMIC_STANDARDS.md).

## Paired isolate-plus-metagenome design (proposed)

The metagenomic track has no independent truth for real samples. A paired design would culture isolates from the same sample, close them, and use their
plasmids as the truth a plasmid reconstruction from the sample's metagenome should recover; Hi-C contact maps and shared methylation motifs would then link
plasmid contigs to hosts as orthogonal evidence. No pipeline here combines the two, no such dataset has been collected, and nothing in this track is validated
against one. See [REFERENCE_MATERIALS.md](REFERENCE_MATERIALS.md) for the design of the physical materials and [MULTI_SAMPLE_DESIGN.md](MULTI_SAMPLE_DESIGN.md) for the multi-sample case.

## Metric cards

Common rules unless a card says otherwise. **Unit:** one community and one tool. **Ambiguous sequence** (class `unknown`) is neither a hit nor chromosome
contamination; sequence shared by plasmids counts for each. **Missing or failed** results have no value and are listed, never averaged as 0 (the separate
`mean_missing_as_zero` column shows that view). **Undefined** is blank. Interpretation: higher is better unless stated.

| Metric | Definition (numerator / denominator) | Edge cases | Limitations |
|---|---|---|---|
| `bin_precision` | matched true plasmid contigs / all binned contigs | blank when nothing is binned; contigs outside the truth count against it | counts every contig equally |
| `bin_recall` | matched true plasmid contigs / truth plasmid contig memberships | blank without truth plasmids | only plasmids present in the assembly |
| `bin_f1` | harmonic mean of the two | 0 when truth exists and nothing is predicted | per-contig tools lose to one-to-one matching |
| `bp_precision` | matched bp / binned bp | blank unless every needed length is known | long contigs dominate |
| `bp_recall` | matched bp / truth plasmid bp | as above | as above |
| `bp_f1` | harmonic mean of the two | as above | as above |
| `amber_purity_bp` | mean over bins of majority-genome bp / labelled bp in the bin | bins with no labelled contig are left out | rewards many tiny pure bins |
| `amber_completeness_bp` | mean over truth plasmids of best single-bin share | unrecovered plasmids count 0 | plasmids only, unlike AMBER over all genomes |
| `ari_bp` | adjusted Rand index of binned labelled contigs, bp pairs | 1 for a single trivial grouping | ignores unbinned contigs |
| `nmi_bp` | mutual information / mean entropy, bp | 1 when both sides have one group | ignores unbinned contigs; can mislead alone |
| `split_cost` | PlasEval cost of splitting bins that **mix** plasmids / its normaliser (lower is better) | blank without lengths | depends on alpha 0.5 |
| `merge_cost` | PlasEval cost of merging the **fragments** of one plasmid (its join cost) / its normaliser (lower is better) | as above | as above |
| `plaseval_dissimilarity` | split + join + extra + missing, normalised (lower is better) | 0 is identical | repeat search can be capped |
| `nc_plasmids` | truth plasmids with matched-bin precision at least 0.95 and recall at least 0.90 | by contig count when lengths are missing (`quality_basis`) | thresholds from one study |
| `mq_plasmids` | the same at 0.90 and 0.50, near-complete included | as above | as above |
| `split_truth_bins` | plasmids whose unshared contigs are in more than one bin (lower is better) | shared repeats do not count | a count, not a size |
| `merge_predicted_bins` | bins no single plasmid explains (lower is better) | as above | a count, not a size |
| `false_positive_contig_rate` | non-plasmid truth contigs called plasmid / all of them (lower is better) | the measure for negative controls | short contigs weigh as much as long |
| `false_positive_bp_rate` | the same by bp | blank without lengths | |
| `chromosome_contamination_fraction` | chromosomal contigs / binned contigs (lower is better) | blank with no bins | |
| `virus_contamination_fraction` | viral contigs / binned contigs (lower is better) | as above | |
| `macro_f1` | mean F1 over supported classes present in truth | tools with different supported classes are not comparable | class balance is ignored |
| `plasmid_mcc` | Matthews correlation, plasmid against the rest; uncalled contigs count as not plasmid | blank when a margin is empty | |
| `plasmid_auprc` | average precision of plasmid probability | tied scores form one step; unreported contigs score 0 | depends on prevalence |
| `circular_claims_confirmed` | claimed-circular bins that are near-complete for a circular truth plasmid | unjudgeable claims are left out | says nothing about unclaimed circles |

Intervals and tests are described below; quality tiers follow `nc_plasmids` and `mq_plasmids`.

## Ground truth

| Evidence tier | Meaning | Not evidence for |
|---|---|---|
| `simulated_known_truth` | reads simulated from declared references | real samples |
| `reference_confirmed` | `verified`: checked against complete references of the sequenced material | other settings |
| `long_read_validated` | independent long-read or plasmidome assembly of the same sample | completeness of the long-read assembly |
| `mock_community` | physical mock of known members | complex natural communities |
| `unresolved` | no truth; never scored | anything |

Tiers come from the sheet's `truth_status`, so they are **declarations** that PlasBench records, not verifies. Alignment-supported truth built by
`meta build-truth` also records identity and coverage thresholds, ambiguous contigs and each plasmid's fraction present in the assembly. Not assessed
automatically: reference completeness, reference redundancy and selection bias. Use `reference_cluster_id` from an ANI dereplication.

## Fairness protocol

1. Compare tools only on one assembly per community, and only within a regime, truth status, comparison group and evaluation type.
2. Compare classifiers with classifiers and reconstructors with reconstructors; never penalise a tool for a task it does not claim.
3. Fix versions and databases and record them (`meta_tool_versions.tsv`, `database_identity`); state overlap between databases and truth.
4. Give every tool the same threads and memory, and disclose the hardware (run manifest).
5. Keep failures and missing results visible; read coverage before means.
6. Keep default parameters, or tune every tool by the same rule on communities that are not used to compare.
7. Repeat stochastic steps (`meta stress-design --seeds`).

PlasBench enforces 1, 2 and 5. Items 3, 4, 6 and 7 are the experimenter's to carry out.

## Statistics

The unit is an independent reference cluster (else community), never a contig. Intervals use the isolate track's cluster interval from 5 units; paired
sign-flip permutation tests from 6, Holm-adjusted within a group. Beside each p-value: mean and median difference, wins, losses, ties, matched-pairs
rank-biserial correlation, and the range of the mean when any one community is left out. A significant difference can be too small to matter; judge by the
effect size. A simulation in `test/test_metagenomic_validation.py` checks that noise is not called significant far above 5% with 8 units; it does not map
every design.

## Validation report (2026-12-03)

| Claim | How checked | Result |
|---|---|---|
| Known cases: complete, partial, fragmented, merged, chromosomal, wrongly assigned, outside-truth, ambiguous, shared, plasmid-free | hand-computed expectations | pass |
| ARI, NMI, MCC, average precision, precision | independent brute-force implementations on 25 random fixtures | agree to 2e-6 |
| Purity, completeness, ARI against AMBER 2.0.8 | 8 random fixtures | agree to 5e-7; **not rerun automatically** |
| PlasEval dissimilarity | calls the isolate track's implementation, which has its own replication | no separate check here |
| Paired test false-positive rate | 300 null simulations, 8 units | within bound |
| geNomad, its contig baseline, metaplasmidSPAdes, SCAPP, MetaBAT2, MEGAHIT, Flye end to end | one simulated community each | ran after one fix; accuracy not generalisable |

**Not established:** performance on real communities with plasmid-positive truth (none is shipped); any independent replication; scientific validity of the
chosen thresholds; behaviour on large assemblies with real tools.

## Experiments

```bash
plasbench meta scenarios
plasbench meta stress-design --replicons replicons.tsv --scenario depth --seeds 3 --out-dir stress
plasbench meta consensus -p predictions_meta --tools toolA toolB toolC --community c1 --min-support 2
plasbench meta replay --results-dir results_meta --out-dir replayed
plasbench meta combine --results run_depth5 run_depth30 --out-dir combined
plasbench meta scaling --sizes 1000 100000 --out scaling.tsv
```

* A stress design changes one factor; each value is a folder with a replicon table and `run.sh`.
* Consensus is a hypothesis to test, not an improvement: score it beside its components. Its chaining rule can join bins.
* Replay says `reproduced` only when every input checksum matches and every value is equal.
* Combine never pools datasets; it reports rank agreement when at least three tools are shared.
* Scaling measures PlasBench's scoring only, not the external tools.

## First experiments on real output (2026-12-03)

**Replay:** the three real runs were scored again from their recorded manifests: every input checksum matched and none of the 8 results differed.

**Consensus** of geNomad contigs, metaplasmidSPAdes and SCAPP on one simulated community:

| Bins | bin F1 (count) | bp F1 |
|---|---|---|
| SCAPP alone | 0.43 | 0.48 |
| geNomad contigs alone | 0.10 | 0.52 |
| metaplasmidSPAdes alone | 0.09 | 0.04 |
| consensus, support 1 (union) | 0.28 | 0.58 |
| consensus, support 2 | 0.13 | 0.22 |
| consensus, support 3 | 0.09 | 0.04 |

Consensus did not clearly help: the union was best by bp and worse than SCAPP by count, and requiring agreement lost recall. One community supports no
general statement.

**Scaling** of PlasBench's own scoring (WSL, 6 CPUs, 7 GB, one run each, timed with memory tracing on):

| Contigs | bins, s | classification, s |
|---|---|---|
| 1,000 | 0.04 | 0.02 |
| 10,000 | 0.24 | 0.12 |
| 100,000 | 2.7 | 2.0 |
| 1,000,000 | 39 | 31 |

Traced memory at one million contigs (about 210 MB and 170 MB) is what scoring adds, not the input tables already in memory.

## Roadmap status

| Phase | Built | Not built |
|---|---|---|
| 5 Validation | known cases, metric oracle, cards, tiers, effect sizes, fairness protocol | reference quality and redundancy assessment |
| 6 Robustness | scenario catalogue, stress designs, dataset registry, cross-dataset comparison | a curated multi-dataset cohort and its results |
| 7 Workflows | workflow registry, baselines, consensus | weighted or confidence-based consensus; isolate-track combinations |
| 8 Performance | runtime and peak memory per tool, disk check, scoring scaling | profiling-led optimisation of the whole workflow; large-scale demonstration |
| 9 Reproducibility | versions, hashes, replay | environment reconstruction, lockfiles for this track, independent user testing |
| 10 Reporting | profiles, failure categories, evidence wording | performance-against-resource plots |
| 11 Maintainability | registries, contracts, tests | architecture review and debt register |
| 12 Publication | nothing | studies, replication, manuscripts |

The isolate track is unchanged: the feature-freeze exception covers the metagenomic track only.

## Independent testing checklist (not yet carried out)

Ask someone who did not build it to: install; run `meta fetch-references`, `simulate` and a `genomad` run; score their own tables; interrupt and resume;
read the report and state what it does and does not show; `meta replay` the run. Record where they needed help.
