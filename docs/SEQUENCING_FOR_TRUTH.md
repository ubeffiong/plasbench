# Sequencing an isolate so that its reference can be trusted

A benchmark score is only as good as the reference it is scored against. This page says how to produce a reference (a "truth") that can carry the claim "this resistance gene sits on this plasmid, not on the chromosome", what PlasBench measures about a reference you give it, and what it still takes on trust. It is guidance for people who sequence isolates for a cohort. It changes no score.

## Which route to take

| Aim | Route | What PlasBench does with it |
|---|---|---|
| Score tools against a public assembly | Use the NCBI complete genome and its reads (`docs/FINDING_DATA.md`) | Records technology and read support as declared; flags a reference built or polished from the benchmark reads (dependent truth) |
| A reference that does not depend on the benchmark reads | Long reads alone (ONT R10.4.1, or PacBio HiFi), assembled and checked without the Illumina library you benchmark | Marks it independent of the benchmark reads |
| A reference you build yourself from both read types | Hybrid assembly (`python/build_hybrid_truth.py`, Unicycler today) | Accepts it only if one chromosome and every other contig are circular; records that it depends on the short reads |
| Proof that a gene lies on a given plasmid | Long reads that span from the plasmid backbone across any repeat into the gene, with the read evidence kept | `python/truth_read_support.py` counts those reads and gives a level; see below |

A long-read-first route is built: `python/build_hybrid_truth.py --route flye-polish` (settings `HYBRID_TRUTH_ROUTE`, `HYBRID_TRUTH_PLATFORM`, `HYBRID_TRUTH_MEDAKA_MODEL`) runs Flye (`--nano-hq` or `--pacbio-hifi`), Medaka for ONT only, then Polypolish and pypolca when short reads are given. The Medaka model must be named (a wrong one quietly degrades the assembly), HiFi reads are never run through Medaka, a contig Flye leaves open rejects the sample, and a polisher that changes the contigs rejects it too. Short reads that polish the reference are normally the benchmark's own, so the reference is recorded as partially independent; with no short reads it is long-read-only. The tools are installed separately (see the support-tools table, `long_first_truth`). It has been tested with stub tools, not on a real isolate.

## At the bench

* **Extract high-molecular-weight DNA gently.** Avoid vortexing and aggressive size selection: a size cut-off near 10 kb throws away small plasmids, and a plasmid that no long read covers cannot be built or checked. PlasBench reports a truth plasmid with less than 5x long-read depth (`TRUTH_MIN_LONG_READ_DEPTH`) as unsupported and excludes it from the confirmed set.
* **Take both libraries from the same DNA extract.** A short-read and a long-read library from different extracts can differ in which plasmids they carry; PlasBench grades `same_extraction` and says so when it cannot tell.
* **Depth to aim for.** About 30x of long reads (N50 above 10 kb) for ONT, about 20x for HiFi, about 50x of 2 x 150 bp Illumina. These are working figures from the usual recipe, not thresholds PlasBench has calibrated; PlasBench records the depth it measures and does not exclude an isolate for missing them.
* **Record what you did:** platform, flow cell or chemistry, basecaller and model, the assembler and each polisher with versions. A reference polished with the benchmark short reads is dependent on them, and the later score must say so.

## What PlasBench measures about a reference, and what it does not

