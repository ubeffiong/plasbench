# Real insertion sequences checked by independent evidence (version 0)

> **Kept as a record only.** The command that made this set, `curate-is-real`, and the detection benchmark it served were removed on 28 December 2026 as outside PlasBench's scope (a benchmark of insertion sequence callers). No scorer or report reads this folder. The code is in git history at `b60a5b14`.

Made on 16 December 2026 by `plasbench analysis curate-is-real` from the four trial isolates (`docs/registration/trial-isolates.tsv`): ISEScan and ISFinder BLAST calls on the plasmids, the ISFinder sequence file (5,970 records, SHA-256 `47607f9e398d200f1954b18b9d91d6f5a612331ee137cb10d63897688f9d5507`, not in this repository), and the three signs described in `docs/METHODS.md`.

* `truth.tsv`: the curated loci (coordinates 0-based, half open, on NCBI accessions). The plasmid sequences are public NCBI records and are not copied here; `curate-is-real` rebuilds `sequences.fna` with them.
* `curation.evidence.tsv`: every plasmid locus examined, with the match, inverted repeat and duplication found, and the reason a locus was left out.
* `curation.summary.json`: counts, criteria, curator and limits.

**Read it for what it is.** The curator is an AI assistant applying fixed rules; no person has read these loci, and a person should check a sample before the set is cited. It is small (see the counts), conservative (families such as IS110 make no target site duplication and cannot pass) and drawn from the callers' own candidates, so recall on it is a ceiling on sensitivity. It is a real-sequence check of boundaries, family and element assignment, not a benchmark of how many elements a caller misses. It enters no score or rank.

## What a first run showed (16 December 2026)

`is-detection run` (ISEScan plasmid scope `all`, and ISFinder BLAST) on the four curated plasmids, then `score`: 7 curated loci; both callers matched all 7 at overlap 0.5 (ISEScan 6 of 7 at 0.8, ISFinder 7 of 7), with family and element assignment correct and a median start and end error of 0 bases. That is what the set can show: where a locus has a full-length match, inverted repeats and a duplication, both callers find it and place it exactly. It cannot show how many elements they miss, and 7 loci is too few for any ranking. Precision is not reported on this set.
