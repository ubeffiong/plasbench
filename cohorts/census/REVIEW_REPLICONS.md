# The three replicons labelled REVIEW in the census (checked 18 December 2026)

Each of three census isolates has one replicon whose `truth.tsv` label is `REVIEW`, so the census counts it neither as plasmid nor as chromosome. A pasted review of these isolates was checked against the files in this folder and the reference sequences.

| Isolate | Accession | Length | GC | NCBI location type | MOB-typer 3.1.9 (replicon, relaxase, mating-pair, oriT) |
| --- | --- | --- | --- | --- | --- |
| *Enterobacter hormaechei* CAV1176 (SAMN03733727, GCF_001874505.1) | NZ_CP011660.1 | 37,297 bp | 34.5 % | Extrachromosomal Element | none found |
| *Klebsiella pneumoniae* CAV1217 (SRR1582870, GCF_001908715.1) | NZ_CP018673.1 | 44,015 bp | 35.0 % | Extrachromosomal Element | none found |
| *Klebsiella pneumoniae* CAV1417 (SRR2965682, GCF_001902535.1) | NZ_CP018349.1 | 43,482 bp | 34.9 % | Extrachromosomal Element | none found |

(The chromosomes of these isolates are 55.5 to 57.5 % GC.)

**What the pasted review got wrong.** It said the two *Klebsiella* references could not be found. They are in this repository (`cohorts/census/publication-v1/<sample>/truth.tsv`, `sequence_report.jsonl`) and are the NCBI assemblies named above. It took CP011660 to be a plasmid because the assembly lists it among four plasmids; the other three replicons of that isolate are already labelled plasmid, and CP011660 is the one left open. Its citation ("KEGG/GenBank") was not checked, and it says nothing about the sequence.

**What the sequences say.** Each is a single 37 to 44 kb element with a GC content about 20 points below its chromosome, and MOB-typer finds no replicon, relaxase, mating-pair or oriT marker on any of them. NCBI calls them extrachromosomal, which it does for plasmids and for circular phage genomes alike. These are features of a phage-like or other non-plasmid element, but this is not proof. MOB-typer misses plasmids with no known replicon.

**Decision: the three stay `REVIEW`, so nothing is changed in any truth table.** Not yet done: a geNomad plasmid-versus-virus classification of the three sequences (postponed while a benchmark run was using the memory), and a person's decision. Until then they remain outside the plasmid counts.
