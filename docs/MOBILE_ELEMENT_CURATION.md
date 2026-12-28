# Curating composite transposons

PlasBench never infers a composite transposon from two neighbouring insertion sequences (IS). A structure is evaluated (preserved, partially preserved, broken, missing, unplaceable) only when a person records it in `data/<sample>/truth_mobile_elements.tsv`. This page says how that is done, what was done for the census genomes, and what is still open.

## What counts

A composite (compound) transposon is two copies of an IS flanking a passenger segment that usually carries genes such as resistance genes. The copies may be direct (Tn9, Tn602 and the IS26 pseudo-compound transposons) or inverted (Tn5, Tn10, Tn903). Few of the structures in any registry have been shown to move, so a curated entry means "has the structure", not "is known to be mobile". Sources: TnCentral and TnPedia (tncentral.ncc.unesp.br, Transposons families/compound transposons), the Wikipedia article on insertion sequences, and Harmer, Moran and Hall (mBio 2014) and Harmer, Pong and Hall (2020) for IS26 translocatable units and pseudo-compound transposons.

## Written criteria (version 1)

`python python/is_curate.py candidates` lists every pair of same-family IS copies on a plasmid with a resistance gene between them and no copy of that family between them, with the evidence below. Nothing is recorded by that command. A pair is accepted only when all five hold:

