# Tool agreement: do the tools repeat each other, and do they make different mistakes?

`plasbench analysis consensus-evidence` (stage 6, `RUN_CONSENSUS_EVIDENCE=1`, on by default) answers the question that has to be answered **before** anyone builds a consensus of plasmid tools: would combining them help? A consensus only beats its parts when (1) the tools that agree are not repeating each other's evidence, and (2) their mistakes differ. It reads files stages 4 and 5 already wrote, runs no tool, and changes no score or rank.

## What it writes

| File | What it holds |
|---|---|
| `benchmark.contig_manifest.tsv` | one row per contig of the assembly every tool ran on: length, depth, a SHA-256 of its sequence, how it relates to the assembly graph (the same sequence, or how many graph segments sit inside it), and whether it is under the length floor |
| `benchmark.bin_overlap_edges.tsv` | for each pair of tools that group contigs into bins, how much each bin of one overlaps each bin of the other (length-weighted Jaccard), and which pairs are each other's best match; bins are matched by content, never by name (`AA474` need not be `Bin_1`) |
| `benchmark.tool_diversity.tsv` | for each pair of tools: Yule's Q and Cohen's kappa of being right or wrong together, the share of plasmid bases only one of them found, the recall of the union and the precision of the intersection; pooled over isolates with truth, with an interval resampled over isolates |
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
- **Not built yet (planned):** the per-contig tiers with the rules for repeats, splits and merges, the consensus report panel, and fused methods scored beside their parent tools as a labelled derived arm.
