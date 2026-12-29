# Per-bin biological check: does each predicted plasmid bin make sense?

Reference-based scoring asks **how accurate** a reconstruction was. This asks, for every predicted bin and without a reference, whether its content is what a self-replicating plasmid would hold and whether its contigs belong together. The questions are kept apart on purpose:

| Stage | Asks |
|---|---|
| Reconstruction | Can the tool recover plasmids? |
| **Biological check (this page)** | Do the recovered plasmids make biological sense? |
| Benchmarking | How accurately, against a reference? |

It is descriptive. It changes no score, rank or recommendation, and no scorer reads its tables (`test/test_bin_scorecard.py` enforces that). The thresholds are **experimental and uncalibrated**: they are the checklist's numbers, not fitted to any cohort, and a flag asks for a look, never a verdict.

## Commands

```bash
# any predicted plasmid FASTA: a folder (one bin per file) or one file (one bin per record)
plasbench analysis bin-scorecard --plasmids bins/ --out-prefix out/mine
plasbench analysis bin-scorecard --plasmids bins/ --assembly contigs.fasta --reads R1.fq.gz R2.fq.gz --graph assembly_graph.gfa --out-prefix out/mine
plasbench analysis bin-scorecard --bins bins.tsv --assembly contigs.fasta --reads R1.fq.gz R2.fq.gz --proteins plasmid.proteins.tsv --json-dir out/json --out-prefix out/mine
plasbench analysis bin-scorecard --plasmids bins/ --components markers,contamination --out-prefix out/mine     # run a subset: markers, contamination, depth, structure

# how each rule behaves against the truth (isolates with a reference)
plasbench analysis bin-scorecard-validate --scorecard results/benchmark.bin_scorecard.tsv --results-dir results --data-dir data --out-prefix results/benchmark
```

In a run, stage 6 does both (`RUN_BIN_SCORECARD=1`, default; `BIN_SCORECARD_SCOPE=all|reads_only|off`). It annotates the contigs of the predicted bins only, once per isolate and not once per tool, with the callers your `ANNOTATE_WITH_*` settings allow. Without minimap2, prodigal, hmmsearch, MOB-typer or barrnap the matching checks say `not_measured` and why.

## The six categories

Each gets a status: `ok`, `flag` (look at it), `fail` (a chimera or contamination candidate) or `not_measured` (and the reason). A blank is "not measured", never zero. Nothing is added into a number.

| Category | What is read | Flag or fail |
|---|---|---|
| replicon | replicon types from MOB-typer and abricate (PlasmidFinder) | none found: flag `no_replicon` (novel and incomplete plasmids can lack one). Two alleles of one type: fail `incompatible_replicons`. Two types not listed as co-resident in `config/replicon_compatibility.tsv`: flag `multiple_replicon_types_unreviewed` |
| mobility | relaxase, mate-pair formation, oriT and MOB-typer's own mobility call | a bin at or above `large_bin_bp` (50 kb) with no relaxase and no mate-pair gene: flag `large_without_mobility`; with no replicon and no maintenance gene either, `large_without_machinery`. A small bin is never flagged |
| maintenance | partition and toxin-antitoxin genes by exact gene symbol, from a protein annotation | a large bin with none: flag. No annotation: not measured |
| contamination | 16S or 23S rRNA (barrnap) and universal single-copy markers (prodigal and the CheckM marker HMMs) on the bin's contigs | one: flag; two or more distinct: fail. Under `min_marker_bin_bp` (20 kb) the marker check is not measured. tRNA and 5S are not used |
| depth | each contig's read depth over the chromosome estimate (copy number); length-weighted median and MAD per bin | the long contigs split into two groups whose median copy numbers differ by `bimodal_ratio` (2.0) or more: fail `bimodal_depth`. Contigs under 2 kb that carry an insertion sequence or are mostly multi-mapped are masked and listed |
| structure | graph closure, discordant read pairs, low-depth windows | discordant pairs at 5 % or more, or low windows at 10 % or more: flag. GC difference from the chromosome estimate is reported without a threshold |

Depth comes from the minimap2 alignment (primary alignments above the mapping-quality cutoff, median of window means) and falls back to the assembler's header depth, labelled. **Copy number is relative to a chromosome estimate** (long contigs in no bin of any tool), not absolute, and depth is biased by GC and mappability.

