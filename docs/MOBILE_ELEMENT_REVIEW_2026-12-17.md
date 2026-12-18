# Review of the 14 curated composite transposons (17 December 2026)

The project owner reviewed the 14 structures that `cohorts/curation/publication-v1/` holds (see [MOBILE_ELEMENT_CURATION.md](MOBILE_ELEMENT_CURATION.md)).
The review text was supplied on 17 December 2026 and is applied as written. `python python/is_curate.py apply-review` writes it into the curated
tables from `cohorts/curation/publication-v1/human_review.tsv`, one line per structure per isolate (14 lines: the two *E. coli* isolates carry the
same plasmid). Nothing was re-decided by the assistant that applied it.

## Outcome

| Row | Isolate | Interval | Cargo | Review | Result in the tables |
|---|---|---|---|---|---|
| 1 | Citrobacter 3741 | 14246-18486 | aac(3)-IIe | accept | `reviewed`, high |
| 2 | Citrobacter 3741 | 26439-44810 | blaTEM-1, blaKPC-2, tet(D) | change | `resistance_island`, `reviewed_changed`, moderate |
| 3 | Citrobacter 3741 | 43990-47029 | catA2 | accept | `reviewed`, high |
| 4 | Citrobacter 3754 | 7770-13155 | tet(A) | accept | `reviewed`, high |
| 5, 8 | E. coli 6131, 6132 | 15568-19252 | dfrA14 | accept (one independent event) | `reviewed`, high |
| 6, 9 | E. coli 6131, 6132 | 98341-104421 | erm(B) | accept (one independent event) | `reviewed`, high |
| 7, 10 | E. coli 6131, 6132 | 103601-107841 | aac(3)-IIe | change: ambiguous boundary | `reviewed_ambiguous`, **uncertain** |
| 11 | Phytobacter 3692 | 163956-166995 | catA2 | accept; shares an IS26 copy with row 12 | `reviewed`, high |
| 12 | Phytobacter 3692 | 166175-177672 | aac(6')-IIc, aac(3)-IIg, arr, ere(A), qacEdelta1, sul1 | change | `resistance_island`, `reviewed_changed`, moderate |
| 13 | Phytobacter 3692 | 227495-230534 | catA2 | accept; shares an IS26 copy with row 14 | `reviewed`, high |
| 14 | Phytobacter 3692 | 229714-244562 | aadA2, qacEdelta1, sul1, dfrA19, aph(3'')-Ib, aph(6)-Id | change | `resistance_island`, `reviewed_changed`, moderate |

Accepted: rows 1, 3, 4, 5, 6, 8, 9, 11, 13 (9 lines; 7 distinct structures once the two *E. coli* isolates are merged). Changed: rows 2, 12, 14
(relabelled) and 7, 10 (ambiguous).

## What the three words do

* **accept** sets `review_status = reviewed`. The element is high confidence (the catalogue's confidence is limited to moderate while a person has not reviewed it).
* **change** is for a structure that is still two copies of one insertion sequence around a segment but is not a plain composite transposon, because the segment
  holds other insertion sequences or the 3-prime conserved segment of a class 1 integron. It becomes element type `resistance_island` (name `RI-IS6-<start>`,
  review status `reviewed_changed`, moderate). A resistance island is scored for structural preservation like a transposon (it has two outer copies and cargo) but it
  is **not** counted among the composite transposons, so a plain composite transposon figure is not inflated by regions the review did not accept as one.
* **ambiguous** keeps the row with `review_status = reviewed_ambiguous` and confidence `uncertain`. It is shown on the maps but excluded from headline figures.

## The review, as written

* **Rows 1, 3, 4:** two IS26-family copies in direct orientation, each with the 14-bp terminal repeat `GGCACTGTTGCAAA`, the cargo wholly between them. No 8-bp target duplication, which is expected for IS26 (conservative, targeted transposition). Accepted as IS26 pseudo-compound transposons.
* **Rows 5 and 8, 6 and 9:** the same structure in two near-identical isolates; accepted, counted as one independent event.
* **Row 2:** an 18 kb IS26-flanked region with several resistance genes and other insertion sequences inside; boundaries uncertain. Not a standard composite transposon: label it an IS26-flanked resistance island, possibly with an integron, and check the boundaries.
* **Rows 7 and 10:** blaTEM overlaps the right IS26 copy by 46 bp and an IS3 call overlaps its start, so the unit cannot be confirmed. Incomplete or ambiguous boundary.
* **Rows 11 and 12, 13 and 14:** one IS26 copy is shared between neighbouring structures (arrays of overlapping units). Rows 11 and 13 are accepted. Rows 12 and 14 carry `qacEdelta1` and `sul1` (the 3-prime conserved segment of a class 1 integron) and are better described as IS26-flanked resistance islands.
* **Reasoning:** IS26 forms pseudo-compound transposons (translocatable units) from directly oriented copies and does not duplicate its target. Where other insertion sequences or integron cassettes break that pattern (rows 2, 12, 14) the structure is not a simple pseudo-compound transposon. The review cites Harmer and Hall (2024) for this; that citation was supplied with the review and was not looked up when it was applied.

## Checked when the review was applied

* The shared copies are real: row 11's right copy (166175-166995) is row 12's left copy, and row 13's right copy (229714-230534) is row 14's left copy. Rows 2 and 3 also share a copy (43990-44810), which the review did not mention; it is recorded in the note of row 3.
* Rows 2, 12 and 14 hold other insertion sequences inside (IS21 and IS1182; IS1380; IS91), which fits the change.
* **No integrase was called in rows 12 and 14.** The review suggests a class 1 integron; the tables do not record one, because only a caller or a person who has seen the integrase can. The suggestion is in the notes. Running IntegronFinder on those plasmids would settle it.
* Row 14 lists six resistance genes, not five.
* The review applies to the interval and the two copies as the pipeline reports them. The review cannot say the structures are *the* units of mobility, and nothing here has been tested against real tool output.

## Limits

* The review text was supplied as one document and applied as written; the reviewer's own check of the sequence is not recorded beyond it.
* The *E. coli* pair counts as one independent event only in the notes; the benchmark still counts the structure in each isolate, as it counts each isolate's plasmid.
* Moving three rows to `resistance_island` and two to `uncertain` changes what a composite-transposon figure counts: from 14 composite transposon rows to 11 (9 accepted and 2 ambiguous; the 2 ambiguous are excluded from headline figures), with 3 resistance islands.
