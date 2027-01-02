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
| maintenance | partition and toxin-antitoxin genes by exact gene symbol, from a protein annotation | a large bin with none: flag. No Bakta or Prokka table: the Pfam family search below stands in when its HMMs are installed, otherwise not measured |
| contamination | 16S or 23S rRNA (barrnap) and universal single-copy markers (prodigal and the CheckM marker HMMs) on the bin's contigs | one: flag; two or more distinct: fail. Under `min_marker_bin_bp` (20 kb) the marker check is not measured. tRNA and 5S are not used |
| depth | each contig's read depth over the chromosome estimate (copy number); length-weighted median and MAD per bin | the long contigs split into two groups whose median copy numbers differ by `bimodal_ratio` (2.0) or more: fail `bimodal_depth`. Contigs under 2 kb that carry an insertion sequence or are mostly multi-mapped are masked and listed |
| structure | graph closure, discordant read pairs, low-depth windows | discordant pairs at 5 % or more, low windows at 10 % or more, or (short reads) a k-mer collapsed or excess share of 10 % or more: flag. GC difference from the chromosome estimate is reported without a threshold |

Depth comes from the minimap2 alignment of the reads to the shared assembly. A tool's predicted record is matched to a contig of that assembly by whole-sequence identity (either strand), so geNomad records, whose ids carry a tool prefix, get the depth of the contig they are. A record that matches no contig (an assembler's own contigs such as plasmidSPAdes', a merged or trimmed gplas2 record) gets its depth from the same reads mapped onto those records alone; the depth source says so. Primary alignments above the mapping-quality cutoff count, and the depth is the median of window means. Depth falls back to the assembler's header depth, labelled, when there is no alignment. **Copy number is relative to a chromosome estimate** (long contigs in no bin of any tool), not absolute, and depth is biased by GC and mappability.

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
| `benchmark.bin_scorecard_calibration.tsv`, `benchmark.bin_scorecard_calibration_proposal.tsv` | each numeric threshold swept over the cohort's values, and one proposal row per threshold (see below) |
| `benchmark.bin_scorecard_whatif.tsv` | per isolate and tool, and pooled: approximate precision and recall with and without the flagged bins (see below) |
| `benchmark.bin_scorecard.provenance.json` | SHA-256 of the rules and replicon tables, components run, and the statement of what the table means |

With `--json-dir`, one JSON per bin holds the row and its checks.

## Validating the rules against the truth

On an isolate with a reference, a bin is **contaminated** when at least 10 % of its aligned bases are chromosome, **merged** when its second-largest truth plasmid holds at least 20 % (two plasmids in one bin), **clean** otherwise; a bin that aligns to nothing is left out. Each rule is then a prediction of one of those outcomes. A bin for which the rule was not measured makes no prediction. Intervals draw whole isolates, so bins of one isolate do not look independent; fewer than 5 isolates give the rate and `too_few`, never an interval.

**Circularity guard.** The truth labels themselves use replicon and MOB-typing calls (`truth_labels.tsv`, `evidence_status` evaluated). A replicon or mobility rule validated against truth those markers labelled would agree with itself, so those rules use only isolates whose truth was not labelled by markers, and the row says so. The depth, contamination and structure rules read no such evidence and use every isolate.

## What if the flagged bins were left out?

`benchmark.bin_scorecard_whatif.tsv` shows what a user would gain and lose by dropping flagged bins, for two filters: `suspect` only, and `review_or_suspect`. It is **approximate and is not the scorer's `lw_bin_f1`**: each bin is credited to the truth plasmid it overlaps most (no one-to-one match), precision is those bases over every base of the bin that aligns to the truth, and recall is the best bin's bases on each plasmid over the plasmids' length. Pooled rows (`sample` = `ALL`) sum bases over isolates instead of averaging. No headline score is touched.

## Six additions (29 December 2026)