| Question | Measured by PlasBench | Where |
|---|---|---|
| Is a plasmid circular? | Declared (NCBI "Complete Genome", assembler flag). **Measured from reads** by counting reads that cross the origin, and by looking for a duplicated end | `truth_read_support.tsv` (`junction_reads`, `junction_status`, `end_overlap_bp`) |
| Does a read cross a repeat into a gene? | Counts reads covering an insertion sequence or resistance gene plus 1000 bp of flank on both sides in one alignment; says `ambiguous_flank` when the flank itself repeats | `truth_read_support_loci.tsv` |
| Is the depth what the plasmid should have? | Long-read depth against the chromosome, in bands (`very_low`, `low_copy`, `multi_copy`, `very_high`); no pass or fail, because copy number differs by plasmid | `truth_read_support.tsv` (`depth_band`) |
| Is a plasmid missing from the long reads? | Yes, `TRUTH_MIN_LONG_READ_DEPTH` | `truth_long_read_depth.tsv` |
| Does a resistance gene sit on this plasmid and nowhere else? | Position on the reference, plus a ladder of read evidence (on the reference, on a plasmid, plasmid closed by reads, gene spanned by reads, independent reads) | `truth_amr_linkage.tsv`, `amr_placement*` |
| Does a tool report a chromosomal gene as plasmid-borne? | Yes, per tool and isolate | `<tool>.amr_chromosomal_leak.tsv` |
| Is a recovered resistance gene still in frame in a tool's sequence? | Yes, per tool and gene copy, from the CIGAR of the alignment to the reference allele (a frameshift is indels inside the gene that do not add up to a multiple of three) | `<tool>.amr_gene_integrity.tsv` |
| Did a tool return each truth plasmid as one record, and call it closed? | Yes: one record covering at least 95% of the plasmid and no more than 1.05 times its length; "closed" only where the tool writes a `circular=` flag | `<tool>.circular_recovery.tsv` |
| Is the reference itself free of base errors in its genes? | Not measured | |

## Reading the evidence level

`truth_read_support.tsv` gives each replicon a level of `high`, `moderate`, `low`, `unresolved` or `not_assessed`, with the counts and the reason beside it. The rules are in `python/truth_read_support.py` (`level_of`) and the thresholds in `config/truth_read_support.tsv`; every output file records the thresholds used in its first line.

* **The level is about consistency.** The reads that were used to build an assembly cannot validate it. Unless you pass `--independent-reads` (a second library, or another platform), every level is labelled `consistency_only` and its reason says "consistency, not validation".
* **A read inside an insertion sequence supports nothing.** Only a read that covers the element and the flank on both sides counts, and only when that flank is unique in the replicon.
* **Missing evidence is `not_assessed`**, never a pass: no long reads, no reference sequence for the duplicated-end check, no annotation for the loci.
* **The levels are advisory.** No score, ranking, tier or recommendation reads them. They may be used to ask "do the conclusions hold on the best-supported references?".
* The thresholds are provisional and have not been calibrated on a known set. Treat the level as a way to find the references that need a look, then look (map the reads and view the region) before claiming a gene is on a plasmid.

## Platform, tools and slices to look at

* **The platform is declared or looked up, never guessed.** Put `long_read_platform` (`ont`, `hifi` or `clr`) in the sample sheet, or set `LONG_READ_PLATFORM`. If you give neither and the sheet has a `long_read_sra_run`, stage 2 asks ENA once for that run and keeps the answer in `data/<sample>/long_read_platform.json` (`LONG_READ_PLATFORM_LOOKUP=0` turns this off). ENA's `OXFORD_NANOPORE` is read as `ont`. Its `PACBIO_SMRT` covers both HiFi and CLR, so it is never read as HiFi: declare it. A declared value that disagrees with ENA is recorded as a conflict. ENA does not record the basecaller or the flow cell, so the Medaka model is never taken from it (`HYBRID_TRUTH_MEDAKA_MODEL`).
* **Installing the Flye route.** `plasbench install-tools truth-route` installs bwa, Polypolish (0.6 or later) and pypolca in their own environment; Flye comes from `plasbench install-tools long-read` and Medaka (ONT only) from `plasbench install-tools trycycler`.
* **Looking at a call by hand.** For each insertion sequence or resistance gene, `data/<sample>/locus_slices/` holds a table of the reads that touch it and the matching PAF lines, capped at 100 reads and 300 kb per locus and 40 loci, with the loci that are not spanned first. `manifest.tsv` gives the region to type into a genome viewer, and the `samtools` command that cuts the same region from a BAM if you pass `--bam`. Nothing reads these files for a score.

## Running each step by hand

