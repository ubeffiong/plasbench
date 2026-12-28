# Insertion sequences in PlasBench: a guide to the commands

Insertion sequences (IS) are short mobile DNA elements. PlasBench treats them as a property of the truth plasmids: something that may explain why a reconstruction tool fails, and something a reconstruction can keep or break. **None of this enters `scores.tsv` or the registered ranking.** The reasoning, the phases and the real-data checks are in [the plan](INSERTION_SEQUENCE_PLAN.md); the method in [METHODS.md](METHODS.md); the freeze exception in [FEATURE_FREEZE.md](FEATURE_FREEZE.md).

## Where the IS calls come from

Stage 2 writes `truth_features.tsv` for each isolate. Two callers can contribute, and a locus found by both is one record:

| Caller | Gives | Needs |
|---|---|---|
| ISEScan | a family (IS6, IS3, ...) | installed with the main environment; on by `ANNOTATE_WITH_ISESCAN=1` (the thorough profile turns it on); scope set by `ISESCAN_SCOPE` (`plasmids` default, `all` also searches the chromosome) |
| ISFinder BLAST | an element name (IS26, ISKpn26, ...) | your own copy of the ISFinder FASTA, given as `ISFINDER_FASTA`; PlasBench ships no sequence. `plasbench analysis is-db` records its version and checksum |

Two calls are the same locus when they overlap by at least 80% of each call's length, or by at least 50% when both name the same family (ISEScan's family against the family in the ISFinder header; `new`, `ISNCY` and unknown never count). On four real isolates this merged 7 of 125 loci that the strict rule had counted twice. Nested and adjacent copies stay separate, because tandem and nested IS are real. A caller that did not run gives a blank, never a zero.

## What to run

| I want to | Command | Needs | Writes |
|---|---|---|---|
| Know whether a cohort has enough IS-bearing plasmids to study | `plasbench analysis is-census --samples cohorts/NAME.tsv --data-dir DIR --out-prefix OUT/census` | annotated isolate folders (`scripts/is_census_annotate.sh` makes them) | `OUT/census.*` and a decision: go, incomplete or no_go |
| Describe IS on any plasmid FASTA files, no truth | `plasbench analysis is-screen plasmids/*.fasta --out-dir OUT` | the FASTA files | copies, families, diversity, genes beside IS, sharing; fragmented input flagged |
| Record my IS database | `plasbench analysis is-db --version "ISFinder 2026-12" --out OUT/is_db IS.fna` | a FASTA you downloaded | version and SHA-256 |
| See the IS of a benchmark run in the report | `plasbench run ...` with IS calling on | `ANNOTATE_WITH_ISESCAN=1` and/or `ISFINDER_FASTA` | the `is-content` report section, `benchmark.is_content.tsv`, `benchmark.is_diversity.tsv` |
| See what each tool keeps of the IS and of resistance gene linkage | `plasbench analysis is-retention --results-dir R --data-dir D --samples S --scores R/scores.tsv --out-prefix R/benchmark` | a finished run | per-tool outcomes: joined, one side, unjoined, truncated, unplaceable, missed |
| See whether repeats, not the tool, explain a loss | `plasbench analysis repeat-aware all --results-dir R --data-dir D --samples S --scores R/scores.tsv --out-prefix R/benchmark` | a finished run with IS calls | the `repeat-aware` report section and the `benchmark.is_copy_recovery*`, `is_region_fragmentation*`, `arg_*`, `repeat_*` tables (design in `docs/REPEAT_AWARE_DESIGN.md`) |
| See curated mobile elements, genes beside IS and sharing, per tool | `plasbench analysis is-context ...` (same flags) | `data/<sample>/truth_mobile_elements.tsv` for the element part | kept whole, broken, lost, unplaceable |
| Describe context without any tool results | `plasbench analysis mobile-context --data DIR --out-prefix OUT/context` | annotated isolate folders | candidate composite transposons, genes beside each IS, replicon and MOB cross-table, plasmid and chromosome sharing |
| Get composite and unit transposons as element truth | `plasbench analysis import-mefinder --csv mef.csv --out data/SAMPLE/truth_mobile_elements.tsv` | MobileElementFinder output (your own install, GPL-3) | the table `is-context` reads; a caller's predictions, labelled so |
| Get ICE and IME modules as element truth | `plasbench analysis import-conjscan --solution out/best_solution.tsv --proteins proteins.faa --out data/SAMPLE/truth_mobile_elements.tsv` | MacSyFinder with CONJScan on the chromosome (your own install, GPL-3) | the table `is-context` reads; module span (a T4SS and a relaxase within 30 kb is an ICE, a relaxase alone an IME), not att-site boundaries; a caller's prediction |
| Get integrons and gene cassettes as element truth | `plasbench analysis import-integronfinder --integrons out/X.integrons --out data/SAMPLE/truth_mobile_elements.tsv` | IntegronFinder output (your own install, GPL-3) | the table `is-context` reads; complete integrons and their cassettes, labelled as a caller's predictions |
| Build the reference catalogue the tool tables are judged against | `plasbench analysis is-truth --data-dir D --samples S --scores R/scores.tsv --out-prefix R/benchmark` | annotated isolate folders; no tool result is read | `benchmark.truth_mge_features.tsv` (stable `feature_id`, confidence), `arg_mge_links`, `mge_context`, `mge_provenance` |
| Curate composite transposons, or apply a person's review | `plasbench analysis is-curate candidates`, `decide`, `build`, `check`, `review`, `apply-review` | annotated isolate folders; a person's decisions | `truth_mobile_elements.tsv` with `reviewed`, `reviewed_changed` or `reviewed_ambiguous` rows ([rules](MOBILE_ELEMENT_CURATION.md)) |
| Check by hand whether the recovery outcomes are right | `plasbench analysis mge-handcheck --results-dir R --out R/benchmark.mge_handcheck.tsv --seed 12345` | a finished run with IS calls and the stage 5 alignments | a fixed-seed sample of outcomes, judged again from the raw alignments, with an empty `person_agree` column for a person ([method](MGE_HANDCHECK.md)) |
| Test how well callers find IS (simulated truth) | `plasbench analysis is-detection build ...`, then `run`, `run-mefinder`, `assemble`, `score` | element FASTA and backbones | its own report; simulation is easier than nature |
| Hold a family out of the callers | `is-detection holdout` (ISFinder FASTA) or `holdout-isescan --family IS6 --out DIR` then `run --isescan-models DIR` | the callers | whether a caller still finds what it was not given |
| Check detection on real sequence | `plasbench analysis curate-is-real --data-dir D --reference-elements IS.fna --out-dir SET`, then `is-detection score --sim SET` | annotated isolate folders, blastn, an element FASTA | loci with a full-length match, inverted repeats and a target site duplication |

