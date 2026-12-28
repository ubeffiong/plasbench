# How well does the repeat-aware "collapse" call work? (simulated reads, known repeat count)

Measured on 28 December 2026 with `test/validation/validate_collapse.py` (seed 20261228). Table: [repeat_collapse.tsv](repeat_collapse.tsv); settings and tool versions: [repeat_collapse.json](repeat_collapse.json). The repeat-aware module calls a copy `potentially_collapsed` when a tool's reconstruction holds fewer regions for a repeat than the reference has copies, and only with flank evidence (`docs/REPEAT_AWARE_DESIGN.md`). This page measures that call where the true repeat count is known.

## What was done

130 simulated plasmids: 1, 2, 3 or 5 copies of one 1,300 bp insertion sequence (random strand), 3,000 bp unique sequence between and around the copies, and 0, 0.5, 1 or 2 % divergence of each copy from a common ancestor (10 plasmids per condition; the single-copy control has no divergence). Each plasmid got simulated 2 x 150 reads (60x, 0.2 % substitutions), was assembled with SPAdes, and the contigs were aligned to the reference as stage 5 does. The truth does not use the module: a repeat counts as *resolved* when the contigs hold at least as many exact copies of the distinct element sequences as the reference has copies, and as *collapsed or broken* otherwise. 103 of the 130 plasmids were collapsed or broken, and 27 were resolved (10 single-copy controls and 17 plasmids with 2 or 5 copies).

## Result

| Signal | Plasmids it flagged | Of the 103 collapsed or broken (sensitivity) | Of the 27 resolved (false alarms) |
|---|---|---|---|
| `potentially_collapsed` on any copy | 0 | **0 of 103** | 0 of 27 |
| any copy not `fully_recovered` | 81 | **81 of 103 (79 %)** | **0 of 27** |

1. **The collapse call never fired on SPAdes contigs.** SPAdes does not merge a repeat into one place with all flanks attached: it breaks contigs at the repeat. In the module that appears as `partially_recovered`, `split_across_contigs` or `ambiguous_copy_assignment`, which are the honest labels. Do not read the absence of `potentially_collapsed` as "no collapse".
2. **The broader signal is useful.** Any copy not fully recovered caught 79 % of the broken repeats with no false alarm in the 27 resolved plasmids. It was complete (100 %) for identical copies (0 % divergence) with 3 or 5 copies.
3. **It misses diverged copies that the assembler merged into one consensus.** At 0.5-2 % divergence the assembler often writes one consensus sequence where the reference has several variants, and every copy still aligns at high identity. All 22 misses are of this kind (for example 2 copies at 0.5 % and at 1 %, and 3 or 5 copies at 2 %): the module says `fully_recovered` for copies the truth says are not intact. The per-copy counts are in the table (`called_fully_recovered`, `copies_anchored_truth`, `recovered_agrees`).
4. **The single-copy control was always correct** (10 of 10 `fully_recovered`, none flagged).

## What follows

- Report the collapse and incomplete-copy rates as *lower bounds* for repeats with diverged copies. The report already describes the collapse class as an argument from counts; this measurement is the evidence for that wording.
- The module does not currently detect a diverged repeat merged into a consensus. Detecting it needs read depth over the copy (about n times the contig depth when n copies collapse) or a SNP-level check against each reference variant. Neither is implemented, and neither is a scoring change; adding one is a decision for the owner.
- No score, rank or existing table is changed by this measurement.

## Limits

Simulated reads, one plasmid shape (linear, 1,300 bp element, 3 kb unique segments), one assembler (SPAdes 4 with its default error correction), one read profile. Collapse and breakage are one category in the truth. Long-read assemblers and plasmid-aware tools resolve repeats differently, so this does not transfer to them. The exact-match truth is stricter than the module's alignment test for diverged copies, by design, and that difference is the finding in point 3.

## Reproduce

```
python test/validation/validate_collapse.py --replicates 10 --out docs/validation/repeat_collapse.tsv
```

Needs `spades.py` and `minimap2` on the PATH; takes about an hour on 2 threads. `test/test_collapse_validation.py` checks the helpers and the arithmetic without them.
