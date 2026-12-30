# Tool agreement: do the tools repeat each other, and do they make different mistakes?

`plasbench analysis consensus-evidence` (stage 6, `RUN_CONSENSUS_EVIDENCE=1`, on by default) answers the question that has to be answered **before** anyone builds a consensus of plasmid tools: would combining them help? A consensus only beats its parts when (1) the tools that agree are not repeating each other's evidence, and (2) their mistakes differ. It reads files stages 4 and 5 already wrote, runs no tool, and changes no score or rank.

## What it writes

| File | What it holds |
|---|---|
| `benchmark.contig_manifest.tsv` | one row per contig of the assembly every tool ran on: length, depth, a SHA-256 of its sequence, how it relates to the assembly graph (the same sequence, or how many graph segments sit inside it), and whether it is under the length floor |
| `benchmark.bin_overlap_edges.tsv` | for each pair of tools that group contigs into bins, how much each bin of one overlaps each bin of the other (length-weighted Jaccard), and which pairs are each other's best match; bins are matched by content, never by name (`AA474` need not be `Bin_1`) |
| `benchmark.tool_diversity.tsv` | for each pair of tools: Yule's Q and Cohen's kappa of being right or wrong together, the share of plasmid bases only one of them found, the recall of the union and the precision of the intersection; pooled over isolates with truth, with an interval resampled over isolates |
| `benchmark.consensus_contigs.tsv` | one row per contig that at least one tool called plasmid, in isolates where two or more independent families could assess it: the families that called it plasmid and not plasmid, depth against the chromosome, MOB-recon's replicon and relaxase hit, AMR and IS loci, the **tier**, the **rule** that decided it and the reason |
| `benchmark.consensus_bins.tsv` | one row per bin of each tool that groups contigs: size, mean depth, replicon types, how many of its contigs fall in each tier, the best-matching bin of another tool, and a diagnostic (`database_over_merge`, `graph_fragmentation`, `spans_several_graph_bins`) |
| `benchmark.conflict_summary.json` | the tools and evidence families used for each isolate, the tools left out and why, the thresholds, and the hashes of the inputs |

## Graph tools name segments, not contigs

On a real SPAdes assembly the contigs are called `NODE_1_length_626626_cov_16.06` and the graph's segments `5`, `7`, `19`; gplas2 labels its own copy of the segments as `S13723_KC:i:298044_`. Three namespaces, no shared name. A comparison that matches by name would silently drop every graph-based tool. This module places each segment inside the contigs by sequence (the first `graph_index_kmer` bases of the segment, on either strand, then the whole segment) and says how well that worked:

- `identity_ok_by_segments`: at least 90 % of the graph's segment bases sit inside the contigs, so the graph is this assembly's graph;
- `graph_partly_mapped` (10 to 90 %) and `graph_not_this_assembly` (under 10 %): graph tools are left out for that isolate, with the reason in `benchmark.conflict_summary.json`;
- `identity_ok` / `identity_mismatch`: the graph does name its segments like the contigs, so identity is checked by sequence hash instead, and a mismatch leaves every tool out.

A tool that labels segments is then projected onto the contigs: a contig is called plasmid when at least half of its bases lie in segments the tool called plasmid, and a bin of segments becomes the bin of contigs that are mostly inside it. A repeat segment sits in several contigs and counts in each. On the E. coli EcPF14 assembly used for the real-binary records, 97.9 % of the graph's segment bases were found inside the contigs, and gplas2_mob's one bin (segment 13723) landed on the 7,231 bp contig that is the isolate's plasmid.

The older `benchmark.reference_free_consensus.tsv` reads tool output by contig name only, so on a real SPAdes run it leaves a graph-based tool out as "not assembly contigs" (checked on the same assembly: `resolved_bins` returns nothing for gplas2_mob). Using this module's placement there is a planned follow-up; until then that table's agreement counts cover contig-naming tools only.

## Evidence families

Support is counted in independent **families**, not tools (`config/tool_families.tsv`):

- `gplas2_mob` is seeded by MOB-recon's own hard labels, so it repeats MOB-recon's evidence: it adds graph grouping, not a second vote. `gplas2_external` is treated the same way until the run records which tool seeded its classifier table.
- PlasmidEC is itself a vote of RFPlasmid, PlaScope and Platon, so it adds nothing beyond them.
- Platon and PlaScope are both database homology: two tools, one family.
- A baseline is shown as a reference arm and is never a vote.
- A tool that writes sequences (plasmidSPAdes, Plassembler, plsMD) or works on another assembly (long-read, hybrid) cannot vote on the shared contigs. It is left out of the tables, with its reason in `benchmark.conflict_summary.json`.