Each is also in the window: **All commands, then `analysis`**, choose the name, and the arguments it needs appear under the form. `plasbench analysis --list` names them all, and [COMMANDS.md](COMMANDS.md) has every option.

## How to read the results

* **Which caller named the family.** Family names in a census or a run come from the callers that ran. The census of 151 isolates ran ISEScan only (no ISFinder database), so its families are ISEScan's; cross-caller merging was exercised on constructed data and on the element callers' real output for one isolate, not at census scale. Say "ISEScan only" wherever census family counts are quoted.
* **Blank is not zero.** "Not searched" (for example the chromosome under ISEScan scope `plasmids`), "caller failed" and "caller not installed" are blank.
* **A call is an annotation, not a fact.** Results say "annotated IS loci" and name the callers and versions.
* **Diversity** (Shannon and Simpson) is shown per plasmid only above five copies, and is computed on complete references; a fragmented prediction is never read as lower diversity.
* **Composite transposons** from `mobile-context` are candidates: the feature table has no orientation, so direct and inverted repeats are not told apart. Calls under 200 bp apart are treated as one element split in two.
* **Curated real sequence** (`curate-is-real`) reports recall and boundary error but not precision: an uncurated locus is not a false call. Its candidates come from the callers, so recall is a ceiling. Version 0 has 7 loci, curated by an AI assistant applying fixed rules, and a person should check a sample ([details](curated/is-real-v0/README.md)).
* **Checked by hand on two real runs, and provisional.** The recovery outcomes were re-judged from the raw alignments on an *E. coli* isolate (30 of 30 on the main seed, but the check's rules were adjusted after seeing it) and, with the rules unchanged, on a *Klebsiella* isolate (25 of 30 on the main seed, 155 of 180 over six seeds). Every disagreement is a copy the pipeline calls unplaceable and the check calls broken or lost. No person has filled in `person_agree` yet and a second *E. coli* has not been run, so treat the recovery, linkage and map figures as provisional ([results](MGE_HANDCHECK.md)).
* **Curated elements are labelled by who checked them.** The 14 composite transposons of the publication cohort were curated by an AI assistant and reviewed by the project owner (accepted, changed to a resistance island, or left ambiguous; the ambiguous ones count as `uncertain`). Rows from a caller are `caller_prediction`, never curated ([review record](MOBILE_ELEMENT_REVIEW_2026-12-17.md)).
* **A copy covered by under 5 % is `missed`, not `truncated`** (`lost_below` in `config/is_retention.tsv`); an overlap of a few dozen bases is not a recovery.
* **Underpowered** groups are flagged the way the other strata are; no composite score and no ranking is built from IS results.

## Known limits

* The ISFinder FASTA is not shipped; callers differ in what they call an element (ISEScan sometimes spans an element and its neighbours). Two calls count as one locus at 0.80 reciprocal overlap, or 0.50 when both name the same non-generic family; two calls from different callers that name different families but cover mostly the same bases (the shorter at least 90% inside the longer, overlap at least 0.50) are also one locus. A short element inside a long one, and adjacent copies, stay separate.
* IS families that make no target site duplication (IS110, IS1111, IS200/IS605, IS91) are accepted by `curate-is-real` on the full-length match alone, at a stricter match (99% of the element, 98% identity). They are marked `match_only` in the evidence and carry less evidence than the rest; leave them out if you want only the three-sign set.
* Integrons, gene cassettes, composite and unit transposons, ICEs and IMEs come from opt-in callers (`ANNOTATE_WITH_INTEGRONFINDER`, `ANNOTATE_WITH_MEFINDER`, `ANNOTATE_WITH_CONJSCAN`) that are predictions, not curated truth; a curated table you supply is never overwritten. CONJScan runs on chromosome sequences only. It gives the conjugation module; stage 2 then extends it to an attL/attR direct repeat (18 to 100 bp, within 20 kb each side) when one is found, and says in the source column that this is a candidate, not confirmed. With no repeat the span stays the module.
* The census on the registered cohort has to be declared in the protocol (`--acknowledge-foreknowledge`); it reads reference sequences only and scores nothing.
