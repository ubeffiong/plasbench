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

## Limits

- **Descriptive.** Nothing reads these tables to score or rank. They are not a finding until a cohort has been run and the result read.
- **Calls are per contig on the shared assembly.** A tool that does not report chromosome calls is "not plasmid" for a contig it did not call.
- **The assembly check is by sequence.** A graph without sequences, no graph, or a graph that is not this assembly's is stated, not guessed; an isolate whose graph names its segments like the contigs but holds other sequences is left out of the agreement tables with the reason `assembly_identity_mismatch`.
- **Projection onto contigs is approximate.** A contig half inside plasmid segments is a call at a threshold (`graph_call_min_fraction`), and a segment shorter than the index k-mer cannot be placed; both are counted in the summary.
- **Tiers are rules, not measurements.** The thresholds are judgment calls fixed in `config/consensus_rules.tsv`; no cohort has shown that tier 1 contigs are more often right than tier 2 or 3 (`consensus_tiers` in the claims ledger says so). Checked on constructed tables and by hand on one real isolate.
- **Checked by hand on one real isolate** (E. coli EcPF14, SPAdes assembly, seven recorded tool outputs, no MOB-recon report for the contigs): the 7,154-bp plasmid contig (`NODE_46`) is tier 1 (all four independent families), the contigs only PlasmidHunter or RFPlasmid called are tier 2 or have no tier, and replicon evidence is stated as not assessed. The check found a defect in the first part (a classifier's header-only `bins.tsv` hid its FASTA, so its calls read as not plasmid), now fixed and tested. One isolate with no truth labels says the pipeline runs on real output, not that the tiers are right.
- **Not built yet (planned):** a table of typical plasmid size per replicon (so a merge cannot yet be checked against a size range), the consensus report panel, and fused methods scored beside their parent tools as a labelled derived arm.