* **Calibration, as a proposal.** `plasbench analysis bin-scorecard-calibrate` (stage 6 runs it after the validation) sweeps `discordant_flag`, `low_window_flag`, `bimodal_ratio`, `kmer_collapsed_flag`, `kmer_excess_flag` and `fail_distinct_hits` over the values the cohort produced, against the truth outcome each should predict, and writes the curve (sensitivity and specificity with isolate-resampled intervals, Youden's J) and one proposal row per threshold. **It never edits the rules table.** A value is suggested only with at least 5 isolates and 10 problem and 10 clean bins that have a measurement; otherwise the row says `too_few`. J weighs a missed problem and a false alarm equally, which is a judgment about your cost, and the cohort that suggested a value also judged it: check a proposal on isolates it was not fitted on. The thresholds stay uncalibrated until someone has done that on a large cohort with an independent truth, which has not been done.
* **Replicon co-residence from data.** `config/replicon_cooccurrence.tsv` is counted by `plasbench analysis replicon-cooccurrence` from MOB-suite's `clusters.txt` (23,240 complete plasmids): a pair of named replicon types is listed when it sits on at least 5 plasmids and at least 5 % of the rarer type's plasmids, with the file's SHA-256 in the header. It records what was *seen*, not that the pair is compatible: a chimeric database entry would be counted too, which is why a count and a share are required. The scorecard accepts a listed pair only at 20 plasmids and 10 % of the rarer type (22 of the 36 pass; the bar is a parameter and is recorded in the provenance file), and the rest stay unreviewed. Some accepted pairs (for example IncFIA with IncQ1) are real multi-replicon resistance plasmids that this check will now accept. Both tables are read; the curated one's citations were checked against Crossref on 29 December (Carattoli et al. 2005, doi 10.1016/j.mimet.2005.03.018; Villa et al. 2010, doi 10.1093/jac/dkq347), but the papers were not re-read in full. Unnamed `rep_cluster_*` types are left out.
* **Partition and toxin-antitoxin genes without Bakta or Prokka.** `plasbench analysis maintenance-hmm fetch` (each download tried three times; a family InterPro still refuses is skipped with a warning and listed as `unavailable` in `maintenance.sources.json`) downloads twelve Pfam family HMMs (`config/maintenance_families.tsv`; each accession and name is checked against the file it downloads, and a mismatch is refused) into `$PLASBENCH_DB_DIR/maintenance`; with them present, prodigal and `hmmsearch --cut_ga` stand in for the protein annotation of any bin the annotation table does not name. This is a **domain** match, not a gene call: the table marks each family `specific`, `moderate` or `broad`, and the broad ones (the MinD/ParA-like domain, PIN) also occur on chromosomes, so a hit supports a maintenance system without proving one. The evidence source on the row says so. Setup does not download them; run the `fetch` command once.
* **Depth from long reads.** `--long-reads FASTQ [--long-preset map-ont|map-hifi|map-pb|lr:hq]` (stage 6 reads `data/<sample>/$LONG_READS_FILE` when `ANALYSIS_TRACK` is not `short_read`) maps up to `BIN_SCORECARD_LONG_READS` (default 200,000) reads with minimap2 and uses the same window-median depth. Read pairs do not exist, so `discordant_share` stays blank; the k-mer checks need short reads and also stay blank.
* **k-mer collapse and excess per bin.** The per-prediction k-mer figures of `reference_free_checks.py` are computed for each bin's own k-mers against the short reads: `kmer_collapsed_fraction` (single-copy k-mers at 1.5 times or more of the bin's usual read multiplicity: a repeat or second plasmid folded in) and `kmer_excess_fraction` (repeated k-mers the reads do not support). Flags at `kmer_collapsed_flag` and `kmer_excess_flag` (0.10, uncalibrated). Not measured when the bin has too few single-copy k-mers, the depth is below 3, or the bin is over the size cap, and the row says which.
* **CONJScan on bins.** CONJScan has a plasmid model set (`CONJScan/Plasmids`) as well as the chromosome one. When MacSyFinder is installed (`MACSYFINDER` or on `PATH`) the scorecard switches the annotator's `conjscan` caller on with `--conjscan-plasmids`, and each T4SS, MOB or decayed system found on a bin becomes an `mpf`, `mob` or `dconj` feature labelled `CONJScan:<model>`, counted by the mobility check beside MOB-typer's calls. **Not run here:** MacSyFinder is not installed in the environment this was built in, so the call is tested only against fake MacSyFinder output; its first real run is still to do.

