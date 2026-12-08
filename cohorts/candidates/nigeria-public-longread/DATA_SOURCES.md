# Data sources

Every sequencing read set used in this desk analysis was deposited publicly by others; the applicants generated no sequencing data. The only new reads are the simulated short reads of tier C. Searches and metadata checks were run on 7 December 2026.

## How the cohort was found

- NCBI SRA search (E-utilities): `Nigeria[All Fields] AND bacteria[Organism] AND ("OXFORD NANOPORE"[Platform] OR PACBIO SMRT[Platform])`; BioSample records were kept where the submitter-declared `geo_loc_name` contains Nigeria; all SRA runs of those BioSamples were then classed as short (Illumina) or long (Oxford Nanopore, PacBio). Method and limits: the search record kept with the grant planning material.
- Curation (depth, library type, read layout, duplicates, declared country): the search record kept with the grant planning material; definition of tiers: the search record kept with the grant planning material.
- Reads are downloaded from the European Nucleotide Archive (ENA) portal API, which mirrors NCBI SRA and DDBJ. Accessions are those of the International Nucleotide Sequence Database Collaboration (INSDC).

## What is used, by tier

| Tier | Isolates | Short reads | Reference (truth) |
|---|---|---|---|
| A | 54 | public Illumina reads of the same BioSample | built here from the isolate's long reads only |
| B | 22 | public Illumina reads (environment or animal source) | same |
| C | 122 | simulated from the reference (InSilicoSeq, NovaSeq model, fixed seed) | same |

## By BioProject

