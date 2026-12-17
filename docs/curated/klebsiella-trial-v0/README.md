# Klebsiella trial isolate: evidence log for the element callers' 32 rows (17 December 2026)

`evidence.tsv` applies the curation rules to the rows that IntegronFinder, MobileElementFinder and CONJScan wrote to `truth_mobile_elements.tsv` for the Klebsiella pneumoniae trial isolate (WCHKP020120; one chromosome and four plasmids). Each row is judged by the sequence where the sequence can judge it. **No curated truth table is written from it**, and the `source` of the caller rows is left as "not curated".

| Decision | Rows | Meaning |
|---|---|---|
| candidate | 19 (12 composite transposons, 2 integrons, 5 gene cassettes) | passes the sequence check; still needs a person to confirm the cargo and the boundaries |
| needs_review | 2 composite transposons (`cn_23350_IS26`, `cn_50996_IS26`) | terminal repeats match, but the spans are 23 and 51 kb |
| drop | 11 (2 repeated rows, 9 composite transposons whose ends carry no matching terminal repeats) | would not be kept in a truth table |

Why no truth table:

* The run had resistance gene calling off, so the rule "the cargo lies wholly between the two copies and is a resistance gene" cannot be checked for any composite transposon.
* The integron rows rest on IntegronFinder's own table (integrase, attC sites, cassettes). That is the caller agreeing with itself, not an independent check; the attI site is not reported.
* Nothing here was compared with a GenBank record or the literature.
* No ICE or IME was predicted (CONJScan found none on the chromosome), and none is expected on a plasmid.

Coordinates of every row lie inside its reference sequence. MobileElementFinder's intervals are one base wider on the left than the length in each name (see docs/INSERTION_SEQUENCE_PLAN.md).
