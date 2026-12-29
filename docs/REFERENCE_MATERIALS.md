# Reference materials: truth by construction

Status: **a design. Nothing has been built or sequenced.** It needs a laboratory partner the project does not yet have.

Hybrid assemblies are not perfect truth: small plasmids are lost or mis-closed, and only closable plasmids ever enter a truth set. A physical reference material removes the assembler from the chain of truth: the plasmid content is known because it was put there.

## Two kinds

1. **Defined-plasmid strains.** A host carrying plasmids chosen to span the cases that are hard in practice, each closed independently by two technologies and deposited in a strain repository so anyone can resequence it.
2. **Spike-in mixtures.** Synthetic or purified plasmids added to a background genome at known molar ratios, so copy number is set, not estimated.

## What the set should span

| Axis | Levels |
|---|---|
| Size | below 10 kb (the class assemblers lose), 10 to 50 kb, 50 to 150 kb, above 150 kb |
| Copy number | single copy, about 10x, about 50x, above 100x |
| Repeat load | none, one shared insertion sequence, several copies of one transposon across different plasmids |
| Structure | a cointegrate of two plasmids, a multimer, a plasmid sharing a long segment with the chromosome |
| Content | a resistance island, a plasmid with no known replicon or relaxase |

## Truth schema (what a partner would hand back)

One row per replicon in `cohorts/reference-materials-v1/truth.tsv`: `material_id`, `replicon_id`, `length_bp`, `topology`, `copy_number_design`, `construction` (how it was made), `technology_1`, `technology_2` (the two independent closures), `agree` (yes/no), `deposit_accession`. A replicon whose two closures disagree is a finding, not a row to drop. `plasbench analysis validate-reference-materials TABLE` checks the table (required columns, whole positive lengths, circular or linear, two different technologies, no repeats) and keeps disagreeing closures as findings. It was written from this schema, not from a real submission, so expect its rules to change with the first one.

## Metagenomic extension

For plasmid reconstruction from metagenomes, the design pairs cultured isolates from one sample with the metagenome of that sample, so isolate truth stands in for what the metagenome should recover. Linkage evidence (Hi-C contact maps, methylation motifs shared between a plasmid and its host) is recorded as orthogonal evidence (see `docs/ORTHOGONAL_VALIDATION.md`); no pipeline here combines the two yet.

## Owner actions

Find a wet-lab partner, agree what is deposited and where, and decide who may use the material before release.