| BioProject | A | B | C | Long-read platform | Submitting centre (as recorded in BioSample) | Source | Years |
|---|---|---|---|---|---|---|---|
| [PRJNA1509477](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA1509477) | 42 | 15 | 16 | OXFORD_NANOPORE | UNIVERSITY OF OXFORD | baby rectal, blood culture, caregiver rectal, cleaning solut | 2023 |
| [PRJEB86992](https://www.ncbi.nlm.nih.gov/bioproject/PRJEB86992) | 0 | 0 | 47 | OXFORD_NANOPORE | UNIVERSITY OF CAMBRIDGE | anal swab, blood, cervix, stool, urine | 2024 |
| [PRJNA1509541](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA1509541) | 0 | 0 | 23 | OXFORD_NANOPORE | UNIVERSITY OF OXFORD | baby rectal, blood culture, caregiver rectal, healthcare wor | 2023 |
| [PRJEB47698](https://www.ncbi.nlm.nih.gov/bioproject/PRJEB47698) | 0 | 0 | 19 | OXFORD_NANOPORE | CARDIFF UNIVERSITY | Homo sapien | 2016 |
| [PRJNA1300812](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA1300812) | 0 | 0 | 14 | OXFORD_NANOPORE | KING'S COLLEGE LONDON | Foot swab | 2024 |
| [PRJNA231221](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA231221) | 11 | 0 | 0 | PACBIO_SMRT | UMIGS | clinical isolate | not recorded |
| [PRJNA186035](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA186035) | 0 | 4 | 0 | PACBIO_SMRT | CFSAN | cattle stool | 2011, 2012 |
| [PRJNA838568](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA838568) | 0 | 0 | 3 | OXFORD_NANOPORE | AFRICAN CENTRE OF EXCELLENCE FOR GENOMICS OF INFECTIOUS DISE | Homo sapiens | 2020 |
| [PRJNA553122](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA553122) | 0 | 2 | 0 | OXFORD_NANOPORE | JUSTUS-LIEBIG-UNIVERSITY GIESSEN | Gallus gallus domesticus | 2015 |
| [PRJEB56918](https://www.ncbi.nlm.nih.gov/bioproject/PRJEB56918) | 1 | 0 | 0 | OXFORD_NANOPORE | CENTRE FOR GENOMIC EPIDEMIOLOGY, NATIONAL FOOD INS | blood | 2020 |
| [PRJNA816352](https://www.ncbi.nlm.nih.gov/bioproject/PRJNA816352) | 0 | 1 | 0 | OXFORD_NANOPORE | RIVM | Poultry feed | 2012 |

## Per isolate (accessions)

| Isolate | Tier | Species | BioProject | BioSample | Short runs | Long runs | Platform |
|---|---|---|---|---|---|---|---|
| ng_samea111505116 | A | Klebsiella pneumoniae | PRJEB56918 | SAMEA111505116 | ERR10438913 | ERR14129341 | OXFORD_NANOPORE |
| ng_samn11056401 | A | Salmonella enterica | PRJNA231221 | SAMN11056401 | SRR9163266 | SRR9163265 | PACBIO_SMRT |
| ng_samn11056402 | A | Salmonella enterica | PRJNA231221 | SAMN11056402 | SRR9163323 | SRR9163324 | PACBIO_SMRT |
| ng_samn11056403 | A | Salmonella enterica | PRJNA231221 | SAMN11056403 | SRR9163435 | SRR9163434 | PACBIO_SMRT |
| ng_samn11056422 | A | Salmonella enterica | PRJNA231221 | SAMN11056422 | SRR9171842, SRR9171843 | SRR9171840, SRR9171841 | PACBIO_SMRT |
| ng_samn11056423 | A | Salmonella enterica | PRJNA231221 | SAMN11056423 | SRR9172018 | SRR9172016, SRR9172017 | PACBIO_SMRT |
| ng_samn11056424 | A | Salmonella enterica | PRJNA231221 | SAMN11056424 | SRR9172070 | SRR9172071, SRR9172072 | PACBIO_SMRT |
| ng_samn11056425 | A | Salmonella enterica | PRJNA231221 | SAMN11056425 | SRR9172097 | SRR9172095, SRR9172096 | PACBIO_SMRT |
| ng_samn11056426 | A | Salmonella enterica | PRJNA231221 | SAMN11056426 | SRR9172100 | SRR9172099 | PACBIO_SMRT |
| ng_samn11056427 | A | Salmonella enterica | PRJNA231221 | SAMN11056427 | SRR9172122 | SRR9172121 | PACBIO_SMRT |
| ng_samn11056432 | A | Salmonella enterica | PRJNA231221 | SAMN11056432 | SRR9172266 | SRR9172267 | PACBIO_SMRT |
| ng_samn11056433 | A | Salmonella enterica | PRJNA231221 | SAMN11056433 | SRR9172268 | SRR9172269 | PACBIO_SMRT |
| ng_samn62266325 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266325 | SRR41445539 | SRR41445540 | OXFORD_NANOPORE |
| ng_samn62266328 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266328 | SRR41445498 | SRR41445366 | OXFORD_NANOPORE |
| ng_samn62266330 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266330 | SRR41445538 | SRR41445436 | OXFORD_NANOPORE |
| ng_samn62266331 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266331 | SRR41445516 | SRR41445527 | OXFORD_NANOPORE |
| ng_samn62266332 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266332 | SRR41445466 | SRR41445477 | OXFORD_NANOPORE |
| ng_samn62266337 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266337 | SRR41445395 | SRR41445396 | OXFORD_NANOPORE |
| ng_samn62266338 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266338 | SRR41445393 | SRR41445394 | OXFORD_NANOPORE |
| ng_samn62266339 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266339 | SRR41445391 | SRR41445392 | OXFORD_NANOPORE |
| ng_samn62266340 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266340 | SRR41445389 | SRR41445390 | OXFORD_NANOPORE |
| ng_samn62266341 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266341 | SRR41445386 | SRR41445387 | OXFORD_NANOPORE |
| ng_samn62266343 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266343 | SRR41445382 | SRR41445383 | OXFORD_NANOPORE |
| ng_samn62266344 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266344 | SRR41445380 | SRR41445381 | OXFORD_NANOPORE |
| ng_samn62266345 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266345 | SRR41445378 | SRR41445379 | OXFORD_NANOPORE |
| ng_samn62266351 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266351 | SRR41445507 | SRR41445508 | OXFORD_NANOPORE |
| ng_samn62266352 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266352 | SRR41445505 | SRR41445506 | OXFORD_NANOPORE |
| ng_samn62266353 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266353 | SRR41445503 | SRR41445504 | OXFORD_NANOPORE |
| ng_samn62266355 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266355 | SRR41445499 | SRR41445500 | OXFORD_NANOPORE |
| ng_samn62266361 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266361 | SRR41445486 | SRR41445488 | OXFORD_NANOPORE |
| ng_samn62266363 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266363 | SRR41445482 | SRR41445483 | OXFORD_NANOPORE |
| ng_samn62266367 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266367 | SRR41445444 | SRR41445445 | OXFORD_NANOPORE |
| ng_samn62266369 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266369 | SRR41445440 | SRR41445441 | OXFORD_NANOPORE |
| ng_samn62266371 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266371 | SRR41445435 | SRR41445437 | OXFORD_NANOPORE |
| ng_samn62266373 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266373 | SRR41445431 | SRR41445432 | OXFORD_NANOPORE |
| ng_samn62266374 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266374 | SRR41445429 | SRR41445430 | OXFORD_NANOPORE |
| ng_samn62266375 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266375 | SRR41445427 | SRR41445428 | OXFORD_NANOPORE |
| ng_samn62266376 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266376 | SRR41445537 | SRR41445425 | OXFORD_NANOPORE |
| ng_samn62266377 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266377 | SRR41445535 | SRR41445536 | OXFORD_NANOPORE |
| ng_samn62266378 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266378 | SRR41445533 | SRR41445534 | OXFORD_NANOPORE |
| ng_samn62266385 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266385 | SRR41445521 | SRR41445522 | OXFORD_NANOPORE |
| ng_samn62266386 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266386 | SRR41445519 | SRR41445520 | OXFORD_NANOPORE |
| ng_samn62266387 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266387 | SRR41445517 | SRR41445518 | OXFORD_NANOPORE |
| ng_samn62266389 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266389 | SRR41445512 | SRR41445513 | OXFORD_NANOPORE |
| ng_samn62266390 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266390 | SRR41445510 | SRR41445511 | OXFORD_NANOPORE |
| ng_samn62266391 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266391 | SRR41445480 | SRR41445509 | OXFORD_NANOPORE |
| ng_samn62266393 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266393 | SRR41445476 | SRR41445478 | OXFORD_NANOPORE |
| ng_samn62266394 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266394 | SRR41445474 | SRR41445475 | OXFORD_NANOPORE |
| ng_samn62266395 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266395 | SRR41445472 | SRR41445473 | OXFORD_NANOPORE |
| ng_samn62266397 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266397 | SRR41445468 | SRR41445469 | OXFORD_NANOPORE |
| ng_samn62266403 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266403 | SRR41445457 | SRR41445458 | OXFORD_NANOPORE |
| ng_samn62266404 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266404 | SRR41445454 | SRR41445456 | OXFORD_NANOPORE |
| ng_samn62266407 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266407 | SRR41445423 | SRR41445424 | OXFORD_NANOPORE |
| ng_samn62266408 | A | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266408 | SRR41445421 | SRR41445422 | OXFORD_NANOPORE |
| ng_samn07163931 | B | Salmonella enterica subsp. enterica serovar Eastbourne | PRJNA186035 | SAMN07163931 | SRR5627237 | SRR8362619 | PACBIO_SMRT |
| ng_samn07163933 | B | Salmonella enterica subsp. enterica serovar Dublin | PRJNA186035 | SAMN07163933 | SRR5627247 | SRR8306355 | PACBIO_SMRT |
| ng_samn07163935 | B | Salmonella enterica subsp. enterica serovar Carno | PRJNA186035 | SAMN07163935 | SRR5627235 | SRR8362630 | PACBIO_SMRT |
| ng_samn07163940 | B | Salmonella enterica subsp. enterica serovar Dublin | PRJNA186035 | SAMN07163940 | SRR5627240 | SRR8362614 | PACBIO_SMRT |
| ng_samn12229536 | B | Escherichia coli | PRJNA553122 | SAMN12229536 | SRR9681908 | SRR9681892 | OXFORD_NANOPORE |
| ng_samn12229546 | B | Escherichia coli | PRJNA553122 | SAMN12229546 | SRR9681897 | SRR9681914 | OXFORD_NANOPORE |
| ng_samn26674805 | B | Salmonella enterica subsp. enterica serovar Abeokuta | PRJNA816352 | SAMN26674805 | SRR18503846 | SRR18503845 | OXFORD_NANOPORE |
| ng_samn62266329 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266329 | SRR41445447 | SRR41445487 | OXFORD_NANOPORE |
| ng_samn62266334 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266334 | SRR41445407 | SRR41445418 | OXFORD_NANOPORE |
| ng_samn62266335 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266335 | SRR41445400 | SRR41445401 | OXFORD_NANOPORE |
| ng_samn62266342 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266342 | SRR41445384 | SRR41445385 | OXFORD_NANOPORE |
| ng_samn62266347 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266347 | SRR41445373 | SRR41445374 | OXFORD_NANOPORE |
| ng_samn62266349 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266349 | SRR41445369 | SRR41445370 | OXFORD_NANOPORE |
| ng_samn62266350 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266350 | SRR41445367 | SRR41445368 | OXFORD_NANOPORE |
| ng_samn62266354 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266354 | SRR41445501 | SRR41445502 | OXFORD_NANOPORE |
| ng_samn62266358 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266358 | SRR41445492 | SRR41445493 | OXFORD_NANOPORE |
| ng_samn62266359 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266359 | SRR41445490 | SRR41445491 | OXFORD_NANOPORE |
| ng_samn62266362 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266362 | SRR41445484 | SRR41445485 | OXFORD_NANOPORE |
| ng_samn62266364 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266364 | SRR41445451 | SRR41445481 | OXFORD_NANOPORE |
| ng_samn62266366 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266366 | SRR41445446 | SRR41445448 | OXFORD_NANOPORE |
| ng_samn62266368 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266368 | SRR41445442 | SRR41445443 | OXFORD_NANOPORE |
| ng_samn62266379 | B | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266379 | SRR41445531 | SRR41445532 | OXFORD_NANOPORE |
| ng_samea117851165 | C | Escherichia coli | PRJEB86992 | SAMEA117851165 | simulated | ERR17374864 | OXFORD_NANOPORE |
| ng_samea117851166 | C | Escherichia coli | PRJEB86992 | SAMEA117851166 | simulated | ERR17374876 | OXFORD_NANOPORE |
| ng_samea117851167 | C | Escherichia coli | PRJEB86992 | SAMEA117851167 | simulated | ERR17374863 | OXFORD_NANOPORE |
| ng_samea117851168 | C | Escherichia coli | PRJEB86992 | SAMEA117851168 | simulated | ERR17374868 | OXFORD_NANOPORE |
| ng_samea117851169 | C | Escherichia coli | PRJEB86992 | SAMEA117851169 | simulated | ERR17374929 | OXFORD_NANOPORE |
| ng_samea117851170 | C | Escherichia coli | PRJEB86992 | SAMEA117851170 | simulated | ERR17374928 | OXFORD_NANOPORE |
| ng_samea117851171 | C | Escherichia coli | PRJEB86992 | SAMEA117851171 | simulated | ERR17374878 | OXFORD_NANOPORE |
| ng_samea117851172 | C | Escherichia coli | PRJEB86992 | SAMEA117851172 | simulated | ERR17374913 | OXFORD_NANOPORE |
| ng_samea117851173 | C | Escherichia coli | PRJEB86992 | SAMEA117851173 | simulated | ERR17374906 | OXFORD_NANOPORE |
| ng_samea117851174 | C | Escherichia coli | PRJEB86992 | SAMEA117851174 | simulated | ERR17374933 | OXFORD_NANOPORE |
| ng_samea117851175 | C | Escherichia coli | PRJEB86992 | SAMEA117851175 | simulated | ERR17374936 | OXFORD_NANOPORE |
| ng_samea117851176 | C | Escherichia coli | PRJEB86992 | SAMEA117851176 | simulated | ERR17374872 | OXFORD_NANOPORE |
| ng_samea117851177 | C | Escherichia coli | PRJEB86992 | SAMEA117851177 | simulated | ERR17374930 | OXFORD_NANOPORE |
| ng_samea117851178 | C | Escherichia coli | PRJEB86992 | SAMEA117851178 | simulated | ERR17374926 | OXFORD_NANOPORE |
| ng_samea117851179 | C | Escherichia coli | PRJEB86992 | SAMEA117851179 | simulated | ERR17374884 | OXFORD_NANOPORE |
| ng_samea117851180 | C | Escherichia coli | PRJEB86992 | SAMEA117851180 | simulated | ERR17374870 | OXFORD_NANOPORE |
| ng_samea117851181 | C | Escherichia coli | PRJEB86992 | SAMEA117851181 | simulated | ERR17374880 | OXFORD_NANOPORE |
| ng_samea117851182 | C | Escherichia coli | PRJEB86992 | SAMEA117851182 | simulated | ERR17374871 | OXFORD_NANOPORE |
| ng_samea117851183 | C | Escherichia coli | PRJEB86992 | SAMEA117851183 | simulated | ERR17374919 | OXFORD_NANOPORE |
| ng_samea117851184 | C | Escherichia coli | PRJEB86992 | SAMEA117851184 | simulated | ERR17374869 | OXFORD_NANOPORE |
| ng_samea117851185 | C | Escherichia coli | PRJEB86992 | SAMEA117851185 | simulated | ERR17374882 | OXFORD_NANOPORE |
| ng_samea117851186 | C | Escherichia coli | PRJEB86992 | SAMEA117851186 | simulated | ERR17374867 | OXFORD_NANOPORE |
| ng_samea117851187 | C | Escherichia coli | PRJEB86992 | SAMEA117851187 | simulated | ERR17374865 | OXFORD_NANOPORE |
| ng_samea117851189 | C | Escherichia coli | PRJEB86992 | SAMEA117851189 | simulated | ERR17374875 | OXFORD_NANOPORE |
| ng_samea117851190 | C | Escherichia coli | PRJEB86992 | SAMEA117851190 | simulated | ERR17374898 | OXFORD_NANOPORE |
| ng_samea117851191 | C | Escherichia coli | PRJEB86992 | SAMEA117851191 | simulated | ERR17374904 | OXFORD_NANOPORE |
| ng_samea117851192 | C | Escherichia coli | PRJEB86992 | SAMEA117851192 | simulated | ERR17374901 | OXFORD_NANOPORE |
| ng_samea117851194 | C | Escherichia coli | PRJEB86992 | SAMEA117851194 | simulated | ERR17374883 | OXFORD_NANOPORE |
| ng_samea117851195 | C | Escherichia coli | PRJEB86992 | SAMEA117851195 | simulated | ERR17374911 | OXFORD_NANOPORE |
| ng_samea117851196 | C | Escherichia coli | PRJEB86992 | SAMEA117851196 | simulated | ERR17374881 | OXFORD_NANOPORE |
| ng_samea117851197 | C | Escherichia coli | PRJEB86992 | SAMEA117851197 | simulated | ERR17374886 | OXFORD_NANOPORE |
| ng_samea117851198 | C | Klebsiella pneumoniae | PRJEB86992 | SAMEA117851198 | simulated | ERR17374877 | OXFORD_NANOPORE |
| ng_samea117851199 | C | Escherichia coli | PRJEB86992 | SAMEA117851199 | simulated | ERR17374927 | OXFORD_NANOPORE |
| ng_samea117851200 | C | Escherichia coli | PRJEB86992 | SAMEA117851200 | simulated | ERR17374923 | OXFORD_NANOPORE |
| ng_samea117851201 | C | Escherichia coli | PRJEB86992 | SAMEA117851201 | simulated | ERR17374907 | OXFORD_NANOPORE |
| ng_samea117851202 | C | Escherichia coli | PRJEB86992 | SAMEA117851202 | simulated | ERR17374885 | OXFORD_NANOPORE |
| ng_samea117851204 | C | Escherichia coli | PRJEB86992 | SAMEA117851204 | simulated | ERR17374892 | OXFORD_NANOPORE |
| ng_samea117851205 | C | Escherichia coli | PRJEB86992 | SAMEA117851205 | simulated | ERR17374866 | OXFORD_NANOPORE |
| ng_samea117851206 | C | Escherichia coli | PRJEB86992 | SAMEA117851206 | simulated | ERR17374897 | OXFORD_NANOPORE |
| ng_samea117851207 | C | Escherichia coli | PRJEB86992 | SAMEA117851207 | simulated | ERR17374934 | OXFORD_NANOPORE |
| ng_samea117851209 | C | Escherichia coli | PRJEB86992 | SAMEA117851209 | simulated | ERR17374891 | OXFORD_NANOPORE |
| ng_samea117851210 | C | Escherichia coli | PRJEB86992 | SAMEA117851210 | simulated | ERR17374893 | OXFORD_NANOPORE |
| ng_samea117851211 | C | Escherichia coli | PRJEB86992 | SAMEA117851211 | simulated | ERR17374905 | OXFORD_NANOPORE |
| ng_samea117851213 | C | Escherichia coli | PRJEB86992 | SAMEA117851213 | simulated | ERR17374896 | OXFORD_NANOPORE |
| ng_samea117851214 | C | Escherichia coli | PRJEB86992 | SAMEA117851214 | simulated | ERR17374873 | OXFORD_NANOPORE |
| ng_samea117851216 | C | Escherichia coli | PRJEB86992 | SAMEA117851216 | simulated | ERR17374935 | OXFORD_NANOPORE |
| ng_samea117851217 | C | Escherichia coli | PRJEB86992 | SAMEA117851217 | simulated | ERR17374874 | OXFORD_NANOPORE |
| ng_samea12292527 | C | Escherichia coli | PRJEB47698 | SAMEA12292527 | simulated | ERR8007807 | OXFORD_NANOPORE |
| ng_samea12292528 | C | Escherichia coli | PRJEB47698 | SAMEA12292528 | simulated | ERR8007808 | OXFORD_NANOPORE |
| ng_samea12292529 | C | Escherichia coli | PRJEB47698 | SAMEA12292529 | simulated | ERR8007809 | OXFORD_NANOPORE |
| ng_samea12292530 | C | Escherichia coli | PRJEB47698 | SAMEA12292530 | simulated | ERR8007810 | OXFORD_NANOPORE |
| ng_samea12292531 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292531 | simulated | ERR8007845 | OXFORD_NANOPORE |
| ng_samea12292532 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292532 | simulated | ERR8007846 | OXFORD_NANOPORE |
| ng_samea12292533 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292533 | simulated | ERR8007847 | OXFORD_NANOPORE |
| ng_samea12292534 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292534 | simulated | ERR8007848 | OXFORD_NANOPORE |
| ng_samea12292535 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292535 | simulated | ERR8007849 | OXFORD_NANOPORE |
| ng_samea12292536 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292536 | simulated | ERR8007850 | OXFORD_NANOPORE |
| ng_samea12292537 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292537 | simulated | ERR8007851 | OXFORD_NANOPORE |
| ng_samea12292538 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292538 | simulated | ERR8007852 | OXFORD_NANOPORE |
| ng_samea12292539 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292539 | simulated | ERR8007853 | OXFORD_NANOPORE |
| ng_samea12292540 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292540 | simulated | ERR8007854 | OXFORD_NANOPORE |
| ng_samea12292541 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292541 | simulated | ERR8007855 | OXFORD_NANOPORE |
| ng_samea12292542 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292542 | simulated | ERR8007856 | OXFORD_NANOPORE |
| ng_samea12292543 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292543 | simulated | ERR8007857 | OXFORD_NANOPORE |
| ng_samea12292544 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292544 | simulated | ERR8007858 | OXFORD_NANOPORE |
| ng_samea12292545 | C | Klebsiella pneumoniae | PRJEB47698 | SAMEA12292545 | simulated | ERR8007859 | OXFORD_NANOPORE |
| ng_samn35756657 | C | Escherichia coli | PRJNA838568 | SAMN35756657 | simulated | SRR24962226 | OXFORD_NANOPORE |
| ng_samn35756658 | C | Escherichia coli | PRJNA838568 | SAMN35756658 | simulated | SRR24962225 | OXFORD_NANOPORE |
| ng_samn35756659 | C | Klebsiella pneumoniae | PRJNA838568 | SAMN35756659 | simulated | SRR24962224 | OXFORD_NANOPORE |
| ng_samn50428075 | C | Escherichia coli | PRJNA1300812 | SAMN50428075 | simulated | SRR34854882 | OXFORD_NANOPORE |
| ng_samn50428076 | C | Escherichia coli | PRJNA1300812 | SAMN50428076 | simulated | SRR34854881 | OXFORD_NANOPORE |
| ng_samn50428077 | C | Escherichia coli | PRJNA1300812 | SAMN50428077 | simulated | SRR34854870 | OXFORD_NANOPORE |
| ng_samn50428078 | C | Escherichia coli | PRJNA1300812 | SAMN50428078 | simulated | SRR34854859 | OXFORD_NANOPORE |
| ng_samn50428079 | C | Escherichia coli | PRJNA1300812 | SAMN50428079 | simulated | SRR34854857 | OXFORD_NANOPORE |
| ng_samn50428080 | C | Escherichia coli | PRJNA1300812 | SAMN50428080 | simulated | SRR34854856 | OXFORD_NANOPORE |
| ng_samn50428081 | C | Escherichia coli | PRJNA1300812 | SAMN50428081 | simulated | SRR34854855 | OXFORD_NANOPORE |
| ng_samn50428082 | C | Escherichia coli | PRJNA1300812 | SAMN50428082 | simulated | SRR34854854 | OXFORD_NANOPORE |
| ng_samn50428083 | C | Escherichia coli | PRJNA1300812 | SAMN50428083 | simulated | SRR34854853 | OXFORD_NANOPORE |
| ng_samn50428084 | C | Escherichia coli | PRJNA1300812 | SAMN50428084 | simulated | SRR34854852 | OXFORD_NANOPORE |
| ng_samn50428085 | C | Escherichia coli | PRJNA1300812 | SAMN50428085 | simulated | SRR34854880 | OXFORD_NANOPORE |
| ng_samn50428086 | C | Escherichia coli | PRJNA1300812 | SAMN50428086 | simulated | SRR34854879 | OXFORD_NANOPORE |
| ng_samn50428087 | C | Escherichia coli | PRJNA1300812 | SAMN50428087 | simulated | SRR34854878 | OXFORD_NANOPORE |
| ng_samn50428088 | C | Escherichia coli | PRJNA1300812 | SAMN50428088 | simulated | SRR34854877 | OXFORD_NANOPORE |
| ng_samn62266326 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266326 | simulated | SRR41445399 | OXFORD_NANOPORE |
| ng_samn62266360 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266360 | simulated | SRR41445489 | OXFORD_NANOPORE |
| ng_samn62266392 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266392 | simulated | SRR41445479 | OXFORD_NANOPORE |
| ng_samn62266398 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266398 | simulated | SRR41445467 | OXFORD_NANOPORE |
| ng_samn62266409 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266409 | simulated | SRR41445420 | OXFORD_NANOPORE |
| ng_samn62266410 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266410 | simulated | SRR41445419 | OXFORD_NANOPORE |
| ng_samn62266411 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266411 | simulated | SRR41445417 | OXFORD_NANOPORE |
| ng_samn62266413 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266413 | simulated | SRR41445415 | OXFORD_NANOPORE |
| ng_samn62266414 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266414 | simulated | SRR41445414 | OXFORD_NANOPORE |
| ng_samn62266415 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266415 | simulated | SRR41445413 | OXFORD_NANOPORE |
| ng_samn62266416 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266416 | simulated | SRR41445412 | OXFORD_NANOPORE |
| ng_samn62266418 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266418 | simulated | SRR41445410 | OXFORD_NANOPORE |
| ng_samn62266419 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266419 | simulated | SRR41445409 | OXFORD_NANOPORE |
| ng_samn62266422 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266422 | simulated | SRR41445405 | OXFORD_NANOPORE |
| ng_samn62266423 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266423 | simulated | SRR41445404 | OXFORD_NANOPORE |
| ng_samn62266425 | C | Klebsiella pneumoniae | PRJNA1509477 | SAMN62266425 | simulated | SRR41445402 | OXFORD_NANOPORE |
| ng_samn62268519 | C | Escherichia coli | PRJNA1509541 | SAMN62268519 | simulated | SRR41432013 | OXFORD_NANOPORE |
| ng_samn62268520 | C | Escherichia coli | PRJNA1509541 | SAMN62268520 | simulated | SRR41432012 | OXFORD_NANOPORE |
| ng_samn62268521 | C | Escherichia coli | PRJNA1509541 | SAMN62268521 | simulated | SRR41432001 | OXFORD_NANOPORE |
| ng_samn62268522 | C | Escherichia coli | PRJNA1509541 | SAMN62268522 | simulated | SRR41431990 | OXFORD_NANOPORE |
| ng_samn62268524 | C | Escherichia coli | PRJNA1509541 | SAMN62268524 | simulated | SRR41431984 | OXFORD_NANOPORE |
| ng_samn62268525 | C | Escherichia coli | PRJNA1509541 | SAMN62268525 | simulated | SRR41431983 | OXFORD_NANOPORE |
| ng_samn62268526 | C | Escherichia coli | PRJNA1509541 | SAMN62268526 | simulated | SRR41431982 | OXFORD_NANOPORE |
| ng_samn62268530 | C | Escherichia coli | PRJNA1509541 | SAMN62268530 | simulated | SRR41432010 | OXFORD_NANOPORE |
| ng_samn62268531 | C | Escherichia coli | PRJNA1509541 | SAMN62268531 | simulated | SRR41432009 | OXFORD_NANOPORE |
| ng_samn62268532 | C | Escherichia coli | PRJNA1509541 | SAMN62268532 | simulated | SRR41432008 | OXFORD_NANOPORE |
| ng_samn62268533 | C | Escherichia coli | PRJNA1509541 | SAMN62268533 | simulated | SRR41432007 | OXFORD_NANOPORE |
| ng_samn62268534 | C | Escherichia coli | PRJNA1509541 | SAMN62268534 | simulated | SRR41432006 | OXFORD_NANOPORE |
| ng_samn62268535 | C | Escherichia coli | PRJNA1509541 | SAMN62268535 | simulated | SRR41432005 | OXFORD_NANOPORE |
| ng_samn62268537 | C | Escherichia coli | PRJNA1509541 | SAMN62268537 | simulated | SRR41432003 | OXFORD_NANOPORE |
| ng_samn62268538 | C | Escherichia coli | PRJNA1509541 | SAMN62268538 | simulated | SRR41432002 | OXFORD_NANOPORE |
| ng_samn62268539 | C | Escherichia coli | PRJNA1509541 | SAMN62268539 | simulated | SRR41432000 | OXFORD_NANOPORE |
| ng_samn62268540 | C | Escherichia coli | PRJNA1509541 | SAMN62268540 | simulated | SRR41431999 | OXFORD_NANOPORE |
| ng_samn62268545 | C | Escherichia coli | PRJNA1509541 | SAMN62268545 | simulated | SRR41431994 | OXFORD_NANOPORE |
| ng_samn62268546 | C | Escherichia coli | PRJNA1509541 | SAMN62268546 | simulated | SRR41431993 | OXFORD_NANOPORE |
| ng_samn62268547 | C | Escherichia coli | PRJNA1509541 | SAMN62268547 | simulated | SRR41431992 | OXFORD_NANOPORE |
| ng_samn62268549 | C | Escherichia coli | PRJNA1509541 | SAMN62268549 | simulated | SRR41431989 | OXFORD_NANOPORE |
| ng_samn62268550 | C | Escherichia coli | PRJNA1509541 | SAMN62268550 | simulated | SRR41431988 | OXFORD_NANOPORE |
| ng_samn62268551 | C | Escherichia coli | PRJNA1509541 | SAMN62268551 | simulated | SRR41431987 | OXFORD_NANOPORE |

## Citing and reuse

- Cite each BioProject and its publication where one exists (not all have a linked paper; none was assumed). Reads remain the property of the submitting groups and are used here under the INSDC open-access policy for analysis; if a result is published, the submitting groups should be told and credited, and data-use statements on individual BioProjects checked first.
- ENA: Burgin J et al. The European Nucleotide Archive in 2022. Nucleic Acids Res 2023. NCBI SRA and BioSample: Sayers EW et al. Database resources of the National Center for Biotechnology Information. Nucleic Acids Res (current edition). (Check the edition and year when citing.)
- Tools: Flye (Kolmogorov et al. 2019, Nat Biotechnol), InSilicoSeq (Gourlé et al. 2019, Bioinformatics), PlasBench 0.6.3 (registered OSF study, ID to be added).
