# Sequencing an isolate so that its reference can be trusted

A benchmark score is only as good as the reference it is scored against. This page says how to produce a reference (a "truth") that can carry the claim "this resistance gene sits on this plasmid, not on the chromosome", what PlasBench measures about a reference you give it, and what it still takes on trust. It is guidance for people who sequence isolates for a cohort. It changes no score.

## Which route to take

| Aim | Route | What PlasBench does with it |
|---|---|---|
| Score tools against a public assembly | Use the NCBI complete genome and its reads (`docs/FINDING_DATA.md`) | Records technology and read support as declared; flags a reference built or polished from the benchmark reads (dependent truth) |
| A reference that does not depend on the benchmark reads | Long reads alone (ONT R10.4.1, or PacBio HiFi), assembled and checked without the Illumina library you benchmark | Marks it independent of the benchmark reads |
| A reference you build yourself from both read types | Hybrid assembly (`python/build_hybrid_truth.py`, Unicycler today) | Accepts it only if one chromosome and every other contig are circular; records that it depends on the short reads |
| Proof that a gene lies on a given plasmid | Long reads that span from the plasmid backbone across any repeat into the gene, with the read evidence kept | `python/truth_read_support.py` counts those reads and gives a level; see below |

A long-read-first route with polishing (Flye, then Medaka for ONT only, then short-read polishing) is **not yet built into PlasBench**; do it outside and give PlasBench the finished assembly, the reads and the polishing record (`truth_polish_reads`, polisher and version).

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
| Does a resistance gene sit on this plasmid and nowhere else? | Position on the reference only; **not** linked by reads | `amr_placement*` |
| Is the assembly free of base errors in the genes? | Not measured | |

## Reading the evidence level

`truth_read_support.tsv` gives each replicon a level of `high`, `moderate`, `low`, `unresolved` or `not_assessed`, with the counts and the reason beside it. The rules are in `python/truth_read_support.py` (`level_of`) and the thresholds in `config/truth_read_support.tsv`; every output file records the thresholds used in its first line.

* **The level is about consistency.** The reads that were used to build an assembly cannot validate it. Unless you pass `--independent-reads` (a second library, or another platform), every level is labelled `consistency_only` and its reason says "consistency, not validation".
* **A read inside an insertion sequence supports nothing.** Only a read that covers the element and the flank on both sides counts, and only when that flank is unique in the replicon.
* **Missing evidence is `not_assessed`**, never a pass: no long reads, no reference sequence for the duplicated-end check, no annotation for the loci.
* **The levels are advisory.** No score, ranking, tier or recommendation reads them. They may be used to ask "do the conclusions hold on the best-supported references?".
* The thresholds are provisional and have not been calibrated on a known set. Treat the level as a way to find the references that need a look, then look (map the reads and view the region) before claiming a gene is on a plasmid.
