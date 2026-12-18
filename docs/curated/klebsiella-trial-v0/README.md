# Klebsiella trial isolate: evidence log for the element callers' 32 rows (17 December 2026)

`evidence.tsv` applies the curation rules to the rows that IntegronFinder, MobileElementFinder and CONJScan wrote to `truth_mobile_elements.tsv` for the Klebsiella pneumoniae trial isolate (WCHKP020120; one chromosome and four plasmids). Each row is judged by the sequence where the sequence can judge it. **No curated truth table is written from it**, and the `source` of the caller rows is left as "not curated".

| Decision | Rows | Meaning |
|---|---|---|
| candidate | 19 (12 composite transposons, 2 integrons, 5 gene cassettes) | passes the sequence check; still needs a person to confirm the cargo and the boundaries |
| drop | 13 (2 repeated rows, 9 composite transposons whose ends carry no matching terminal repeats, 2 whose spans are too large) | would not be kept in a truth table |

The two large ones, `cn_23350_IS26` (pKPC2, 76,641 to 99,992, 23 kb) and `cn_50996_IS26` (pKPC2, 99,171 to 150,168, 51 kb), have matching terminal repeats but are far beyond one composite transposon. They were first marked "needs review" and are now dropped, on the review of 17 December 2026: not counted as composite transposons, and not recorded as resistance islands either (no curated table exists for this isolate). If a person later splits them into units, the new rows go through the same check.

Why no truth table:

* The run had resistance gene calling off, so the rule "the cargo lies wholly between the two copies and is a resistance gene" cannot be checked for any composite transposon.
* The integron rows rest on IntegronFinder's own table (integrase, attC sites, cassettes). That is the caller agreeing with itself, not an independent check; the attI site is not reported.
* Nothing here was compared with a GenBank record or the literature.
* No ICE or IME was predicted (CONJScan found none on the chromosome), and none is expected on a plasmid.

Coordinates of every row lie inside its reference sequence. MobileElementFinder's intervals are one base wider on the left than the length in each name (see docs/INSERTION_SEQUENCE_PLAN.md).
