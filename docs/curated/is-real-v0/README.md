# Real insertion sequences checked by independent evidence (version 0)

Made on 16 December 2026 by `plasbench analysis curate-is-real` from the four trial isolates (`docs/registration/trial-isolates.tsv`): ISEScan and ISFinder BLAST calls on the plasmids, the ISFinder sequence file (5,970 records, SHA-256 `47607f9e398d200f1954b18b9d91d6f5a612331ee137cb10d63897688f9d5507`, not in this repository), and the three signs described in `docs/METHODS.md`.

* `truth.tsv`: the curated loci (coordinates 0-based, half open, on NCBI accessions). The plasmid sequences are public NCBI records and are not copied here; `curate-is-real` rebuilds `sequences.fna` with them.
* `curation.evidence.tsv`: every plasmid locus examined, with the match, inverted repeat and duplication found, and the reason a locus was left out.
* `curation.summary.json`: counts, criteria, curator and limits.

**Read it for what it is.** The curator is an AI assistant applying fixed rules; no person has read these loci, and a person should check a sample before the set is cited. It is small (see the counts), conservative (families such as IS110 make no target site duplication and cannot pass) and drawn from the callers' own candidates, so recall on it is a ceiling on sensitivity. It is a real-sequence check of boundaries, family and element assignment, not a benchmark of how many elements a caller misses. It enters no score or rank.