## In the report: the Bins view

The report has a **Bins** page (`#bins`, beside the Evidence atlas) built from the tables above and from nothing else. It changes no score, rank or recommendation, and no scorer reads it. It opens from `file://`, uses no library and no network, and prints.

* **Overview.** A table of every bin (sortable; filters for isolate, tool, summary, category, size band, "only checks that do not use the tool's own evidence", "has a reference", and a text search), a strip of counts, an UpSet-style chart of which flags occur together (click a bar to filter to that combination), flags by tool, mobility mix, and GC difference against relative depth.
* **Bin detail** (click a bin, or open `#bins?bnbin=<sample>/<tool>/<bin>`). A ring of the bin's contigs (**an order by length, not a genome map**: arc length is bp, colour is log2 copy number against the chromosome, a hatched arc is a contig with no measured copy number; outer glyphs mark rRNA, marker and IS hits; the inner band is the multi-mapped read share), a length-weighted strip of copy number with the median and its MAD band, every check with its value, reason, evidence source and whether the tool used the same evidence, the remaining scorecard columns, and the contig table. Clicking a contig in one view highlights it in the other.
* **Rules against the truth** (isolates with a reference only): validation points with intervals, truth outcomes against the check summary, and the what-if before and after. Without a truth table the section says so.
* **Thresholds.** The calibration sweeps and the proposal, a slider that re-reads the stored sweep at a chosen value (a read of stored rows, with a Python twin and a parity test; nothing is recomputed or saved). A proposal is never written to the rules file.
* **Provenance.** The rules and replicon-table hashes, the components run, the versions of the programs the scorecard called (a program that is not installed says "not installed", never a version), and what was not measured.

A blank is "not measured" everywhere (hatched or "not measured", never zero). Statuses are drawn as a glyph and a word as well as a colour. Detail panels are embedded for the worst bins first up to a size budget; the page says "N of M" when it shows fewer than all, and the CSV and `benchmark.bin_scorecard.tsv` have all of them. Every output column has a place in the page: `config/bin_report_wiring.tsv` lists each column of the eight tables and each provenance key with the element that shows it, and `test/test_bin_report_wiring.py` fails when one has none.

Not drawn in this release: the assembly-graph subgraph of a bin, the reference synteny panel, a ring ordered by graph walk, the flag-rate forest plot, mobility by size band, and an option that replaces isolate and bin ids with hashes. The data exist (the scorecard already reads `assembly_graph.gfa`); the drawings do not.

## Not built, and what each needs

* **Assembly-graph and synteny drawings in the report.** The Bins view draws each bin's contigs, copy number, checks and the validation tables (see above); it does not yet draw the bin's assembly subgraph or its alignment to the reference.
* **Calibrated thresholds.** The calibration command exists, but no cohort has been run through it: every value in `config/bin_scorecard_rules.tsv` is still the checklist's starting value. It needs a large cohort of isolates with an independent truth, and a second set of isolates to check a proposal on.
* **A reviewed replicon compatibility table.** The observed table is data, not review: it accepts pairs that occur on sequenced plasmids, including any chimeras in the database, and pairs that never co-occur in 23,240 plasmids may still be compatible. The bar of 20 plasmids and 10 % was the maintainer's choice instead of reading each pair; nobody has read the accepted pairs, so a person should still read `config/replicon_cooccurrence.tsv` before relying on it.
* **Gene-level partition and toxin-antitoxin calls without Bakta or Prokka.** The Pfam search is domain-level (see above) and is not downloaded by setup.
* **Real runs of the additions.** Only the Pfam search has run on real sequences: on three plasmids from the MOB-suite database it reported, for NC_002483 (the F plasmid) ccdA, ccdB, hok, maze, para, parb and vapc, for NC_001735 para, parb and rele, and for NC_002134 maze, mazf and parb. That fits the F plasmid's known ccdAB and sopAB systems, but no truth set was compared and some of those symbols come from broad families (see above), so it shows the search runs and finds plausible systems, not how accurate it is. The long-read mapping, the per-bin k-mer figures on real reads and CONJScan on real MacSyFinder output have not been run; they are tested on synthetic inputs with the programs replaced. The calibration has had no real cohort.

