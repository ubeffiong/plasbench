# Insertion sequences in PlasBench: plan

How to run what exists: [INSERTION_SEQUENCES.md](INSERTION_SEQUENCES.md).

Status, 28 December 2026. Nothing here changes a score or rank.

| Phase | State |
|---|---|
| 0 Repair | Done (`python/is_loci.py`). Its resolver rules were checked on real ISEScan and ISFinder output from four isolates (last section); the overlap rule is decided: 0.80 reciprocal, or 0.50 when both calls name the same non-generic family (125 loci became 118 on those isolates). |
| 1 Census | Code done (`is-census`, criterion in `config/is_census_criterion.tsv`). Finished on the 151 not-registered isolates (148 measured, decision **go**; [result](#census-of-the-151-not-registered-isolates-17-december-2026)); its small result files are in `cohorts/census/`. Nothing from later phases should be claimed for the registered cohort. |
| 2 Describe the truth | Done: tables and report section when a run had IS calling on, and a summary on the "About this cohort" card. |
| 3 What tools keep | Done (`is-truth` catalogue, `is-retention`), tested on constructed cases and the demo. Hand check of real outcomes: done on two real runs (*E. coli* 30 of 30, with rules adjusted after seeing it; *Klebsiella* 25 of 30 with the rules unchanged; [results](MGE_HANDCHECK.md)); no person has filled in `person_agree` yet. |
| 4 Detection and discovery | **Removed 28 December 2026: outside the scope narrowed on 16 December.** Was: simulated truth, scoring and report for ISEScan, ISFinder BLAST and MobileElementFinder (`is-detection`), including assemblies of simulated reads (`assemble`, `lift`) and ISEScan family hold-out (`holdout-isescan`). One small real run (a pipeline check, not a performance figure; on a small simulation, removing IS6 and IS91 removed exactly their 7 calls and recall fell from 0.69 to 0.23). A real-sequence set of 7 loci on 4 plasmids (`curate-is-real`, `docs/curated/is-real-v0/`) was curated by an AI assistant applying fixed rules, not by a person, so a person should check a sample. ISMapper (finds sites from reads, not loci on an assembly) and OASIS (no licence) are not used. |
| 5 Mobile element context | Done: description of the references (`mobile-context`, candidate composite transposons from IS pairs) and what tools keep (`is-context`, curated elements). Stage 2 can now write `truth_mobile_elements.tsv` from IntegronFinder (integrons, cassettes), MobileElementFinder (composite and unit transposons) and MacSyFinder with CONJScan (ICE and IME modules on the chromosome), each opt-in and a caller's prediction, not curated truth (`import-mefinder`, `import-integronfinder`, `import-conjscan` convert existing output). On one real reference (the Klebsiella trial isolate, 17 Dec 2026) `annotate_reference.py` ran all three and wrote 32 rows to `truth_mobile_elements.tsv` (7 integron and cassette rows, 25 transposon rows, no ICE or IME on the chromosome); `is-context` reads that table without error. That is a wiring check on one isolate, not a performance figure; `is-curate` (criteria in `docs/MOBILE_ELEMENT_CURATION.md`) made 14 composite transposons for 5 census genomes, curated by an AI assistant and awaiting a person's review. The catalogue records a caller's elements as `caller_prediction`, moderate confidence at most. |
| 6 Screening and database support | **Removed 28 December 2026: outside the scope narrowed on 16 December.** Was: `is-screen`, `is-db`. |

The findings in section 3 come from reading the code; none has been reproduced in a run.

## 1. Purpose and scope

PlasBench benchmarks plasmid reconstruction tools. Insertion sequences (IS) belong in it as a property of the truth plasmids that may explain why a
tool fails, and as something a reconstruction can keep or break. The questions:

1. Do tools recover the IS copies of a plasmid, in place?
2. Do resistance genes stay joined to their neighbouring IS?
3. Do tools do worse on IS-rich plasmids, or on particular IS families?

A [freeze exception](FEATURE_FREEZE.md) of 16 December 2026 opens all of the following. The phases are ordered by how good the available truth is.

| Track | Phases | Truth it rests on |
|---|---|---|
| Repair existing IS results | 0 | Constructed test cases |
| What reconstruction tools keep | 1 to 3 | Annotated loci on complete references |
| IS detection and discovery | 4 | Simulated sequences with known IS positions |
| Mobile element context | 5 | Curated or simulated, per element type |
| IS screening of any collection | 6 | None needed: it describes, it does not score |

Two limits remain, and the freeze is not their source: IS results do not enter `scores.tsv` or the registered ranking, and ISfinder sequences are not shipped.

## 2. What exists

| Part | Where |
|---|---|
| ISEScan calls (family labels), opt-in; ISfinder BLAST (element names), optional | `python/annotate_reference.py` |
| Strata: IS load (none, 1-4, 5+), resistance gene within 1 kb of an IS, share on the chromosome | `python/stratify_recovery.py` |
| Full-length, truncated, missed per feature kind, and gene order (NGOC) | `python/feature_preservation.py` |
| `repeat_rich` scenario tag (IS density) | `python/scenario_tags.py` |
| Lower and upper bounds for sequence the alignment filters leave out | `python/repeat_resolution.py` |

## 3. Problems in what exists

| # | Problem | Effect | When |
|---|---|---|---|
| P1 | `05_score.sh` scores `truth_proteins.tsv` instead of `truth_features.tsv` whenever the protein table exists | With protein annotation on (`RUN_PROTEIN_ANNOTATION=1`), no IS recovery rows are produced | Opt-in protein annotation |
| P2 | Duplicate calls are removed only when coordinates and label match exactly; ISEScan gives a family, ISfinder a name | One element counted twice | Both callers on |
| P3 | Every ISfinder hit passing the thresholds is kept, so closely related entries can each report the same locus | One element counted several times | ISfinder on, alone or not |
| P4 | A feature is "full length" if its bases are covered, even by different predicted records | A broken IS can read as recovered | Always |
| P5 | A short contig holding only an IS maps to several places and fails the mapping-quality filter | "Missed" mixes "not assembled" with "cannot be placed" | Repeated IS |

P2 and P3 inflate the IS load bands, the `arg_near_is` context, the `repeat_rich` tag and IS recovery counts. The strata feed the recommendation tables, so a
recommended tool for a stratum could differ.

## 4. Order of work

Phase 0 comes first, because every later result depends on the IS calls. Phase 1 decides whether the current cohorts can support phases 2 and 3; it does not block
phases 4 to 6, which bring their own data. All new results are exploratory unless they are written into the protocol before registration.

## 5. Phase 0: repair

| Item | Work | Test that fails without the fix |
|---|---|---|
| P1 | Score IS features from `truth_features.tsv` alongside the protein table. Do not merge replicon or AMR rows from both (they would count twice). Keep NGOC on one table so its value does not change | A sample with both tables yields an `insertion_sequence` row |
| P2, P3 | One resolver for IS calls, applied when the annotation is written | Two callers on one element give one; two related ISfinder hits give one |
| P4, P5 | Documentation only: state both limits in `docs/METHODS.md` and the FAQ | None |

**Resolver rules (to confirm on real output before coding):**

* Same sequence and reciprocal overlap of at least 80%: one locus. Decided 16 Dec 2026 on real output: also one locus from 50% when both calls name the same non-generic family (see the real-output section).
* Within ISfinder, keep the best hit (identity x subject coverage, ties by name).
* Across callers, keep one record holding the family (ISEScan) and the element name (ISfinder), with both sources.
* Do not merge nested or adjacent copies: tandem and nested IS are real.

**Also check:**

* The two callers use the same coordinate convention (the ISfinder path subtracts 1 from the start; confirm the ISEScan path).
* The annotation cache key changes with the resolver, so old `truth_features.tsv` files are not reused.
* The explorer, maps and presence figure read the new record correctly.

**Release notes:** `CHANGELOG.md` and `docs/SCORING_CHANGES.md`: `scores.tsv` and ranks unchanged; IS strata, recommendations and IS recovery rows can change for
runs that had IS calling on. Re-run stage 2 and stage 6.

## 6. Phase 1: census (decides whether to go further)

Run IS calling (plasmid scope) on the references of the current cohorts, after phase 0. Record:

* IS copies and families per plasmid, and copies of the same element within a plasmid and shared with the chromosome;
* resistance genes within 1 kb of an IS;
* how many plasmids, isolates and independent studies fall in each group;
* agreement between ISEScan and ISfinder, and a hand check of a sample of loci;
* measured run time per isolate (the existing figure of about 3 minutes is from the settings table, not a full run).

**Go criterion, fixed before looking at tool results:** continue only if enough independent studies have IS-bearing plasmids and resistance genes near an IS for
a study-clustered interval, using the same underpowered rule as the other strata. If not, publish the census as a cohort limitation and stop, or add IS-rich
isolates to the cohort on grounds that do not depend on how tools perform.

## 7. Phase 2: describe the truth

A per-plasmid table, `benchmark.is_content.tsv`: copies, families, family richness, repeated copies of one element, copies shared with the chromosome, resistance
genes near an IS, caller and database version. A summary goes on the "About this cohort" card.

* "Not searched" and "caller failed" are blank, never zero.
* Family names need one vocabulary. ISEScan reports families only, so IS26 can be separated from the rest of its family (IS6) only with ISfinder. Check what the
  ISfinder FASTA headers hold before relying on them.
* Shannon and Simpson indices are reported for the cohort and per species. Per plasmid they are shown only above a minimum copy number fixed in advance, because
  small counts make them unstable.
* Diversity is computed on complete references. A fragmented prediction is never read as lower diversity.

## 8. Phase 3: measure what tools keep

**3a. IS recovery in place.** Per truth IS copy and tool, exactly one outcome:

| Outcome | Meaning |
|---|---|
| joined | One predicted record covers the IS and a minimum length of unique flank on both sides |
| one side joined | Flank on one side only |
| unjoined | IS bases covered, no flank in the same record |
| truncated | IS partly covered |
| unplaceable | A predicted sequence matches, but cannot be assigned to one location |
| missed | No predicted sequence matches |

"Unplaceable" reuses the all-placements alignment of `repeat_resolution.py`; one predicted base is credited once.

**3b. Resistance gene and IS linkage.** For each gene within 1 kb of an IS: linked in one record with the truth's order and orientation; both recovered in the
same bin but not joined; recovered in different bins; one or both unrecovered; unplaceable. Sharing a bin is reported separately and is not linkage.

**3c. By family.** 3a split by family (IS26 separately where ISfinder is available), and the existing strata by family presence.

**3d. Boundaries.** For each truth IS copy that a predicted record covers at all: the number of truth bases missing at its 5' and 3' ends, in the element's own
orientation, and whether both ends are within a tolerance fixed before tool results are seen. A missing end is measured from the alignment to the truth, never
from calling IS on the prediction, so a caller's error on a fragment is not scored against the tool. An end that several placements explain equally is "unplaceable".

**3e. Placement.** For each truth IS copy a tool recovered, where its record was put: in the bin matched to the copy's own plasmid, in a bin matched to another
plasmid, in a predicted plasmid that matches no truth plasmid, or in no plasmid bin. For an element with copies on both chromosome and plasmid, only copies the
alignment places uniquely count, and a chromosomal copy reported as plasmid is counted separately. Tools that emit no bins are given plasmid or not-plasmid only.

Composite transposon preservation stays in phase 5, which needs curated truth.

Statistics: the existing study-clustered intervals and paired tests, with the underpowered flag. No new composite, no ranking.

**Tests** use small constructed cases with known answers: a fully joined IS; a contig break at each boundary; a collapsed repeat; two copies of one element; a
reverse-complemented record; a circular plasmid with an IS across the origin; a caller that did not run.

**Validation on real data:** hand-check a sample of outcomes against the alignments, and repeat at other flank lengths and overlap thresholds to show the
conclusions do not depend on them.

## 9. Phase 4: IS detection and discovery

A separate track with its own report. It never mixes with reconstruction results.

**Truth.** Real references cannot serve, because their annotation comes from the callers. Build it instead:

* take plasmid backbones with no IS call from any caller, and insert known elements at recorded positions, orientations and copy numbers;
* vary divergence from the source element, partial copies, nested and tandem copies, and IS at contig ends;
* add backbones with nothing inserted, to measure false positives;
* reuse `python/simulate_reads.py` to assemble the results from reads, so detection is tested on fragmented assemblies as well as complete ones.

**Callers.** ISEScan and ISfinder BLAST first, then add-ons under `tools.d/available/`. Candidates to assess: MobileElementFinder, OASIS, digIS, ISMapper (from
reads). Confirm for each its source, licence, maintenance and input type before adding it.

**Metrics.** Precision, recall and F1 by locus; family and element assignment; boundary error in bases; partial versus full length; copy number; run time.

**Discovery of new elements.** Hold out whole families or element groups from the reference database, then measure whether a caller still finds them. A candidate
"new IS" in real data is reported as a candidate, with its inverted repeats and transposase, never as confirmed.

**Limit.** Simulated insertions are easier than nature. State this with every result, and add a small hand-curated set of real plasmids as a check.

## 10. Phase 5: mobile element context

| Item | Measure | Truth needed |
|---|---|---|
| Composite transposons (two IS flanking cargo) | Kept whole, broken or lost | Annotated references plus hand curation |
| Unit transposons, integrons, gene cassettes | Recovery and cassette order | A named database or caller per type (wired: MobileElementFinder and IntegronFinder, opt-in, predictions not curated) |
| ICEs and IMEs | Recovery | Curated; mostly chromosomal, so outside the plasmid scores (wired: MacSyFinder with CONJScan, opt-in, module spans on chromosomes) |
| Genes beside each IS | Neighbours and orientation kept | `truth_proteins.tsv` or the feature table |
| IS by replicon, incompatibility group and mobility | Cross-tables, description only | Existing annotation |
| IS shared between plasmid and chromosome | Copies and similarity | Needs `ISESCAN_SCOPE=all` |

Imported annotations go through `python/import_mobilome_evidence.py` where its format fits.

## 11. Phase 6: screening mode and database support

* **Screening:** a command that takes any set of plasmid FASTA files and reports IS copies, families, diversity, resistance gene neighbours and sharing between
  plasmids. It needs no truth, scores no tool and writes its own report. Fragmented input is flagged.
* **Database:** a helper that records the version and checksum of a user-downloaded ISfinder file, and accepts further user FASTA files. No sequences ship with
  PlasBench. A PlasBench-curated database is possible only from openly licensed sources, and would need its own curation and release process.

## 12. Wiring for any new table

`config/table_contracts.tsv`, `python/report_surfaces.py`, `config/report_inputs.tsv`, the report section and its help text, `docs/METHODS.md`,
`docs/CAPABILITIES.md`, `docs/COMMANDS.md`, the changelog and the assistant's knowledge file.

## 13. Risks

| Risk | Handling |
|---|---|
| Truth IS calls are wrong or incomplete | Name callers and versions beside every result; report caller agreement; describe results as "annotated IS loci" |
| Too few IS-rich plasmids | The phase 1 gate |
| Long-read truth has errors in repeat arrays | Use the existing truth provenance and depth-anomaly flags |
| Reconstruction and detection results confused | Separate tracks and reports; reconstruction results say callers are not being scored there |
| Scope dilutes the core benchmark | Phase order, the exploratory label, and no IS input to ranks |
| Seven phases for a small project | Each phase is releasable on its own; stop after any of them |

## 14. Decisions for the owner

1. Whether any IS result becomes a registered secondary endpoint (only possible before registration).
2. How far to go after phase 3: detection (4), context (5) and screening (6) are independent of each other.
3. Whether a PlasBench-curated IS database is worth its upkeep.

## Real-output check of the resolver (16 December 2026)

ISEScan (plasmid scope) and BLAST against the public ISFinder sequence file (5,970 records, SHA-256 `47607f9e398d200f1954b18b9d91d6f5a612331ee137cb10d63897688f9d5507`, kept outside the repository) were run on the four trial isolates. It is a pipeline check on four isolates, not a measurement of the callers.

* **Cross-caller merging works on real output.** 63 loci carried both callers (for example IS26 with family IS6), and ISFinder's 80 to 442 raw hits per isolate reduced to 19 to 106 loci.
* **Two bugs found and fixed:** the whole ISFinder header (`IS200C_IS200/IS605_IS200`, form `NAME_FAMILY_GROUP`) was stored as the element name, and the blastn version was recorded as `USAGE`.
* **The 0.8 reciprocal-overlap rule is conservative.** Of 39 loci reported by ISEScan alone, 14 partly overlap an ISFinder-only locus (reciprocal overlap 0.17 to 0.77; five at 0.7 or more). Several ISEScan calls are 3 to 4.4 kb long where the element is about 1 kb (an IS1 of 4,400 bp), so a looser same-locus rule would also merge ISEScan calls that span an element plus its neighbours. The rule was left at 0.8: a different one is a decision for the owner, and it changes IS counts, so it should be taken before the census results are read. Until then a locus found by both callers with a ragged boundary is counted twice.
* **Coordinate convention confirmed (16 Dec 2026, same four isolates).** For all 102 ISEScan loci, the reference sequence at the stored coordinates (1-based inclusive in, 0-based half-open stored) equals ISEScan's own extracted element, forward or reverse complement; 92 begin with the terminal inverted repeat ISEScan reports (the rest are on the other strand). Of 63 loci matched at 0.8 or more between ISEScan and ISFinder BLAST, the start differs by 0 bases in 48 and by 3 or fewer in 55; the end by 0 in 48. The two callers therefore use the same convention. The larger offsets (up to a few hundred bases) are the ragged-boundary cases discussed above.
* **Hand check of boundaries:** done by the alignments above and by recomputation, not by a person's reading of each locus; the 30-locus hand-check sample of the census (`<prefix>.handcheck.tsv`) is still to be filled in.

**Decision on the overlap rule (16 December 2026).** On the raw calls of the four isolates, the strict 0.8 rule gave 125 loci and the family-aware rule 118: seven loci that two callers reported with ragged boundaries (overlap 0.55 to 0.77, same family) are now one. Calls that name different or generic families, and an ISEScan call far longer than the element it spans (overlap below 0.5), stay separate. The census criterion `config/is_census_criterion.tsv` is unchanged and was fixed before any result was read; the census re-resolves loci when it reads them, so it uses this rule.

**Hand check of the three element callers on the Klebsiella trial isolate (17 December 2026).** The 32 rows of `truth_mobile_elements.tsv` (7 IntegronFinder, 25 MobileElementFinder, 0 CONJScan) were compared with the reference sequence by recomputation, one row at a time; a person did not read each one.

* **Coordinates.** All 25 MobileElementFinder rows are one base wider on the left than the length in their own name (`cn_4424_IS26` is 4,425 bp wide). The base before the terminal repeat is extra on the left; on the right the repeat ends exactly at the stored end. `import-mefinder` converts the caller's 1-based start correctly, so the extra base comes from the caller. It is far below what the 80 % overlap rule can see and is left as written.
* **Repeated rows.** MobileElementFinder listed two structures twice (`cn_5566_IS26` on pKPC2 and `cn_13890_IS26` on p1: same name, same interval). The reader would have counted each as two elements. `import-mefinder` now keeps one and `is-context` counts a repeated row once (tests added). Two different names on one interval (`cn_36299_ISKpn14`, `cn_36299_ISSen9`) are kept: they are different calls.
* **Terminal repeats.** Of the 23 distinct structures, 14 have both ends carrying matching inverted terminal repeats (14 to 16 of 16 bases within 2 bp of the boundary), including 10 of the 11 IS26 structures. Nine do not (6 to 13 of 16): `cn_1789_ISKpn26`, `cn_29093_ISKpn1`, `cn_50581_ISEcl1`, `cn_49948_ISSen9`, `cn_36299_ISKpn14` and `cn_36299_ISSen9`, `cn_2596_IS26` (left end is not an IS26 end), `cn_5267_ISKpn14` and `cn_10662_ISKpn14`. They stay `caller_prediction`, moderate at most.
* **Size.** Six intervals span 23 to 51 kb (`cn_29093_ISKpn1`, `cn_23350_IS26`, `cn_50996_IS26`, `cn_50581_ISEcl1`, `cn_49948_ISSen9`, `cn_36299_*`), far beyond the 10 kb the curation criteria accept as strong. They are probably arrays or plasmid-scale spans, not single transposons, and the structure score treats them as written.
* **Integrons.** Both integrons have an integrase (`intI`) and attC sites in `reference.integrons`; the rows' intervals match the integrase and the last cassette. `cn_4424_IS26` on the chromosome encloses the chromosomal integron (3,126,007 to 3,128,346) between two IS26 copies, a structure worth a person's look.
* **Limits.** IS and resistance gene calling were off in that run, so no insertion sequence or linkage table could be compared with it. This is a check of the caller rows and the reader, not of the recovery tables on real data.

**Check of the recovery, linkage and map tables on real tool output (17 December 2026).** One isolate, *E. coli* `escherichia_coli_samn50713113` (an assembly from the evaluation study pool, not a registered isolate), was taken from an end-to-end run of 12 real tools on real reads (MOB-recon, gplas2 with MOB, Platon, plasmidSPAdes, geNomad, PlasmidEC, PlasmidHunter, PlaScope, RFPlasmid, plASgraph2 and two baselines). Its reference was annotated again with ISEScan 1.7.3 and the ISfinder sequence file (SHA-256 `47607f9e...`), which the original run had left off: 21 insertion sequence loci on the two plasmids (4 and 17), 256 copy assessments. The recovery, linkage and map outputs were then compared with the raw alignments (`<tool>.pred_vs_ref.paf`) by a script that did not use the pipeline's code. It is a check of one isolate, not a performance figure.

* **Recovery.** Every copy a tool "missed" has no alignment of that tool over it (or one base). Every copy with a joined, one-side-joined or unplaceable outcome is covered 95 % or more by alignments. Copies with partial overlap come out truncated.
* **Linkage.** All 300 gene and insertion sequence pairs (25 pairs by 12 tools) agree: a pair is `linked` exactly when one record covers the gene and the copy together (60 pairs); no pair is linked without that, and none is unrecovered while one record covers both.
* **Maps.** The linear and circular maps drew all 12 tools; plASgraph2 and plasmidSPAdes, which aligned nothing to the larger plasmid, are labelled as having no aligned record and are not drawn as missed copies. Frames, joined/truncated colours and the guide lines match the table. No curated composite transposon exists on this isolate, so the structure view was empty by design.
* **Truncated can name the wrong record.** gplas2 with MOB holds the IS4 copy at 8,759 to 9,980 of the larger plasmid as a separate 1,201 bp contig that covers 94.9 % of it, just under the 95 % bar, and that contig's primary alignment may lie on another copy. The table calls the copy truncated and names the neighbouring record that covers 35 bp of it (5-prime missing: 1,186 bp). "No single record holds it" is true; the record and missing-length columns describe the wrong record. This was not changed.
* **No copy was "unjoined".** None of the 256 assessments has that outcome: a copy that sits alone on a contig either falls just under the coverage bar (truncated) or is placed by its primary alignment elsewhere (unplaceable).
* **Linkage "unrecovered" is wider than its name.** Ten of the 213 unrecovered cells (floR with the two uncertain IS91 loci, several tools) have both the gene and the copy covered 95 % or more by several records together; no single record holds either. The label is `unrecovered`, the specification's `one_or_both_unrecovered`.
* **The two callers do not always merge.** ISEScan (81,205 to 82,957) and ISfinder (81,210 to 82,055) mark the same IS91 stretch, with reciprocal overlap 0.48, below the 0.5 same-family rule: two loci, both `uncertain`. ISEScan 96,602 to 99,170 and ISfinder 96,959 to 98,016 (IS5, 0.41, `moderate`) also stay two loci; the ISEScan span reaches `blaCTX-M-65`.
* **Not covered by this check.** Curated composite transposons and structural preservation, gene cassettes and integrons, the element callers, a second *E. coli* isolate, and the report's census section. A second isolate (*Klebsiella*, 11 tools) was checked on 20 December 2026: [result](MGE_HANDCHECK.md). IntegronFinder, MobileElementFinder and CONJScan were off.

## Census of the 151 not-registered isolates (17 December 2026)

* **Result:** 148 of 151 isolates measured, 491 plasmids, decision **go**. It scores no tool and reads no prediction. It was run on the not-registered sheet only, so `--acknowledge-foreknowledge` was not needed and was not passed; any foreknowledge declaration for the registered study remains the owner's to make in the protocol.
* **Six isolates were first left out** (all of PRJNA292901: `escherichia_coli_samn04014847`, `_855`, `_856`, `_860`, `citrobacter_freundii_samn04014863`, `klebsiella_aerogenes_samn04014850`) because "the reference could not be prepared". The download, unpacking and truth table all worked when repeated by hand, so the failure was transient; its exact cause was not recorded because the script discarded the download's messages. Re-running those six annotated all of them: 142 to 148 isolates measured and 480 to 491 plasmids. The decision stayed **go**.
* **Three isolates remain unmeasured** because their `truth.tsv` has REVIEW rows (it is not known which sequences are plasmids): `enterobacter_hormaechei_samn03733727`, `klebsiella_pneumoniae_srr1582870_096`, `klebsiella_pneumoniae_srr2965682_092`. They need a person to decide, not a re-run. On 21 December 2026 the REVIEW replicon of each (NZ_CP011660.1, NZ_CP018673.1, NZ_CP018349.1, 37 to 44 kb, about 35 % GC) was checked with MOB-typer (no replicon, relaxase, mating-pair or oriT marker) and geNomad (plasmid score 0.98, no hallmark gene, no virus call); the evidence neither confirms nor rules out a plasmid, and they stay REVIEW ([note](../cohorts/census/REVIEW_REPLICONS.md)).
* **Change:** `scripts/is_census_annotate.sh` now keeps the download's messages in `<sample>/reference.download.log` and prints the last line in the warning, so the next failure names its cause.
* The owner reviewed the census output on 18 December 2026 and found it in order.

