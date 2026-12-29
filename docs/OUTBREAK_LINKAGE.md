# Outbreak linkage

Plasmid-based outbreak work calls two isolates linked when they carry nearly identical plasmids. A reconstruction that splits, merges or loses a plasmid changes those calls. `plasbench analysis outbreak-linkage` measures how much, per tool, against the links the true plasmids give.

It is descriptive. It is not an outbreak call, uses no SNP distances and changes no registered score or rank.

## What you supply

An outbreak truth table, `outbreak_truth.tsv`, one row per truth plasmid:

| column | meaning |
|---|---|
| `sample_id` | the isolate, as in the sample sheet |
| `replicon_id` | the truth plasmid's id in the isolate's truth FASTA |
| `outbreak_id` | the outbreak the isolate belongs to; empty, `none`, `na` or `sporadic` for an isolate outside any outbreak |
| `collection_date` | optional, `YYYY-MM-DD`; only used to report the longest span between two truth-linked plasmids |

A template is in [templates/outbreak_truth.tsv](templates/outbreak_truth.tsv). Outbreak membership should come from an independent source (epidemiological investigation or a core-genome analysis of the chromosomes), not from the plasmids being scored, or the test is circular.

## How a pair is scored

For every pair of truth plasmids from different isolates:

- truth linked: both have the same non-empty `outbreak_id`;
- called linked: the reconstructed records that best match the two plasmids (at least half of the truth plasmid's k-mers, taken only from that plasmid's own isolate) are at k-mer Jaccard distance at most `--threshold` (default 0.10); two plasmids matched to the same record are at distance 0.

A truth plasmid with no matching record is `unmatched`, and each truth-linked pair it is in is a missed link. The `oracle` row applies the rule to the truth sequences themselves: the gap between a tool and the oracle is the reconstruction's cost, the gap between the oracle and a perfect score is the rule's (for example a sporadic isolate carrying the same lineage looks linked to the outbreak). Under `--min-pairs` (default 5) truth-linked pairs the status is `too_few_pairs`.

## Running it

```
plasbench analysis outbreak-linkage --truth truth_plasmids.fasta --outbreaks outbreak_truth.tsv \
    --pred gplas2=pred_gplas2.fasta --pred mob_recon=pred_mob_recon.fasta --out benchmark.outbreak_linkage.tsv
```

Names in the FASTA files are `<sample>/<record>`. Stage 6 runs it by itself when `OUTBREAK_TRUTH` points to the table, or `outbreak_truth.tsv` sits in the data directory.