| | Criterion |
|---|---|
| C1 | Both copies are full length (not marked partial) and within 10 % of each other in length |
| C2 | The two copies are at least 98 % alike (difflib similarity of the two sequences, best of both strands; not an aligner's identity) |
| C3 | Their orientation is one this family is known to flank transposons in: direct for the IS6 family (IS26-like), inverted or direct for IS5 (IS903-like), direct for IS1, inverted for IS10, IS50 and IS4 |
| C4 | No other copy of the same family lies between them (adjacent pairs; pairs that share a flank are separate, overlapping structures) |
| C5 | The span is at most 20 kb for the IS6 family and 30 kb otherwise |

A pair that fails is **rejected** with the failed criteria as its reason. A pair a curator cannot settle is **unresolved** and is not entered, with a note. Accepted pairs are marked `strong` (nothing else inside, 10 kb or less) or `moderate` (another IS inside, or longer).

## What was done for the census genomes

The 18 genomes of the non-registered publication-v1 set that were annotated on 16 December 2026 (the census has since finished, on 151 isolates) were reviewed: 92 candidate pairs, **14 accepted**, 64 rejected and 14 unresolved. Everything is in `cohorts/curation/publication-v1/`: `candidates.tsv` (the evidence), `decisions.tsv` (every decision and its reason) and one `<sample>.mobile_elements.tsv` per isolate with accepted structures.

- All 14 accepted structures are IS6-family (820 bp, the length of IS26) pseudo-compound transposons: two copies 99.7 to 100 % alike, direct, adjacent, with 1 to 7 resistance genes between them (catA2, dfrA14, erm(B), aac(3)-IIe, tet(A), blaKPC-2 with blaTEM-1 and tet(D), class 1 integron cassettes with sul1, and others). Seven are `strong`.
- The IS6 pairs in inverted orientation were rejected (C3): IS26 pseudo-compound transposons are direct.
- Pairs of different elements (IS3 of 242 bp against 1,653 bp), truncated copies (IS1 of 766 bp against 567 bp) and IS110 pairs around class 1 integrons (no precedent for IS110 as a transposon flank) were rejected.
- The 14 IS5-family pairs around `aph(3')-Ia` (1,057 bp, the size of IS903, whose Tn903 carries that gene between inverted copies) were left **unresolved**: the copies are only 96 to 98 % alike, overlap other IS5 and ISNCY copies, and no pair has the Tn903 layout.
- Two isolates (`escherichia_coli_samd00056131` and `...132`) carry the same plasmid, so each structure appears twice.

## Second look, by sequence

`python python/is_curate.py review` re-examines each curated structure by a route that does not reuse the criteria: it reads the sequence of both flanking copies and checks (1) the 14-bp terminal inverted repeat, with the conserved G at positions 1, 2 and 7 of the IS6 family (TnPedia IS6 family page; Harmer and Hall on IS26), (2) 8-bp direct repeats around each copy and around the whole structure, and (3) that the resistance genes lie wholly between the copies. The evidence is in `cohorts/curation/publication-v1/review.tsv`. It changes no review status.

- All 28 flanking copies (14 structures) carry a perfect 14-bp terminal repeat, `GGCACTGTTGCAAA`, with the conserved positions present.
- **No 8-bp target duplication was found** around any copy or structure. This is expected: IS26 pseudo-compound transposons sit in arrays and move as translocatable units, and IS26 often inserts next to a copy already present, so a duplication is not a test these structures can be held to. It is therefore not evidence for or against them.
- **Two structures were weakened** (`PCT-IS6-103601`, in both isolates of the same plasmid): `blaTEM` overlaps the right-hand copy by 46 bp and an IS3 call overlaps its start, so the right boundary is less certain. Their evidence strength was lowered from strong to moderate. The other 12 stand.
- Public resources were used as a guide, not as a source of these exact structures. No public record of these cargo combinations was found, so matching them to registry names is left to a person.

## Size of a composite transposon

A structure of more than about 20 kb is not counted as one composite transposon. Its ends may carry matching terminal repeats, but it probably holds several units, an array or a resistance island; it is dropped from the composite list (or, once a person has curated it, recorded as a `resistance_island` or split into its units) and the reason is written in the evidence log. On 17 December 2026 the two such rows of the Klebsiella trial isolate (23 and 51 kb) were dropped.

## Rules for curating a caller's rows

A caller's row (`source` contains "not curated") is a candidate, never truth. A person or an assistant keeps it only when the sequence supports it, and replaces `source` with what supported it (the date and the evidence, for example "curated from the reference sequence, ISfinder and IntegronFinder, 2026-12-17"); a row whose `source` does not say "not curated" is read as curated truth (row by row, not by table). Rows that cannot be confirmed are removed, not kept as doubtful. Every decision, kept or dropped, is written down with its reason (see docs/curated/klebsiella-trial-v0/ for an example).

* **Composite transposon:** two copies of one insertion sequence, in the orientation the family is known to flank transposons in, around a segment; both ends carry the family's terminal inverted repeat (IS26: the 14 bp `GGCACTGTTGCAAA`); the cargo, usually resistance genes, lies wholly between the copies. Reject different families, an orientation the family is not known to flank transposons in, or a gene overlapping an end. An 8 bp target duplication supports a copy-and-paste event; its absence does not reject an IS26 structure, which also moves by targeted conservative transposition.
* **Unit transposon:** one transposase with its own inverted repeats (and resolvase where the family has one); a solo transposase with no flanking second copy.
* **Integron:** an integrase (`intI`), its recombination site (`attI`), and one or more cassettes each flanked by `attC`; coordinates span the first to the last. A class 1 integron usually ends in `qacEdelta1` and `sul1`.
* **Gene cassette:** one reading frame flanked by `attC` with `parent` set to its integron; recorded only to score cassette recovery.
* **ICE/IME:** an integrase plus a full transfer module. None is expected on a plasmid; a relaxase alone is not an ICE.
* **Overlap:** where two predictions share a copy, decide whether they are one structure or two nested ones and say which; where one contains another (an integron inside an IS26 structure), keep both if both are supported. A resistance island (`resistance_island`) is two copies around a segment that holds other insertion sequences or an integron.
* **Coordinates:** 0-based half-open, inside a sequence of `truth.tsv`.

## Limits, stated plainly

- **Curated by an AI assistant, then reviewed by the project owner on 17 December 2026** ([review](MOBILE_ELEMENT_REVIEW_2026-12-17.md), `human_review.tsv`): nine lines accepted (`reviewed`), three relabelled `resistance_island` (`reviewed_changed`, moderate) and two kept as `reviewed_ambiguous` (uncertain, outside headline figures). The text below describes the state before that review: every entry had `review_status = pending_human_review`. The catalogue gives such an entry moderate confidence (never high) until a person sets `reviewed`, and the report counts the entries still waiting.
- Names are not registry names. The elements are called `PCT-IS6-<start>`; matching them to TnCentral entries (for example a named IS26 transposon) needs a person with access to the registry's sequences.
- Similarity is not an aligner's identity, and the IS calls are ISEScan's with no ISfinder confirmation. Orientation comes from the sequence of the two copies.
- Only composite transposons were curated. Integrons, unit transposons and ICEs are not.
- Overlapping IS26 arrays give overlapping structures that share a copy; whether the first or the second is the real unit of mobility cannot be told from the reference.
- Nothing here has been tested against real tool output.

## Using the tables

Copy `<sample>.mobile_elements.tsv` to `data/<sample>/truth_mobile_elements.tsv` (the extra columns are ignored by the benchmark). `python python/is_curate.py check` re-tests every curated composite against the reference.
