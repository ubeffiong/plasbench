# Prior work: what PlasBench adopts, and what is still missing

PlasBench is not the first plasmid benchmark. This page lists the strongest points of earlier work, what PlasBench does
about each, and which gaps are **open**. "Implemented" means code and tests exist; it does not mean a result exists.

Reading status, as of 1 December 2026: the two Teixeira papers and the Connor preprint were read from their pages (the 2025
paper in part); PlasEval and plsMD were seen only through search summaries and this repository's earlier notes.

| Work | Its strongest points |
|---|---|
| [Teixeira et al., Brief Bioinform 2025](https://doi.org/10.1093/bib/bbaf589) | 12 detection and 4 reconstruction tools on 250 isolates; hybrid truth; homogeneity, completeness and NMI with bootstrap intervals; perfect-reconstruction counts; groups analysed separately |
| [Teixeira et al., response, 2026](https://academic.oup.com/bib/article/27/3/bbag317/8709878) | Checked that rankings hold under length weighting, without unbinned chromosome, and under PlasEval |
| [Connor et al., bioRxiv 2025](https://doi.org/10.1101/2025.07.24.666686) (preprint) | 568 isolates of one species complex; per-isolate recall and precision; medians; public workflow |
| [Mane et al., PlasEval, BMC Bioinformatics 2024](https://doi.org/10.1186/s12859-024-05941-0) | Weighted, repeat-aware bin dissimilarity split into split, join, extra and missing |
| plsMD, BMC Bioinformatics 2026 ([article](https://doi.org/10.1186/s12859-026-06585-y)) | Per-plasmid recall published as supplementary data |

## Adoption and gaps

| Point | In PlasBench | State |
|---|---|---|
| Contig-level homogeneity, completeness, NMI, pooled | `benchmark.contig_clustering.tsv` | Implemented; definitions differ as listed below |
| Length-weighted version, and without unbinned chromosome | Same table, `weighting` and `scope` | Implemented |
| Pooled values include between-isolate information | Per-isolate means written beside pooled values | Implemented (an addition) |
| Intervals | Cluster bootstrap over studies or clonal groups | Implemented |
| Perfectly reconstructed plasmids | `perfect_plasmids`; CPRR remains the stricter endpoint | Implemented |
| Separate taxon groups | `all`, Enterobacterales, *Enterococcus*, species with 5 or more isolates | Implemented |
| Do rankings hold across metric families | `benchmark.metric_family_agreement.tsv` | Implemented |
| PlasEval dissimilarity | `python/bin_agreement.py`, comparison gate | Implemented earlier; agreement with the original is recorded in [PLASEVAL_REPLICATION](PLASEVAL_REPLICATION.md) and was **not re-run** for this page |
| Published outcomes beside a run | `plasbench compare-published` (plsMD, Teixeira) | Implemented earlier |
| Neutrality: who configured each tool | `config/tool_config_provenance.tsv` | Table implemented. **Open:** every developer relationship is `not_declared`; no tool author has reviewed a configuration |
| HyAsP | `tools.d/available/hyasp` | Manifest and adapter tested with a stand-in. Installed through PlasBench on 28 December 2026 (`plasbench check --with-addons hyasp` installs it at setup). Run once on a real isolate on 31 December 2026 against a 1,000-plasmid database (31 records, length-weighted bin F1 0.126; one isolate, not a ranking). **Open:** `hyasp create` downloads each record from NCBI, so a database of PLSDB's 72,556 plasmids would take days; the 1,000 were drawn from PLSDB and may include this isolate's plasmid |
| gplasCC (classifier plus binner in one step; the successor of the plasmidEC then gplas2 workflow) | `tools.d/available/gplascc` | Manifest, model choice and adapter tested with stand-ins. Kept beside gplas2, never instead of it; labelled a pipeline. Installed through PlasBench on 14 December 2026 and run once on one isolate (see [the run record](tool-inventory/RUNS.md)). Run on a second real isolate on 31 December 2026 (K. pneumoniae, 18 records, length-weighted bin F1 0.343; one isolate, not a ranking): that run found and fixed a species-name parsing fault, and showed the Zenodo database download can fail on a 429. **Open:** the database build dates are unverified; the General model needs more than 47 GB of RAM; authors have not reviewed the configuration |
| gplas2 seeded by a classifier ensemble | `gplas2_external` accepts supplied labels | **Open:** the published seeding was not verified and no converter from plasmidEC output exists |
| 250-isolate breadth | `pub-teixeira2025` (5, deposited truth) and `pub-teixeira2025-selfbuild` (232 of the other 245, verified read pairs) | Cohorts built. **Open:** truths not yet assembled, no tool run |
| 568 *Klebsiella* isolates | `pub-connor2025`: 487 of 579 table isolates passed every check | Cohort built. **Open:** no tool run; which 568 the preprint used is not listed; no per-sample results to compare |
| plsMD actually run | Wrapper tested with a stand-in; installs natively since 28 December 2026 (`plasbench install-tools plsmd`, no Docker). Run once on a real isolate on 31 December 2026 against the full PLSDB 2024_05_31_v2 (72,556 sequences, BLAST index built locally): 4 records (154,188 bp), CPRR 0/1; 13,234 s. Headline length-weighted precision 1.000, recall 0.203, F1 0.337, but only 20.6% of the predicted bases passed the alignment gate (strict precision 0.205, strict F1 0.204): the 110,942 bp record aligns to the truth plasmid over about 99 kb (0.635 of it) in rearranged pieces, and three of its alignments cross large gaps, so their row identity (0.43 to 0.68) fails the 0.90 floor although the aligned bases match at 0.999 ([explained in METHODS](METHODS.md), `plasbench analysis alignment-gate-audit`). Quote the strict figures, not 1.000. The other three records (43 kb, replicons Col_pHAD28 twice and ColRNAI) align to nothing in the truth, which holds one plasmid. One isolate, not a ranking; scores, audit and database overlap kept in `docs/tool-inventory/evidence/`. | **Open:** only one isolate; the truth lists one plasmid and the three small records are unjudged (real small plasmids the long-read truth lacks, or false); whether the scorer should use a gap-compressed identity is the maintainer's decision. Database overlap checked: PLSDB holds no copy of this isolate's plasmid (best relative covers 80.9% at 97.8% identity), only related plasmids |
| A large real result | `results_real_cohort1/` has 10 isolates | **Open:** the external evaluation is separate |
| Independent truth | Tiers, independence classes, primary analysis without fallback | Implemented; few cohort rows qualify, so **open** as evidence |

## Validation against the study's own predictions

`python/reproduce_teixeira_reconstruction.py` runs PlasBench's clustering code on the authors' published per-contig
predictions (no tool is run). Result, in `cohorts/published/teixeira2025.reconstruction.tsv`: **gplas2 ranks first on NMI in
both taxon groups, with count or length weighting, with or without unbinned chromosome**, which agrees with the published
ordering and the 2026 response. This validates the metric implementation and conventions on real data. It does not
validate PlasBench's truth labelling, tool runs or its own endpoints. The paper's printed values were not compared digit
for digit.

## Reviewed before adopting

| Their choice | Adopted? | Why |
|---|---|---|
| Unicycler 0.5.0 short-read assemblies for every tool | As an option for comparison runs: `ASSEMBLER=unicycler` | Graph tools expect its graph; changing the default would alter the registered protocol |
| Exclude contigs under 1 kb and chromosome/plasmid ties | Yes, in the contig view | Same rule PlasBench's contig layer already used |
| Pooled clustering metrics | Yes, beside per-isolate means | Pooled values include between-isolate information |
| Bootstrap over isolates | No: clusters of study or clone | Isolates of one study are not independent |
| gplas2 and PlasBin-Flow fed by the best detector (PlaScope or Plasmer) | Not yet | Choosing the detector from the same truth favours the binner; if added it must be a separately named variant |
| PlasBin-Flow results substituted for one taxon | No | A post-hoc substitution; PlasBench scores the declared configuration |
| HyAsP | Manifest only | Upstream unchanged since 2022; include for replication, not as a default |
| PlasEval metric | Yes (already) | Peer-reviewed, repeat-aware |
| Connor et al.: QUAST precision and recall, assemblies from SPAdes | Precision and recall not adopted | Base-level scores already measure this without counting duplicated coverage twice; SPAdes is already the default |
| Connor et al.: report medians per tool | Yes (`median_f1`) | Published medians are recorded in the cohort's `.publication.json` |

## Where definitions differ from the publication

* PlasBench leaves out and counts `SHORT` (under 1 kb), `AMBIGUOUS`, `UNPLACED` and `CHIMERIC` contigs. The publication's
  methods also exclude contigs under 1 kb and contigs mapping equally well to a chromosome and a plasmid.
* The publication labels each chromosome replicon separately; PlasBench uses one chromosome class per isolate.
* The publication labels contigs with `nucmer`; PlasBench uses `minimap2` (95% identity over 80% of the contig).
* A contig with several truth or predicted classes has its weight shared equally; the publication expands it by its own rule.
* A failed run counts as binning nothing.

So compare directions and orders, not third decimal places.

## What PlasBench does not claim as new

Plasmid benchmarking, length-weighted evaluation, repeat-aware bin dissimilarity, hybrid-assembly truth and bootstrap
intervals all have prior publications. The claim under test is narrower: see [the research question](RESEARCH_QUESTION.md).

## Applying it to a larger external run

All of the new views are post hoc. On a finished run they need `scores.tsv`, `tool_status.tsv`, the sample sheet, the
stage-6 provenance tables, and for the contig view each isolate's `contig_labels.tsv` and each tool's bins file. Check that
those two were kept before cleaning a data folder. No tool is rerun, and no score or rank changes.