Related: [PEFR.md](PEFR.md) (six claims per prediction), [README](../README.md#per-bin-biological-check-does-each-predicted-plasmid-make-sense).

## Additions to the report view

- **Replicon network** in a bin's detail panel: each pair of replicons is an edge, green when `config/replicon_compatibility.tsv` lists it as found together, blue dashed for a listed multi-allele type, red for two alleles of one type that are not listed (a chimera candidate), and grey dashed for any other pair, which is *unverified* and never drawn as compatible.
- **Rules on a check**: the *rules* link of each check carries that category's parameters and meanings from `config/bin_scorecard_rules.tsv` as hover text; the whole table stays in the provenance section.
- **Which tools use which evidence** (from `config/tool_evidence_use.tsv`) in the provenance section, beside the note that a reference-free check is circular for a tool that uses the same evidence.
- **`scores.tsv` hash**: the provenance section prints the SHA-256 of the scores file at report time and states that nothing in this view reads it to produce a flag or changes it.
- **Links out**: the detail panel links to the plasmid maps, assembly graph, consensus tables and reconstruction levels, only where those sections exist in the report.

## Explore the bins (linked charts)

Under the matrix, an *Explore the bins* panel draws the rows of the table as linked charts (`assets/report/bins_explore.html`; it needs JavaScript, and the table holds the same rows):

- **Parallel coordinates** of seven features (length, replicons, median copy number, copy-number MAD, GC difference, discordant-pair share, low-depth-window share). Drag on an axis to keep only bins in that range; click the axis to release it. A bin with no value for an axis has a gap in its line and is hidden by a brush on that axis: a blank is never a zero.
- **GC difference against copy number** with a rectangle brush over both axes; bins hidden by any filter are drawn faint.
- **Ridgeline** of each tool's median copy number (smoothed density on a log2 axis), **treemap** of bases by tool and summary (click a block to filter the table), and **summaries**: flagged share by size band, how often each check is flagged, and the spread of copy-number MAD by size band.
- **Compare**: open a bin and press *Pin for comparison*; up to four bins sit side by side, and a fifth is refused with a message.

A brush and the pins are kept in the address, so a link restores them. Every chart follows the table's filters. Nothing here computes a score: a brush hides rows. The draggable threshold is the slider of the threshold section, which re-reads a stored row of the sweep.

## `benchmark.bin_features.tsv`: where each feature lies

Columns: `sample, tool, bin_id, contig, contig_length, contig_offset, feature_type, label, source, start, end, strand` (append-only contract). One row per annotated feature with a position: replicons, mobility and conjugation genes, oriT, chromosomal rRNA, resistance genes, insertion sequences. `contig_offset` is where the contig starts in the bin when the contigs are laid end to end, longest first; `start` and `end` are on the contig. A blank position is blank, never 0. Maintenance genes have no coordinates in their source tables and are not here. A bin that was not annotated has no rows; that is not the same as having no features. The file is written sorted, so the same input gives the same bytes. The report draws it as a circle only when the assembly graph closes the bin, otherwise as contigs on a line, and no scorer, ranking or recommender reads it.