Summary per bin: `no_flags`, `review` (any flag), `suspect` (any fail), `not_assessed` (nothing measured). It never says "pass" or "correct". A bin that is both chimeric and contaminated keeps both flags.

`tool_uses_evidence` says whether the tool's own method uses the evidence (`config/tool_evidence_use.tsv`): agreement with evidence a tool used proves little.

## Tables

| Table | Holds |
|---|---|
| `benchmark.bin_scorecard.tsv` | one row per bin: the columns above, a status per category, `checks_measured`, `summary` |
| `benchmark.bin_checks.tsv` | the same as rows: bin, category, check, status, value, reason, evidence source, `tool_uses_evidence` |
| `benchmark.bin_scorecard_contigs.tsv` | per contig: depth, copy number, multi-mapped share, repeat masking, marker hits |
| `benchmark.bin_scorecard_validation.tsv` | per rule: 2x2 counts, sensitivity, specificity and positive predictive value, by size band, with isolate-resampled intervals |
| `benchmark.bin_truth_outcomes.tsv` | per bin: clean, merged, contaminated or both, from the alignments to the reference |
| `benchmark.bin_scorecard_whatif.tsv` | per isolate and tool, and pooled: approximate precision and recall with and without the flagged bins (see below) |
| `benchmark.bin_scorecard.provenance.json` | SHA-256 of the rules and replicon tables, components run, and the statement of what the table means |

With `--json-dir`, one JSON per bin holds the row and its checks.

## Validating the rules against the truth

On an isolate with a reference, a bin is **contaminated** when at least 10 % of its aligned bases are chromosome, **merged** when its second-largest truth plasmid holds at least 20 % (two plasmids in one bin), **clean** otherwise; a bin that aligns to nothing is left out. Each rule is then a prediction of one of those outcomes. A bin for which the rule was not measured makes no prediction. Intervals draw whole isolates, so bins of one isolate do not look independent; fewer than 5 isolates give the rate and `too_few`, never an interval.

**Circularity guard.** The truth labels themselves use replicon and MOB-typing calls (`truth_labels.tsv`, `evidence_status` evaluated). A replicon or mobility rule validated against truth those markers labelled would agree with itself, so those rules use only isolates whose truth was not labelled by markers, and the row says so. The depth, contamination and structure rules read no such evidence and use every isolate.

## What if the flagged bins were left out?

`benchmark.bin_scorecard_whatif.tsv` shows what a user would gain and lose by dropping flagged bins, for two filters: `suspect` only, and `review_or_suspect`. It is **approximate and is not the scorer's `lw_bin_f1`**: each bin is credited to the truth plasmid it overlaps most (no one-to-one match), precision is those bases over every base of the bin that aligns to the truth, and recall is the best bin's bases on each plasmid over the plasmids' length. Pooled rows (`sample` = `ALL`) sum bases over isolates instead of averaging. No headline score is touched.

## Not built, and what each needs

* **A report panel for scored isolates.** The panel in "Isolates without a reference" shows each predicted bin of an isolate with no reference; the bins of scored isolates, and the validation and what-if tables, are in the tables and the Artifact explorer only.
* **Calibrated thresholds.** Every value in `config/bin_scorecard_rules.tsv` is a starting value. The validation table is how they are examined; it needs a large cohort of isolates with an independent truth.
* **A complete replicon compatibility table.** `config/replicon_compatibility.tsv` lists only the F-type combinations, with citations that were written from memory and are not yet re-checked; every other pair of types is flagged as unreviewed and never guessed.
* **Partition and toxin-antitoxin genes without Bakta or Prokka.** There is no fallback search; the maintenance check says `not_measured`. In a run it reads `<tool>.proteins.tsv` only when the protein annotation ran and its sequence ids name the bin or its contigs.
* **Long-read depth.** Depth from the read alignment is built for short reads; with long reads the header depth is used, labelled as such.
* **k-mer collapsed or duplicated content per bin.** Only the existing per-prediction figures exist (see [PEFR.md](PEFR.md)).
* **CONJScan on bins.** Conjugation systems are found from MOB-typer's relaxase, mate-pair and mobility columns; running MacSyFinder on the bins, as `ANNOTATE_WITH_CONJSCAN` does for the chromosome, is not wired.

Related: [PEFR.md](PEFR.md) (six claims per prediction), [README](../README.md#per-bin-biological-check-does-each-predicted-plasmid-make-sense).
