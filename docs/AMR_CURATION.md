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
4. Promote with both names and the database version: `plasbench promote-amr-truth`.

## Report

Per gene class, with denominators: placed on the correct plasmid, on another plasmid, on the chromosome, recovered but
unplaced, missed. Report agreement between curators before resolution. State that placement in an assembly is not evidence
of transmission between hosts.
