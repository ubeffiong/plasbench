# Metagenomic Plasmid Benchmarking

**Status: experimental.** The track is separate from isolate benchmarking. It has its own truth, metrics and report, names no overall winner, and nothing in it
has been validated by an independent group. What has and has not been run on real software is listed under [Adapter status](#adapter-status).

## Scope and safety boundary

Use isolate mode for a cultured isolate with its own reference. Use metagenomics only for mixed communities (wastewater, environmental, gut, surveillance). A
metagenomic candidate bin is not a host assignment, a closed plasmid or a clinical confirmation. Host linkage needs independent long-read, Hi-C, methylation or
validated co-abundance evidence; PlasBench records such evidence and never scores it from bin membership.

## Three ways to use it

| You have | Command | What happens |
|---|---|---|
| Your own tool outputs and a truth table | `plasbench meta score -s sheet.tsv -p predictions_meta -o results_meta` | Score and report |
| Reads or an assembly | `plasbench run --mode meta -s sheet.tsv --meta-tools genomad metaplasmidspades` | Assemble, build truth, run tools, score, report |
| Nothing yet, and complete reference genomes | `plasbench meta simulate`, then `plasbench run --mode meta` | A community with known answers |

## Start to finish with a simulated community

1. Describe the replicons in a table (one row per chromosome or plasmid):

```text
replicon_id  fasta        biological_class  genome_id  record  circular  copy_number  abundance
org1_chr     org1.fasta   chromosome        org1       chr     no        1            1.0
org1_p1      org1.fasta   plasmid           org1       p1      yes       4            1.0
org2_chr     org2.fasta   chromosome        org2       chr     no        1            0.3
```

`record` picks one sequence of a multi-record FASTA. `abundance` is the genome's relative abundance (above 0, at most 1); `copy_number` is copies per
chromosome. A community may have no plasmid at all (a negative control).

2. Simulate reads, install the tools, run:

```bash
plasbench meta simulate --replicons replicons.tsv --out-dir sim --community mini --seed 42 --depth 25
plasbench install-tools metagenomics
bash env/download_genomad_db.sh
plasbench run --mode meta -s sim/metagenomics.simulated.tsv --meta-tools genomad genomad_contigs metaplasmidspades --study meta-mini
```

3. Open the report: `plasbench open-report --results-dir studies/meta-mini/results`, or **Runs & reports** in the window.

The simulator is small and deterministic (uniform substitution errors, no coverage or GC bias). It gives known truth for testing a pipeline and comparing
settings. It is not a model of a sequencer, and its results are labelled synthetic.

## The community sheet

One row per source sample; a multi-sample community has several rows with the same `community_id`. Copy `cohorts/metagenomics.example.tsv`, or make one from a
folder of paired reads:

```bash
plasbench meta init-sheet --reads-dir reads/ --out meta_samples.tsv --environment wastewater
plasbench meta validate -s meta_samples.tsv
```

| Column | Meaning |
|---|---|
| `community_id`, `sample_id` | Required. Rows sharing a `community_id` are co-assembled. |
| `information_regime` | Required: `single_sample`, `multisample` (needs a graph or `coverage_tsv`), `graph_aware` (needs a graph), `long_read_supported`. |
| `truth_status` | Required: `synthetic`, `mock`, `verified`, `long_read_validated` (truth from independent long-read or plasmidome assembly) or `unavailable`. `synthetic`, `long_read_validated` and `verified` must supply truth; a `mock` without truth is kept and never ranked. |
| `reads_1`, `reads_2`, `long_reads`, `long_read_type` | Inputs of the workflow. `long_read_type`: `nano-hq` (default), `nano-raw`, `pacbio-hifi`, `pacbio-raw`. |
| `assembly_fasta`, `assembly_graph_gfa` | Use your own assembly instead of assembling. |
| `truth_contigs_tsv` | Truth for the contigs of `assembly_fasta`. |
| `replicons_tsv` | Replicon table; the workflow builds truth for the assembly it makes. |
| `reference_cluster_id` | Communities built from the same or near-identical references. They count as one unit in statistics. |
| `comparability_group` | Results are only summarised within the same group, regime and truth status. |

Provenance columns (`dataset_class`, `dataset_license`, `truth_provenance`, `independence_status`, `database_overlap_status`, `database_identity`,
`tool_mode`, `assembler`, `container_image`, `container_digest`, `read_depth_x`, `community_complexity`, `phage_burden`, `contamination_level`, ...) are
preserved in the run manifest; `plasbench meta validate -s sheet.tsv --release-ready` requires the ones a public release needs. `database_overlap_status` must
say whether a predictor's database holds truth sequences or close relatives.

## Truth

`truth_contigs.tsv`:

```text
contig_id  truth_bin_id  biological_class  length  abundance  copy_number
```

The first three columns are required. `biological_class` is `plasmid`, `chromosome`, `virus` or `unknown`. A plasmid row must name its plasmid; a contig shared
by several plasmids lists them with `|`. `contig_id` is the first word of the FASTA header.

Build it from complete references:

```bash
plasbench meta build-truth --assembly assembly.fasta --replicons replicons.tsv --out truth/truth_contigs.tsv
```

Each contig is aligned with minimap2 (circular references are doubled). It is labelled when at least 90% of it aligns to a reference at 97% identity or more.
Sequence matching both a plasmid and a chromosome is `unknown` and not scored either way. Beside the table, `truth_contigs.replicons.tsv` says how much of each
replicon the assembly holds: a plasmid with no contig cannot be recovered by anyone from that assembly and is **not** in the recall denominator, so check it.

### Physical control: BMock12

`plasbench materialize-meta-bmock12 --out-dir controls` downloads BMock12's checksum-pinned scaffolds, graph and gold standard
([raw reads: SRR8073716](https://www.ncbi.nlm.nih.gov/sra/SRR8073716), not downloaded) and writes
`controls/bmock12/metagenomics-bmock12-verified.tsv` (the file name is kept for compatibility; its `truth_status` is `mock`). Or in one step:

```bash
plasbench run --mode meta --cohort bmock12 -p predictions_meta
```

Its gold standard gives source-genome membership only, so every contig is labelled chromosome. It measures **false positives** (`false_positive_contig_rate`)
and never plasmid recall or precision.

## Tool output contracts

Predictions live in `PREDICTIONS/<tool>/<community_id>.bins.tsv` (reconstruction):

```text
predicted_bin_id  contig_id  graph_path  orientation  path_confidence  plasmid_score  ambiguity_status  source_tool
```

or `<community_id>.classification.tsv` (classification only):

```text
contig_id  predicted_class  plasmid_probability  chromosome_probability  phage_probability  uncertainty_status  source_tool  supported_classes
```

* A header with no rows means "ran and found no plasmid". Write it; do not leave the file out.
* `<community_id>.failed` (first line: the reason) records a failed run.
* A community with neither is reported `missing`.
* `contig_id` must be the community assembly's. If none of a file's IDs match, that result is marked failed with an example of each.

Turn native outputs into these tables:

```bash
plasbench normalize-meta-classifier --tool genomad --input sample_aggregated_classification.tsv --out predictions_meta/genomad/community_01.classification.tsv
plasbench normalize-meta-classifier --tool ppr_meta --input ppr_meta.csv --threshold 0.70 --out predictions_meta/ppr_meta/community_01.classification.tsv
plasbench meta normalize-plasmids --assembly assembly.fasta --plasmids plasmids.fasta --tool mytool --out predictions_meta/mytool/community_01.bins.tsv
plasbench meta bin-classifier --clusters clusters.tsv --classification community_01.classification.tsv --assembly assembly.fasta --tool mybinner --out predictions_meta/mybinner/community_01.bins.tsv
plasbench meta import-bioboxes --input binning.tsv --tool mytool --predictions-dir predictions_meta
```

Never invent graph paths, confidence, circularity, host linkage or long-read support that a tool did not report.

## The workflow

`plasbench run --mode meta` runs `scripts/meta/meta_run.sh`. Stage numbers mirror the isolate track:

| Stage | Does |
|---|---|
| 0 | Check the tools the chosen stages need |
| 3 | fastp, then metaSPAdes or MEGAHIT (`--meta-assembler`), or `flye --meta` for long reads; skipped when the sheet gives an assembly |
| 2 | Build truth from `replicons_tsv` |
| 4 | Run `--meta-tools` and normalize their output |
| 5 | Score and write the report |
| 6 | Rebuild the report only |

```bash
plasbench run --mode meta -s sheet.tsv --meta-tools genomad --threads 8 --memory-gb 32
plasbench run 4 5 --mode meta -s sheet.tsv --meta-tools scapp -o results_meta
plasbench run --mode meta -s sheet.tsv --meta-tools genomad -p predictions_meta
plasbench run --mode meta -s sheet.tsv --meta-tools genomad --write-script run_meta.sh
```

* **Resume:** run the same command again (or `plasbench study resume`). A finished step is reused when its inputs and settings are unchanged;
  `--force-rerun-tools` redoes it.
* **Failures:** one tool's failure is recorded (`meta_tool_status.tsv`, a `.failed` marker, the report) and the others continue. An assembly failure stops the run.
* **Watching:** `plasbench status --study NAME` and `plasbench diagnose --study NAME` read the same events and lock as isolate runs. Logs: `logs/meta_<community>_<step>.log`.
* **Clusters:** save a script with `--write-script` and submit it with your scheduler. `plasbench hpc` generates isolate jobs only.
* **Not supported for this mode:** Apptainer, batches, panels and submissions, `--cleanup` (for Docker see [Clusters and containers](#clusters-and-containers)).
  Isolate options are refused, not ignored.

### Adapter status

| Tool (`--meta-tools`) | Output | Run on real software by PlasBench |
|---|---|---|
| metaSPAdes (assembler) | assembly, graph | yes (4.0.0, one simulated community, 2026-12-03) |
| `genomad` | classification | yes (geNomad 1.12.0, database 1.9, one simulated community, 2026-12-03) |
| `genomad_contigs` (baseline) | each plasmid-called contig is a bin | yes (same run) |
| `metaplasmidspades` | plasmid sequences, mapped to bins | yes (SPAdes 4.0.0, same community) |
| `scapp` | confident cycles, mapped to bins | yes (metaSPAdes graph, one simulated community) |
| `metabat2_genomad` | clusters kept when geNomad supports them | yes (MetaBAT2 2.18, MEGAHIT assembly, one simulated community) |
| `flye_circular` | circular contigs geNomad calls plasmid | yes (Flye 2.9.7, simulated long reads without indels) |
| `plasmaag` | imports its `candidate_plasmids.tsv` | **no**: needs about 32 GB of memory; the importer follows its README |
| MEGAHIT, Flye (assemblers) | assembly | yes (same runs) |

"No" means tested only against made-up fixtures, or not at all. Check the logs and the tables before relying on such a result. A run on one tiny community
shows that the plumbing works, not how accurate a tool is. Install with `plasbench install-tools metagenomics` (metaSPAdes, geNomad, minimap2, fastp, MEGAHIT);
install SCAPP, MetaBAT2 and PlasMAAG from their own instructions. `plasbench meta tools` prints the current status.

**What the first real run showed** (one simulated community: two 400 kb chromosome segments and five real plasmids of 64 to 190 kb, 25x chromosome depth,
metaSPAdes assembly). geNomad: classification macro F1 0.80. geNomad contigs as bins: bin F1 0.10 by contig count but 0.52 by bp (each contig is its own bin,
so only one contig per plasmid can match). metaplasmidSPAdes: one bin, precision 1.0, recall 0.05. These numbers describe one tiny community and say nothing
general about the tools.

On the same community: SCAPP gave 8 bins (bin F1 0.43), and MetaBAT2 plus geNomad on a MEGAHIT assembly scored 0.11. On simulated long reads, Flye circles
plus geNomad scored 0.89; the geNomad-contig baseline scored the same, because there every plasmid assembled into one circle. Simulated long reads without
indels are far easier than real ones.

## Results

| File | Holds |
|---|---|
| `metagenomics.report.html` | The dashboard |
| `metagenomics.summary.tsv` | One reconstruction row per tool and community, with `status` (`scored`, `missing`, `failed`) |
| `metagenomics.bin_metrics.tsv` | Per predicted bin |
| `metagenomics.classification_metrics.tsv` | One classification row per tool and community |
| `metagenomics.plasmid_metrics.tsv` | Per truth plasmid: precision, recall, quality tier |
| `metagenomics.method_summary.tsv` | Means, coverage, intervals |
| `metagenomics.paired_comparisons.tsv` | Paired tests on shared communities |
| `metagenomics.strata.tsv` | Recovery by plasmid length, abundance, copy number, complexity, phage burden, contamination, environment |
| `metagenomics.pr_curves.json` | Plasmid classification curves |
| `metagenomics.run_manifest.json` | Input checksums (sheet, truth, predictions, assembly, graph, reads), code version, thresholds, hardware |
| `meta_tool_status.tsv`, `run_events.jsonl` | Workflow runs only |

Other commands:

```bash
plasbench meta report -s meta_samples.tsv -o results_meta
plasbench report-pdf --results-dir results_meta
plasbench meta compare --first results_a --second results_b --out difference.tsv
plasbench meta export-bioboxes -s meta_samples.tsv -p predictions_meta --out-dir bioboxes
plasbench import-mobilome-evidence --gff sample_mobilome.gff.gz --community community_01 --sample sample_01 --out results_meta/metagenomics.mobilome_evidence.tsv
```

Short forms: `plasbench meta` and `plasbench beta` are aliases of `plasbench metagenomics`; `-s`, `-p`, `-o` mean sheet, predictions folder, results folder.

## Interpretation

Definitions and thresholds are in [METAGENOMIC_STANDARDS.md](METAGENOMIC_STANDARDS.md). In short:

* **Reconstruction:** one-to-one bin matching; precision, recall and F1 by contig count and by bp; near-complete and medium-quality plasmid counts; AMBER-style
  purity, completeness and ARI; splits, merges, false positives and contamination.
* **Classification:** per-class precision, recall, F1, macro F1, plasmid MCC and average precision. A classifier is never credited with reconstruction.
* **Comparing tools:** only within one regime, truth status, comparison group and evaluation type. Look at coverage first: a tool scored on fewer communities is
  not directly comparable (`mean_missing_as_zero` shows the pessimistic view). No interval below 5 independent units, no paired test below 6.
* A blank value means undefined or not computable (for example bp metrics without contig lengths). It is not zero.

## Cohort readiness

`cohorts/metagenomics-real-v1.tsv` (Zymo mock and wastewater runs) and `cohorts/metagenomics-physical-mock-v1.tsv` (BMock12, MBARC-26, HMP mock) are review
lists: their rows have no contig truth here, so they validate and are never ranked. MBARC-26 and the HMP mock stay pending until their component references can
be pinned and projected onto contigs. The `.example.tsv` files are templates, not runnable data. There is **no real plasmid-positive truth** in the repository
yet; simulation is the only built-in source of plasmid-positive truth.

## Pinned reference community, CAMI and other benchmarks

```bash
plasbench meta fetch-references --out-dir references
plasbench meta simulate --replicons references/replicons.tsv --out-dir sim --seed 42
```

The panel (`config/metagenomic_reference_panel.tsv`) is a 300 kb segment of *E. coli* K-12 with the F plasmid, pOSAK1 and pBR322, each pinned by SHA-256; a
changed record is refused. It is small and easy: use it to check an installation, not to compare tools.

**CAMI II** (toy human microbiome, [CC BY 4.0](https://frl.publisso.de/resource/frl:6425518)): each sample archive is 9 to 19 GB, so PlasBench does not
download it. With a sample you downloaded yourself:

```bash
plasbench meta camisim-truth --mapping gsa_mapping.tsv.gz --genomes source_genomes --out truth_contigs.tsv
```

A source record whose FASTA header says "plasmid" is a plasmid; `--overrides` settles others, and the provenance file counts source IDs that matched nothing.
Some CAMI reference files count plasmids as part of the host genome; check yours. **This importer was tested on a made-up mapping in CAMISIM's documented
format, not on a CAMI download.**

**MBARC-26** ([data descriptor](https://pmc.ncbi.nlm.nih.gov/articles/PMC5037974/), CC BY 4.0) publishes no contig truth, and published plasmid lists for it
disagree. Download the reference genomes yourself, then:

```bash
plasbench meta replicons-from-genomes --genomes mbarc_genomes --out replicons.tsv
plasbench meta build-truth --assembly assembly.fasta --replicons replicons.tsv --out truth_contigs.tsv
```

Review `replicons.review.tsv` before trusting it. No MBARC-26 truth is shipped or claimed.

## Long reads, multisample coverage, hosts, database novelty

* `plasbench meta simulate --long-reads` writes long reads (substitution errors only) and a sheet with `long_reads`.
* A `multisample` community assembled from several samples gets per-sample contig depth in `community/<id>/coverage/` (`plasbench meta coverage` by hand);
  MetaBAT2 uses it.
* `plasbench meta import-host-evidence --table hosts.tsv --community c1 --source NAME --out results_meta/metagenomics.host_evidence.tsv` (columns
  `contig_id`, `host`, `method`: `long_read`, `hic`, `methylation`, `validated_coabundance` or `prediction`). Shown in the report, never scored.
* `plasbench meta build-truth --novelty-database plsdb.fasta` labels each truth plasmid known, related or novel (same rule as the isolate track's PLSDB
  analysis); the report stratifies by it.

## Clusters and containers

```bash
plasbench meta hpc-script -s meta_samples.tsv -o results_meta --scheduler slurm --meta-tools genomad --out run_meta.sbatch
```

**Docker:** only with an image built from your checkout (`plasbench runtime build`, then `plasbench run --mode meta --runtime docker ...`). Published images from 0.6.1 hold this workflow's code,
but PlasBench does not run this mode in them yet: neither they nor their metagenomic tools have been tried. **This path has not been run against a Docker engine.** Apptainer is not supported for this mode.
`workflows/cwl/metagenomics-score.cwl` scores tables, taking the scorer from a source folder you pass as an input.

## Validation, experiments and replay

Metric cards, truth evidence tiers, the fairness protocol, what has been verified, and the `scenarios`, `stress-design`, `consensus`, `replay`, `combine` and
`scaling` commands are in [METAGENOMIC_VALIDATION.md](METAGENOMIC_VALIDATION.md). Each run also writes `metagenomics.failures.tsv` and
`metagenomics.tool_profiles.tsv`; the report shows both, with the evidence tier of every community.

## Ecosystem intake and synthetic design

Record a candidate tool, workflow, dataset or evidence provider in `config/metagenomic_ecosystem_intake.tsv` and check it before implementing it:

```bash
plasbench validate-meta-intake
plasbench audit-meta-cohort --manifest meta_samples.tsv --out results_meta/cohort_audit.json
```

The release-ready audit rejects mock and synthetic operational cohorts and a `reference_cluster_id` shared across communities. For a design to be simulated by an
external simulator (CAMISIM) with pinned container provenance, `plasbench design-meta-synthetic` writes the design and sheet without making reads.

## When something goes wrong

| Message or symptom | Cause and fix |
|---|---|
| `none of the N contig IDs is in the truth or assembly` | Predictions use different names from the assembly (often a re-assembly). Use the community assembly the truth was built for. |
| `no normalized prediction tables were found` | Files must be `<predictions>/<tool>/<community_id>.bins.tsv` or `.classification.tsv`. |
| `ignored ... community 'x' is not a truth-backed community` | A file name typo, or that community has no truth. |
| `plasmid contig with an empty truth_bin_id` | Name the plasmid of every plasmid contig in the truth table. |
| `truth_contigs_tsv is required for truth scoring` | A `synthetic` or `verified` row has no truth. Add it, or use `replicons_tsv` with the workflow. |
| `no contig passed the thresholds against any reference` | The references are not the ones behind the assembly. |
| `missing for the selected stages and tools` | Install what is listed; geNomad also needs its database (`bash env/download_genomad_db.sh`). |
| A tool shows `failed` | Read `logs/meta_<community>_<tool>.log`; rerun the same command after fixing it. |
| Assembly killed or out of memory | Lower `--threads`, raise `--memory-gb`, or use `--meta-assembler megahit`. |
