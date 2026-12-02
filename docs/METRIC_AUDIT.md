# Binning metric audit status

`config/metric_audit.tsv` is the review ledger for all metrics registered on the binning rung. It records review state and intended use separately from `config/metrics.tsv`, which remains the authority for metric definitions and rankability.

```text
plasbench metric-audit list
plasbench metric-audit validate
```

The current entries are `review_pending`. This means an independent review has not yet been completed; it does not mean the metric has been shown to be wrong. NMI, VI, count-based bin F1, purity, splits, and merges are supplemental diagnostics in the existing metric registry. Length-weighted bin F1 is currently a provisional primary endpoint and is explicitly flagged for review; this status is surfaced in report metadata. Its existing computation and leaderboard behavior are not changed by adding the audit ledger.

## Review checklist

For each metric, the reviewer should document and independently verify:

1. Unit of analysis and weighting: sample, contig, base, bin, or plasmid; how length imbalance changes the result.
2. Background handling: how chromosome/non-target groups and omitted/unassigned contigs enter denominators.
3. Repeat handling: whether duplicated/repeated units are counted once, multiple times, dropped, or matched optimally.
4. Empty and boundary cases: no predicted bins, no truth bins, empty bins, zero denominators, all-unassigned input, and perfect/permuted labels.
5. Invariants: label-permutation invariance where expected, stable behavior under deterministic row reordering, and declared behavior under duplication or length rescaling.
6. Independent oracle: a small hand-computable fixture or separately implemented reference calculation for each edge case.
7. Interpretation: what a high or low value supports, what it does not support, and whether it may be a primary ranking endpoint.

The review is motivated in part by the 2026 analysis of clustering statistics for plasmid-bin evaluation, which discusses how contig length, a large chromosome/background group, and repeated units can distort common homogeneity/completeness-style scores: [Briefings in Bioinformatics, bbag240](https://academic.oup.com/bib/article/27/3/bbag240/8687179).

## Promotion rules

- `review_pending`: checklist/oracle or independent sign-off is incomplete.
- `reviewed_supplemental`: review is complete, but metric remains diagnostic or its assumptions do not support ranking.
- `reviewed_primary`: review is complete and the preregistered use supports a primary endpoint. The row's `current_use` must be `primary` and `config/metrics.tsv` must independently mark it rankable.
- `deprecated`: retained for historical interpretation, not used for new ranking.

Do not change a formula under the same metric ID. If a review requires a changed definition, introduce a new metric ID/version, preserve the historical output, and explain the migration. Review approval requires an independent reviewer and linked evidence; editing the TSV status alone is not an approval process.