The family assignments come from each tool's documentation. They are a judgment, and `consensus_independent_families` in the claims ledger says so: nothing yet shows that tools in different families make more different mistakes than tools in one family. The diversity table is how that gets tested.

## Tiers and rules

A contig gets a tier only when at least one tool called it plasmid. The evidence is what the tools already wrote: each tool's calls on the shared contigs, MOB-recon's `contig_report.txt` (cluster, replicon, relaxase), the contigs' depth, and the AMR and IS loci of `benchmark.reference_free_consensus.tsv`. Nothing is re-run. Every row names the rule that decided it, so it can be checked by hand; the thresholds are in `config/consensus_rules.tsv` and were fixed before any result.

| Tier | Rule id | Meaning |
|---|---|---|
| 1 | `R1_agreement` | a strict majority of the independent families that could assess the contig call it plasmid, with at least two of them, and the agreed core (the contigs that share a bin) holds at least one MOB-recon replicon or relaxase hit |
| 2 | `R1_no_rep_in_core` | agreed by independent families, but no contig of the agreed core holds a replicon or relaxase hit |
| 2 | `R1_incompatible_bins` | agreed, but the bins of the tools that placed it overlap by less than `bin_incompatible_jaccard` |
| 2 | `R2_single_family_cargo` | one family called it and it carries an insertion sequence or AMR gene |
| 2 | `R2_short_repeat_like` | one family called it; it is shorter than `short_repeat_max_length` and `repeat_depth_ratio` times deeper than the chromosome, as a repeat is |
| 2 | `R2_single_family` | one family called it and nothing says it is chromosomal (depth not chromosomal, depth not assessed, or it carries a replicon hit) |
| 3 | `R3_conflict` | two or more families call it plasmid, and as many or more say it is not |
| none | `R0_no_family_majority` | a tool called it plasmid, but the majority of its family did not (a tie inside a family is read as not plasmid), so no independent family does; the row is kept so the call is visible, with no tier and no final assignment |
| 3 | `R3_likely_chromosomal` | one family called it, its depth is inside the chromosomal band (`chromosomal_depth_low` to `chromosomal_depth_high` of the chromosome depth), MOB-recon assessed it and found no replicon or relaxase, and it is not short |

The chromosome depth is the length-weighted median depth of the contigs MOB-recon calls chromosome; with no MOB-recon report, of the contigs no voting tool called plasmid. With neither, depth rules say `not assessed` and a contig is never discarded on depth. Without a MOB-recon report the replicon check is `not assessed`: a tier 1 stays tier 1 and the reason says so, and a single-family contig is not discarded.

A dependent tool adds a family only when none of the tools it depends on could assess the isolate (PlasmidEC run without RFPlasmid, PlaScope and Platon counts as one family); with no recorded parents (`gplas2_external`) it never counts. A tie inside a family is read as not plasmid.

**Bin diagnostics.** For each MOB-recon bin the table lists the other tool's bins that hold at least `fragment_min_share` of its bases. Two or more of them at depths at least `split_depth_ratio` apart is `database_over_merge` (a database cluster over depth-distinct plasmids; the suggested resolution is to split per graph bin). The same at similar depth and one replicon type is `graph_fragmentation` (suggested: merge the graph bins). Otherwise `spans_several_graph_bins`, with no suggestion. These are diagnostics: no bin is split or merged and no score changes.

## Reading the diversity table

For two tools A and B, over contigs whose truth label is PLASMID or CHROMOSOME (SHORT, AMBIGUOUS, CHIMERIC and UNPLACED are left out, as in scoring), each contig is right or wrong for each tool. With bases as weights, the four cells are both right (a), only A right (b), only B right (c), both wrong (d).

