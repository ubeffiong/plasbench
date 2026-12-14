# PlasBench: software for benchmarking plasmid-reconstruction tools against complete bacterial reference genomes

**Manuscript for a preprint and for an F1000Research Software Tool Article, written for version 0.6.3.** Items in square brackets are for the author to fill in or
confirm: they are facts that only the author or the author's institution can supply. See [the submission plan](SUBMISSION_PLAN.md) before posting or submitting.

**Author:** Ubokobong Effiong ([ORCID 0009-0004-2463-2501](https://orcid.org/0009-0004-2463-2501))

**Affiliation:** [the form the institution has authorised in writing]

**Corresponding author:** ueffiong@ihvnigeria.org

**Keywords:** plasmid, benchmarking, genome assembly, antimicrobial resistance, bacterial genomics, reproducibility, workflow, open-source software

---

## Abstract

**Background.** Many tools predict which sequences of a bacterial genome are plasmid. They are usually evaluated on different isolates with different definitions of
accuracy, so their reported numbers cannot be compared directly, and a tool can score well on bases while recovering few intact plasmids.

**Methods.** PlasBench reduces every tool, whether a classifier, a binner or a re-assembler, to one predicted-plasmid FASTA and projects it onto a complete long-read or
hybrid reference whose sequences are labelled plasmid or chromosome from the NCBI sequence report, never by a tool under test. It reports base-level precision, recall
and F1 beside plasmid-level recovery and structural measures, records the evidence tier of each reference and keeps short-read, long-read and hybrid results apart. It is
a Python and Bash command-line program with a local browser window, installable with conda or as a container image.

**Results.** Version 0.6.3 is released under GPL-3.0-only and archived on Zenodo. We describe the software and illustrate its output on one *Escherichia coli* isolate, on
which twelve methods, including two trivial baselines, ran to completion. The example shows what the software produces; one isolate cannot rank tools.

**Conclusions.** PlasBench gives laboratories a common, auditable way to compare plasmid-reconstruction tools on their own isolates. It has not yet been validated by
people outside the project, and it makes no claim about which tool is best.

---

## Introduction

Plasmids carry antimicrobial-resistance genes and move between bacteria, so recovering them from sequencing data matters for surveillance. Short reads assemble plasmids
poorly, in part because repeats are shared between plasmids and the chromosome, and complete reconstruction from short reads alone is frequently not possible (Arredondo-Alonso
et al., 2017). Many tools now classify assembled contigs (for example Platon, RFPlasmid, PlaScope, geNomad, PLASMe and PlasmidHunter), group contigs into plasmids
(MOB-suite, gplas) or re-assemble plasmid sequence (plasmidSPAdes, Plassembler).

A user choosing among them meets three problems: the tools are evaluated on different data; accuracy is counted differently (per contig, per base or per plasmid); and the
reference truth is often produced by a method that resembles one of the tools being tested. PlasEval (Mane et al., 2024) addresses the comparison of predicted plasmid bins
with a ground truth. PlasBench addresses the surrounding workflow: it fixes one scoring contract for every tool, builds the reference truth without using any tool under
test, records how strong the evidence for each reference is, runs the tools, and reports the results by input type.

PlasBench is a benchmark harness. It does not identify the plasmids in a clinical sample, infer outbreaks or transmission, or confirm that a candidate is a closed plasmid.

## Methods

### Implementation

**Reference truth.** For each isolate a complete long-read or hybrid assembly is the reference. Each reference sequence is labelled plasmid or chromosome from the
`assigned_molecule_location_type` field of the NCBI sequence report. A sequence that cannot be labelled unambiguously stops the run until a person decides, rather than
being defaulted to chromosome. An assembly without explicit evidence of long-read or hybrid sequencing is rejected as truth.

**One contract for every tool.** Each tool's output is converted to a single predicted-plasmid FASTA and aligned to the reference with minimap2 (Li, 2018). Predicted bases
are projected onto the reference, giving a base-level confusion matrix with plasmid as the positive class: true positives are plasmid bases claimed, false positives are
chromosomal bases claimed and false negatives are plasmid bases missed. Predicted bases that do not map, or map outside the labelled reference, are reported but not counted
as false positives, and redundant coverage is a diagnostic rather than a penalty. A plasmid counts as recovered when at least 90% of it is covered (the threshold is
configurable). Where an alignment is ambiguous between chromosome and plasmid, repeat-resolved bounds are also reported; a tool is named the leader only if it is separated
from the runner-up both by the headline score and by the stricter repeat-resolved score in a paired test.

**Binning.** For tools that group contigs into plasmids, length-weighted bin precision, recall and F1 and diagnostics of split and merged plasmids are reported. The
best-match precision, recall and F1 and the normalised dissimilarity are re-implemented from the published definitions of PlasEval, without using its code. When compared with
the original program on Linux, the two agreed in all 59 constructed and random cases; on 53 *E. coli* isolates from the PlasEval study, 210 of 211 pairs agreed within 0.001
and none disagreed.

**Tools.** The registry holds 28 entries: 20 reconstruction or classification routes (MOB-suite `mob_recon`, Platon, plasmidSPAdes, two gplas2 routes, geNomad, PLASMe,
RFPlasmid, PlasmidHunter, Plasmer, PlaScope, plASgraph2, PlasmidEC, plsmd, plasbin-flow, and the long-read and hybrid routes Flye with MOB-suite, Plassembler, two
Hybracter modes and Trycycler with MOB-suite), three trivial baselines (depth of coverage, replicon marker and reference match) and five synthetic methods used only by the
demonstration. Users can add their own tool by declaring it in a manifest. Third-party tools are installed on request, with consent, into isolated environments.

**Reporting.** Results are not pooled across input tracks. Each track has its own ranking with intervals from resampling isolates, and a difference that is not supported is
flagged. An offline HTML report presents the results. A separate workflow scores metagenomic community bins.

**Software.** The pipeline stages (setup, download, truth, assembly, tools, scoring, aggregation and reconstruction) are written in Bash and Python, with a Python package
(`plasbench`) providing per-step commands and a browser window served only on the local machine. Automated tests are included, and continuous integration is configured for
Python 3.9, 3.11 and 3.13.

**Use of generative AI.** Generative AI (Claude, Anthropic, used through Claude Code) was used to help write and test the software, its documentation and drafts of this
manuscript, to reduce development time. [AUTHOR: list each model and version used, and any other AI tool, then confirm: "The author reviewed, edited and verified all
AI-assisted content and takes full responsibility for it." No AI tool is an author.]

### Operation

**Requirements.** Linux, macOS, or Windows with WSL 2 or Docker; at least 4 CPU cores, 8 GB RAM and 30 GB free disk (16 to 32 GB RAM and 60 to 100 GB recommended; some
optional tools need more); internet access to download isolates and install tools. Scoring works offline.

**Installation and use.**

```bash
plasbench check --yes          # check the machine; install missing tools and databases with consent
plasbench demo                 # synthetic end-to-end run that needs no internet
plasbench run --cohort <file>  # download, build truth, assemble, run tools, score and report
plasbench ui                   # open the local browser window
```

The scoring steps are also provided as a CWL workflow, registered on WorkflowHub, and as Galaxy tool wrappers.

## Use cases

**1. Inputs and outputs.** A run takes a cohort sheet (tab-separated, one row per isolate with its reference assembly accession and read run accession). For each isolate and
tool it produces a predicted-plasmid FASTA, and across isolates a table `scores.tsv` (one row per isolate and tool, with the base counts, precision, recall, F1 and plasmid
recovery), a leaderboard per input track and an HTML report. A sample report is included in the repository (`docs/sample_report/`).

**2. A worked example on one isolate.** *E. coli* BioSample SAMN50713113 (reference GCF_056157895.1, short reads SRR35156819, BioProject PRJNA1308800) has a hybrid reference
with two plasmids totalling 206,441 bp. Twelve methods ran to completion (Table 1). The run was made to find tools that fail on real data, and several tool configurations
were corrected during that work.

**Table 1. Base-level results on one isolate (illustration of output, not a comparison of tools).**

| Method | Kind | Precision | Recall | F1 | Plasmids recovered (of 2) |
|---|---|---|---|---|---|
| Coverage baseline | trivial baseline | 0.98 | 0.30 | 0.45 | 1 |
| Replicon baseline | trivial baseline | 1.00 | 0.54 | 0.70 | 0 |
| geNomad | classification | 0.38 | 0.41 | 0.40 | 1 |
| PlaScope | classification | 1.00 | 0.95 | 0.97 | 2 |
| plASgraph2 | classification | 1.00 | 0.29 | 0.45 | 1 |
| PlasmidEC | classification | 1.00 | 0.94 | 0.97 | 2 |
| PlasmidHunter | classification | 0.86 | 0.95 | 0.90 | 2 |
| Platon | classification | 1.00 | 0.89 | 0.94 | 1 |
| RFPlasmid | classification | 1.00 | 0.94 | 0.97 | 2 |
| gplas2 (seeded by MOB-recon) | binning | 0.87 | 0.91 | 0.89 | 1 |
| MOB-recon | binning | 0.96 | 0.92 | 0.94 | 2 |
| plasmidSPAdes | re-assembly | 1.00 | 0.29 | 0.45 | 1 |

The order of the values must not be read as a ranking. This is one isolate of one species; the reference was polished with the same short reads that the tools received, so it
is not fully independent of them; the methods answer different tasks; and the configurations changed during the run. [AUTHOR: add each tool's version and database, taken
from the run manifest of this study.]

**3. Demonstration without data.** `plasbench demo` builds a synthetic cohort with synthetic methods and produces the full report. It checks that the software works and
says nothing about real tools.

## Discussion

PlasBench makes comparisons of plasmid tools consistent and auditable. It does not by itself decide which tool is best.

**Limitations.** Truth depends on the quality of the deposited reference and its annotation. Results from small or species-skewed cohorts do not generalise. The scoring rules
are choices: for example, unmapped predicted sequence is not counted against a tool in the headline score. None of the binning metrics has yet been reviewed by anyone
independent of the project. Several optional tools have large memory or installation requirements. The software was written and is maintained by one author, and its usability
has not yet been tested by a completed study with outside users.

**Future work.** A preregistered comparison on an independent cohort, a pilot with outside users, and review of the scoring methods by an independent expert.

## Data and software availability

**Data.** The worked example uses public NCBI data: BioProject PRJNA1308800, BioSample SAMN50713113, assembly GCF_056157895.1 and run SRR35156819. Its score and status tables
are in the repository (`docs/seen_before_registration/all-tools-2026-12-06.*.tsv`). [AUTHOR: for F1000Research, also deposit these tables on Zenodo and cite that DOI here.]
The synthetic demonstration data are generated by the software.

**Software.**

- Software available from: https://github.com/ubeffiong/plasbench/releases
- Source code available from: https://github.com/ubeffiong/plasbench
- Archived source code at time of publication: https://doi.org/10.5281/zenodo.24899585 (version 0.6.3)
- License: GPL-3.0-only

## Author contributions

Ubokobong Effiong: conceptualisation, software, validation, writing (original draft, review and editing). [AUTHOR: confirm; add anyone who meets authorship criteria.]

## Competing interests

The author develops PlasBench. The project collaborates with Julian Paganini, first author of gplas2 and PlasmidEC, both of which PlasBench evaluates. [AUTHOR: confirm and
add any other interest.]

## Grant information

[AUTHOR: state funding, or "The author(s) declared that no grants were involved in supporting this work."]

## Acknowledgements

[AUTHOR: wording approved by the institution, and only people who agreed to be named.]

## References

1. Arredondo-Alonso S, Willems RJ, van Schaik W, Schürch AC. On the (im)possibility of reconstructing plasmids from whole-genome short-read sequencing data. *Microb Genom.* 2017;3(10). https://doi.org/10.1099/mgen.0.000128
2. Robertson J, Nash JHE. MOB-suite: software tools for clustering, reconstruction and typing of plasmids from draft assemblies. *Microb Genom.* 2018;4(8). https://doi.org/10.1099/mgen.0.000206
3. Schwengers O, Barth P, Falgenhauer L, et al. Platon: identification and characterization of bacterial plasmid contigs in short-read draft assemblies. *Microb Genom.* 2020;6(10). https://doi.org/10.1099/mgen.0.000398
4. Antipov D, Hartwick N, Shen M, et al. plasmidSPAdes: assembling plasmids from whole genome sequencing data. *Bioinformatics.* 2016;32(22):3380-3387. https://doi.org/10.1093/bioinformatics/btw493
5. Arredondo-Alonso S, Bootsma M, Hein Y, et al. gplas: a comprehensive tool for plasmid analysis using short-read graphs. *Bioinformatics.* 2020;36(12):3874-3876. https://doi.org/10.1093/bioinformatics/btaa233
6. Paganini JA, Kerkvliet JJ, Vader L, et al. PlasmidEC and gplas2: an optimized short-read approach to predict and reconstruct antibiotic resistance plasmids in *Escherichia coli*. *Microb Genom.* 2024;10(2). https://doi.org/10.1099/mgen.0.001193
7. Camargo AP, Roux S, Schulz F, et al. Identification of mobile genetic elements with geNomad. *Nat Biotechnol.* 2024;42(8):1303-1312. https://doi.org/10.1038/s41587-023-01953-y
8. van der Graaf-van Bloois L, Wagenaar JA, Zomer AL. RFPlasmid: predicting plasmid sequences from short-read assembly data using machine learning. *Microb Genom.* 2021;7(11). https://doi.org/10.1099/mgen.0.000683
9. Royer G, Decousser JW, Branger C, et al. PlaScope: a targeted approach to assess the plasmidome from genome assemblies at the species level. *Microb Genom.* 2018;4(9). https://doi.org/10.1099/mgen.0.000211
10. plASgraph2: using graph neural networks to detect plasmid contigs from an assembly graph. *Front Microbiol.* 2023;14:1267695. https://doi.org/10.3389/fmicb.2023.1267695 [AUTHOR: add the author list]
11. Tang X, Shang J, Ji Y, Sun Y. PLASMe: a tool to identify PLASMid contigs from short-read assemblies using transformer. *Nucleic Acids Res.* 2023;51(15):e83. https://doi.org/10.1093/nar/gkad578
12. Tian R, Zhou J, Imanian B. PlasmidHunter: accurate and fast prediction of plasmid sequences using gene content profile and machine learning. *Brief Bioinform.* 2024;25(4):bbae322. https://doi.org/10.1093/bib/bbae322
13. Zhu Q, Gao S, Xiao B, He Z, Hu S. Plasmer: an accurate and sensitive bacterial plasmid prediction tool based on machine learning of shared k-mers and genomic features. *Microbiol Spectr.* 2023;11(3):e04645-22. https://doi.org/10.1128/spectrum.04645-22
14. Bouras G, Sheppard AE, Mallawaarachchi V, Vreugde S. Plassembler: an automated bacterial plasmid assembly tool. *Bioinformatics.* 2023;39(7):btad409. https://doi.org/10.1093/bioinformatics/btad409
15. Li H. Minimap2: pairwise alignment for nucleotide sequences. *Bioinformatics.* 2018;34(18):3094-3100. https://doi.org/10.1093/bioinformatics/bty191
16. Mane A, Sanderson H, White AP, Zaheer R, Beiko R, Chauve C. PlasEval: a framework for comparing and evaluating plasmid detection tools. *BMC Bioinformatics.* 2024;25:365. https://doi.org/10.1186/s12859-024-05941-0
