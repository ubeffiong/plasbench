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
| lost | no record covers more than 5 % of it (`lost_below` in `config/is_retention.tsv`, 0.05; the pipeline uses the same line since 17 December 2026) |
| unplaceable | the covering record has less than 200 bp (the pipeline's `flank_bp`) beyond the copy to place it by and also aligns elsewhere on the reference, or only an alignment outside the prediction covers it |

The table has `agree` and `note` (the script's verdict and, for a disagreement, why) and an empty `person_agree` column for a person to fill in after opening the alignment. The summary prints agreement per class and names a class with fewer than 5 samples as underpowered. **It is a diagnostic: it changes no score and no ranking.**

## What the words mean

* **joined:** one alignment chain covers the copy by 95 % or more and holds at least 200 bp of unique sequence on both sides (`flank_bp`).
* **one side joined:** the same, but only one side holds 200 bp. **unjoined:** the copy is whole but neither side does (a record that is only the copy).
* **truncated:** the best chain covers 5 % or more of the copy and less than 95 %.
* **missed:** the best chain covers less than 5 % of the copy, or there is none. A few bases of overlap are not a recovered copy.
* **unplaceable:** a record whose bases are not already placed by the prediction matches the whole copy, but the match is one of several places on the reference (a repeated IS). It is not counted as missed.
* A tool that was not run, or whose alignments are unavailable, has a blank outcome, never "missed".

## What the plan said and what the repository does

The hand-check plan of 17 December 2026 was applied with these differences:

* `is-retention` and `is-context` do not write a hand-check file. The only `*.handcheck.tsv` is the census's (`is-census`), which lists reference *loci* whose boundaries a person should look at, not tool outcomes. The sample here is drawn by `mge-handcheck`.
* The plan's "lost: under 90 % covered" overlaps "broken: partly covered". Lost here means under 5 %. Until 17 December 2026 the pipeline counted any overlap as truncated (a copy covered by 35 bp was truncated); the review of that day moved the line to 5 % (`lost_below`), so 13 of 83 truncated copies of the real run below became missed. Mobile element context (`is-context`) keeps "broken" for any overlap of a structure.
* Stage 2 writes `truth_mobile_elements.tsv` directly (every row a caller's prediction, `source` containing "not curated") when a caller is switched on and no table exists. It does not write a separate `.predicted.tsv`.
* The curation rules for composite transposons, unit transposons, integrons, gene cassettes and ICE/IME are in docs/MOBILE_ELEMENT_CURATION.md ("Rules for curating a caller's rows").

## Overlapping calls

Two IS callers can mark the same stretch with different boundaries. When the overlap is under 0.5 (same family) the two stay two loci. In the example below both are `uncertain` (partial copies); uncertain loci are left out of headline figures, so that element is not counted twice there. They still appear as two rows of the recovery table, and as two dots on the maps. Example: IS91 at 81,205 to 82,957 (ISEScan) and 81,210 to 82,055 (ISfinder), both uncertain. A person checking such a row should look at the whole stretch, not at the single call.

## Result on one real run (17 December 2026, seed 12345)

*E. coli* `escherichia_coli_samn50713113`, 12 real tools, insertion sequences re-annotated with ISEScan and ISfinder. The first version of the check (before the 5 % line moved into the pipeline) agreed on 29 of 30. With the pipeline's new line the sample is different, because the pool of "truncated" and "missed" rows changed; the committed table (`docs/curated/ecoli-samn50713113-v0/mge_handcheck.tsv`) is the final one:

| Class | Sampled | Agree |
|---|---|---|
| kept whole | 10 | 10 |
| broken | 10 | 10 |
| lost | 5 | 5 |
| unplaceable | 5 | 5 |
| **all** | **30** | **30** |

The check was changed twice after a look at this isolate: a rule for repeated copies (without it, 24 of 30), and a rule that a record already placed by the prediction's own alignments is not credited a second time (without it, 29 of 30). Because of that, 30 of 30 on seed 12345 is not an out-of-sample figure. Five other seeds (1 to 5, other rows of the same isolate) give 28, 29, 30, 30 and 29 of 30 (146 of 150, 97 %); the four disagreements are all a copy the pipeline calls unplaceable and the script calls broken (5 to 9 % covered): the script reads the raw alignments, while the pipeline first drops alignments below its length, identity, mapping-quality and query-coverage filters, so a record the pipeline discards still counts for the script. That is a difference between the two, not a verdict on either.

No person has yet filled in `person_agree`. The 30 rows are in `docs/curated/ecoli-samn50713113-v0/mge_handcheck.tsv`.

## Result on a second real run (20 December 2026, seeds 12345 and 1 to 5)

*Klebsiella pneumoniae* `klebsiella_pneumoniae_samn61880625`, 11 real tools (the first isolate had 12), insertion sequences from ISEScan and ISfinder. The rules of the check were not changed after seeing this isolate, so this is the out-of-sample figure. **25 of 30 agree on seed 12345; seeds 1 to 5 give 27, 26, 25, 26 and 26 (155 of 180, 86 %)**, against 97 % on the first isolate. Every disagreement is a copy the pipeline calls unplaceable and the check calls broken (9 to 10 % covered) or lost: the same cause as on the first isolate (the check reads raw alignments, the pipeline filters them first), and more frequent here. Whether the pipeline's filters or the check's rule is the better judge of such a copy is for a person to decide, not for this document. The table is in `docs/curated/klebsiella-samn61880625-v0/mge_handcheck.tsv`, with `person_agree` empty.

## Limits and what is still open

* **Two isolates.** The check has now been run on one *E. coli* and one *Klebsiella* isolate (86 % to 97 % agreement); a second *E. coli* and a different study are still open. The first paragraph below was written when only one isolate existed. Everything above is *E. coli* and *Klebsiella*, one isolate each; the composite transposon evidence log is one *Klebsiella* isolate. None of the mobile element recovery, linkage, placement and structure figures should be used for a conclusion until a person has filled in `person_agree` and the same check has been run on at least one more independent isolate (a second *E. coli* and a *Klebsiella*, ideally a different study). The first run to use is any isolate of the `evaluation-study-v1` pool with real reads and the 12 tools; the sample, the seed and the rules stay as they are, so a change in agreement is not caused by tuning.
* **Provisional figures.** The recovery, linkage, placement, structural-preservation and map outputs describe the pipeline's behaviour on constructed cases and on this one real run. Treat them as provisional in any draft.
* The 35 bp case (PlasmidEC, IS4 at 8,759 to 9,980) that prompted the change is now missed, in the table and in the script.