- **Yule's Q** = (ad - bc) / (ad + bc): 1 when the tools are right and wrong together, 0 when unrelated, -1 when one is right where the other is wrong.
- **Cohen's kappa** of the same two outcomes, to correct for how often both are right by chance.
- **Found by only one**: the share of truth plasmid bases that exactly one of the two called plasmid. **Union recall** and **intersection precision** are the ceiling and the floor of what an "either" and a "both" rule could reach.
- The interval is a cluster bootstrap over isolates, given only with at least five isolates (the project's floor); with fewer the value is shown and the row is marked `descriptive_few_isolates`.

High Q and low "found by only one" mean the two tools make the same mistakes and combining them cannot help much. Low Q and a large "found by only one" are the condition under which a consensus can.

## Audit of the consensus work (30 Dec 2026)

The module was read end to end, its tests were run (adversarial, evidence, tiers, fuse, evaluate, calibration, report: all passed before any change) and its configuration readers were attacked with bad files. Found and fixed:

| Fault | Effect | Rule now |
|---|---|---|
| `config/consensus_rules.tsv` was read with bare `float()` / `int()` | a depth band written backwards, `nan`, a Jaccard above 1, a negative minimum length or a k-mer length of 0 was accepted and changed every tier silently; a missing setting was a `KeyError` | each setting has a type and range (`RULE_RANGES` in `python/consensus_evidence.py`); the low depth must be below the high depth and the partial-mapping share below the full one; the error names the setting; the command prints `error: ...` and exits 2 |
| a tool listed twice in `config/tool_families.tsv` | the second row silently replaced the first, so a typo could move a tool to another family | refused, naming the tool |
| an empty `evidence_family`, or tools that depend on each other in a ring | a vote with no family; a dependence that never resolves | refused |
| `benchmark.reference_free_consensus.tsv` counts read as `int(float(x))` | `nan`, `inf`, `1e400` or text crashed the whole command; a negative count was kept | a cell that is not a whole non-negative number reads as "not assessed" (the rule then says so instead of "none") |

Two design choices were found that are **not** changed, because they are the documented rules and only a cohort result could say they are wrong. Both are checked by `test/test_consensus_tiers.py` as they stand:

- A contig that **one** family called, with the other families saying "not plasmid", is not tier 3 unless it also sits at chromosomal depth with no replicon hit. With IS or AMR cargo it is tier 2 (`R2_single_family_cargo`) even when three of four families disagree and its depth is chromosomal, because the cargo rule comes first. Insertion sequences also sit on chromosomes, so this may over-rate such contigs.
- Only two or more plasmid votes can make `R3_conflict`; one vote against several is a single-family tier 2 or 3, never a conflict.

Neither is a measured defect. They are listed so the thresholds are reviewed when the first cohort has been run.

## Limits

- **Descriptive.** Nothing reads these tables to score or rank. They are not a finding until a cohort has been run and the result read.
- **Calls are per contig on the shared assembly.** A tool that does not report chromosome calls is "not plasmid" for a contig it did not call.
- **The assembly check is by sequence.** A graph without sequences, no graph, or a graph that is not this assembly's is stated, not guessed; an isolate whose graph names its segments like the contigs but holds other sequences is left out of the agreement tables with the reason `assembly_identity_mismatch`.
- **Projection onto contigs is approximate.** A contig half inside plasmid segments is a call at a threshold (`graph_call_min_fraction`), and a segment shorter than the index k-mer cannot be placed; both are counted in the summary.
- **Tiers are rules, not measurements.** The thresholds are judgment calls fixed in `config/consensus_rules.tsv`; no cohort has shown that tier 1 contigs are more often right than tier 2 or 3 (`consensus_tiers` in the claims ledger says so). Checked on constructed tables and by hand on one real isolate.
- **Checked by hand on one real isolate** (E. coli EcPF14, SPAdes assembly, seven recorded tool outputs, no MOB-recon report for the contigs): the 7,154-bp plasmid contig (`NODE_46`) is tier 1 (all four independent families), the contigs only PlasmidHunter or RFPlasmid called are tier 2 or have no tier, and replicon evidence is stated as not assessed. The check found a defect in the first part (a classifier's header-only `bins.tsv` hid its FASTA, so its calls read as not plasmid), now fixed and tested. One isolate with no truth labels says the pipeline runs on real output, not that the tiers are right.
- **The evaluation is exploratory only.** It was run once, on three isolates of the registration trial ([docs/validation/CONSENSUS.md](validation/CONSENSUS.md)); that is below the floor of five, so there is no claim that the fused methods beat their parents. `consensus_mob_gplas2` could not be evaluated (no independently seeded `gplas2_external` was run). The replicon size ranges are approximate values from the literature (sources are in the table), not checked against a cohort. The plan's depth-and-size rules are applied only by the `consensus_k_rules` variant.

## Evaluating the fused methods on a finished run

`plasbench analysis consensus-evaluate --source-results RESULTS --data-dir DATA --sample-sheet SHEET --out-dir OUT` works on a copy and never changes the run it reads. It makes each fused prediction from the recorded tool outputs, records a method that cannot apply as skipped, scores them with the real stage 5, checks that the other tools' rows of `scores.tsv` are the same as in the source run, and writes `benchmark.derived_arm.tsv` and the tier tables. It never ranks or tests; below five isolates the table says exploratory, and what may be claimed is set by `docs/decisions/2026-12-28-inferential-claims.md`. Its first use, on the four-isolate registration trial, is recorded in [docs/validation/CONSENSUS.md](validation/CONSENSUS.md): three isolates scored, exploratory, no claim.

## Replicon size table

`config/replicon_typical_size.tsv` gives a wide, approximate size range per replicon family (IncF, IncI, IncN, IncX, IncHI, IncA/C, IncL/M, IncP, IncR, IncW, IncY, IncQ, Col, IncB/O/K/Z), each with its source (Carattoli 2014; Rozwandowicz 2018; Orlek 2017). The replicon type MOB-recon reports for a bin is matched to a family by prefix (case and parentheses ignored, the longest prefix wins); a bin whose bins hold several families, or a type with no row, is `not checked`. `benchmark.consensus_bins.tsv` then carries `size_family`, `size_range_bp` and `size_check` (`within`, `below`, `above`, `not_checked`). A `database_over_merge` whose size is above the range is marked as supported by size; a `graph_fragmentation` whose merged size is below or above the range has its suggested merge withheld. The size never changes a tier. The ranges are wide on purpose and have not been validated on a cohort.

## The report panel

The HTML report has a section **Tool agreement** (id `consensus`, in the diagnostics group), read from the tables above: (A) overview and tier bars, (B) the contig table with the tier-against-truth grid where truth exists (the first 300 rows; the table is the full list), (C) the diversity table, independent pairs first, (D) bin diagnostics with the size check, (E) what was read and what was left out, and (F) the fused methods beside their parents. Every panel shows its denominator and says when it has too few isolates. The command `plasbench analysis consensus-evidence` rebuilds the tables on a finished run, and `plasbench report` redraws the panel.

## Fused methods (opt-in, a derived arm)

Three methods turn the agreement into a prediction that is scored like any tool. All are off by default and each needs its parent tools to have run:

| Method | Setting | What it keeps |
|---|---|---|
| `consensus_k` | `RUN_CONSENSUS_K=1` | contigs that at least `CONSENSUS_MIN_FAMILIES` (default 2) independent families call plasmid, except those whose rule is `R3_conflict`, `R3_likely_chromosomal` or `R1_no_rep_in_core`; bins are MOB-recon's clusters, else the connected components of the other tools' bins |
| `consensus_k_rules` | `RUN_CONSENSUS_K_RULES=1` | the same, and a MOB-recon bin flagged `database_over_merge` is split per graph bin; a merge is never applied |
| `consensus_mob_gplas2` | `RUN_CONSENSUS_MOB_GPLAS2=1` | contigs that both MOB-recon and `gplas2_external` call plasmid; it needs a recorded `gplas2_external` seed that is not MOB-recon, and says `not applicable` (stage 4 records it as skipped, with the reason, never as a zero score) when there is none |

The parents are the tools whose status in this run says completed or reused, never leftover files. Each fused prediction is written beside a `.consensus_decisions.tsv` (every contig kept or refused, with the rule) and a `.consensus_info.json` (parents, thresholds).

**How they are scored, and the deviation from the plan.** Stage 5 scores a fused prediction with the same metrics as any tool, but the result goes to `scores.derived.tsv` and the run record to `tool_status.derived.tsv`; `scores.tsv` and `tool_status.tsv` never hold them. So no ranking, comparison, multiple-comparison family, recommendation or leaderboard can see a fused method, and `scores.tsv` is byte-identical with the fused methods on and off (a test checks it on a real stage 4 and 5 run). The plan said to mark them in the ranking code; keeping them out of the file is a stronger guarantee and needs no edits to the consumers. `benchmark.derived_arm.tsv` (stage 6, `plasbench analysis derived-arm`) shows each fused method beside its parents: the mean of F1 and of length-weighted bin F1, the paired difference with wins, ties and losses, against each parent, the best parent per isolate (an oracle, labelled so, which no real method can use) and the best baseline. No test and no rank; marked exploratory under five isolates. A descriptive analysis that reads `pred_*.plasmid.fasta` directly may still list a fused method.

**A seed that is not MOB-recon for gplas2.** `gplas2_mob` is seeded with MOB-recon's own hard labels, so MOB-recon and `gplas2_mob` agreeing is partly circular. To get an independent pair, run PlasmidEC, turn its table into gplas2's input with `plasbench analysis classifier-for-gplas` (it writes `<sample>.tsv` and `<sample>.provenance.json`: seed tool, family, contigs left unplaced or tied, input checksum), point `GPLAS2_EXTERNAL_PREDICTIONS_DIR` at it, and re-run stage 4 with `RUN_GPLAS2_EXTERNAL=1`. The run records the seed, and the evidence families then count `gplas2_external` as dependent on that seed tool for that isolate.