Stage 2 runs all of these for you when long reads are staged. To run one alone (paths are examples):

```bash
python python/long_read_platform.py lookup --run SRR35156808 --out data/<sample>/long_read_platform.json   # ENA instrument model; never the Medaka model
python python/long_read_facts.py --sample <sample> --reads long.fastq.gz --reference-length 5055482 --platform ont --out long_read_facts.tsv
minimap2 --secondary=no -x map-ont -t 4 ref.fna long.fastq.gz > truth_long_reads.paf
python python/truth_read_support.py --paf truth_long_reads.paf --truth truth.tsv --reference ref.fna --features truth_features.tsv --out truth_read_support.tsv --loci-out truth_read_support_loci.tsv
python python/truth_amr_linkage.py --truth truth.tsv --features truth_features.tsv --read-support truth_read_support.tsv --read-support-loci truth_read_support_loci.tsv --out truth_amr_linkage.tsv
python python/truth_locus_slices.py --paf truth_long_reads.paf --truth truth.tsv --loci truth_read_support_loci.tsv --out-dir locus_slices
python python/build_hybrid_truth.py --route flye-polish --platform ont --medaka-model <model> --long-reads long.fastq.gz --r1 R1.fastq.gz --r2 R2.fastq.gz --out-reference ref.fna --out-truth truth.tsv --out-provenance prov.json
```

`--help` on any of them lists every option. The route refuses at once, before assembling, when an Oxford Nanopore run has no `--medaka-model`.

## A real run, and what it found

The checks were run on one public isolate that is in no registered set, *Escherichia coli* SAMN50713113 (Oxford Nanopore run SRR35156808, Illumina run SRR35156819, reference GCF_056157895.1). The long reads are the ones the reference may have been built from, so everything below is consistency, not validation.

* **Closure and depth.** Reads cross the origin of the chromosome and of both plasmids (95, 216 and 96 reads). Long-read depth against the chromosome is 2.46 for the 63,589 bp plasmid (multi-copy) and 1.15 for the 142,852 bp plasmid (low-copy).
* **Resistance genes on the larger plasmid.** dfrA17, aadA5, sul1, aph(4)-Ia and tet(A) are spanned by clean reads (rung 4, 21 to 40 reads each); mph(A), floR, sul2, aac(3)-IVa and blaCTX-M-65 stop at rung 3 because their flank repeats inside the plasmid. blaOXA-48 on the smaller plasmid also stops at rung 3 for a repeated flank. The four chromosomal genes stop at rung 1.
* **Faults the run found, now fixed.** (1) The linkage ladder joined the loci table with the wrong key type and reported every plasmid gene as not checked (#380). (2) The route did not refuse a missing Medaka model until after about 30 minutes of Flye (#384). (3) Stage 2 passed an empty `--platform` to the default route (#378).
* **Hand check.** For tet(A) an independent count from the raw alignments gives 33 reads covering the gene and 1,000 bp each side (mapping quality 20 or more, mean identity 0.95); PlasBench reports 32. The two agree within one read.
* **The Flye, Medaka and short-read route did not give a reference on this isolate.** The Medaka model was declared by the project lead (`r1041_e82_400bps_sup_v5.0.0`), not read from the run's records. Four attempts: (1) 30x reads reached the end of polishing with every contig closed, then were wrongly rejected because pypolca wrote the contigs in a different order (fixed: a reorder is accepted, a renamed, dropped or added contig is still refused); (2) 30x, one contig left open; (3) 59x, three of five contigs left open; (4) 30x again, one contig left open. The route refused each time with "not a trustworthy complete reference", which is the intended behaviour. Flye did not close the same contigs on repeated runs of the same reads, and more depth did not help, so on this isolate the route is not dependable. No comparison with the NCBI reference was made, because no accepted assembly exists. A model that was not declared is refused before Flye starts.
* **Not yet done:** a PacBio HiFi isolate (HiFi is untested); a route result on an isolate where Flye closes every contig.
