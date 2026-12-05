# Curating AMR truth

**Status: no curated AMR truth ships for any cohort, so no AMR claim is supported.**

## Scope

Start with isolates of an independent-truth cohort. Genes of public-health priority first: extended-spectrum
beta-lactamases, carbapenemases, mobile colistin resistance, then the rest.

## Procedure (two curators, independently)

1. Draft from the reference annotation: `plasbench derive-amr-truth` (or `DERIVE_AMR_TRUTH_DRAFT=1`). A draft is never scored.
2. Curator A and curator B each check, for every row: gene and allele, replicon (plasmid or chromosome), coordinates,
   copy number, database name and version, and any flanking insertion sequence that makes the location uncertain.
3. Record disagreements; resolve them with a stated reason. Rows that stay unresolved are marked uncertain and left out.
4. Promote with both names and the database version: `plasbench amr-truth promote` (below). `plasbench promote-amr-truth` still promotes a single draft to one
   run's `truth_amr.tsv`, outside the store.

## Draft from several sources

Annotate the reference (stage 2 with `RUN_REFERENCE_ANNOTATION=1`, with AMRFinderPlus and abricate installed), then:

```bash
plasbench amr-truth draft --features data/S/truth_features.tsv --truth data/S/truth.tsv --reference data/S/reference.fna \
    --accession GCF_000000000.1 --gff genomic.gff --out S.review.tsv
```

`--gff` is an NCBI RefSeq/PGAP GFF3 you downloaded yourself; it must name the sequences as `truth.tsv` does. This writes `S.review.tsv` (one row per
locus on a plasmid) and `S.review.tsv.record.json` (keep it; do not edit it).

**Agreement between the automated sources is not curation.** They share reference databases and can agree and be wrong together.

| Rule | Definition |
|---|---|
| Locus | Calls on one sequence overlapping by at least half of the shorter call (linked transitively) |
| Compatible names | Equal ignoring case and spaces, or family and family-number (`blaTEM`, `blaTEM-1`); different numbers are not compatible |
| `agree` | Two or more sources, one call each, all names compatible (`name_match` says `exact` or `family`) |
| `disagree` | Names that are not compatible, or one source calling the locus twice |
| `single_source` | Only one source calls it; a silent source does not count against it |
| GFF | A feature without a gene name is shown, not counted. A GFF feature alone makes a locus only if its name starts with a prefix of `config/amr_gene_classes.tsv` |

Chromosomal genes are not in the table. An allele naming difference between sources (`aac(6')-Ib` and `aac(6')-Ib-cr`) shows as `disagree`.

## Review and promote

Each curator fills a copy of the table **alone**. For every row set `decision` to `accept` or `reject`; an accepted row also needs `final_gene_name`,
`final_start` and `final_end` (0-based, end excluded). Do not edit or delete the automated columns or rows. A gene the sources missed is a new row whose
`locus_id` starts with `added`, with `sequence_id`, `decision` = `accept` and the three `final_` columns.

For two curators, first record their agreement before resolution (`amr-truth compare`), then resolve in both tables.

```bash
plasbench amr-truth compare --record S.review.tsv.record.json --review a.tsv --review b.tsv
plasbench amr-truth promote --record S.review.tsv.record.json --truth data/S/truth.tsv --reference data/S/reference.fna \
    --tier curated_double --curator "FIRST CURATOR" --review a.tsv --curator "SECOND CURATOR" --review b.tsv \
    --database-version amrfinderplus=DB_VERSION --database-version abricate_ncbi=DB_VERSION --database-version pgap=VERSION \
    --date YYYY-MM-DD --confirm-reviewed
```

| Tier | Meaning | Used as truth |
|---|---|---|
| `draft` | Automated calls, nobody's review (no `--review`, no `--curator`) | Never |
| `curated` | One named human curator | Yes |
| `curated_double` | Two different named curators whose two tables give the same decisions | Yes |

Promotion refuses: no `--confirm-reviewed`; placeholder or test names; the same person twice; undecided, removed or altered rows; a missing database
version or date; a reference other than the drafted one; replacing an entry without `--force`. The program cannot tell whether a named person really
reviewed the table, or whether two curators worked independently: that is for the pull request that adds the entry.

## The store and automatic pickup

Entries are in [`cohorts/amr_truth/`](../cohorts/amr_truth/README.md) (shipped empty). Stages 2 and 5 copy an entry to `data/<sample>/truth_amr.tsv` when
the sample's `assembly_accession` **and** the SHA-256 of its `reference.fna` match, the entry is intact and its tier is curated. `data/<sample>/amr_truth_pickup.json`
records what happened; the run manifest and report state tier and curators. Your own `truth_amr.tsv` is never overwritten. A mismatch or damaged entry is
warned about and not used. `AMR_TRUTH_PICKUP=0` switches pickup off and withdraws copies made earlier; `AMR_TRUTH_STORE` names another folder.
A reference rewritten by PlasBench (a collapsed dimer) no longer matches an entry made on the original bytes: draft from the rewritten `reference.fna`.

## Report

Per gene class, with denominators: placed on the correct plasmid, on another plasmid, on the chromosome, recovered but
unplaced, missed. Report agreement between curators before resolution. State that placement in an assembly is not evidence
of transmission between hosts.
