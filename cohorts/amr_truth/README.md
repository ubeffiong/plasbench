# AMR truth store

**Empty: no curated AMR truth ships for any genome, so no AMR claim is supported.**

One genome has two files, written only by `plasbench amr-truth promote` (never by hand):

| File | Content |
|---|---|
| `<accession>.truth_amr.tsv` | one row per gene copy, in the format of `truth_amr.tsv` |
| `<accession>.provenance.json` | tier, curators, date, database versions, SHA-256 of the reference FASTA and of the truth file |

A run uses an entry only when the accession **and** the reference SHA-256 match and the tier is `curated` or `curated_double`.
How to make one: [`docs/AMR_CURATION.md`](../../docs/AMR_CURATION.md). Check the entries with `plasbench amr-truth check`.
