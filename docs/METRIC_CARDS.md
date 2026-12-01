# Binning metric cards

<!-- Written by python/metric_cards.py --write-doc from config/metric_cards.tsv and config/metric_audit.tsv. -->

These describe what the scorer does. They are not a review: each metric's review state is shown and changes only when an independent reviewer signs.

## lw_bin_f1

Review: **review_pending**. Current use: **primary_provisional**.

- **Computed over:** Aligned reference bases of binned predicted sequences, after the scorer's alignment filters.
- **Weighting:** By aligned base pairs: a large plasmid outweighs a small one.
- **Chromosome and background:** Chromosome bases in a bin lower precision; chromosome left out of every bin has no effect.
- **Repeats:** Primary alignments only; positions are counted once per bin and replicon, so a repeat claims one placement chosen by the aligner.
- **Unassigned contigs:** Unbinned plasmid bases lower recall only.
- **Empty or unaligned bins:** A bin with no aligned base adds nothing to either numerator or denominator; sequence aligning nowhere is not charged (see lw_bin_f1_strict).
- **Zero denominators and empty input:** No true plasmid: recall and F1 undefined; precision 0 if anything was binned, else undefined. Nothing binned on an isolate with plasmids: precision and recall 0.
- **Interpretation:** Share of binned bases that sit in each bin's one assigned plasmid, against share of true plasmid bases recovered that way, under the best one-to-one assignment.
- **Independent check:** test/oracle_binning.py (precision, recall, F1)
- **Known issues:** none recorded

## bin_f1

Review: **review_pending**. Current use: **supplemental**.

- **Computed over:** Bins and truth plasmids as units.
- **Weighting:** Each bin and plasmid counts once, whatever its length.
- **Chromosome and background:** Chromosome bases lower a bin's purity and can stop it matching.
- **Repeats:** Primary alignments only; positions are counted once per bin and replicon, so a repeat claims one placement chosen by the aligner.
- **Unassigned contigs:** An unmatched plasmid lowers recall.
- **Empty or unaligned bins:** Every bin, matched or not, is in the precision denominator.
- **Zero denominators and empty input:** Nothing binned: precision undefined, F1 0. No true plasmid: recall and F1 undefined.
- **Interpretation:** Share of bins and of plasmids in a one-to-one match passing the completeness and purity thresholds.
- **Independent check:** none
- **Known issues:** none recorded

## purity

Review: **review_pending**. Current use: **supplemental**.

- **Computed over:** Bins (the registry column is bin_precision).
- **Weighting:** Each bin counts once.
- **Chromosome and background:** Chromosome bases lower a bin's purity and can stop it matching.
- **Repeats:** Primary alignments only; positions are counted once per bin and replicon, so a repeat claims one placement chosen by the aligner.
- **Unassigned contigs:** Not counted.
- **Empty or unaligned bins:** In the denominator.
- **Zero denominators and empty input:** No bins: undefined. No true plasmid with bins: 0.
- **Interpretation:** The computed value is the share of bins that are matched under the thresholds.
- **Independent check:** none
- **Known issues:** config/metrics.tsv describes it as the share of a bin's aligned bases belonging to its matched plasmid; the column it reads (bin_precision) is matched bins over all bins. A reviewer must decide which is intended.

## split

Review: **review_pending**. Current use: **supplemental**.

- **Computed over:** Truth plasmids.
- **Weighting:** Count of extra bins, not weighted by length.
- **Chromosome and background:** Not counted.
- **Repeats:** Primary alignments only; positions are counted once per bin and replicon, so a repeat claims one placement chosen by the aligner.
- **Unassigned contigs:** Not counted.
- **Empty or unaligned bins:** A bin below the split threshold of a plasmid does not count.
- **Zero denominators and empty input:** 0 when no plasmid is spread over two bins, including an empty prediction: 0 splits does not mean good.
- **Interpretation:** For each plasmid, the number of bins holding at least the split threshold of its length, minus one, summed.
- **Independent check:** none
- **Known issues:** Reads as perfect for an empty prediction.

## merge

Review: **review_pending**. Current use: **supplemental**.

- **Computed over:** Bins.
- **Weighting:** Count of extra plasmids, not weighted by length.
- **Chromosome and background:** Not counted.
- **Repeats:** Primary alignments only; positions are counted once per bin and replicon, so a repeat claims one placement chosen by the aligner.
- **Unassigned contigs:** Not counted.
- **Empty or unaligned bins:** Contributes nothing.
- **Zero denominators and empty input:** 0 when no bin holds two plasmids, including an empty prediction.
- **Interpretation:** For each bin, the number of plasmids it holds at least the split threshold of, minus one, summed.
- **Independent check:** none
- **Known issues:** Reads as perfect for an empty prediction.

## nmi

Review: **review_pending**. Current use: **supplemental**.

- **Computed over:** Base pairs in a bin-by-truth table, with one chromosome column.
- **Weighting:** By base pairs.
- **Chromosome and background:** Chromosome bases claimed by a bin form their own truth class; unbinned chromosome is excluded.
- **Repeats:** Primary alignments only; positions are counted once per bin and replicon, so a repeat claims one placement chosen by the aligner.
- **Unassigned contigs:** Each missed plasmid base is a cluster of its own.
- **Empty or unaligned bins:** Contributes no base.
- **Zero denominators and empty input:** Empty table: undefined. Both sides a single cluster: 1. One side only: 0.
- **Interpretation:** Shared information between predicted and true grouping (arithmetic normalisation). It ignores which plasmid a bin is.
- **Independent check:** none
- **Known issues:** none recorded

## vi

Review: **review_pending**. Current use: **supplemental**.

- **Computed over:** As nmi.
- **Weighting:** By base pairs; unbounded, lower is better.
- **Chromosome and background:** As nmi.
- **Repeats:** Primary alignments only; positions are counted once per bin and replicon, so a repeat claims one placement chosen by the aligner.
- **Unassigned contigs:** As nmi.
- **Empty or unaligned bins:** Contributes no base.
- **Zero denominators and empty input:** Empty table: undefined.
- **Interpretation:** Information lost and gained between predicted and true grouping.
- **Independent check:** none
- **Known issues:** Not comparable across isolates with different amounts of plasmid sequence.
