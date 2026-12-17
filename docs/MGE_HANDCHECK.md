# Hand check of mobile element outcomes

The recovery table says, for every reference insertion sequence copy and every tool, whether the copy was joined, truncated, missed or unplaceable. This page describes the check that those words are right, and how to run it.

## Run it

```
python python/is_retention.py ...                         # writes benchmark.mge_recovery.tsv (stage 6 does this)
python python/mge_handcheck.py --results-dir results --out results/benchmark.mge_handcheck.tsv [--seed 12345]
plasbench analysis mge-handcheck --results-dir results --out results/benchmark.mge_handcheck.tsv
```

It takes a fixed-seed sample of about 30 plasmid copies: 10 kept whole (joined, one side joined, unjoined), 10 broken (truncated), 5 lost (missed) and 5 unplaceable, round-robin over the tools so none dominates. For each it reads the tool's own alignments (`<tool>.pred_vs_ref.paf` and `.pred_vs_ref.all.paf`) and judges again **without the pipeline's chaining, filters or placement code**:

| Class | Rule |
|---|---|
| kept whole | one record covers the copy by 95 % or more |
| broken | the copy is partly covered, or covered only by several records together |
| lost | no record covers more than 5 % of it |
| unplaceable | the covering record has less than 200 bp (the pipeline's `flank_bp`) beyond the copy to place it by and also aligns elsewhere on the reference, or only an alignment outside the prediction covers it |

The table has `agree` and `note` (the script's verdict and, for a disagreement, why) and an empty `person_agree` column for a person to fill in after opening the alignment. The summary prints agreement per class and names a class with fewer than 5 samples as underpowered. **It is a diagnostic: it changes no score and no ranking.**

## What the plan said and what the repository does

The hand-check plan of 17 December 2026 was applied with these differences:

* `is-retention` and `is-context` do not write a hand-check file. The only `*.handcheck.tsv` is the census's (`is-census`), which lists reference *loci* whose boundaries a person should look at, not tool outcomes. The sample here is drawn by `mge-handcheck`.
* The plan's "lost: under 90 % covered" overlaps "broken: partly covered". Lost here means 5 % or less; the pipeline counts any overlap as truncated, so a copy covered by 35 bp is truncated in the table and lost here (one such disagreement below).
* Stage 2 writes `truth_mobile_elements.tsv` directly (every row a caller's prediction, `source` containing "not curated") when a caller is switched on and no table exists. It does not write a separate `.predicted.tsv`.
* The curation rules for composite transposons, unit transposons, integrons, gene cassettes and ICE/IME are in docs/MOBILE_ELEMENT_CURATION.md ("Rules for curating a caller's rows").

## Result on one real run (17 December 2026, seed 12345)

*E. coli* `escherichia_coli_samn50713113`, 12 real tools, insertion sequences re-annotated with ISEScan and ISfinder:

| Class | Sampled | Agree |
|---|---|---|
| kept whole | 10 | 10 |
| broken | 10 | 9 |
| lost | 5 | 5 |
| unplaceable | 5 | 5 |
| **all** | **30** | **29 (97 %)** |

The one disagreement: PlasmidEC's record covers 35 bp (2.9 %) of an IS4 copy; the table says truncated, the alignments rule says lost. That is the two definitions differing at the edge, not an error in either.

How the check was developed: the first version had no rule for repeated copies and agreed on 24 of 30; every disagreement was a bare record that also aligns elsewhere, which the pipeline calls unplaceable. The repeat rule was added, tried at 50 bp (29 of 30) and then set to the pipeline's own 200 bp (29 of 30), so the rule was not fitted to the count. Because the rule was adjusted after a look at this isolate, 29 of 30 on this one isolate is a sanity check, not a validation figure.

No person has yet filled in `person_agree`. The 30 rows are in `docs/curated/ecoli-samn50713113-v0/mge_handcheck.tsv`.
