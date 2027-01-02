# Methods — the scoring model

This document is written so you can lift it into a methods section.

**What changed after v0.6.3.** One scoring change (version 3.0: query coverage over all of a record's alignments to one sequence; [SCORING_CHANGES.md](SCORING_CHANGES.md)), and a set of descriptive measures of how a reconstruction outcome is judged: insertion sequence retention and linkage, repeat-aware copy recovery, fragmentation around repeats, resistance gene linkage tiers and repeat ambiguity (later sections), a plasmid error profile, reference-free evidence and its validation, cost per accuracy and stress simulation. None of them changes a score or a rank. They are listed, with their provisional status, in [the v0.6.4 notes](releases/v0.6.4.md).

## Ground truth
For each isolate, a complete (long-read or hybrid) assembly is treated as truth. Each
reference sequence is labelled **plasmid** or **chromosome** using the
`assigned_molecule_location_type` field of the NCBI sequence report
(`python/make_truth.py`). This avoids using any tool-under-test to define truth, which would
bias the benchmark.

A reference sequence that cannot be labelled unambiguously is written as `REVIEW`, never
guessed. That covers an id absent from the report, a location type other than Plasmid or
Chromosome (for example Segment or Unlocalized), and a report that labels the same
accession, or the same version-less accession, both plasmid and chromosome. `chr_name` is
used only as a last resort and only when it is unambiguous. `validate_truth_table.py`
rejects `REVIEW`, so stage 2 stops until a person decides. Defaulting such a sequence to
CHROMOSOME would charge every tool that correctly calls a real plasmid with false-positive
bases and drop those bases from recall's denominator. `ALLOW_DEFAULTED_TRUTH=1` (or
`make_truth.py --allow-default`) restores the old guess-CHROMOSOME behaviour; use it only
after reviewing the sequences listed in the warnings.

For NCBI cohorts, PlasBench obtains `sequencing_tech` and `assembly_method`
from NCBI Datasets v2. An assembly without explicit ONT/PacBio/SMRT evidence is
rejected: “Complete Genome” alone is not sufficient evidence of independent
long-read/hybrid truth.

### Self-built hybrid truth (`truth_source=self_assembled_hybrid`)

Some cohort sources deposit long+short reads without ever formally submitting a
finished assembly (see `docs/FINDING_DATA.md`'s Route C). For these,
`python/build_hybrid_truth.py` builds the truth reference itself: a Unicycler
hybrid assembly (long + paired-short reads), labelled chromosome/plasmid from
Unicycler's own reported topology alone — a circular contig at or above a
configurable minimum length (`HYBRID_TRUTH_MIN_CHROMOSOME_LENGTH`, default
1,500,000 bp) is chromosome, every other circular contig is plasmid. This is
deliberately the same kind of signal `make_truth.py` uses for an NCBI-deposited
assembly (a submitter's own topology declaration), never a gene-content
classifier: several of those (`mob_recon`, PlaScope, RFPlasmid, geNomad, ...)
are themselves benchmarked prediction tools here, and building "truth" from one
would make it trivially perfect against itself. A non-circular contig anywhere
in the assembly, or more than one contig clearing the chromosome-length bar,
means the result is not a trustworthy complete reference — the sample is
rejected outright, never scored against a partial or uncertain truth. Unicycler
is not itself a benchmarked plasmid caller in this project, only an assembler
(the same role `ASSEMBLER=unicycler` already gives it for short-read
assemblies).

A self-built truth is, by construction, never independent of the long reads
that built it. `validate_cohort.py` enforces this as a schema rule, not a
judgment call: a `self_assembled_hybrid` row may never declare
`truth_independent_of_long_reads=yes`. Left unset — the only allowed state —
`scripts/lib.sh`'s existing `long_read_truth_eligible()` guard applies
unchanged, so every long-read/hybrid tool is automatically excluded from
scoring on these samples; they contribute to the short-read track only.

### Simulated reads from a real reference (`truth_source=simulated`)

The mirror image of self-built hybrid truth above: `assembly_accession` is a REAL,
independently-deposited Complete Genome assembly (required, downloaded and used as truth
unchanged — checked online by `validate_cohort.py`'s `verify_simulated_row()` against the
exact same Complete-Genome/plasmid-replicon bar as an `ncbi_deposited` row), but the reads
are not real sequencing data: `python/simulate_reads.py` generates them locally with
InSilicoSeq (short reads) and Badread (long reads) at a depth, seed, and error model
declared in the cohort sheet (`simulation_seed`, `simulation_short_depth_x`,
`simulation_long_depth_x`, and two optional error-model columns). `sra_run` is reused as
the local read-file prefix for these rows, never a real SRA accession, so
`validate_cohort.py` does not apply its SRR/ERR/DRR pattern check to it.

Short-read depth is applied UNIFORMLY across every reference contig (chromosome and
plasmid(s) alike) via InSilicoSeq's `--coverage_file`, a documented simplification rather
than a per-replicon depth model. Badread's read-length distribution is deliberately left at
its own natural default rather than forced to a fixed length, unlike some published
simulation pipelines that fix every long read to exactly 10,000 bp — a real fidelity choice
worth flagging, not copying uncritically, since real long-read runs are not length-uniform.

Because the reference is real and independently deposited, a `simulated` row's truth is, by
construction, independent of whatever reads (real or simulated) exist for it — the opposite
relationship from `self_assembled_hybrid` above, where the truth is built FROM the reads. A
`simulated` row may therefore freely declare `truth_independent_of_long_reads=yes` with no
special restriction. The HTML report still marks every simulated sample with its own
distinct "simulated reads" badge (never the same badge as `self_assembled_hybrid`'s
"self-built truth"), so a simulated isolate can never be silently read as a real-world
result.

### Difficulty descriptors (benchmark-only, never a live recommendation input)

`python/compute_difficulty_features.py` (gated by `RUN_DIFFICULTY_FEATURES`, off by
default; run in stage 3, once this isolate's own assembly graph exists) computes three
signals for how intrinsically hard *this isolate* is to correctly separate into plasmid
vs. chromosome, independent of any tool's own performance on it:

- **`gfa_dead_end_count`** — the assembly graph's own dead-end count
  ([rrwick/GFA-dead-end-counter](https://github.com/rrwick/GFA-dead-end-counter), the
  same author as Filtlong and Trycycler), a direct fragmentation signal.
- **`plasmid_chromosome_depth_ratio`** — median plasmid-contig depth divided by median
  chromosome-contig depth, from aligning this isolate's own short reads back to its
  truth reference (`minimap2` + `samtools coverage`).
- **`plasmid_chromosome_mash_distance`** — the minimum Mash distance between this
  isolate's own truth plasmid sequence(s) and its own truth chromosome. A plasmid
  sharing many k-mers with its own chromosome (shared IS elements, integrated regions)
  is intrinsically harder to correctly separate for every tool, not just a weak one; the
  *minimum* across a multi-plasmid isolate's plasmids is reported, since the most
  chromosome-similar plasmid is the harder case to flag.

Each of the three fields is independently optional: a missing prerequisite (no assembly
graph, no reads, the external tool not installed) leaves that field empty, never a
guessed or zero value — the same convention every other optional per-isolate feature in
this project follows.

**These are truth-derived, exactly like `plasmid_count` and Inc-type stratification, and
follow the same rule: benchmark-only descriptors, never wired into
`recommendation_model.py`.** A genuinely unknown operational isolate has no truth
reference to compute a plasmid-vs-chromosome Mash distance or depth ratio from, so
feeding these to a live recommendation model would be leakage, not a real feature —
`recommendation_model.py`'s `ASSEMBLY_STAT_FIELDS` deliberately excludes them, with that
exclusion stated in code so it cannot be "fixed" accidentally later.

### QUAST supplementary diagnostics (`RUN_QUAST_DIAGNOSTICS`, off by default)

`python/run_quast_diagnostics.py` (stage 5) runs QUAST three ways per sample/tool,
against the SAME predicted-plasmid FASTA: a `combined` reference (every truth plasmid
in one multi-FASTA), one `individual` run per truth plasmid, and a `chromosome`-only
reference. This is C-Connor/PlasmidToolBenchMarking's own verified pattern (a sibling
plasmid-tool benchmarking pipeline), reused here for a genuinely different purpose:
explaining WHY a low F1 happened (a high chromosome-reference genome fraction means the
tool's "plasmid" call actually contains substantial chromosome sequence; an uneven
per-plasmid genome fraction means recall is concentrated in one plasmid, not spread
evenly), never replacing `score_plasmids.py`'s own base-level precision/recall/F1 as the
ranking metric. `--min-contig 0` is always passed explicitly — QUAST's own default
(500 bp) would otherwise silently drop short plasmid contigs from the analysis, exactly
the kind of hidden filtering this project avoids elsewhere. Report.tsv is parsed by ROW
LABEL ("Genome fraction (%)", "# misassemblies", "Duplication ratio"), never a fixed row
position, since QUAST only emits fields applicable to a given run. Real per-tool-per-
sample compute cost (up to `2 + n_truth_plasmids` QUAST invocations), so off by default
like every other optional diagnostic in this project.

**Enabling and reading it.** Install QUAST with `plasbench install-tools quast`, then set
`RUN_QUAST_DIAGNOSTICS=1` in `config/config.sh` and re-run stage 5. Stage 5 merges the
per-tool files into `results/quast_diagnostics.tsv` (sample, tool, reference_type,
reference_id, genome_fraction_pct, misassembly_count, duplication_ratio), and the HTML
report summarises it per tool and reference type under "QUAST structural diagnostics"
(mean genome fraction, total misassemblies, mean duplication ratio; blank values are
skipped, never counted as zero). It is descriptive only. Misassembly counts are
alignment-derived, not validated against read or graph support, and they never change
the ranking. For typed per-record structural calls see `python/call_structural_variants.py`.

### Equal CPU allocation across tools (fairness policy)

Every registered tool gets its own `<TOOL>_THREADS` config variable, defaulting to the
same shared `$THREADS` value — never a tool-specific hardcoded thread count, and never one
tool silently favored with more CPU than another by default. This is a deliberate fairness
policy, not an accident of how the config file grew: a tool given more threads than its
competitors runs faster (and, for a genuinely parallelizable step, sometimes also more
accurately, e.g. via better default heuristics tuned for multi-core execution) for reasons
that have nothing to do with the tool itself. C-Connor/PlasmidToolBenchMarking, a sibling
plasmid-tool benchmarking pipeline, states this concern explicitly and independently: its
own Nextflow configuration labels every tool process `process_8` (8 CPUs each), applied
uniformly "even if the tool does not support multi-threading" — external validation that
this is a real methodological concern in this space, not a PlasBench-specific scruple.

An audit of every `<TOOL>_THREADS` variable against its tool's real invocation (2026-09-08)
found the policy correctly wired for every tool that actually accepts a thread-count flag,
with three exceptions worth recording:

- **`flye_mob_recon` and `plassembler`** previously used the general `$THREADS` value
  directly in their Flye/MOB-Recon/Plassembler invocations, with no dedicated override
  variable of their own — inconsistent with every other tool's own `<TOOL>_THREADS`
  pattern (though not itself unfair, since the shared default was still identical for
  every tool). Fixed: both now have their own `FLYE_MOB_RECON_THREADS`/
  `PLASSEMBLER_THREADS` variables, defaulting to `$THREADS` like everywhere else.
- **`GPLAS_THREADS`** exists but is not actually wired into any invocation: the `gplas`
  binary itself takes no thread flag (confirmed single-threaded), and neither
  `python/mob_to_gplas_classifier.py` nor `python/validate_gplas_classifier.py`
  (gplas2_mob's/gplas2_external's own classifier-prep steps) accept one either — both are
  lightweight single-threaded table/graph transformations. The variable is kept for
  interface consistency with every other tool's own `<TOOL>_THREADS` var, with its
  `config/config.sh` comment corrected to say so plainly, rather than silently deleted or
  left with a misleading comment implying it does something it does not.
- **`plASgraph2`**'s adapter invocation passes no thread-count flag at all, and whether
  `plASgraph2_classify.py` even accepts one has not been verified this pass — recorded
  here as an open question for whoever next revisits this policy, not silently assumed
  either way.

#### Thread-scaling sweep (`scripts/thread_scaling_sweep.sh`, opt-in)

An empirical check for the fairness policy above, not just a documentation claim: reruns
ONE already-registered tool on a small, already-assembled sample subset at several
thread counts (default 1/4/8), reusing `scripts/04_run_tools.sh`'s own `ONLY_TOOL`
restriction and its existing `profile_exec`/RSS-capture instrumentation — the SAME
`tool_status.tsv` `runtime_seconds`/`peak_rss_kb` columns a normal run already writes,
never a second profiling mechanism. Writes
`results/thread_scaling_sweep.<tool>.tsv` (`tool, sample, threads, runtime_seconds,
peak_rss_kb`). Every sweep point is force-rerun (a cached "reused" result would report a
stale runtime from a different thread count), so this only ever touches stage 4, never
stages 1-3.

```bash
bash scripts/thread_scaling_sweep.sh --tool platon --samples s1,s2 --threads 1,4,8
```

Answers whether the leaderboard's own runtime numbers (and, for a genuinely
parallelizable step, sometimes its reported accuracy too) depend on the thread-count
choice a tool happens to be given — not run automatically, since it multiplies one
tool's own stage-4 runtime by the number of sweep points.

### Research and investigation scripts (one-off, never part of the pipeline)

Two scripts exist purely to investigate open questions raised by the sibling-repo
cross-pollination review, matching `python/parse_teixeira2025_supplement.py`'s own
"one-time migration/investigation script" precedent — neither is wired into any stage
script, gated behind a config toggle, or run automatically. Run them by hand; each
script's own module docstring is the full usage reference.

- **`python/audit_three_class_scoring.py`** — checks whether PlasBench's binary
  plasmid/chromosome truth model is missing something RasmussenLab/PlasMAAG models
  explicitly as a third class (`candidate_virus`): does any curated isolate's truth
  reference contain an INTEGRATED PROVIRUS region embedded inside a truth plasmid or
  chromosome sequence? Runs geNomad's own provirus-finding (on by default in
  `genomad end-to-end`, confirmed from geNomad's own source) against the truth
  reference itself, and cross-references its real `<prefix>_virus_summary.tsv` output
  (specifically its `coordinates`/`seq_name` columns — verified from geNomad's own
  documentation, not assumed) against truth.tsv's own sequence boundaries. A research
  script, not a fix: per the approved plan, a three-class scoring change is only worth
  designing if running this across a real cohort finds a genuine, non-trivial incidence
  — this script has not yet been run against real cohort data (it requires a geNomad
  database this project's own development environment does not have installed), so
  that finding is still outstanding for whoever runs it next.
- **`python/compare_scoring_methods.py`** — cross-checks PlasBench's own minimap2-based
  scoring (`score_plasmids.py`'s exact interval-merge) against
  C-Connor/PlasmidToolBenchMarking's own verified BLASTN command (confirmed by direct
  fetch of `modules/BlastContigs/main.nf`: `blastn -perc_identity 80 -evalue 1E-20
  -culling_limit 1 -max_target_seqs 10000 -dust no -outfmt '6 qseqid qlen sseqid slen
  length pident qcovhsp' -subject <reference> -query <prediction>`), for the SAME
  sample/tool. That repo's own chosen `-outfmt` has no alignment coordinates to
  interval-merge exactly, so this script computes a clearly-labeled, capped
  hit-length proxy F1 rather than claiming methodological equivalence, and reports it
  next to PlasBench's own real (never re-derived) F1 from an existing `scores.tsv` row.

## Predictions
Each tool emits a set of sequences it considers plasmid. A thin per-tool adapter
(`adapters/`) normalises these disparate outputs into a single **predicted-plasmid FASTA**:
- classification tools (Platon, mob_recon) → the contigs/bins they labelled plasmid;
- re-assembly tools (plasmidSPAdes, gplas) → their reconstructed plasmid contigs.

The default workflow consumes paired short-read FASTQs, usually Illumina, and
long reads establish the complete reference. Long reads are ALSO a native
prediction input for the tools that take them: `flye_mob_recon`,
`hybracter_long` and `trycycler_mob_recon` (long reads alone), and
`plassembler` and `hybracter_hybrid` (long + short). Each is off by default.
Where a tool sits is a declared registry property (`analysis_track` in
`config/tool_capabilities.tsv`), so every score is stamped with the track it
was earned on and leaderboards are written per track, never pooled -- see
"Recommendation validation and tracks" below and the circularity section.

## Projection onto the reference
The predicted-plasmid FASTA is aligned to the reference with `minimap2 -x asm5` (same
isolate, so ≤5% divergence). Alignment target intervals are merged per reference sequence,
so a reference base covered by one or more predicted-plasmid alignments is counted once.
The primary-only PAF defines TP/FP/FN. When enabled, a separate all-mappings PAF
records `ambiguously_mapped_pred_bp`: query bases having retained placements on
both plasmid and chromosome. It is a mapping-ambiguity diagnostic and does not
alter F1.

Retained alignments must meet configured length, identity, MAPQ, and per-record
query-coverage thresholds. Length, identity and MAPQ apply to each alignment row. Query
coverage (default 0.20) applies to a record and one reference sequence: the union of the
query intervals of the rows that pass the other filters, divided by the record length
(scoring version 3.0). A record split into several alignments on one molecule (a circular
plasmid that starts elsewhere than its reference) is therefore kept whole. Pieces on
different reference sequences are never added together. Which
copy of a repeat minimap2 reports as primary is arbitrary at low MAPQ, so it is the MAPQ
filter, not `--secondary=no`, that keeps repeat placements from deciding TP or FP. A
chimeric record still contributes every one of its primary pieces, so a record that is half
plasmid and half chromosome is charged for the chromosome half. The scorer ignores any
secondary alignment row (`tp:A:S`) it is handed and warns, so a user-supplied PAF cannot
claim bases on several replicons. The score table separates mapped predicted bases
into unambiguous, plasmid/chromosome-ambiguous, and unmapped categories. These
categories support interpretation but do not silently change the TP/FP/FN
definition.

Because coverage is merged, a prediction that claims the same reference bases
more than once (duplicate records, or one record per copy of a plasmid) earns no
extra TP but is also not penalised. `redundant_pred_bp` reports how many retained
reference-base claims were redundant (raw retained target coverage minus merged
coverage). It is a diagnostic and does not alter F1.

**Strict precision.** `strict_precision` = TP / (TP + FP + `unmapped_pred_bp`). It
charges predicted sequence that never produced a retained alignment, which ordinary
precision ignores, so noisy, chimeric or contaminant output becomes visible as a
precision drop. TP/FP are reference bases and `unmapped_pred_bp` is query bases, so this
is an approximation. It is supplementary and never used for ranking.

**Precision is optimistic by design.** Predicted bases with no retained alignment (unmapped,
or removed by the filters above) are neither true nor false positives, so a tool that emits
chimeric or repeat-rich records that fail the MAPQ filter pays no precision penalty. Always
read `strict_precision` and `unmapped_pred_bp` beside precision and F1. The adversarial cases
in `test/test_scoring_adversarial.py` pin this behaviour down: with MAPQ 20 a repeat shared
with the chromosome leaves precision at 1.0 and strict precision at 0.71; with MAPQ 0 the
same input costs 800 false-positive bases.

**Ranking robustness.** `python/rank_sensitivity.py` (stage 6, `RUN_RANK_SENSITIVITY=0` skips
it) writes `benchmark.rank_robustness.tsv`. Per analysis track it re-scores every PAF already on
disk with one filter changed at a time (MAPQ 0 and 30, identity 0.80 and 0.95, query coverage 0,
minimum alignment length 100 and 500 bp), and re-ranks from the recorded columns under strict F1,
per-plasmid recovery (50% and 90% completeness) and the length-weighted binning F1. It also re-ranks
CPRR at thresholds 0.80, 0.90, 0.95 and 0.99, compared with the pre-registered 0.95 ranking. For each variant it gives every tool's mean, rank, change from baseline,
Kendall's tau against the baseline ordering, and whether the top tool is unchanged. Read a
leaderboard together with this table: a first place that does not survive a defensible
change of filter is not a finding. The analysis uses the samples that have a PAF, so the
leaderboard's failure-as-zero rule is not applied; it measures sensitivity to scoring
choices, not to failures. It re-computes the baseline and warns if that differs from
`scores.tsv`, which means different filters were used. It says nothing about truth quality,
database leakage or sample selection.

**Recall ceiling.** Plasmid sequence that also occurs elsewhere in the genome (an IS
element or transposon shared with the chromosome, or a plasmid present in two identical
copies) maps with MAPQ near 0 and is removed by the MAPQ filter, so no prediction can ever
be credited for it. Stage 5 measures this per isolate with `python/scorable_truth.py`:
each truth plasmid is tiled into windows (`SCORABLE_WINDOW_BP`, default 1000 bp, step
`SCORABLE_STEP_BP`, default 250 bp), the windows are mapped back to the reference with the
same minimap2 preset and filters as predictions, and a window counts as scorable only if
its retained alignment lands on its own origin. The result, `DATA_DIR/<sample>/truth_scorable.tsv`,
gives `scorable_plasmid_bp`, `recall_ceiling` (scorable / total plasmid bp, the largest
recall any tool could reach) and `ceiling_adjusted_recall` (TP within scorable bases /
scorable bases). A real contig spanning a repeat and its unique flanks does map uniquely,
so the window view is conservative for repeats longer than the window and blind to much
shorter ones. It is a diagnostic only; recall and F1 are unchanged. Disable with
`RUN_SCORABLE_TRUTH=0`.

**Reference-database overlap.** Most tools score contigs against a database of known
plasmids, or a model trained on one, built from the same public complete genomes PlasBench
uses as truth. A truth genome that was public before the tool's database was built may
already be inside it, so the tool can be "recognising" rather than inferring.
`python/flag_database_overlap.py` (stage 6) compares each truth assembly's release date
(the sample sheet's `truth_release_date`, else NCBI's `assembly_data_report.jsonl`, which
stage 1 now keeps) with each tool's database release date in
`config/tool_database_releases.tsv`, and labels every sample × tool pair
`possible_overlap`, `after_database`, `no_reference_database` or `unknown`
(`benchmark.database_overlap.tsv`). **Fill in `database_release_date` for the database
versions you installed**; until then every pair is `unknown`. The leaderboard reports
`n_possible_db_overlap`, `n_after_database` and `mean_f1_after_database` (F1 on samples the
database cannot contain). With `EXCLUDE_DATABASE_OVERLAP=1`, `possible_overlap` rows are
dropped before ranking (and the shared-sample rule then applies). This is a date-based
screen, not proof that a genome is in a database.

The screen is configurable (also in `plasbench ui`, Settings, which writes `config/local.env`):
`LEAKAGE_CUTOFF_POLICY=per_tool` (default, recommended) uses each tool's own database date;
`fixed_date` uses one `LEAKAGE_CUTOFF_DATE` (for example `2025-01-01`) for every tool that may
use a database, to ask "was this genome public before that date?". `LEAKAGE_DATE_BASIS` chooses
what "public" means: `earliest_public` (default: the earlier of the assembly release and the
first paired read run's year, read as 1 January), `assembly`, or `read`. A cohort sheet from
`plasbench import-contributed-cohort` carries `first_read_year`; a sheet without it behaves as
`assembly`. Reads can be public years before the assembly is released (957 of the 2,430
"2025-26" genomes in the contributed pool), so a deposit-year cutoff alone understates leakage.
The settings, and the counts they produce, are recorded in `run_manifest.json` and shown at the
top of the report's "Truth plasmids in tool databases" section.

## Base-level confusion matrix (positive class = plasmid)
Let `C` be the set of reference bases covered by predicted-plasmid alignments.
- **TP** = |{plasmid reference bases} ∩ C|
- **FP** = |{chromosome reference bases} ∩ C|
- **FN** = |{plasmid reference bases}| − TP

Then:
- **precision** = TP / (TP + FP) — the complement of chromosomal contamination;
- **recall** (completeness) = TP / (TP + FN) — fraction of true plasmid sequence recovered;
- **F1** = 2·precision·recall / (precision + recall).

Predicted sequence with no *retained* alignment is reported as `unmapped_pred_bp` and
is **not** counted as FP, because it cannot be attributed to a chromosome or plasmid
origin (it usually reflects mis-assembly or contamination). This includes sequence that
aligns but whose every alignment fails the length, identity, MAPQ or query-coverage
filters above — for example a chimeric or low-identity contig, or a repeat placed with
low MAPQ. Such output therefore lowers neither precision nor F1; read `unmapped_pred_bp`
alongside F1 rather than relying on F1 alone to expose noisy predictions.

Predicted sequence that *does* align, but only to a reference sequence absent from
`truth.tsv` (for example a contig the NCBI sequence report never classified), is a
different failure mode and is reported separately again as `off_truth_pred_bp`. It is
also excluded from FP for the same reason: it cannot be attributed to a chromosome or
plasmid origin, since truth has no label for that target at all.

### Zero-true-plasmid isolates: undefined ratios and negative-control metrics

An isolate with no true plasmid at all (`total_plasmid` = 0) makes recall and F1
mathematically undefined (0/0), and makes precision undefined too whenever nothing
was predicted (TP + FP = 0). PlasBench reports these as empty (`""`), never a
misleading `0.0` — a `0.0` would read as total failure for a tool that in fact
correctly abstained. Precision *is* still a real, defined number whenever something
*was* predicted on such an isolate (TP is always 0 there, so precision is exactly
0.0 — a genuine, meaningful "of what you predicted, none was correct").

The same rule applies to the binning metrics from `score_bins.py` (`bin_precision`, `bin_recall`, `bin_f1`, `lw_bin_precision`, `lw_bin_recall`, `lw_bin_f1` and the strict variants): on an isolate with no true plasmid they are empty, precision is 0.0 when something was binned, and the isolate does not enter the mean.

The converse case is **not** undefined. On an isolate that *has* true plasmid, a
tool that predicts nothing (empty output, or every alignment filtered out) has
recall 0 and therefore **F1 = 0**, even though its precision stays empty. Earlier
versions left F1 empty there, which silently dropped exactly the samples a tool
gave up on from its mean F1: a tool that abstained on every hard isolate could tie
a tool that was perfect everywhere.

Because such an isolate is the only kind that can directly measure a tool's
false-positive plasmid-calling behaviour (there is nothing true to recall, so
anything predicted is by construction a false positive), `score_plasmids.py` also
reports three fields specifically for this purpose, defined for every isolate but
most informative on a zero-true-plasmid one:
- **`isolate_specificity`** — the classic true-negative rate: the fraction of the
  isolate's chromosome correctly *not* claimed as plasmid (`1 − FP/total_chromosome_bp`).
- **`chromosome_fp_bp`** — raw false-positive base count (an explicit alias for FP,
  named for this negative-control context).
- **`fp_predicted_record_count`** — how many distinct predicted records contributed
  any false-positive coverage, a record-level complement to the base-level count.

These are never blended into the main precision/recall/F1 ranking; the leaderboard
carries them as a separate summary (`n_zero_plasmid_isolates`,
`mean_zero_plasmid_specificity`, `total_zero_plasmid_chromosome_fp_bp`) restricted to
isolates that actually have zero true plasmids.

## Plasmid-level recovery
In addition to base-level F1, PlasBench reports the number of true plasmid
replicons and the number recovered to at least the configured fraction of their
reference length (default 90%). `plasmid_recall` is the fraction of true
replicons meeting that threshold. `predicted_record_count` is intentionally a
sequence-record proxy, not a bin-level precision claim: tools differ in whether
they output one contig, multiple contigs, or one FASTA per plasmid bin.

### Graded plasmid-recovery completeness tiers (supplementary, never a ranking replacement)
`plasmid_recall` answers one question at one configured threshold: recovered, or not.
`score_plasmids.py` additionally computes each true plasmid's own per-plasmid
completeness fraction once (covered bp / reference length) and reports it against two
further FIXED bands, independent of `--plasmid-recovery-threshold`:

- **`plasmid_recall_ge50`** — fraction of true plasmids at least half covered.
- **`plasmid_recall_ge90`** — fraction of true plasmids at least 90% covered.
- **`complete_circular_plasmid_recall`** — fraction of the isolate's CIRCULAR true
  plasmids that are essentially fully covered (matching `merge_bin_metrics.py`'s own
  "essentially 1.0" convention for its perfect-recovery label) — the strictest
  per-plasmid claim this script makes. Only defined when circular-truth evidence was
  supplied at all (`--circular-plasmids`); reported as not-applicable, never a fabricated
  0, otherwise.

These fill a genuine gap between "any recall" and the whole-sample "Perfect reference
recovery"/"Strict reconstruction" labels (`merge_bin_metrics.py`'s `perfect_metrics()`,
which score every predicted base across the WHOLE sample at once, not one plasmid at a
time): a tool that gets every plasmid to 60% complete and one that gets half its plasmids
to 100% complete can land on the same `plasmid_recall` and the same `mean_f1`, yet
represent very different practical outcomes. None of these bands replace `mean_f1` as the
ranking metric or `mean_plasmid_recall` as the primary completeness figure; the HTML
report surfaces them in their own "Graded plasmid recovery" section, explicitly labeled as
supplementary.

For adapters that supply `pred_<tool>.bins.tsv`, PlasBench also performs
deterministic global one-to-one bin matching using a maximum-weight assignment,
not a greedy first-match rule. A bin is eligible for a truth plasmid only when
it reaches the configured completeness and purity thresholds. Bin
precision/recall/F1 use these assignments; split events count extra qualifying
bins for one truth plasmid, merge events count extra qualifying truth plasmids
for one bin, and chromosome-aligned bin bases are reported separately.
The same all-mapping diagnostic records repeat-associated ambiguity per bin.

### NMI and Variation of Information (supplementary, never a replacement)

Bin precision/recall/F1 above are computed only from the *matched* bin-plasmid
pairs the maximum-weight assignment picks — a tool that merges every plasmid into
one giant bin, or leaves plasmid sequence completely unassigned, is not
automatically penalised by that alone. `score_bins.py` additionally computes
**Normalized Mutual Information (NMI)** and **Variation of Information (VI)** over
a deliberately wider, bp-weighted contingency table: every predicted bin as a row,
every true plasmid as a column, plus two virtual categories — one
**singleton cluster per unassigned true-plasmid base** (sequence no bin covers was
placed with nothing; an earlier version pooled all such bases into one
`"__unassigned__"` row, so a single wholly missed plasmid matched that row one to one and
scored a perfect NMI, VI and ARI, corrected on 17 November 2026 and checked against a per-base
brute force in `test_bin_clustering_missed.py`) — and a
`"CHROMOSOME"` column for chromosome bp a bin wrongly claims. Chromosome bp no bin
ever claims (the correct, desired outcome for most of a bacterial genome) is
deliberately excluded, so the metric is not swamped by an enormous, uninteresting
"true negative" mass.

NMI uses the arithmetic-mean normalization (`2·I(X,Y) / (H(X)+H(Y))`, natural log),
matching scikit-learn's `normalized_mutual_info_score` convention so it can be
cross-checked against a familiar reference. A single-point-mass distribution on
both sides scores NMI = 1.0 (perfect agreement by construction); a single-point-mass
on only one side scores NMI = 0.0 (no information could be shared with the other
side's real variability) — the same convention scikit-learn uses. This means NMI
alone cannot distinguish a genuinely independent (random) assignment from a single
giant merged bin, since both collapse to the same zero-entropy shortcut; **VI's
unnormalized scale is what actually orders them** (a merged bin is a smaller
information loss than true independence). Both are reported together for exactly
this reason, and both are strictly supplementary — the leaderboard's ranking stays
on mean F1, never NMI/VI, and they are absent (`""`, never `0`) whenever the
contingency table is empty or the tool is not `binning_capable`.

## Structural and AMR evidence

### External evaluator cross-checks

PlasBench's native base, bin, split/merge, contamination, AMR, and QUAST
diagnostics remain the source of its native results. An external evaluator such
as PlasEval can be useful as a supplementary structural cross-check, but its
metrics must be archived with its exact version, command, truth definition, and
source citation using `plasbench import-external-benchmark`; they are not mixed
into `scores.tsv`, the native leaderboard, or operational recommendations.
This prevents a superficially similar metric from silently changing a published
rank. PlasEval integration becomes a first-class adapter only after its
versioned input/output contract and a regression fixture are available.

`circular_truth_plasmid_recovery` only says a circular *reference* plasmid was
covered. PlasBench does not infer closure from that fact. A source may supply
`pred_<tool>.evidence.tsv` with `record_id`, `evidence_type`, and
`evidence_value` for replicon, MOB, or independently supported closure evidence;
it is copied and displayed as source-reported evidence, not upgraded to proof.

AMR recovery runs only after `truth_amr.tsv` passes
`python/validate_amr_truth.py`. Curators must supply plasmid coordinates,
normalized gene and database identifiers, unique gene-copy identifiers, and a
database version. This preserves AMR context as independent truth evidence.

**Drafting AMR truth from reference annotation (opt-in).** Without a curated
`truth_amr.tsv`, `amr_gene_recall` is blank. `python/derive_amr_truth.py` turns the
AMRFinderPlus rows that `python/annotate_reference.py` already writes for each truth
reference into a **draft**, `truth_amr.draft.tsv`:

```bash
python3 python/derive_amr_truth.py --features data/<sample>/truth_features.tsv \
    --truth data/<sample>/truth.tsv --out data/<sample>/truth_amr.draft.tsv
```

The same command is `plasbench derive-amr-truth`. Setting `DERIVE_AMR_TRUTH_DRAFT=1` makes stage 2
write the draft for every sample automatically (default off).

The draft is never written to `truth_amr.tsv`, so the scorer cannot use it by accident
(the script refuses that output name). Every row is tagged `evidence_tier = auto_derived`.
Annotation runs on the reference, not on any tool's predictions, so the draft is not
circular with the tools being scored. Limitations: the annotation table has no gene
accession (`gene_id` is the gene symbol) and records the caller's version rather than
the AMR database version (`database_version` holds that caller version), so review the
draft and correct those fields before promoting it. Promotion is a deliberate step:
copy or rename the reviewed file to `truth_amr.tsv`, which must still pass
`validate_amr_truth.py`. Only AMRFinderPlus rows on PLASMID-labelled sequences are kept
by default (`--source` widens this), so overlapping databases are not counted as
separate gene copies.

### What long reads say about the structure of a truth replicon (advisory)

The six fields of the evidence record are declared or inferred from metadata. `python/truth_read_support.py` measures three of the facts behind them when long reads are available: whether reads cross the origin of a replicon and whether its end repeats its start (closure); whether reads cover an insertion sequence or resistance gene together with at least 1000 bp of flank on each side in one alignment, counting only flank that is unique in the replicon (spanning); and the long-read depth of the replicon against the chromosome (a band, not a pass or fail). It never edits the truth and nothing in scoring reads its tables (`truth_read_support.tsv`, `truth_read_support_loci.tsv`). The reads that built an assembly cannot validate it, so the evidence is labelled `consistency_only` unless an independent library is given. Thresholds are provisional (`config/truth_read_support.tsv`) and recorded in every output. See `docs/SEQUENCING_FOR_TRUTH.md` for what this does and does not verify.

`python/truth_amr_linkage.py` lays the evidence for each resistance gene on a reference out as a ladder: the gene is on the reference; it sits on a plasmid; the plasmid is closed by reads; reads span the gene with unique flank on both sides; and the reads are independent of the assembly. The table (`truth_amr_linkage.tsv`) names the rung each gene reached and why it stopped; with reads that may have built the assembly the top rung is never reached. `python/truth_locus_slices.py` cuts the reads around each locus into `data/<sample>/locus_slices/` for checking a call by hand. Neither changes a score, rank or tier.

### Chromosomal genes, reading frame and closed plasmids on the tool side (advisory)

Three further descriptive checks per tool and isolate, none of which changes a score or a rank. `amr_chromosomal_leak.py` counts chromosomal resistance-gene calls of the reference annotation that a tool reports as plasmid-borne (`leaked_into_prediction`; a record shared with another replicon is counted apart; the rate is blank when the isolate has no chromosomal gene). `amr_gene_integrity.py` reads the CIGAR of the alignment that covers a recovered gene copy and reports `intact`, `frameshift` or `not_covered`. `circular_recovery.py` reports whether each truth plasmid came back as one record and, for tools that write a `circular=` flag, whether that record is flagged closed; a tool that writes no topology gets a blank, not a no. They rest on the alignment to the reference and on its annotation, and are only as good as both.

### Recovery by replicon and mobility type (descriptive, non-ranking)

Pooled F1 cannot say *which kinds* of plasmid a tool misses. `score_plasmids.py`
writes an additive side file, `results/<sample>/<tool>.per_plasmid.tsv` (one row per
true plasmid: length, covered bp, completeness, recovered at the configured threshold).
It never changes `scores.tsv`. `python/stratify_recovery.py` joins it to the replicon
(Inc/rep) and relaxase (MOB) labels in `data/<sample>/truth_features.tsv` written by
`annotate_reference.py`. Stage 6 (`scripts/06_aggregate.sh`) runs it automatically and
writes `benchmark.recovery_by_replicon.tsv`; a failure there only warns. Its fractions cover
the runs that produced a prediction: a failed or skipped run contributes no plasmid (unlike the
ranking, which scores a failure as zero), so read them with each tool's failure count. It can also
be run by hand:

### The metric registry and the evaluation ladder

`config/metrics.tsv` lists every metric with its ladder rung (detection, sequence recovery, binning, sequence reconstruction, biological validity, plus computational efficiency beside the ladder), the tool types it applies to, its inputs, whether it ranks tools, its evidence grade (published definition, defined by PlasBench, unvalidated estimate, not available), the table and column that hold it and its limitations. The ranking metrics are exactly the pre-registered endpoints (base F1 for classifiers, length-weighted binning F1 for short-read reconstruction, CPRR for long-read and hybrid reconstruction). `python/metric_registry.py` validates the file; `test/test_metric_registry.py` and `test/test_metric_wiring.py` check it against the glossary, the scorecard and the demo output.

### Truth-label audit (advisory)

Also available as `plasbench audit-truth-labels`; shown in the report's "Truth-label audit" section.

`python/audit_truth_labels.py` (run by `scripts/06_aggregate.sh`) cross-checks every
truth sequence's PLASMID/CHROMOSOME label against replicon and MOB evidence in
`truth_features.tsv` and writes `benchmark.truth_label_audit.tsv`. Findings:
`chromosome_with_plasmid_markers` (candidate chromid or integrated plasmid),
`plasmid_without_markers` (candidate mislabel, or a cryptic plasmid the databases do not
know), `consistent`, and `not_evaluated`. A second column, `flags`, adds: integrated_plasmid_candidate, chromid_candidate, secondary_chromosome (>= `CHROMID_MIN_BP`, default 350 kb), large_plasmid (>= `LARGE_PLASMID_BP`, default 500 kb), multi_replicon_plasmid, marker_free_plasmid, multimer_<k>x, collapsed_repeat_candidate and low_depth_region. The flags are heuristics to look at, never relabels. Absence of a marker is reported only when both
the replicon and MOB callers ran according to `annotation_provenance.json`; otherwise the
result is `not_evaluated`. The audit never edits `truth.tsv` and never changes a score.

`python/truth_marker_overlap.py` writes `benchmark.truth_marker_overlap.tsv`: for every tool that uses a reference database and every marker caller behind the truth labels (`config/truth_marker_databases.tsv`), whether the database is the same (`yes`), possibly overlapping in content (`possible`), not shared (`no`) or unknown. MOB-suite tools share the MOB-typing database with the truth evidence. It is a name-level screen, not a sequence-level proof (that is the database-leakage analysis).

`python/truth_exclusion_sensitivity.py` writes `benchmark.truth_exclusion_sensitivity.tsv` (stage 6, after rank sensitivity; also shown in the report's Truth labels tab): the mean base-level F1 of every tool under the NCBI labels (no exclusion, the pre-registered primary) and under the evidence labels (marker-free plasmids and other ambiguous replicons excluded), the rank change, whether the top tool changes, and the mean change for tools that share a database with the truth markers against those that do not. This answers whether the replicon-database exclusion favours replicon-based tools by construction. It covers base-level F1 only; the reconstruction headlines are not re-scored under another truth. Advisory: it never changes a score or a rank.

```bash
python3 python/stratify_recovery.py --results-dir results --data-dir data \
    --out results/benchmark.recovery_by_replicon.tsv
```

It appears in the HTML report as "Recovery by replicon and mobility type". Runs scored
before the side file existed produce no rows until they are re-scored.

One row per (analysis track, tool, label type, label): `n_plasmids`, `n_samples`,
`mean_completeness`, `recovered_fraction`, `underpowered`. Tracks are never mixed. A
plasmid with several labels counts once in each. A plasmid in an annotated sample with
no label of that type is `untyped`. A plasmid in a sample with **no** annotation file is
skipped rather than called `untyped`, because its callers never ran and an absence was
not measured. Groups smaller than `--min-plasmids` (default 5) are flagged
`underpowered`; with the current small cohorts most will be, so treat this as a way to
spot patterns worth investigating, not as a ranking.

## Research design: endpoints, reference standard and species balance

These rules are pre-specified. Set every threshold in `config/config.sh` before a run
and do not tune it afterwards.

### Endpoints

Plasmid reconstruction from a fragmented assembly has three parts, scored separately
and reported together:

| Outcome | What it measures | Metric |
|---|---|---|
| Detection | Is plasmid sequence called plasmid? | base-level precision, recall, F1 (classification) |
| **Binning** (primary) | Are a plasmid's contigs grouped together, and only with each other? | **length-weighted binning F1** |
| Reconstruction | Is each truth plasmid recovered whole, alone and accurately? | Correct Plasmid Reconstruction Rate (CPRR) |

**Primary endpoint: length-weighted binning F1** (`lw_bin_f1`, `python/score_bins.py`).
Predicted bins and truth plasmids are paired one-to-one by a Hungarian match that
maximises aligned plasmid bases. Recall = bases placed in the correct (matched) bin /
all truth-plasmid bases; precision = those bases / all bases the tool's bins align to
(chromosome, other plasmids and unmatched bins count against it). It is computed per
isolate and averaged across isolates. The older count-based `bin_f1` (matched bins /
bins) is kept for continuity but is not a headline: a tiny correct bin counts as much
as a 200 kb plasmid there. Clustering statistics (NMI, VI) remain supplementary
because they can ignore contig length and misrepresent repeats.

**Secondary endpoint: CPRR** = correctly reconstructed truth plasmids / all truth
plasmids. A plasmid counts only if all of these hold for its matched bin:
identified (matched); covers >= `CPRR_MIN_COVERAGE` (0.95) of the plasmid; the plasmid
is >= `CPRR_MIN_SHARE` (0.95) of the bin's aligned bases (no chromosome contamination or
merged plasmids); no other bin holds a substantial part of it (not split); and, only
for truth not polished with the benchmark's own reads, alignment identity >=
`CPRR_MIN_IDENTITY` (0.99). Per-plasmid verdicts are in `<tool>.cprr.tsv`. CPRR is
pooled over plasmids, with a confidence interval from resampling whole clusters,
because plasmids from one isolate are not independent. Circular closure of the
prediction is reported separately (`complete_circular_plasmid_recall`) and is not
part of CPRR, since most tools do not report topology.

**One primary endpoint per task, on every input track.** There is no track-specific exception: classification is ranked on base-level F1, binning and reconstruction on length-weighted binning F1 (`lw_bin_f1`), and sequence reassembly on isolate-level CPRR (`sample_cprr` = correct plasmids / truth plasmids for each isolate, with the same identity rule), averaged across isolates like any other ranking metric so the species macro-average, cluster bootstrap and paired tests apply unchanged (`headline_design.ranking_metric()`; `config/prereg.tsv` `primary_endpoint` and `primary_endpoint_reassembly`). CPRR is the key secondary endpoint of the binning task and the primary endpoint of the reassembly task. An earlier design ranked long-read and hybrid reconstruction tools on CPRR by input track (`primary_endpoint_long_read`); that row was replaced when the three tasks were separated, so a long-read binner is ranked on binning F1 and a long-read reassembler on CPRR.

**CPRR robustness and weighting** (descriptive; never change a rank):

- *Threshold sweep.* `score_bins.py` counts correct plasmids with the coverage and
  bin-share criteria both set to each value from 0.80 to 0.99 (step 0.01;
  identification, not-split and identity unchanged). `benchmark.cprr_threshold_sweep.tsv`
  gives pooled and isolate-weighted CPRR at each threshold; the leaderboard's
  `cprr_auc` is the normalised trapezoid area under the pooled curve, so no single
  cut-off decides how a tool reads.
- *Isolate weighting.* `cprr` pools plasmids; `cprr_isolate_mean` averages per-isolate
  rates, so isolates with many plasmids cannot dominate. Both are reported.
- *Strata.* `benchmark.recovery_by_replicon.tsv` adds `cprr` and `n_cprr_assessed` per
  size band, replicon, MOB type and AMR carriage, and `benchmark.reference_tiers.tsv`
  adds pooled CPRR per reference tier, so a tool cannot look strong only on small,
  simple plasmids.

**Evaluation tasks.** Three different questions, each ranked on its own and never against another. The task of a tool is the `evaluation_task` of its row in
`config/tool_capabilities.tsv` (`binning_capable` no longer decides it; it only says whether the tool's output is a set of per-plasmid units that the bin metrics can score).

| Task | Question | Tools (examples) | Primary endpoint |
|---|---|---|---|
| `classification` | Is this sequence plasmid-derived? | Platon, geNomad, PLASMe, RFPlasmid, PlaScope | base-level F1 (also MCC, precision, recall) |
| `binning_reconstruction` | Are the existing contigs grouped into the right plasmids? | MOB-recon, gplas2, PlasBin-flow, Flye + MOB-recon | length-weighted binning F1 (also bin precision and recall) |
| `sequence_reassembly` | Is the plasmid sequence itself produced, completely and accurately? | plasmidSPAdes, Plassembler, Hybracter, plsmd | isolate-level CPRR (also completeness, identity, plasmid-level recovery) |

A tool is never scored zero on a task it does not attempt, and the tasks are never pooled. Before this change (v0.4.0 and earlier) the task was decided by `binning_capable` alone: plasmidSPAdes, which
reassembles, was ranked as a classifier, and Plassembler, Hybracter and plsmd, which also reassemble, shared one reconstruction track with the binners. A reassembler's records are
its own bins (`adapt_plasmidspades.sh` writes each contig as its own bin), so it is bin-scored and gets a CPRR. From short reads complete recovery is rare, so a reassembler's CPRR
can floor out there; binning F1 is reported beside it. Input tracks (short-read, long-read, hybrid) stay separate as before.

### Reference standard

**Provenance** (`python/truth_provenance.py`, stage 6) classifies each truth assembly
as `long_read_only`, `long_read_first_hybrid`, `short_read_first_hybrid` or
`unknown`, and records whether it was polished with the benchmark's own Illumina reads
(`truth_polish_reads`). Values come from the sample sheet when set, else PlasBench's
own truth source (self-built truth is Unicycler, i.e. short-read-first), else NCBI's
recorded assembly method and sequencing technologies. Derived values are heuristics
and are labelled as such; set the sheet columns to override them.

**Evidence record** (additive, stage 6). Beside the tier, each reference carries six evidence fields: assembly technology, circularity evidence, long-read support, replicon/MOB evidence, structural integrity and independent validation, each marked `declared` (sample-sheet column), `inferred` (NCBI metadata or `truth_labels.tsv`) or `unknown`. The tier is derived from them and never replaces them: an unknown value never demotes a reference, an explicit adverse value (`read_support` none, `structural_integrity` unresolved_repeats) caps a Tier-1 reference at Tier 2 and says so in `tier_reason`. `evidence_recorded` counts the known fields.

* **Short-read-first hybrids are not headline truth.** Their structure comes from the
  same Illumina assembly graph the tools use, so truth and tools share repeat-resolution
  errors.
* **Long-read-first truth polished with the benchmark's reads is acceptable for
  labelling** (contigs are assigned at about 95% identity, so residual polishing errors
  do not change labels), **but not for base-level accuracy.** The CPRR identity
  criterion is dropped for such truth (`base_level_metrics_valid = no`).

**Reference tiers.** Tier 1 = long-read-first or long-read-only, independent of the
benchmark reads, cohort tier A, evidence-checked labels. Tier 2 = long-read-first but
failing a Tier-1 condition. Tier 3 = short-read-first, unknown provenance or cohort
tier C (provisional). The headline uses tiers <= `HEADLINE_MAX_REFERENCE_TIER` (2), and by default
(`HEADLINE_REFERENCE_INDEPENDENCE=independent`) only those references independent of the
benchmark reads: reference quality (the tier) and independence are separate variables
(`reference_quality`, `evaluation_independence`, `reference_group` in the provenance table). A tier-2 reference
polished with the benchmark's own reads is partially independent and enters only the sensitivity analyses
(`benchmark.reference_independence.tsv`: each tool's mean and rank on each evaluation-independence class, and the
change from the independent class); the headline design table records the composition;
`benchmark.reference_tiers.tsv` and the report's tier-sensitivity chart show results by
tier. When no sample reaches tier 2, the **primary analysis is unavailable**: the same numbers are
computed on all samples but are labelled provisional (`primary_status` and `population` in the leaderboard,
`primary_status` in `benchmark.headline_design.tsv`, a banner in the report) and are not the headline.
`ALLOW_PRIMARY_FALLBACK=1` keeps them as the headline with the warning.

**Statistics validation** (`simulate_validation.py`). Scenarios: balanced, unbalanced, dominant and heavy studies; within-study correlation; missing outputs and resource failures (per isolate and whole studies); a dominant species with the stratified functions; Holm over 6 and 15 comparisons. Results are grouped by the number of independent studies; `by_studies()` marks a number 'supported' only for a full run with no shortfall, and `overall_status()` keeps the procedures provisional otherwise. The committed full run (docs/stats_validation/, 86 scenario rows, 1,000 replicates each, production resampling counts, seed 20261114, all three interval methods and the leaderboard rule) found: the paired tests and the Holm adjustment are calibrated in every structure; the cluster-robust t interval covers 94-96% of a nominal 95% with balanced or moderately unbalanced studies but only 64-79% when one study holds about 60% of the isolates or two hold 80%. The leaderboard therefore falls back to the percentile cluster bootstrap when one study holds more than 30% of the isolates (`PLASBENCH_DOMINANT_SHARE`), which lifts coverage there to 87-91%: better, still below 95%. A dominant species (stratified) reaches 88-93%. No method is adequate for every structure, so the statistical procedures stay provisional and intervals from a cohort dominated by one or two studies are optimistic.

**Reference quality and evaluation independence** (`truth_provenance.py`; separate columns `reference_quality` and `evaluation_independence`, with `independence_reason`).
Quality is the tier (validated / partially validated / provisional). Independence is derived from the assembly strategy and the polishing reads: independent = long-read-only or
long-read-first with polishing none or independent; partially independent = long-read-first polished with the benchmark's reads (or unrecorded); dependent = short-read-first
hybrid; unknown = unrecorded strategy. The primary analysis requires both: its **reference quality** is within the tier limit (`HEADLINE_MAX_REFERENCE_TIER`, default 2: validated or partially validated) AND its **evaluation independence** is `independent` (`HEADLINE_INDEPENDENCE`). Independent means long-read-only or long-read-first truth polished with no reads or reads independent of the benchmark; partially independent is long-read-first truth polished with the benchmark's own reads (or unrecorded); dependent is a short-read-first hybrid; unknown is an unrecorded strategy, never assumed independent. The qualifying references must come from at least `HEADLINE_MIN_CLUSTERS` (default 5, the interval minimum) independent clusters (BioProjects or clonal groups), counted over the qualifying references only. Sensitivity analysis 1 adds partially independent references; sensitivity analysis 2 uses every reference; dependent and unknown references never enter the primary analysis. If the primary analysis is unavailable the ranking is shown as provisional, never as the headline. `benchmark.reference_independence.tsv` gives each tool's ranking metric per class; a provenance table written before the column existed is classified from its strategy and polishing columns.

**Evidence-based labels** (`python/label_truth_evidence.py`, stage 2). Source labels
are confirmed with evidence, never assigned by size:

* CHROMOSOME: source-labelled chromosome with rRNA genes (barrnap), or the largest
  replicon with no plasmid marker.
* PLASMID: source-labelled plasmid with at least one plasmid marker (replicon/Inc type
  or MOB relaxase from MOB-typer/PlasmidFinder, or a Mash match to the plasmid
  reference sketch), no rRNA genes and, when the isolate's long reads are staged,
  long-read depth >= `TRUTH_MIN_LONG_READ_DEPTH` (small plasmids lost in long-read size
  selection are short-read-only evidence).
* AMBIGUOUS: anything with conflicting or missing evidence -- chromids and secondary
  chromosomes without rRNA, plasmid-labelled replicons with rRNA, marker-free plasmids,
  short-read-only plasmids.

AMBIGUOUS replicons are removed from `truth.scored.tsv`, which scoring reads, so
predictions on them are neither credited nor penalised (`off_truth_pred_bp`).
`truth.tsv` stays complete. `truth_labels.tsv` records the evidence per replicon. If
the marker callers did not run, source labels are kept and every row says
`evidence_status = not_evaluated`. Caveat: plasmid markers come from the same kinds of
databases many tools use, so labelling favours known plasmids. `marker_free` counts the
plasmids excluded for lack of a marker (`marker_free_plasmids` in the provenance
table), so this stratum is reported rather than hidden.

### Species balance and independence

The ranking score is the **mean of per-species means** over species with at least
`MIN_SPECIES_CLUSTERS` (20) independent clusters, so one over-represented species
cannot dominate. Smaller species are described only (`benchmark.species.tsv`). When no
species qualifies, the pooled mean is used and labelled `pooled`. A **cluster** joins
isolates that share a BioProject/study or a clonal group (`python/clonal_groups.py`:
the sample sheet's `clonal_group`, e.g. ST or cgMLST cluster, else single-linkage
whole-genome Mash distance <= `CLONAL_MASH_DISTANCE`). Bootstrap CIs resample clusters
within each species, and paired permutation tests flip whole clusters, so clonal
isolates count once.

**Cohort size.** Size the cohort by power, not convenience. For a paired comparison,
n ~ (z_(1-alpha/2) + z_(1-beta))^2 * (sigma_d / delta)^2 non-clonal isolates per
comparison stratum, where sigma_d is the SD of per-isolate metric differences from a
pilot and delta the smallest difference worth detecting (about 71 for sigma_d = 0.15
and delta = 0.05 at alpha = 0.05 and power = 0.8, plus about 15% for non-parametric
testing). Aim for at least five species, with no species above about 30% of isolates.
`validate_cohort.py` prints `COHORT COMPOSITION WARNING` lines when a cohort falls
short. These are advisory: a cohort scoped to one genus is legitimate if its
conclusions are scoped the same way.

## Evidence coverage of a reads-only isolate

`python/evidence_coverage.py` compares an isolate without a reference with the
scored isolates of the same analysis track, using only values knowable without a
reference and measured the same way on both sides: organism and Gram group from
the sheet; size, contig count, N50 and GC of the isolate's own stage 3 assembly;
read depth as paired read bases over that assembly length (not over the
reference, which `observed_depth.tsv` uses; only its `read_bases` column is
read). Derived isolates (`parent_sample_id`) count once. The ranges are the
observed minimum and maximum, a deliberately coarse envelope: they do not
describe density inside the range, and the dimensions are judged one at a time,
so a combination never seen together can still be `within`.

## Reference-free evidence (descriptive)

`python/reference_free_evidence.py` records what can be observed about the
predictions for an isolate with no reference. Every value is at bin level and
comes from files already present. Agreement is the PlasEval-style dissimilarity
of `bin_agreement.py` between two tools' bins over the isolate's own contigs,
averaged over the other eligible tools; a tool whose output is not made of those
contigs is not compared. Depth consistency is the length-weighted coefficient of
variation of contig depth within a bin of two or more contigs, from the assembler
headers. A bin is graph-closed when every segment end of its contigs has a link to
another segment of the same bin (a self-link closes a single circular contig); a
bin whose contigs the graph does not name is not assessed. Content counts the loci
the annotation callers report on the predicted FASTA, blank when no caller ran.

Four further observations were added on 28 December 2026 (`python/reference_free_checks.py`, `REFERENCE_FREE_CHECKS`, default on). **Read mapping:** the first
`REFERENCE_FREE_MAP_MAX_PAIRS` read pairs are mapped back onto each predicted FASTA (`minimap2 -ax sr`, primary alignments; a read with MAPQ 0 adds no depth). The depth
of 250 bp windows gives `window_depth_cv` (length-weighted over records of at least two windows) and `low_depth_window_fraction` (windows under a quarter of their
record's median, for records with a median depth of at least 2); `uncovered_fraction` is the share of bases with no read, and `discordant_pair_fraction` the share of
read pairs mapping to one record without the aligner's proper-pair flag (a mate that is unmapped or on another record is not assessed). **k-mer support:** Merqury-style
but restricted to the prediction's own canonical 21-mers, counted in the first `REFERENCE_FREE_KMER_MAX_PAIRS` pairs (Merqury and meryl are not needed).
`kmer_qv` is -10 log10(1 - (found / total)^(1/21)), reported as a `lower_bound` when every k-mer was found. With `m` the median read multiplicity of the k-mers that
occur once in the prediction (at least 100 such k-mers and `m` >= 3, else blank), `kmer_collapsed_fraction` is the share of those whose reads show at least 1.5 `m`
(a second copy the prediction does not hold) and `kmer_excess_fraction` the share of k-mers that occur more than once in the prediction whose reads show less than
1.5 `m`. 1.5 is halfway between one copy and two; a shared repeat on the chromosome makes `kmer_collapsed_fraction` high, which is the limit short reads cannot
resolve. **Core genes:** prodigal (`-p meta`) proteins searched with hmmsearch (E <= 1e-10) against the phylogenetic marker HMMs of CheckM's data
(`checkm/hmms/phylo.hmm`): distinct markers, proteins and records hit. **Consensus:** `benchmark.reference_free_consensus.tsv`, per contig placed by at least one
of the tools whose bins name the isolate's own contigs (`agreement_class`, and `flag = uncertain` for a contig only one tool placed that carries an AMR gene or an
insertion sequence; only those contigs are annotated). Read mapping is circular for tools that use read depth (`read_depth` in `config/tool_evidence_use.tsv`); no
declaration of what each tool does with k-mers or marker genes has been recorded, so those metrics are `unknown`, never independent. These metrics enter the
hidden-reference test below like the others. On the Klebsiella isolate `ng_samn62266361` (one real run, eight tools, 500,000 read pairs) the table was written
in 7.5 minutes, PlasFlow's prediction was the only one with a marker gene, and plasmidID's prediction had a `kmer_excess_fraction` of 0.67 (overlapping reference-based
sequences): that shows the metrics run and differ between tools, not that they measure accuracy.

None of it is a measure of correctness. Each metric carries whether the tool itself
uses that evidence, because a marker-based tool agrees with marker evidence by
construction, and depth-based binners are expected to produce depth-consistent bins.
The flag comes from `config/tool_evidence_use.tsv`: `yes` or `no` only with a quotation
and link from the tool's documentation or paper, otherwise `unknown`, which is never
treated as independent.
The metrics are reported side by side and never combined. Whether any of them tracks
accuracy has to be shown by hiding the reference of isolates that have one and
comparing (within-isolate rank correlation with bin F1, across tools); until that is
done they are descriptions.

### Hidden-reference validation (the gate)

`python/hidden_reference_validation.py` does that comparison offline, on isolates that have a reference. The evidence is built from the assembly,
bins, graph and predicted sequences only (no truth file is opened; a test checks this) and the scores are joined afterwards. For each isolate and
metric it takes the Spearman correlation across tools between the metric and `bin_f1`, so isolate difficulty cannot create a correlation. Isolates are
resampled by independence cluster (bioproject, else source study). The clusters are split once by a rule fixed in advance (sha256 of the cluster label,
odd = held out). A metric is `validated` only when the discovery and held-out intervals both exclude zero with the same sign, each half has at least 10
clusters, and the held-out isolates cover at least 3 organisms. Otherwise the row says why: `not_validated`, `not_replicated`, `too_few_clusters`,
`too_few_species` or `no_data`. It is reported for all tools, for tools that do not use that evidence (`no` in `config/tool_evidence_use.tsv`) and per
organism; a metric may sit beside a tool only when it is `validated` for both of the first two. Many metrics are tried, so a single `validated` row is
a lead to repeat on a new study, not proof. The provenance file also carries `cohort_status` (`no_scores`, `too_few_clusters`, `no_evidence`, `evaluated`), so an empty table is never read as a pass. On `results_real_cohort1` (10 isolates, 4 bioprojects in its power table, and no per-isolate bins or graphs kept) the answer is `too_few_clusters`: each half needs 10 clusters, so 20 are needed.

## Accuracy per unit of compute (descriptive)

`python/cost_accuracy.py` puts accuracy and cost in one table per analysis track, task and tool (`benchmark.cost_accuracy.tsv`). The endpoint is the leaderboard's own ranking metric;
a failed run scores 0 and its compute still counts; a completed run with no score is left out. Compute is runtime x threads (from `tool_run_resources.tsv`) in thread-hours.
`endpoint_per_thread_hour` is the sum of the endpoint over the sum of the compute, with a 95% percentile interval that resamples whole studies (at least 5 independent clusters).
As in the ranking, a result flagged as possibly in the tool's own database is left out while `EXCLUDE_DATABASE_OVERLAP=1` (counted in `excluded_database_overlap`); a reused result has no recorded runtime and is counted in `runtime_missing`.
`dominated_by` compares only tools measured on the same isolates, and lists those that are at least as accurate, no more costly and no larger in median peak memory, and strictly better on one. It is a description, not a
recommendation, and no scorer, ranking or recommender reads it. `results/run_hosts.tsv` records the machine (CPU model, cores, memory, OS; the host name is only hashed), and the table
says how many hosts were seen, because runtimes from different machines are not comparable. Runtimes are recorded in whole seconds, so a tool that costs under 5 thread-seconds per isolate (the trivial baseline reads 0 or 1 s) gets no ratio and the status `cost_below_resolution`; its accuracy and cost are still shown. On cohort 1 the baseline's ratio had come out at 14,620 per thread-hour.

## More strata for recovery (descriptive)

`python/is_content.py` (stage 6, only when an IS caller ran) describes the reference plasmids themselves in `benchmark.is_content.tsv` and `benchmark.is_diversity.tsv`. Family names are ISEScan's; Shannon is -sum(p ln p) and Simpson 1 - sum(p^2) over copies by family, per plasmid only with at least 5 copies; a value that was not measured is blank. These are annotated loci, so they depend on the callers and their versions.

**What tools keep** (`plasbench analysis is-retention`, `python/is_retention.py`, stage 6, `benchmark.mge_recovery.tsv` (one row per reference locus and tool, keyed by the `feature_id` of the catalogue), `benchmark.is_retention_*.tsv` and `benchmark.is_linkage.tsv`). Each IS copy of a reference plasmid is followed into each tool's predictions through the stage 5 alignments. Alignments of one record that lie within `join_gap_bp` on both sequences form a chain; a predicted base is credited once. Outcomes: **joined** (one chain covers at least `full_coverage` of the copy and `flank_bp` of sequence on both sides), **one side joined**, **unjoined**, **truncated**, **unplaceable** (a sequence matches but its location cannot be told apart) and **missed** (including every copy of a failed run, and every copy whose best alignment chain covers under `lost_below`, 5 %, of it). The thresholds are in `config/is_retention.tsv` and the joined share is also given at other flank lengths and coverages. Boundaries are the truth bases missing at each end, in the element's orientation, measured from the alignment. Placement says whether the record sat in the bin matched to the copy's plasmid, another plasmid's, an unmatched predicted plasmid or none. A resistance gene within 1 kb of an IS is **linked** only when one chain holds both in the truth's order and orientation; a shared bin is not linkage. Intervals resample whole studies, paired tests use the plasmids both tools were assessed on with Holm adjustment, and fewer than 5 plasmids is flagged underpowered.

**Repeat-aware evaluation** (`plasbench analysis repeat-aware`, `python/repeat_aware.py`, report section `repeat-aware`; thresholds in `config/repeat_aware.tsv`, fixed before results). Reference IS copies are grouped by sequence similarity (identity at least 0.95, coverage at least 0.90), not by family label. A copy is *fully recovered* only when it sits on one record with unique flank on both sides; *potentially collapsed* only when the tool returned fewer regions than the reference has copies; otherwise a copy that fits several places is *ambiguous*, which is never counted as a tool failure. *Measured limit:* on 130 simulated plasmids assembled with SPAdes the collapse call fired on none of the 103 collapsed or broken repeats, while "any copy not fully recovered" flagged 79 % of them with no false alarm in the 27 resolved plasmids; collapse rates are lower bounds ([`docs/validation/REPEAT_COLLAPSE.md`](validation/REPEAT_COLLAPSE.md), reproduced with `test/validation/validate_collapse.py`). Windows of 1, 5 and 10 kb around each IS are compared with length-matched control windows. Resistance genes are followed by sequence; a gene and an element in one bin are *same bin, not linked*, and only one record holding both is physical linkage. Plasmids are stratified by reference IS burden (none, 1 to 4, 5 or more); intervals resample isolates; paired tests are permutation tests with Holm adjustment; logistic and linear fits use isolate-clustered errors and are exploratory below 10 isolates or 10 events. These are associations, not causes, and nothing here changes a primary score or rank.

**Maps of the mobile elements** (`python/report_mge_maps.py`, report section `mge-maps`, input `benchmark.mge_map_blocks.tsv`). For the most insertion-sequence-rich reference plasmids (at most 24; the tables hold the rest), the reference is drawn as the top row and each tool as a row on the same coordinates: insertion sequences as arrows coloured by family, resistance genes within 1 kb of one in red, curated composite transposons bracketed, each tool's aligned records as blocks (the alignment chains of `is_retention.py`, so the join gap applies) and a frame round every copy in the colour of its outcome. A circular map shows the same and a click lists each tool's outcome for a copy. A structure view draws each curated composite transposon as left copy, cargo and right copy per tool; the cargo line is solid when one record of the tool covers all of it. A tool with no aligned record on a plasmid is labelled as such. The maps are drawn from the reference catalogue and the alignments, never from an annotation caller's view of the reconstruction, and they change no score or rank. Elements written by `import-mefinder`, `import-integronfinder` or `import-conjscan` carry the note "not curated" in `source`; the catalogue records them as `review_status = caller_prediction`, validation `automated` and moderate confidence at most, so a caller's output is never taken for curated truth.

**Mobile element context** (`python/is_context.py`, `benchmark.mge_structural_preservation.tsv` and related). Composite and unit transposons, integrons, gene cassettes, ICEs and IMEs are reported only where curated in `data/<sample>/truth_mobile_elements.tsv` (`sequence_id`, `start`, `end`, `element_type`, `name`, `parent`): preserved in one record (so its order and orientation are the reference's), partially preserved, broken, missing or unplaceable, with cassette order for integrons. The nearest gene within 5 kb on each side of every IS copy is checked for staying with it. Replicons and mobility are listed beside each plasmid's IS families. Elements on both a plasmid and the chromosome are listed with copy numbers and a sequence similarity (matching bases by Python's `difflib`, not an aligner's identity); chromosomal copies are only found when the IS caller searched the chromosome (`ISESCAN_SCOPE=all`). Chromosomal elements are outside the plasmid benchmark. None of these tables changes a score or a rank. They are exploratory: reference annotation comes from callers that can be wrong or incomplete.

**Reference catalogue** (`python/is_truth.py`, stage 6, `benchmark.truth_mge_features.tsv`, `arg_mge_links`, `mge_context`, `mge_provenance`). Built from the reference annotation alone, so it can be checked before any tool is judged. Each IS locus or curated element on a plasmid has a `feature_id` (a hash of isolate, sequence, type, name and coordinates, the same in every run) and a confidence: **high** (curated, or both IS callers), **moderate** (one caller), **uncertain** (the caller marked it partial, or it touches the end of a sequence that is not circular). One element reported in two pieces at both ends of a circular plasmid is one copy, written with a negative `start` and completeness `split_at_origin`. Strand and completeness come from ISEScan (`strand`, `type`) and from the BLAST hit for ISFinder (complete at 99 % of the element or more); annotations made before these columns existed leave them blank. Distances to resistance genes cross the origin of a circular plasmid. Diversity is given only for a plasmid with at least 5 IS copies.

**Confidence, boundaries and reproducibility.** A copy whose reference call is uncertain is assessed but counted only in the `uncertain_annotation` rows: it is in no headline rate, family, stratum or boundary figure. The recovery rates of `is_retention_summary` are pooled over assessed copies: recovered (any outcome with sequence at the locus), full length (joined, one side joined or unjoined), truncated, unplaceable and missed; `joined_fraction` stays the per-plasmid mean with its interval. `benchmark.mge_boundaries.tsv` summarises the reference bases missing at each end. `benchmark.arg_mge_pairs.tsv` is the paired, Holm-adjusted test of the linked share between tools. `benchmark.mge_run.tsv` records the PlasBench version and commit, resolver and evaluation settings, alignment filters and input checksums; `mge_provenance` records caller and database versions, with the SHA-256 of a user's ISFinder FASTA. An element split at the origin of a circular plasmid is one copy everywhere.

**Curated elements.** Composite transposons are never inferred. `python/is_curate.py` lists candidate pairs with their evidence and checks a curated table; the written criteria, the 16 December 2026 curation of the census genomes (14 accepted, 64 rejected, 14 unresolved) and its limits are in docs/MOBILE_ELEMENT_CURATION.md. A person's review is applied with `is_curate.py apply-review` (`accept` = `reviewed`; `change` = element type `resistance_island`, `reviewed_changed`, moderate; `ambiguous` = `reviewed_ambiguous`, uncertain and kept out of headline figures); a resistance island is scored for structure like a transposon but is not counted as a composite transposon (the 17 December 2026 review of the 14 curated structures is in docs/MOBILE_ELEMENT_REVIEW_2026-12-17.md). Curated rows carry `review_status`: until a person sets `reviewed`, the catalogue gives the element moderate confidence.

**Linkage, placement and strata** (`is_retention.py`). `benchmark.arg_mge_preservation.tsv` is, per tool and family, the share of resistance gene and IS pairs within 1 kb that one record still holds, averaged per plasmid with a study-resampled interval; unplaceable pairs are left out of the share and counted beside it. `benchmark.mge_placement.tsv` counts copies in the own, another or an unmatched plasmid bin, in no bin, or in several bins, and chromosomal copies reported as plasmid. `benchmark.mge_stratification.tsv` splits the joined share by reference plasmid descriptors fixed before any result: copies (1-4, 5+), density (below 1, 1-2, 2 or more per 10 kb), families (1, 2+), a repeated element, a resistance gene within 1 kb, and a curated composite transposon (`not_curated` where nothing was curated). The strata overlap, no test is run on them, and they are exploratory. A composite or unit transposon with two or more IS copies is **partially preserved** when one record holds everything between the outer two together with one of them.




**What is not benchmarked.** Insertion sequence and mobile element callers (ISEScan, ISFinder BLAST, MobileElementFinder, IntegronFinder, CONJScan) are annotation infrastructure: they label the reference, and their output is never scored. A benchmark of the callers themselves, and a standalone screening of arbitrary FASTA files, were part of the first insertion sequence plan and were removed on 28 December 2026 as outside the scope narrowed on 16 December (see the CHANGELOG).

**Mobile element callers (stage 2, opt-in).** `ANNOTATE_WITH_INTEGRONFINDER`, `ANNOTATE_WITH_MEFINDER` and `ANNOTATE_WITH_CONJSCAN` run IntegronFinder, MobileElementFinder and MacSyFinder with the CONJScan models on each reference and write one `truth_mobile_elements.tsv` per sample. Integrons are complete integrons; gene cassettes are the non-integrase proteins inside them, linked to their integron. Composite and unit transposons are the MobileElementFinder predictions. An ICE is a type IV secretion system with a relaxase (MOB) within 30 kb on the same replicon, an IME a relaxase with no secretion system in that distance; lone secretion systems and degenerate conjugation systems are counted and left out. The CONJScan chromosome models run on chromosome sequences only, and the span is the conjugation module, extended to an attL/attR direct repeat (18 to 100 bp, each within 20 kb of the module) when one is found; that is marked an att-site candidate, not confirmed, and the span stays the module when no repeat is found. All rows are marked as a caller's prediction, not curated; a table that holds any curated row is never overwritten (the predictions go to `truth_mobile_elements.predicted.tsv`).

**Mobile element context.** `plasbench analysis mobile-context --data DIR --out-prefix P` describes annotated reference plasmids and scores no tool. It lists candidate composite transposons (two loci of the same ISFinder element name, or of the same ISEScan family when ISFinder did not run, at most 20 kb apart and at least 200 bp apart (closer calls are one element split in two; the generic ISEScan labels `new` and `ISNCY` never pair), with the resistance genes between them), each resistance gene within 1 kb of an IS with the nearest IS on each side, IS copies beside replicon and MOB types, and elements present on a plasmid and on the chromosome. Candidates are not confirmed: the feature table has no orientation, so direct and inverted repeats are not told apart. A caller that did not run gives blanks, never zeros; sharing with the chromosome needs ISEScan scope `all` or ISFinder. Whether tools keep, break or lose these elements is phase 3 and is not measured. Unit transposons, integrons, gene cassettes and ICEs need a named database or caller per type and are not covered.

`python/stratify_recovery.py` also stratifies each truth plasmid's recovery by: `insertion_sequences` (`none`, `1-4`, `5+` on the plasmid, only where an IS caller reported ok, so `none` was measured; counted per locus, so an element found by both IS callers counts once: `python/is_loci.py`),
`arg_context` (a plasmid with a resistance gene: `arg_near_is` when the gene lies within 1 kb of an insertion sequence, else `arg_not_near_is`), `chromosome_shared` (`<1%`, `1-10%`, `>=10%` of its
k-mers also on a chromosome; a blank was not measured) and `assembly_n50` (`<20kb`, `20-100kb`, `>=100kb`: the contiguity of the isolate's own short-read assembly, applied to each of its plasmids).
A stratum is given only where what it needs was measured; groups under `--min-plasmids` are flagged `underpowered`. Many strata are examined (the run prints how many), so no single stratum is a
finding on its own.

## Plasmid error profile across binners and sequence-writing tools (descriptive)

Binners have per-plasmid outcomes and a dissimilarity; tools that write sequences have neither. `python/candidate_multiplicity.py` already accounts for every predicted record of every tool,
so `python/plasmid_diagnosis.py` reads that table (`benchmark.candidate_multiplicity.tsv`) and writes `benchmark.plasmid_diagnosis.tsv`: per tool, the share of truth plasmids that were
**whole** (one candidate covers at least 0.95 and nothing is chimeric), **fragmented**, **duplicated**, **chimeric** (a candidate joins it to chromosome or another plasmid, the sequence-level
counterpart of a merged bin) or **missed** (combined coverage below 0.05). A plasmid can be several of these, so the shares do not sum to one; `whole_only` is whole and nothing else.
Counts sit beside the shares. It never changes a score or a rank.

## Aggregation and uncertainty

**Reads-only isolates are outside every scored statistic.** An isolate with no
reference (`plasbench_common.reference_free_samples`: no accession, no
self-built truth and no score row) says nothing about accuracy, so stage 6 reads
a view of `tool_status.tsv` without its runs (`python/scored_tool_status.py`)
for ranking, comparisons, recommendations and their coverage denominator,
reliability and cost. Otherwise a completed run with no score would stop
aggregation as an inconsistency, and failed runs would change a tool's failure
rate. `test/test_reads_only_wall.py` checks that adding such rows to a cohort
changes none of these results.

Per-sample (sample, tool) rows are averaged per tool (mean and median F1, mean precision,
mean recall) and ranked by mean F1 (`python/aggregate_results.py`), separately within
each analysis track.

**Every tool is ranked on the same samples.** `mean_f1`, its CI and `median_f1` are
computed over the plasmid-bearing samples on which *every* F1-bearing tool in that
track has a result (`n_ranking_samples`, `ranking_basis = shared_samples`). A tool
run that itself **failed** on a plasmid-bearing sample (`status = failed` in
`tool_status.tsv`) counts as F1 = 0 for that tool (`n_failures_scored_zero`), so one
crashing tool cannot shrink every other tool's ranking set, and a tool cannot rise
in the ranking by failing on hard isolates. A sample missing for any other reason
(no status recorded, skipped, or a scoring failure) is removed from every tool's
ranking. Each tool's mean over all the samples it was scored on is kept as
`mean_f1_all_scored` (`n_f1_scored`) for transparency; it is never used to rank. If
the tools share no samples at all, each falls back to its own samples and
`ranking_basis` says so (`own_samples_no_overlap`). The paired comparisons below
apply the same failure-as-zero rule.

A tool that failed on **every** sample has no score rows. It still appears on its track's
leaderboard with F1 = 0 on every plasmid-bearing sample, ranked last, using the capability
registry (`config/tool_capabilities.tsv`) to find its track; a failure is only ever counted
in the failing tool's own track. Equal mean F1 ranks by tool name, so ranking never depends
on the order of rows in `scores.tsv`.

**Resource failures.** `04_run_tools.sh` records a failed run's exit code in the reason
column (`exit_code=<n>`). Exit 124 (timeout) and 137 (SIGKILL, what the out-of-memory killer
sends) are classed as resource failures: the machine ran out of time or memory, which says
little about whether the tool is accurate. By default they score F1 = 0 like any failure
(`--resource-failures score-zero`). `--resource-failures exclude` instead removes such a
sample from every tool's ranking, so a small machine cannot push a tool down the
leaderboard. Either way `n_failed_resource` reports how many there were. A status file
written before exit codes were recorded has none, and its failures are treated as tool
failures.

**Correlated isolates.** Isolates from one BioProject (one study, often one outbreak or
clonal collection) are not independent. When the sample sheet has a `bioproject` column
(else `source_study`), the bootstrap CI resamples whole clusters and the sign-flip
permutation test flips every difference in a cluster together. At least five independent
clusters are required for an interval and six for a permutation test (with five the smallest
attainable two-sided p is 0.0625); with fewer, none is reported. Up to twelve clusters the p-value is
exact (every sign pattern is enumerated); above that, 10,000 random sign flips.
The calibration of these procedures is checked by simulation (`python/simulate_validation.py`): interval coverage, type-I error and power under correlated, unequal and incomplete data. The leaderboard's
`n_independent_clusters` and the comparisons' `paired_clusters` show how many there were.
Without a cluster column every sample is its own cluster and the results are identical to
plain per-sample resampling.

An interval is emitted for each mean F1 and ranking score by `PLASBENCH_CI_METHOD`
(default `cluster_t`: a CR1 cluster-robust standard error with a t critical value on
G−1 degrees of freedom, chosen because it held near-nominal coverage in
`simulate_validation.py` where the percentile cluster bootstrap under-covered; the
percentile and studentized bootstrap remain selectable; for a species-balanced, stratified mean `PLASBENCH_CI_METHOD_STRATIFIED`, default the studentized cluster
bootstrap, which the simulation found at least as good in every stratified design and about 6 points better with one dominant species), and
`benchmark.paired_comparisons.tsv` reports paired per-sample F1 differences, their
interval, the effect status against `SMALLEST_DIFFERENCE` (equivalent, practically
different, different but of unclear size, inconclusive, not assessable), whether the pair
was testable, and win/tie/loss counts. The effect and its interval are the primary reading;
significance is beside them, and a non-significant comparison is never reported as equal
performance. These are descriptive uncertainty aids, not formal claims of clinical or
statistical superiority.

**Significance vs. the runner-up.** The leaderboard's `significant_vs_runner_up`
column asks one specific, narrow question: on the samples the top-ranked and
second-ranked tool actually *share*, is the mean F1 difference between them
distinguishable from chance? This is derived from the same paired data as
`benchmark.paired_comparisons.tsv`, using a two-sided sign-flip permutation test on
the paired per-sample F1 differences (10,000 permutations, a deterministic seed),
with Holm's method controlling the family-wise error rate across every pairwise
tool comparison computed within the same analysis track (each track is a separate
family; comparisons are never made across tracks). `True` only when the Holm-adjusted
p-value is below 0.05 **and** there are at least 6 independent units (the permutation
test's own minimum — fewer than that returns no p-value at all, never a fabricated
one); otherwise `not_assessed`. This is deliberately **not** based on whether the
two tools' bootstrap confidence intervals overlap — CI overlap is a weaker,
different, and more conservative test than a paired permutation test on the same
shared samples, and the two can disagree. Like every other number in this
benchmark, a `True` here describes this cohort, not a general claim that the tool
is better in the field.

## Further benchmark dimensions (advisory)

Stage 5 and stage 6 compute further dimensions beside the headline score. None changes `scores.tsv`, the leaderboard or any
rank; each step only warns on failure, and a table that cannot be produced is simply absent, which the report shows as *not
evaluated* (never zero). `RUN_DIMENSION_ANALYSES=0` skips all of them. Per (sample, tool) tables are written as shards in
`results/<sample>/` and merged in stage 6 by `python/merge_tables.py`, so parallel jobs never write one shared file. Every
script is also available as `plasbench analysis <name>`.

**Nucleotide-level accuracy and missing regions** (`python/alignment_accuracy.py`, `benchmark.accuracy.tsv`,
`benchmark.missing_regions.tsv`). The scorer's own alignment filters are applied, then, for blocks on truth plasmids, the CIGAR
(`minimap2 -c` writes `cg:Z:` and `NM:i:`) is decoded: alignment columns = aligned + inserted + deleted; mismatches come from
`=`/`X` operations when present, else `NM - I - D`; identity, mismatch, insertion and deletion rates are shares of the same
columns, so they sum to one. A block with no CIGAR is counted and never guessed. Missing regions are reference intervals no
retained alignment covers (a circular plasmid's gap across the origin counts as two). `python/mask_accuracy.py` blanks the rates
for samples whose truth was polished with the benchmark's own Illumina reads (`base_level_metrics_valid = no` in
`benchmark.truth_provenance.tsv`), because the truth would carry the reads' own errors; the CPRR identity criterion uses the
same rule. SNP concordance is not computed: it needs known variant positions.

**Feature preservation and NGOC** (`python/feature_preservation.py`, `benchmark.feature_preservation.tsv`,
`benchmark.ngoc.tsv`). Each truth feature is projected through the alignments, so the prediction needs no annotation of its own.
Per feature kind: *full length* (at least 95% covered), *truncated* (covered, less), *missed*. NGOC is the share of adjacent
feature pairs in the reference that are adjacent in the reconstruction, on the same record and orientation, in the order that
orientation implies, with no other projected feature between them (the last-first pair too for circular truth). A feature
covered less than 50% breaks its pairs. With a gene table the value is gene-order conservation; with landmark features only it is
landmark-order conservation, and `ngoc_features` says how many features it rests on. When the gene table is used, insertion
sequences are still read from the landmark table as their own kind, outside the `all` row and NGOC. Each feature is judged on its
own: a feature covered by pieces of several predicted records still counts as full length, and two features recovered on
different records of the same bin are not checked for staying together.

**Bin quality** (`python/bin_quality.py`, `benchmark.bin_quality.tsv`). Each bin is matched to the truth plasmid it overlaps
most; completeness is that plasmid's covered fraction and contamination is one minus the bin's aligned bases on it over all its
aligned bases. High: at least 90% complete and at most 5% contaminated; medium: at least 50% and 10%; low: any other bin on a
plasmid; spurious: a bin aligning to no plasmid. A split plasmid is judged by its best bin. Homogeneity, completeness and
V-measure use the same base-pair weighted table as the NMI. These are secondary diagnostics: the binning endpoint remains the
length-weighted binning F1 and CPRR.

**Performance** (`python/performance_summary.py`, `benchmark.performance.tsv`). From `tool_status.tsv` and, when present, the
CPU seconds stage 4 now records beside peak memory. Success rate is completed over attempted (a skipped run is not a failure);
resource failures (exit code 124 or 137) are kept apart. Cost per recovered plasmid is thread-seconds over truth plasmids
recovered, over scored isolates only; runs on reads-only isolates are reported in separate columns. Scaling exponents are the log-log slope of runtime or memory on reference size, reported only with at least five
distinct sizes spanning a 1.5-fold range.

**Invariance and determinism audit** (`python/metamorphic_audit.py`, `plasbench analysis metamorphic-audit`, `benchmark.metamorphic.tsv`).
A plasmid tool's answer should not depend on contig order, on which strand a contig was written, on contig names, on the number of
threads or on running it twice. From one assembly the audit writes four variants (contigs reordered, a random half reverse-complemented,
contigs renamed, and all three together) with a name map, runs the tool command on the original, on each variant, again on the original
and, if the command has `{threads}`, with another thread count, and maps every answer back to the original contig names. Each transform is
`identical` (the same contigs called, grouped the same way; bin names are ignored, only the grouping counts, as pair agreement), `differs_in_bins`
(the same contigs called, grouped differently), `differs_in_calls` (a different set of contigs or bases is called; `base_overlap` is
shared bases over bases in either answer) or `not_run` (the tool gave no answer; reported, never counted as invariant). The stability score
is identical transforms over transforms that ran. It is shown beside accuracy and never changes a score or a rank. The tool command
runs through a POSIX shell. Read subsampling and assembler swaps change the reads, not the assembly: supply those answers to `compare` with an identity map.

**Score interval and rank stability over plausible truths** (`python/truth_region.py`, `plasbench analysis truth-region`, `benchmark.truth_region.tsv`, `benchmark.rank_stability_truth.tsv`).
Reads the variant table `benchmark.rank_robustness.tsv` (every tool re-scored under each labelling scheme and scoring setting) and keeps the variants that are alternative truths
or settings for the same metric (`baseline`, `scheme:*`, `identity=*`, `mapq=*`, `min_length=*`, `min_contig=*`; metric and cohort variants are left out, `--include` and `--exclude` change that).
Per tool: the lowest and highest mean score over those variants (an identification interval, the spread of the answer when only the truth or setting changes, not a confidence
interval), the baseline score, the best and worst rank reached, and which other tools' intervals it overlaps. Per pair: in how many variants A scores above B, below B, or level
(within 1e-9), and a verdict, `stable_a` or `stable_b` when the same order holds in at least `--stable` (default 0.95, always a majority) of the variants, otherwise `unstable`.
It does not build new plausible truths (for example scoring the REVIEW replicons both ways) and never changes a score or a rank.

**Metric axioms** (`python/metric_axioms.py`, `plasbench analysis metric-axioms`, `benchmark.metric_axioms.tsv`; findings in [METRIC_AXIOMS.md](METRIC_AXIOMS.md)).
Executable tests of eight properties of a plasmid-binning metric (label invariance, a perfect answer attains the maximum, the homogeneity, completeness and
rag-bag constraints of Amigo et al. 2009, unassigned and chromosome sequence cost something, and correcting a minority piece never hurts), run on random small
configurations against the NMI, VI and ARI of `score_bins.py`. A property is `satisfied` (no counterexample in the trials, not a proof) or `violated` with the smallest
counterexample. It changes no score or rank.

**Rank posteriors with isolate difficulty** (`python/irt_rank.py`, `plasbench analysis irt-rank`, `benchmark.irt_rank.tsv`, `benchmark.irt_pairs.tsv`, `benchmark.irt_isolates.tsv`).
One additive model per analysis track and metric, `score = mu + ability(tool) + easiness(isolate) + noise`, with the isolate's easiness drawn around a study effect, fitted by seeded
Gibbs sampling (conjugate updates, inverse-gamma(1, 0.01) variance priors, tool abilities with a N(0, 1) prior, re-centred each draw). Each draw ranks the tools, giving the probability of
being best, the expected rank, a 90% rank interval and, per pair, the probability that A has the higher ability. Per isolate: its difficulty and its informativeness (the spread of
the tools' scores on it, and the mean gap on pairs whose order is still uncertain). Exploratory and descriptive, never an inferential claim; a group with fewer than five independent
clusters is marked `too_few_clusters`. The model is on the raw metric scale and ignores the [0, 1] bound. Choosing new isolates by expected information gain is not done. Calibration is
checked by simulation (`test/test_irt_rank.py`: 90% intervals cover the true abilities at least 80% of the time at ten isolates).

**Practical equivalence and ties** (`python/rank_equivalence.py`, `plasbench analysis rank-equivalence`, `benchmark.rank_equivalence.tsv`).
Per pair of tools in one track, the paired difference is averaged within each independent cluster and the Student t interval of the cluster means is compared with a margin (default 0.05,
the smallest difference the project treats as mattering). `equivalent`: the whole interval is inside the margin, a declared tie. `a_better` or `b_better`: the whole interval beyond it.
`a_ahead` or `b_ahead`: the interval excludes 0 but reaches into the margin. `undecided`: it includes 0 and reaches beyond the margin. Fewer than five clusters: `too_few_clusters`, no interval.
Wins, ties and losses count clusters beyond the margin. The mean difference over isolates (micro) is shown beside the mean over clusters (macro), and `aggregation_disagrees` is `yes` when
their signs differ. Exploratory and descriptive; no verdict is an inferential claim.

**Run attestation** (`python/attest.py`, `plasbench analysis attest create|verify`, `run_attestation.json`).
`create` hashes the named input, output and other files with SHA-256 in sorted path order and links the hashes into a chain; each link hashes the previous link with the file's role, relative
path and digest, and the last link is the root. `verify` recomputes the chain and names each file that is missing or changed, a broken chain or root, and, with `--strict`, files that were not
attested. This shows the files are the ones attested; it does not show who attested them or when. With `PLASBENCH_ATTEST_KEY` set, `create` also writes an HMAC-SHA256 of the root and `verify`
needs the same key, which authenticates a holder of the shared secret to another holder and nothing wider. Public-key signatures need a library the standard library lacks and are not attempted.

**Truth evidence ledger** (`python/truth_ledger.py`, `plasbench analysis truth-ledger`, `benchmark.truth_ledger.tsv`, `benchmark.truth_ledger_variants.tsv`, `benchmark.truth_ledger_agreement.tsv`).
One row per reviewer decision about a replicon, answering three separate questions: is the sequence present and complete (`sequence_present`), is it a plasmid rather than chromosome (`plasmid_status`), and is its molecule-level
topology known (`topology`), with ambiguity flags, technologies and the number of independent technologies. The latest row of each reviewer is used and the consensus of a question is the answer every reviewer gave, else
`disagreement`. Tiers: `confident` (everything agreed and confirmed, a plasmid or chromosome, no flag, at least two independent technologies), `single_technology`, `review` (ambiguous, flagged or only likely) and `disagreement`.
Replicons that are not confident are listed with the alternatives a scorer should try, and reviewer agreement is Cohen's kappa per question for each pair that judged enough replicons in common (blank when both always gave one label).
It describes how much of the truth is trusted and never changes a score.

**Defect injection** (`python/defect_injection.py`, `plasbench analysis defect-injection`, `benchmark.defect_injection.tsv`).
From one assembly it builds seeded defective copies: two contigs merged end to end, one contig split in two, the first half of one joined to the second half of another (a chimera), one contig dropped,
and two random contigs added. A tool command is run on the intact assembly and on each copy and the answers are mapped back to the original contig names. Per defect: the affected original contigs, how
many the tool called plasmid before and after, and the number of untouched contigs whose call changed (`collateral`; `contained` when none). Whether a tool warns about the defect, and whether the damaged contig's
call is correct, are not assessed. Descriptive; no score or rank changes.

**Reproduction check** (`python/reproduce_check.py`, `plasbench analysis reproduce-check`).
Compares the tables of a rebuilt run with the published ones (default `scores.tsv`, `tool_status.tsv` and `benchmark.*.tsv`): each file is `identical` (same bytes), `equal_within_tolerance` (same cells, numbers within
1e-9 relative, after dropping columns that legitimately change such as run time, memory and timestamps), `differs` (the first differing row and column are named) or present on one side only. The exit code is 0 only
when every file reproduces, so it can gate a release; the release checklist records who ran it. It changes nothing in either folder.

**Selective prediction** (`python/selective_prediction.py`, `plasbench analysis selective-prediction`, `benchmark.selective_prediction.tsv`).
For a tool that emits per-contig probabilities, stage 5 now also writes `<tool>.records.tsv` (probability, soft label, weight; `score_plasmids.py --records-out`, additive). Pooled over samples, the table gives the weighted log score
(probabilities clipped to 1e-6), the area under the risk-coverage curve (records accepted from the most plasmid-like down; risk is the chromosome share of accepted bases) and the largest share of bases that can be
called plasmid at weighted precision 0.95 and 0.99. A tool without scores is absent, never zero; fewer than 20 pooled records gives `too_few_records`. Descriptive; no score or rank changes.

**Trivial baselines** (`python/trivial_baseline.py`, `plasbench analysis trivial-baseline`).
Writes `pred_baseline_none|all|short|gc.plasmid.fasta` (call nothing; call every contig; call contigs under 200 kb; call contigs 0.03 or more below the assembly's length-weighted GC) in the ordinary tool output format, so the scorer
scores them like any tool and a result can be read as skill over a baseline. They are reference rows with the `baseline_` prefix, never competitors and never added to a tool list. A graph oracle (the best reconstruction reachable from the
assembly graph) is not built.

**Generalisation curve** (`python/generalisation_curve.py`, `plasbench analysis generalisation-curve`, `benchmark.generalisation.tsv` and `benchmark.generalisation_slope.tsv`).
From the `plsdb_novelty.py` table, each truth plasmid gets a distance `1 - coverage * identity` to its best PLSDB record; per tool and distance band (0-0.1, 0.1-0.25, 0.25-0.5, 0.5-0.75, 0.75-1) the table gives the plasmids, mean completeness and recovered
share (bands under 5 plasmids are `thin`), and a second table gives the least-squares slope of recovery on distance. A steep negative slope marks a tool that looks plasmids up. Descriptive; no interval is claimed, because plasmids from one study are not
independent. A split by deposition date after a tool's freeze is not built.

**Arm gap** (`python/arm_gap.py`, `plasbench analysis arm-gap`, `benchmark.arm_gap.tsv`).
One comparator for two questions: the digital-twin gap (arm A real reads, arm B reads simulated from the same isolate's truth) and the reference-database ablation (arm A native database, arm B a frozen older, taxon-balanced or novel one).
Per tool and track, the gap metric(A) - metric(B) is averaged inside each study or BioProject, then the mean gap is given with a percentile cluster bootstrap interval (none under 5 clusters). A tool in one arm only is `arm_missing`, never a zero gap.
Generating the twin reads and switching a tool's database are done by the existing simulation tools and the tool's own settings; this compares the two scores tables. Descriptive; no score or rank changes.

**Boundary classes** (`python/boundary_classes.py`, `plasbench analysis boundary-classes`, `benchmark.boundary_classes.tsv` and `benchmark.boundary_summary.tsv`).
From the truth-ledger table, a replicon is `boundary` when it has an ambiguity flag (chromid, integrated element, cointegrate, multimer, collapsed repeat), a plasmid status of ambiguous, integrated or disagreement, or a tier of review or disagreement; otherwise `headline`.
Every boundary row names its reasons and the summary gives the share kept in the headline, so nothing is dropped silently. Scoring the boundary stratum separately is not built; this fixes the list.

**Failure causes** (`python/failure_causes.py`, `plasbench analysis failure-causes`, `benchmark.failure_causes.tsv` and `benchmark.failure_causes_summary.tsv`).
From `benchmark.candidate_multiplicity.tsv`, each failing truth plasmid gets inferred causes in a fixed order: `length_filter_dropout` (missed and shorter than the tool's own minimum contig length, given with `--min-length tool=bp`), `depth_dropout` (at least a tenth of the plasmid below 5x, from `truth_depth_windows.tsv`), `graph_tip_truncation` (an aligned contig is identical to a dead-end segment of `assembly_graph.gfa`), `chimeric_join`, `database_bias_merge` (joined with a replicon the reference database knows while this one it does not), `fragmentation`, `duplicate_calls`, `low_coverage_recovery`, and `no_cause_inferred` for an unexplained miss.
Every cause is labelled inferred. A cause whose evidence file is absent is not tagged. Descriptive; no score or rank changes.

**Cost estimate** (`python/cost_estimate.py`, `plasbench analysis cost-estimate`, `benchmark.cost_estimate.tsv`; rates in `config/cost_assumptions.tsv`).
The thread-hours per isolate of `benchmark.cost_accuracy.tsv` are priced with an assumed dollar and kg CO2e rate per thread-hour, and `fits_laptop` compares the peak memory with the profile's laptop memory (`unknown` with no measurement). The rates are illustrative assumptions, marked `assumption: yes` in every row;
replace them with your provider's price and your grid's intensity before quoting a figure. Per-run temporary disk and I/O are not measured. Descriptive; no score or rank changes.

**Epidemiological fidelity** (`python/epi_fidelity.py`, `plasbench analysis epi-fidelity`, `benchmark.epi_fidelity.tsv`).
Each truth plasmid is matched to the reconstructed record sharing most of its k-mers (k = 15, at least half of them; otherwise `unmatched` and counted). Over the matched plasmids it gives the Spearman rank correlation of the pairwise k-mer Jaccard distances in truth against the same pairs after reconstruction, and the share of plasmids whose reconstructed record is still nearest to its own truth plasmid.
Fewer than four matched plasmids gives `too_few_pairs`. Class agreement by replicon type, resistance-gene placement and outbreak linkage are not covered. Descriptive; no score or rank changes.

**Hold-out governance** (`python/holdout_governance.py`, `plasbench analysis holdout log-add|log-verify|leak-check|audit-packet`; procedure in [HOLDOUT_OPERATION.md](HOLDOUT_OPERATION.md)).
An append-only JSON-lines access log in which every entry carries the SHA-256 of the one before (`log-verify` names the first edited, removed or reordered line); a leak check that scans files about to be shown for canary names and sequences (40 bases or more, either strand) and exits 1 on any hit;
and a seeded, stratified, blinded truth-audit packet with the key written separately. It does not name a steward, obtain a hold-out set or run reviews, and `holdout_operational` stays `no`.

**Tool cards** (`python/tool_cards.py`, `plasbench analysis tool-cards`, `benchmark.tool_cards.tsv`, optional `--markdown`).
One row per tool joined from `config/tool_capabilities.tsv`, `config/tool_installers.tsv` and `config/tool_database_releases.tsv`: method class, input, track, task, validation status, install mode, runtime, verify command, and whether and which database release it uses. A value a registry does not hold is empty, and a tool missing from the database table is `not_recorded`; nothing is guessed.
The training-data date of a learned classifier is not a registry field and is not shown. `data_version` in the run manifest and an Omnibenchmark or OpenEBench export are not built.

**Graph-native evaluation** (`python/graph_eval.py`, `plasbench analysis graph-eval`, `benchmark.graph_eval.tsv` and `benchmark.graph_paths.tsv`; experimental).
On an assembly graph (GFA) with a truth label per segment and predicted bins per tool: node level (bases of segments, plasmid against not: precision, recall, F1) and path level per truth plasmid (`whole`, `merged`, `fragmented`, `missed`, and whether the segments in its best bin are linked in the graph).
The tool-free ceiling per plasmid is the share of its true length the graph represents, the number of connected pieces its segments form, and the single-molecule ceiling (its largest piece over its true length); a plasmid in more than one piece cannot be returned whole from this graph by any tool, so that loss is `assembly_limited`.
Segment truth comes from the table the user supplies; nothing is aligned here. Never used to rank tools.

**Posterior-graph track** (`python/posterior_graph.py`, `python/flow_posterior.py`, `python/posterior_graph_score.py`; `plasbench analysis posterior-graph-validate`, `flow-posterior` and `posterior-graph-score`; experimental).
A file (`plasbench.posterior_graph/1`) gives a probability for each junction (prev, node, next on oriented nodes) of an assembly graph and the switches the tool abstains from. The scorer takes closed truth walks on the same graph and reports, per stratum (`unique`, `repeat_ambiguous`), Brier and ECE of the junction probabilities, selective accuracy and the risk-coverage area, false certainty, and gates against over-abstaining and against being sure where no tool can be.
The evidence-fusion audit (`pefr_audit.py`, README section "Evidence-fusion audit (PEFR)", docs/PEFR.md) reads each observation of the reference-free evidence against two thresholds from `config/pefr_rules.tsv` (supports, neutral, contradicts), groups observations in evidence families, and gives each of six claims a state: contradicted if any family contradicts it, supported if a family of read or graph observations supports it, prior_only or shared_only if only annotation or agreement between tools does. The reads that built the assembly count as internal consistency, never as independent support. The states are not probabilities, the thresholds are uncalibrated, and a threshold sensitivity table marks the states that flip when thresholds move by 10 %.

PEFR stage 2 (`pefr_depth.py`, `pefr_junctions.py`, `pefr_cross.py`, `pefr_evidence.py`, `pefr_posterior.py`, `pefr_panel.py`; README section "Phase two"): the assembler's depth is corrected for the isolate's own GC bias by a length-weighted log-linear fit and read as a copy ratio to the chromosome, with copy-number classes from a Gaussian mixture on log2 ratio chosen by BIC; each candidate junction between record ends gets a Poisson likelihood ratio from the read pairs that span it against the pairs that straddle an interior point; recurrence is the containment of a FracMinHash sketch in predictions for other independence clusters; and the audit's evidence families give a naive-Bayes posterior over five explanations ($\log P(H\mid D)=C+\log\pi_H+\sum_g w_g d_g \log P(s_g\mid H)$, $d_g=1/\sqrt{n}$ for the $n$ families from the same reads) with abstention at $p<0.8$ or a margin under $0.4$. Priors, emissions and weights are expert starting values, re-estimated and scored by held-out independence cluster only by `pefr-posterior calibrate`; the synthetic panel exercises the chain and is not evidence about real isolates.

PEFR stage 3 (`pefr_graph.py`, `pefr_orthogonal.py`, `pefr_structure.py`, `pefr_encoder.py`, the fitted insert model in `pefr_junctions.py` and temperature recalibration in `pefr_posterior.py`; README section "Phase three"): switches are oriented segments with at least two entrances and two exits, resolved only where every pairing is bridged by at least two reads; closed walks are locked only if every switch they pass is bridged; the insert reach is $m+4\cdot1.4826\,\mathrm{MAD}$; Hi-C cohesion is the weakest pair's $(\mathrm{obs}+0.5)/(\mathrm{exp}+0.5)$; posterior temperature $T$ is chosen by inner cross-fitting. Experimental, descriptive, tested on a simulated panel only.

PEFR stage 4 (`pefr_composition.py`, `pefr_export.py`, `pefr_inference.py`, the Bayes factor and target-decoy table in `pefr_posterior.py`, the perturbation arm in `pefr_panel.py`; README section "Phase four"): k-mer completeness is the share of the solid 21-mers (seen at least max(2, 0.25 x the k-mer depth) times, the depth read off the spectrum's valley and median; `solid_threshold`) of the reads mapping onto a prediction that the prediction holds; GC spread is the length-weighted SD of a bin's contig GC in units of the SD among chromosome-like contigs and can only contradict; the log10 Bayes factor is $\log_{10}\frac{p/(1-p)}{\pi/(1-\pi)}$ for plasmid_single; the target-decoy table gives, per threshold, the decoys passing over the decoys and over everything passing. Experimental, descriptive, tested on a simulated panel only.

The reference sampler samples copy numbers of closed walks under a negative-binomial depth term, an optional Poisson link term, an optional biology term and a complexity penalty, and measures how undetermined a switch is as the entropy of its junction configurations under a likelihood-equivalence ensemble (flat over complexity), because two plasmids and their concatemer share every segment's copy number and the parsimony prior would pick one with false confidence. The formulas, the differences from the proposal and what is not built are in the README; the file format is in [docs/POSTERIOR_GRAPH.md](POSTERIOR_GRAPH.md).
Checked only on graphs whose answer is known by construction. Never used to rank tools.

**Benchmark definition export** (`python/export_definition.py`, `plasbench analysis export-definition`, `benchmark.definition.json`).
Writes `scores.tsv` and the run manifest as PlasBench's own interchange file (`plasbench.benchmark_definition.v1`): datasets, methods, metrics, every result, the PlasBench and scoring versions, and the manifest's `data_version.data_id`. It is not validated against Omnibenchmark's or OpenEBench's schemas, which this project has not checked, and says so in the file (`validated_against_external_schema: false`).
The run manifest now also records `data_version`: one id (the SHA-256 of the sample sheet's and every truth table's checksum), so two runs on the same data share it and a changed truth table changes it; an unreadable checksum gives no id and is named.

**Blind release** (`python/blind_release.py`, `plasbench analysis blind-release`; procedure in [HOLDOUT_OPERATION.md](HOLDOUT_OPERATION.md)).
Given a `scores.tsv` from a hidden-truth run, it checks the access log's hash chain, that the tool version is the one frozen for the round, that the tool has not used its submission cap, that at least a minimum number of isolates were scored and that the release carries no canary token, then writes only per-metric aggregates (isolates and the mean) and logs a `submit` entry. A failed check writes nothing, logs `refused` with the reason and exits 1.
It enforces what a tool can (one frozen version, a cap, aggregate-only feedback); the private re-test on a fresh slice stays the steward's procedure.

**Reference-material validator** (`python/validate_reference_materials.py`, `plasbench analysis validate-reference-materials TABLE`; schema in [REFERENCE_MATERIALS.md](REFERENCE_MATERIALS.md)).
Checks a truth table for the required columns, a whole positive length, circular or linear topology, a positive designed copy number, two different technologies, `agree` yes or no, a deposit accession and no repeated replicon. Problems are listed by row; a row where the two closures disagree is kept and counted, not rejected. It was written from the documented schema, not from a real submission, so expect its rules to change with the first one.

**Smoke check** (`python/smoke_check.py`, `plasbench analysis smoke [--tool NAME]`).
Runs `plasbench tools validate NAME` (when a tool is named) and `plasbench demo`, prints PASS or FAIL with the time of each step and stops at the first failure with the end of its output. It needs no cohort or network, ranks nothing and is not a cohort run. `--budget-seconds` fails a step that exceeds it.

**Correctness ladder** (`python/reconstruction_ladder.py`, `plasbench analysis ladder`, `benchmark.ladder.tsv` and `benchmark.ladder_summary.tsv`).
For each truth plasmid and tool, the highest of L0 detected (at least 10% present), L1 membership (at least 90% present over any records), L2 one clean bin (one record carries at least 90% and draws under 20% of its k-mers from another plasmid or the chromosome), L3 order (that record is co-linear with the plasmid up to start and strand) and L4 exact circle (the same sequence up to rotation and reverse complement);
an error class `missing`, `chimera` (a record that holds the plasmid also draws at least 20% from another truth plasmid or the chromosome), `split` or `ok`; and `extra` for predicted records matching no truth sequence. Presence is exact canonical k-mer sharing round the circle (k = 21), so a different start or strand scores identically; it is not alignment, and every molecule is read as circular.
Optional payload regions (replicon, relaxase, oriT, resistance cassettes) add recovery counted 1, 5 and 20 times in those regions, reported as a lowest-to-highest range; the weights are a proposal and never a ranking. ARI and variation of information already ship in the bin scores. Descriptive; no registered score or rank changes.

**Truth uncertainty** (`python/truth_uncertainty.py`, `plasbench analysis truth-uncertainty`, `benchmark.truth_uncertainty.tsv` and `benchmark.truth_uncertainty_pairs.tsv`).
From the truth ledger's tiers and alternatives and each tool's per-plasmid recovery: the recovered share of the truth's plasmids under the ledger's primary reading (`point`), on the confident replicons only (`core`), on the confident and on the contested replicons separately (`inside`, `outside`), and the lowest and highest over every combination of the contested replicons being plasmid or not (all of them up to 12, else 4096 seeded samples). For each pair, the share of readings in which A scores above B.
The spread is a bound over the readings the ledger allows, not a probability. Replicons missing from the ledger are kept as plasmids and counted `unreviewed`. No registered score or rank changes.
Two further readings sit beside the registered score. `repeat_share` credits the uncovered bases of a repeat copy when any copy of its group is covered (`benchmark.reference_repeat_groups.tsv`). `extra_supported_share` is, of a tool's aligned bases outside the truth plasmids, the share on reference sequences that an orthogonal-evidence table with a `sequence_id` column confirms or supports as plasmid (`ORTHOGONAL_EVIDENCE`, or `<data>/orthogonal_evidence.tsv`). Each is blank without its evidence.

**Plasmid lineages** (`python/plasmid_lineage.py`, `plasbench analysis plasmid-lineage`).
Two truth plasmids are the same lineage when they share at least half of the k-mers (k = 15, canonical, read round the circle) of the smaller one; lineages are the connected groups. One table gives each plasmid its lineage, the lineage's size and a weight of 1 over that size; a second gives each sample a `source_study` of `lineage:N`, joining samples that share any lineage, in the form the sample-sheet cluster reader of `power-analysis` and `arm-gap` already accepts. A lineage is sequence similarity, not ancestry.

**Difficulty model** (`python/difficulty_model.py`, `plasbench analysis difficulty-model`, `benchmark.difficulty_model.tsv` and `benchmark.difficulty_plasmids.tsv`).
Per tool, a ridge logistic regression of a plasmid being recovered on its log length, GC offset from the chromosome (or the pooled plasmid mean), repeat density (k = 12) and share of k-mers with other plasmids, checked by leave-one-sample-out; the cross-validated AUC and standardised coefficients are reported. A model is `advisory` only with at least 20 plasmids, both outcomes and an AUC of at least 0.65; otherwise `withheld`, and no coefficient should be read as routing advice. Even when advisory it describes this cohort.

**Claim tiers** (`python/claim_tiers.py`, `plasbench analysis claim-tiers`, [CLAIM_TIERS.md](CLAIM_TIERS.md)).
Each analysis added under the plan has a row in `config/claim_tiers.tsv`: `sequence_recovered`, `molecule_assigned`, `structure_supported`, `context_preserved` or `not_a_claim`, and the evidence behind it. `structure_supported` is refused unless the evidence is read or graph; an order inferred only from alignment or k-mer sharing is not structural support. `--check` also fails when an analysis the plan lists as done has no tier or the page is stale.
Tiers are attached to analyses, not yet to individual numbers in the report.

**Skill over baseline** (`python/baseline_skill.py`, `plasbench analysis baseline-skill`, `benchmark.baseline_skill.tsv`).
For every tool and (track, task, metric) group that also has `baseline_*` rows in `scores.tsv`, per sample: skill = (tool - best baseline) / (1 - best baseline), where the best baseline is the highest score any baseline reached on that sample. 0 is no better than the best trivial rule, 1 is perfect, below 0 is worse than a rule that uses no plasmid knowledge. A sample whose best baseline is already 1 has no headroom and is counted, not scored. Skills are averaged inside a study or BioProject, then reported with a percentile cluster bootstrap interval from 5 clusters, with the share of samples on which the tool is above the best baseline. A group with no baseline is `no_baseline`, never a skill of zero; baselines get no row. The registered `beats_best_baseline` column is unchanged.

**Boundary stratum** (`python/boundary_stratum.py`, `plasbench analysis boundary-stratum`, `benchmark.boundary_stratum.tsv`).
The replicons `boundary-classes` keeps out of the headline (chromids, integrated elements, cointegrates, multimers, collapsed repeats, contested status or tier) are scored in a table of their own: per tool and boundary class, how many were scored, how many recovered (the tool's `per_plasmid.tsv` row says `recovered = 1`), and the share. A replicon with no per-plasmid row for the tool is counted in `no_row`, never as a miss. Two roll-up rows put the whole headline (`headline_all`) beside the whole boundary stratum (`ALL_BOUNDARY`). A class under 5 scored replicons is `too_few`. These numbers never enter the headline tables, the registered scores or a ranking.

**Class agreement** (`python/class_agreement.py`, `plasbench analysis class-agreement`, `benchmark.class_agreement.tsv`).
For each truth plasmid with a feature of the asked kind (default `replicon` and `mobility`) in `truth_features.tsv`, the reconstructed record holding most of its k-mers (at least 0.5) is found, and the labels it carries are compared with the truth plasmid's: a feature is carried when at least 0.8 of its k-mers occur in the record. Reported per tool and kind: exact agreement of the label sets, mean label recall, mean label precision (over records carrying at least one label) and the share of plasmids whose record carries another plasmid's label (the typed-as-two signature of a merge). A truth plasmid with no matching record is `unmatched` and left out, never matched to nothing; under 5 labelled plasmids the row is `too_few`, with none `no_labels`. The predicted sequence is never annotated: labels are read from the truth features' own sequence. Descriptive.

**Deposition-date split** (`python/deposition_split.py`, `plasbench analysis deposition-split`, `benchmark.deposition_split.tsv`).
Genomes are split by their `truth_release_date` against each tool's database release date (`config/tool_database_releases.tsv`), or against one `--cutoff` for a tool with no database date (or for every tool with `--cutoff-for all`). Per tool and period (`before`, `after`): samples, plasmids, mean completeness and recovered share, plus a `gap` row (after minus before; a negative gap is what memorisation looks like). Samples with a missing or unreadable date are counted in an `undated` row, never assigned; a tool with no date and no cutoff is `no_cutoff`; a period under 5 plasmids is `thin`. It dates the genome, not each plasmid, so it is a conservative proxy; it reads the same dates as `flag_database_overlap.py`. No interval is given, because genomes of one study are not independent. Descriptive.

**Citation block** (`python/cite.py`, `plasbench analysis cite`).
Reads the release facts from `CITATION.cff` (version, DOI, date) and, when given, a run's `run_manifest.json` (software version, scoring version, data id, panel and sample-sheet checksum, and each available tool's version) and a cohort `*.lock.json`, and prints one block as text (default), a BibTeX `@software` entry or JSON. A fact it cannot find is printed as `not recorded`; a run made with another PlasBench version from the one in `CITATION.cff`, or on a sample sheet that differs from the cohort lock's checksum, is flagged. It ends with the neutrality statement. Changes nothing.

**Interval calibration** (`python/irt_calibration.py`, `plasbench analysis irt-calibration`, `benchmark.irt_calibration.tsv`).
By simulation: a known set of tool abilities and a cohort of 5, 10 or 20 clusters (each with a shared cluster effect, an isolate effect and noise: the model `irt-rank` fits) are drawn, every tool is scored on every isolate, and the share of centred true abilities inside the 90% credible interval of `irt-rank`, and inside the 90% percentile cluster-bootstrap interval of the tool's centred mean, is reported with a binomial standard error. In the default setting (4 tools, 3 isolates per cluster, 30 replicates) the model's interval covered 0.88, 0.91 and 0.90 at 5, 10 and 20 clusters and the cluster bootstrap 0.73, 0.83 and 0.86, which reproduces finding 7 of `INDEPENDENT_VERIFICATION.md` for the bootstrap. The simulation uses the model's own assumptions (additive, Gaussian, no floor or ceiling at 0 and 1), so it shows the fitting is sound under them, not that the model is right for real, bounded scores. Seeded; descriptive.

**Adaptive cohort design** (`python/adaptive_design.py`, `plasbench analysis adaptive-design`, `benchmark.adaptive_design.tsv`).
From `benchmark.irt_isolates.tsv` (the mean score gap of each existing isolate on the tool pairs `irt-rank` still calls uncertain) and a table of numeric features for the existing and the candidate isolates, each candidate's gap is predicted as the distance-weighted mean over its nearest existing isolates (features standardised on the existing isolates only). Candidates are chosen greedily by predicted gap times a cluster weight that halves for every isolate already in, or chosen from, the same cluster, so a new study is preferred; the output says how many clusters the cohort would have and whether that reaches the minimum, and marks a candidate far from every existing isolate `extrapolating` and one with no shared feature `no_features`. A nearest-neighbour guess about what makes an isolate informative, not a result. Descriptive.

**Ledger readings** (`python/ledger_readings.py`, `plasbench analysis ledger-readings`, `benchmark.ledger_variants.tsv` and `benchmark.ledger_readings.tsv`).
For every replicon the truth ledger leaves contested (its alternatives include plasmid and chromosome or absent), a truth table is written for each reading (`ledger:primary` the ledger's own answer, `ledger:all_plasmid`, `ledger:none_plasmid`, and all combinations up to 4 contested replicons or a seeded sample of `--readings` combinations), and every (sample, tool) pair is re-scored from the PAF already on disk with the registered alignment filters through the same scorer `rank-sensitivity` uses. The table of mean base-level F1 per tool and reading has the columns `truth-region` reads, so the identification interval and the share of readings in which A beats B follow with `truth-region --variants benchmark.ledger_variants.tsv --include "^(baseline|ledger:.*)$"`. Only the label of a contested replicon changes ("not real" is scored as not a plasmid, which base-level F1 cannot tell apart); nothing is written into the data or results folders and no registered score changes.

**Digital twins** (`python/digital_twin.py`, `plasbench analysis digital-twin`, `twin_manifest.tsv` and `twin_samples.tsv` in the output folder).
For each real isolate a twin is written under the same sample id in its own folder: the same reference and truth, and reads simulated with InSilicoSeq (`--model`, default novaseq) at the isolate's measured depth (the sheet's `base_count` over the truth length, else counted from the reads) with each plasmid at its measured copy number when a `truth_long_read_depth.tsv` exists, held to `--max-plasmid-depth`. The real read length is measured and recorded. Not copied: the real run's error profile, base qualities, insert sizes, GC bias, adapters, duplicates or chimeric pairs, which is what the real-versus-twin gap then exposes. A twin whose reads could not be simulated is `reads_not_simulated`, never scored as zero. After running the pipeline on both, `arm-gap` pairs real and twin scores by sample id. Twin rows are `truth_source=simulated` and never enter the primary headline; the real data folder is not touched.

**Plan analyses in stage 6** (`python/plan_analyses.py`, `plasbench analysis plan-analyses`, `benchmark.plan_analyses.tsv`).
Stage 6 runs this once, after the scores and the earlier jobs exist (`RUN_PLAN_ANALYSES=0` skips it). Each analysis of `docs/GOLD_STANDARD_PLAN.md` that a run holds the inputs for is run: item-response ranks, rank equivalence, skill over the baselines, the deposition-date split, selective prediction, plasmid lineages, the difficulty model, the correctness ladder, epidemiological fidelity and class agreement (pooled over isolates, skipped above 400 truth plasmids), the truth-ledger chain (ledger tiers, boundary classes and stratum, truth uncertainty, scoring under each reading, and the region and pair stability under them), truth region over the rank-robustness variants, the generalisation curve, failure causes, the cost estimate, metric axioms and tool cards. One that lacks an input is `skipped` with the reason, one that fails is `failed` with the end of its error, and neither stops another or changes a score. The table says what ran. Analyses that need something no run holds (a second arm, candidate isolates, a graph with truth nodes, tool re-runs, a simulator) stay commands; `plan_analyses.py --list` names each and why. Outputs that name a tool carry that tool's `analysis_track`, so short-read and long-read tools can be kept apart.

**Evidence board** (`python/report_evidence.py`). The HTML report's "Evidence and robustness" view lists what each plan analysis did, the tables it wrote with the state of each (available, exploratory, underpowered, not applicable, unavailable, failed, withheld, invalid), coverage by track and truth evidence tier, and the claims ledger. It reads finished tables and computes no score: filtering in the browser only shows and hides rows. **Ranking and truth panels** (`python/report_evidence_panels.py`, charts in `report_evidence_charts.py`). Static SVG drawn from `irt_rank*`, `irt_pairs`, `irt_isolates`, `rank_equivalence`, `truth_ledger*`, `truth_uncertainty*`, `truth_region*`, `rank_stability_truth` and `boundary_stratum`. A row whose status reports too little independent evidence shows no rank, interval or verdict. A range over truth readings is a sensitivity range, not a confidence interval, and a share of readings is not a probability that one tool is better. For a blind holdout run (`PLASBENCH_HOLDOUT=1`, or a `HOLDOUT` file in the results directory) the report is replaced by a page with no isolate-level truth.

**Assembly graph view** (`python/report_evidence_graph.py`). For each truth plasmid of an isolate with an `assembly_graph.gfa`, the segments that carry it and their neighbours within two links (at most 60, at most 30 plasmids). A segment is labelled only when a contig with the same sequence, on either strand, aligns over at least half its length to a truth molecule; a tool is named on a segment when one of its plasmid records has that sequence. Nothing is scored.

**Consensus and repeat panels.** Calibration also draws the consensus tier precision, the calibration of the evidence score by genus and the latent-class error rates of the evidence families; the last are rates among contigs that at least one tool called plasmid, not population error rates. Reconstruction lists the repeat copy assignments that read depth supports. Each is withheld exactly where its own table says so.

**Disk per run** (`scripts/04_run_tools.sh`). `tool_run_resources.tsv` records, for each tool run, the MB read from and written to disk by every attempt (GNU time; reads served from memory are not counted) and the size of the run's folder afterwards. The peak of temporary files is not sampled. Blank means not measured.

**Remaining panels** (`python/report_evidence_rest.py`). Difficulty, calibration, robustness, cost and design panels draw the rows of their tables; nothing is scored in the report. A difficulty model that
did not predict better than chance is withheld: neither its coefficients nor its predictions are shown. The risk-coverage curve is `benchmark.selective_prediction_curve.tsv`, at most 200 points per tool
with the last kept. The precision and memory sliders only move a reference line. Money and carbon figures are the stated profile's assumptions.

**Outbreak linkage** (`python/outbreak_linkage.py`, `plasbench analysis outbreak-linkage`, `benchmark.outbreak_linkage.tsv`).
Given an outbreak truth table (`sample_id`, `replicon_id`, `outbreak_id`, optional `collection_date`; see `docs/OUTBREAK_LINKAGE.md`), every pair of truth plasmids from different isolates is truth-linked when both belong to the same outbreak. A pair is called linked when the reconstructed records that best match the two plasmids (at least half of the truth plasmid's k-mers, taken only from the plasmid's own isolate) are within a k-mer Jaccard distance threshold (default 0.10). A truth plasmid with no matching record is `unmatched` and every truth-linked pair it is in is a missed link. The `oracle` row applies the same rule to the truth sequences: the gap between a tool and the oracle is the reconstruction's cost, and the gap between the oracle and a perfect score is the rule's. Under five truth-linked pairs the status is `too_few_pairs`. It is not an outbreak call, uses no SNP distances and changes no score or rank.

**Lineage clusters in the resampling** (`python/cluster_sensitivity.py`, `plasbench analysis cluster-sensitivity`, `benchmark.cluster_sensitivity.tsv`; `aggregate_results.py --cluster-file`).
The registered resampling counts the isolates of one study as one cluster. Epidemic plasmid lineages run across studies, so isolates from different studies can share a plasmid and are then not independent either. `plasmid-lineage --sample-out` writes lineage clusters; `cluster-sensitivity` computes, for each tool, the interval under the study clusters and under the lineage clusters with the same interval method and scores, the cluster counts, and the ratio of the widths (over 1: the study clusters were optimistic). Under five clusters either way the status is `too_few_clusters`. The lineage clusters enter the registered resampling only when `aggregate_results.py --cluster-file` (or `CLUSTER_FILE`) is given; a sample the file does not name keeps its study cluster, and the default is unchanged. The unit used for a registered result is a registration decision, not made here.

**Optimal-transport distance** (`python/plasmid_transport.py`, `plasbench analysis plasmid-transport`, `benchmark.plasmid_transport.tsv`; experimental).
The matching step that every score needs (which record stands for which plasmid) is taken out of the metric. The truth plasmids and the reconstructed records are masses (lengths in bases); moving a base from plasmid i to record j costs their k-mer Jaccard distance, and a base with no partner on the other side moves to or from a dummy at cost 1. The cheapest plan is found exactly (minimum-cost flow over integer masses). `cost_bp` is a metric on weighted sets of sequences (identity, symmetry and the triangle inequality, which the test checks on random instances); `distance` divides it by the larger total and is symmetric and zero only for identical sets, with no triangle inequality claimed. A merge of two plasmids and a split of one each cost about half of the bases involved; a tool that outputs nothing costs 1. The ground distance is k-mer sharing, so order and orientation are invisible to it. It is a prototype, not used for a ranking, and changes no score or rank.

**Right-of-reply round** (`python/right_of_reply.py`, `plasbench analysis right-of-reply open|record|status|check`; proposed policy, not adopted).
`open` fixes the results file by its SHA-256, writes one packet per tool (that tool's rows only, the hash, the deadline, how to reply) and logs `opened`; `record` logs a reply (accepted, disputed, corrected, withdrawn, resolved); `status` shows each tool's latest reply and whether it is awaiting, overdue, replied or blocked; `check` exits 1 unless the chain is intact, the results file is the one the round opened with, no tool is still inside its reply window and none has an unresolved dispute or correction. A tool that never answered by the deadline does not block and is published as no reply. The log is append-only and chained by SHA-256, so editing an earlier line is detected; it cannot show that a reply was recorded in the first place. Nothing in a release waits for the round unless the owners adopt it.

**Hypotheses H8 to H10** (`python/hypothesis_tests.py`, `plasbench analysis hypothesis-tests`, `benchmark.hypothesis_tests.tsv`; rows of `config/research_hypotheses.tsv` with variant `hypothesis_tests`, status `proposed`).
H1 to H7 are about safeguards and are judged by `safeguard_ablation.py`; these three are about the tools. **H8:** of the pairs of truth plasmids of one isolate, those that share an insertion sequence are put in one reconstructed record more often than those that do not (per study cluster, the difference of the two merge rates averaged over the tools; supported when its interval lies above 0). **H9:** learned classifiers (`method_class` `ml_classification`) have a lower median slope of recovery against distance from the reference database than the other tools by at least the threshold (no interval: tools are not independent draws; the training set of each learned tool is not recorded, so distance is to the public database). **H10:** under the `mixed_strain` stress knob the binning tools fall further below their own baseline than the classification tools, at the hardest tested value. A hypothesis is never judged below 20 independent clusters (genomes for H10) and is `not_assessable` without its evidence. They are proposed: the owner confirms their wording and thresholds, the registration bundle is regenerated, and they are confirmatory only for data first examined after registration.

**Statistical power** (`python/power_analysis.py`, `benchmark.power.tsv`). Paired differences are averaged within each cluster
(BioProject, then study), and `MDD = (t(1 - alpha/2, m - 1) + t(power, m - 1)) * sd / sqrt(m)` over `m` clusters, with Student's t quantiles
(the standard approximation for a paired t-test; from the 28 December 2026 review on, not the normal quantile, which was optimistic with 5 to 15 clusters). A pair with fewer than five clusters gets no estimate.
The clusters needed for a target difference are the fewest `m` whose MDD is at most the target. It is still a planning aid: it models neither the headline design nor the permutation test. An observed difference below the MDD is
*not distinguishable* at this sample size.

**Scenarios** (`python/scenario_tags.py`). One primary scenario per isolate, first match wins: plasmid-free; challenging (read
depth below 30x, when stated); complex (three or more plasmids, a plasmid of at least 100 kb, or repeat-rich by annotated
insertion-sequence density); annotated; simple. Tags overlap, so the primary label never hides a property. Performance is then
reported per scenario with an underpowered flag.

**Composite** (`python/composite_score.py`, `config/composite_weights.tsv`). An optional, descriptive five-dimension view; see
the README for the rules (renormalised over dimensions every tool has, gates, weight sensitivity). Component rules: identity is
0 at 0.95 and 100 at 0.999; fractions are scaled to 100; runtime and memory are relative to the best tool in the track on a
log scale (100 for the best, 0 at two orders of magnitude worse). It is a within-benchmark view, not an absolute grade.

**Reproducibility** (`python/compare_runs.py`). Give it two or more result directories from repeated runs of the same cohort: per
(sample, tool) it reports identical scores, the F1 range, and whether the predicted sequences are identical; per tool a verdict
of `reproducible`, `score_stable` or `variable`. A single run proves nothing and is refused.

## Known limitations / honest caveats
- **Base-level, not object-level, but not blind to it either.** The core metric
  rewards recovering plasmid *sequence*, not object-level correctness on its own —
  but PlasBench also reports bin-level precision/recall/F1, split/merge events, and
  (see above) NMI/Variation of Information specifically so a tool that splits one
  plasmid into two bins, or merges two into one, is not invisible to the benchmark.
- **Reference completeness matters.** If the "complete" assembly actually missed a small
  plasmid, a tool that finds it is unfairly penalised. Curate references carefully
  (`docs/FINDING_DATA.md`).
- **minimap2 preset.** `asm5` assumes same-isolate identity. If you deliberately test
  cross-isolate generalisation, revisit the preset.
- **Depth confound.** Low-coverage runs depress every tool; consider a depth-controlled
  subsampling experiment to separate tool quality from data quality. PlasBench
  measures staged FASTQ bases divided by reference length and rejects a depth
  ladder whose declared source depth differs by more than 20%. Ladder-derived
  samples are correlated and are not valid for a headline leaderboard.
- **Organism-dependent tool failure is a documented, published phenomenon, not
  over-engineering.** Teixeira et al., "Circling in on plasmids: benchmarking
  plasmid detection and reconstruction tools for short-read data from diverse
  species" (*Briefings in Bioinformatics*, 2025; DOI 10.1093/bib/bbaf589) report
  that PlasBin-Flow failed to detect any enterococcal plasmids in their benchmark,
  despite functioning on other taxa. PlasBench's `organism`/`gram_group`
  stratification throughout the leaderboard and recommendation logic exists
  precisely because tool performance is not taxon-independent — this is external,
  peer-reviewed confirmation of that design choice, not a hypothetical.

- **The alignment gate can hide a prediction, and the headline precision does not show it.** A predicted base is scored only if its alignment to the
  truth passes the length, MAPQ and identity floors, and a row's identity is matches divided by its block length, which counts every gap column. One
  alignment that crosses a large insertion or deletion (a tool that joins contigs in the order of a reference plasmid, as plsMD does) therefore has a low
  row identity even when every aligned base matches, and the whole row is dropped. Its bases leave the numerator of recall and also the denominator of
  `lw_bin_precision`, so precision can read 1.000 while most of the prediction was never scored. Read `bin_unaligned_fraction` and `lw_bin_precision_strict`
  beside it. Worked case (31 December 2026, one isolate, plsMD): four records of 154,188 bp; three rows of the 110,942 bp record (103,394 query bases)
  failed only the row-identity floor (row identity 0.43 to 0.68; gap-compressed identity 0.9989 to 0.9999); headline precision 1.000, strict precision 0.205;
  recall 0.203 by the scorer's rule but 0.635 of the truth plasmid by matched columns. `plasbench analysis alignment-gate-audit --results-dir R --data-dir D`
  prints, per tool, the bases lost to the gate and the truth bases covered if gap-compressed identity were used. It is a diagnostic: it changes no score.
  Whether the scorer should use a gap-compressed identity is a maintainer decision, because it would move every published number and need a scoring version.

## Reproducibility
All randomness-free. Regenerate the explicit lock with `bash env/lock_environment.sh` and record tool versions per run. The
scoring scripts depend only on the Python standard library, so they are stable across
environments.

## Recommendation validation and tracks

Stage 6 writes `benchmark.recommendation_validation.tsv`, a leave-one-study-out
check that selects a simple training-only method ranking and evaluates it on
each held-out `source_study`. Each task (column `task`) is validated on its own
tools, and only the recommended task's rows gate the recommendation. A failed run
counts as F1 0, as on the leaderboard. It withholds an assessment when cohort diversity
or training sample size is inadequate. It is descriptive release evidence, not
external clinical validation. Track-specific leaderboard files are emitted as
`benchmark.short_read.leaderboard.tsv`, `benchmark.long_read.leaderboard.tsv`,
and `benchmark.hybrid.leaderboard.tsv`; methods from different tracks must not
be pooled into one operational conclusion.

Optionally (`RUN_RECOMMENDATION_MODEL=1`, off by default), a hand-rolled
ridge regression replaces the recommendation formula's F1/plasmid-recall
terms with predictions from an isolate's own continuous features -- read
depth, plasmid size and count, plus GC content, N50, contig count and
assembly size computed from that isolate's reference during stage 2. At
sufficient cohort scale (default: 60 rows and 5 source studies), its ridge
penalty is selected in an inner study-level LOSO loop and evaluated only on an
outer held-out study. Below that scale, PlasBench records an **approximate
LOSO** result instead: the same folds choose lambda and estimate MAE, so its
apparent improvement can be optimistic. Every fit writes
`benchmark.recommendation_model.card.md` with input checksums, observed scope,
validation strategy/results, and limitations. The model is never used unless
it demonstrably beats the plain per-tool mean under its declared folds. This
is a descriptive recommendation, not a scoring change, and is not validated
beyond the cohorts it was fit on. See `docs/USER_GUIDE.md`'s "Decision-support
recommendation model" section.

## Long-read and hybrid tools and the circularity constraint

Five tools assemble plasmids from long reads: Flye+MOB-Recon, Hybracter
(long-only mode) and Trycycler+MOB-Recon on the long-read track, and
Plassembler and Hybracter (hybrid mode), which add short reads on top. That
creates a problem the short-read tools never had.

PlasBench's truth labels come from a complete long-read or hybrid assembly. If
a long-read or hybrid tool is given the same long reads that produced that
assembly, it is being scored against its own input: it would look near-perfect
for reasons that say nothing about the tool. A short-read tool has no such
exposure, because its input is genuinely independent of the truth.

The pipeline therefore refuses by default. This is a declared, per-tool
property in `config/tool_capabilities.tsv`
(`requires_independent_long_read_truth=yes`), not something hardcoded to one
tool -- every long-read/hybrid tool gets it automatically. A sample is
eligible for such a tool only when the cohort declares independence
explicitly, in a `truth_independent_of_long_reads` column set to `yes`.
Anything else -- absent column, empty value, `no` -- is recorded as
`circular truth: truth_technology=<X> derives from the supplied long reads`
and skipped. Each affected tool has its own override variable, named
`<TOOL>_ALLOW_CIRCULAR_TRUTH` after the tool's registry name
(`FLYE_MOB_RECON_ALLOW_CIRCULAR_TRUTH=1`, `PLASSEMBLER_ALLOW_CIRCULAR_TRUTH=1`,
`HYBRACTER_LONG_ALLOW_CIRCULAR_TRUTH=1`,
`HYBRACTER_HYBRID_ALLOW_CIRCULAR_TRUTH=1`,
`TRYCYCLER_MOB_RECON_ALLOW_CIRCULAR_TRUTH=1`). It overrides this globally and
stamps every affected row in `tool_status.tsv`, so a compromised result can
never be mistaken later for an independent one. A new long-read tool inherits
both the guard and its own override variable from its registry row alone; see
docs/COHORTS.md for the curator-facing version of this table.

Three ways to build an eligible cohort, in descending order of how well they
withstand review:

1. **Independent truth.** The reference comes from a source other than the long
   reads fed to the tool -- a closed reference from a different platform, or a
   curated complete genome. Cleanest, and hardest to source.
2. **Held-out long reads.** Split the long-read set: part builds the truth
   assembly, the remainder feeds the tool. Defensible, and the split must be
   stated.
3. **Simulated data**, where ground truth is known by construction. Needs its own
   quality tier, since it cannot be verified against NCBI the way tiers A and B
   are.

Hybrid results are never ranked against short-read results. Aggregation writes
one leaderboard per analysis track and does not mix track claims, so
`benchmark.hybrid.leaderboard.tsv` answers "what do long reads add?" while
`benchmark.short_read.leaderboard.tsv` answers "what can short reads alone
recover?" -- the same metric, on the same isolates, with the inputs kept
separate.


## Baselines, calibration and interpretation limits

These answer reviewer questions Q62, Q66, Q68-73, Q78, Q85 and Q108
(docs/FAQ_QUESTION_BANK.md).

**Trivial baselines** (`python/baseline_predictors.py`, stage 4, on by default). Two rules
are scored, ranked and reported exactly like tools on the classification track:
`baseline_coverage` calls contigs whose assembler-reported depth is at least
`BASELINE_COVERAGE_RATIO` (1.5) times the assembly's length-weighted median depth and
`BASELINE_MIN_CONTIG_LENGTH` (1000 bp) long; `baseline_reference` calls contigs whose
aligned fraction against `PLASMID_REFERENCE_FASTA` (minimap2 asm5, identity >= 0.95)
reaches `BASELINE_REFERENCE_MIN_QUERY_COVERAGE` (0.8), and gives every contig that
fraction as a probability. A baseline that cannot apply (no depth in the contig headers;
no reference set built) is recorded as skipped, never as a failed run. Each leaderboard row
says whether a tool's ranking score beats the best baseline in its track and task
(`beats_best_baseline`). The bundled reference set is small (16 accessions); point
`PLASMID_REFERENCE_FASTA` at a larger plasmid database for a stronger baseline.

**Probability calibration** (`score_plasmids.py calibration()`). For tools that expose a
per-record probability (adapters/SCORES.md), each candidate record with a truth-labelled
alignment gets a soft label: the share of its aligned bases on PLASMID rather than
CHROMOSOME, weighted by those bases. Brier score = weighted mean (p - y)^2; expected
calibration error = weighted mean |mean p - mean y| over 10 equal-width bins; the
per-bin reliability table is `<tool>.calibration.tsv`. Leaderboards report
`mean_brier_score`, `mean_expected_calibration_error` and `n_calibrated`. Calibration is
supplementary and never ranks tools: a tool can order contigs well and still be
over-confident.

**Interpretation limits and metadata completeness.** The HTML report
(`python/report_question_bank.py`) states what the results support and what they do not
show (transmission, gene versus plasmid spread, novelty, clinical validity,
experimental confirmation), and defines the words it uses. Aggregation writes
`benchmark.metadata_completeness.tsv`: per scored sample, which consequential fields are
missing (organism, bioproject, collection_country, sample_origin, truth provenance) and
what each absence changes.

**Run manifest.** `run_manifest.json` now records every setting that changes a ranking or
a reported number (CPRR thresholds, headline tier and species minimum, clonal distance,
truth-evidence and recall-ceiling settings, leakage exclusion, baseline settings).


## Contig-level classification, ARI, micro averaging and database membership

**Contig labels** (`python/contig_classification.py`, stage 5). The short-read assembly contigs
are aligned to the truth reference (`minimap2 -c --secondary=yes -N 5`). A contig shorter than
`CONTIG_MIN_LENGTH` (1 kb) is SHORT. A contig is PLASMID or CHROMOSOME when at least
`CONTIG_MIN_COVERAGE` (0.80) of it aligns at `CONTIG_MIN_IDENTITY` (0.95) or better to that kind of
truth. A contig that aligns that well to both is AMBIGUOUS, and one that aligns to neither is
UNPLACED. SHORT, AMBIGUOUS, CHIMERIC (defined below) and UNPLACED contigs are excluded from contig-level scoring (not
multi-assigned) and counted. Truth is the file of the scored labelling scheme (`truth.tsv` under the
primary NCBI scheme; under the evidence scheme, evidence-AMBIGUOUS replicons do not label contigs).

**Contig-level metrics.** A contig counts as called plasmid when its id is in the tool's
predicted-plasmid FASTA. Precision, recall, F1 and MCC are computed count-based (each contig once) and
length-weighted (in base pairs). Tools whose predictions are reassembled sequences rather than assembly
contigs are marked not applicable. No wrapped tool reports an explicit unclassified call, so a contig
not called plasmid counts as called chromosome; isolate-level abstention (`abstention_rate`) is reported
by the base-level scorer.

**Assembly-aware binning recall.** The labelling step also records, per truth plasmid, the bases
covered by the assembly's PLASMID contigs. `score_bins.py --assembly-coverage` reports length-weighted
binning recall and F1 against that reachable length, so a tool is not penalised for bases no contig
contains.

**ARI.** A base-pair-weighted Adjusted Rand Index over the same contingency table as NMI: bins plus
unassigned plasmid bases (each a singleton cluster) as rows, truth plasmids plus wrongly claimed chromosome as columns, and each
base as one item. It is descriptive and never ranks tools.

**Micro versus macro.** Ranking scores and `mean_*` columns are macro averages: per isolate, then
averaged, and species-balanced when possible. `micro_precision/recall/f1` pool TP, FP and FN bases over
every isolate a tool was scored on, so large isolates weigh more. Both are reported because they can
rank tools differently.

**Database membership** (`python/database_containment.py`, stage 6). Each truth plasmid is aligned to
the database FASTA a tool actually uses. MOB-suite's `ncbi_plasmid_full_seqs.fas` is found
automatically; others are added via `TOOL_DATABASE_FASTAS`. The plasmid counts as in the database when
one record covers `DATABASE_CONTAINMENT_MIN_COVERAGE` (0.95) of it at `DATABASE_CONTAINMENT_MIN_IDENTITY`
(0.99). Aggregation reports each tool's mean per-plasmid recovery inside and outside its own database.
This complements the date-based screen.

## Scoring specification

The pre-registered scoring decisions are listed in `config/prereg.tsv` and explained in
[PREREGISTRATION.md](PREREGISTRATION.md); [PANEL_ALIGNMENT.md](PANEL_ALIGNMENT.md) maps each panel
question to what was implemented. This section defines what was added.

**Labelling schemes** (`python/label_schemes.py`, stages 2 and 6). The headline is scored on the
pre-registered **Scheme 3, NCBI labels**: `truth.tsv` as `make_truth.py` builds it from the sequence
report's `assigned_molecule_location_type`. The report's SHA-256 and retrieval date are written next to
every label, so the snapshot is pinned. Two sensitivity schemes are re-ranked by `rank_sensitivity.py`:
**Scheme 1** (`truth.nonchromosomal.tsv`: the largest chromosome stays CHROMOSOME, every other replicon
is PLASMID) and the **evidence scheme** (`truth.scored.tsv`, AMBIGUOUS replicons excluded). Rule for
isolates with no NCBI record (in-house, `self_assembled_hybrid`): Scheme 3 uses the truth builder's
label, marked `ncbi_label_field = not_applicable:<truth_source>`, never described as database-labelled.
`TRUTH_LABEL_SCHEME` selects the scored scheme (default `ncbi`); a missing scheme file falls back to
`truth.tsv` with a warning.

**Tandem multimers** (`python/detect_dimers.py`, stage 2): dimers, trimers and higher (up to 6 copies; the largest passing copy number is reported in `copies`, so a tetramer is not called a dimer). The replicon is cut into k equal parts and each is
compared (minimap2 asm5 when available, else Hamming identity). Identity ≥ 0.95 over ≥ 0.90 of the half
length is a dimer. With `COLLAPSE_DIMERS=1` the reference and `truth.tsv` keep only the first half
(original kept as `reference.precollapse.fna`; AMR rows on the second copy dropped); with 0 the dimer is
flagged and AMBIGUOUS under the evidence scheme. `truth.corrections.tsv` lists every change.

**Truth quality grade** (`truth_provenance.py`). A: reference tier 1 and the sample sheet declares
`same_extraction=yes`; B: other tier-1 and tier-2; C: tier 3. Grade A is never inferred.

**Base-level additions** (`score_plasmids.py`). `TN_bp` (chromosome bases not predicted), `mcc`
(blank when a marginal is zero), `f2` and `f0_5` (same undefined rules as F1), `abstention_rate` (1 when
the tool returned nothing), and `--min-contig-length` (records below it treated as not predicted; off by
default, used by the rank-sensitivity axis).

**Per-plasmid outcomes** (`score_bins.py --outcomes-out`). For each truth plasmid, the bin holding most
of it: missed (recall < `MISSED_RECALL`), fragmented (another bin holds ≥ `FRAGMENT_SHARE`), merged (its
bin holds ≥ `FRAGMENT_SHARE` of another plasmid), perfect (precision and recall ≥ `PERFECT_THRESHOLD`),
else partial; `contamination_fraction` is the chromosome share of that bin.

**Contig layer** (`contig_classification.py score --bins`). Contig-level length-weighted binning
precision, recall and F1 (Hungarian matching over PLASMID contigs, with |P| the summed length of contigs
assigned to each plasmid), and the lengths of shared (AMBIGUOUS) and unassigned (UNPLACED) contigs. A
parallel layer; never the headline.

**Independent second scorer for the contig layer** (`python/contig_crosscheck.py`). The same contig
labels and contig-level F1/MCC are recomputed by a route that shares no code with
`contig_classification.py`: labels from alignment-free k-mer containment (canonical 21-mers sampled by
hash, 1 in `CONTIG_CROSSCHECK_SCALED`; containment ≥ `CONTIG_MIN_COVERAGE` in plasmid or chromosome
truth, both → AMBIGUOUS, neither → UNPLACED, fewer than 20 sampled k-mers → LOW_INFORMATION and
excluded), and metrics from a separate implementation. Per sample and tool it reports label agreement,
Cohen's kappa and both scorers' length-weighted F1 and MCC; "agree" when both differences are ≤ 0.02.
`benchmark.contig_crosscheck.tsv`; the report's contig-layer and validity sections cite it.

**Outcome states** (`04_run_tools.sh`, `aggregate_results.py`). completed, reused, failed (tool),
failed (resource: exit 124/137), infrastructure failure (exit 125/126/127, or a full disk in the log:
never scored), not applicable (skipped). `TOOL_RETRIES` automatic retries (not for 124/137);
`TOOL_TIMEOUT_SECONDS` the same budget for all tools (blank by default, with a notice at the start of stage 4; the opt-in `PLASBENCH_TOOL_TIMEOUT_PRESET=generous` sets 172800 s). `tool_outcomes.tsv` carries `exit_code`,
`failure_class` and `attempts`; `tool_status.tsv` keeps its fixed schema.

**Paired tests.** Beside the sign-flip permutation test: the Wilcoxon signed-rank p-value (zeros
dropped; average ranks for ties; exact enumeration over doubled ranks for n ≤ 25, else the normal
approximation with tie-corrected variance and a 0.5 continuity correction), Holm-adjusted; and
`equivalent = yes` when the mean difference and its interval lie inside ±`SMALLEST_DIFFERENCE`.

**Recommender evaluation** (`evaluate_recommender.py`, `evaluate_warnings.py`, `leave_taxon_out.py`).
Leave-one-study-out, on the tools of one task (`--task`, default binning reconstruction). Recommender = best training tool in the held-out isolate's organism (fallback:
single best training tool). Per held-out isolate: regret = best F1 − recommended F1; near-optimal when
regret ≤ `NEAR_OPTIMAL_MARGIN`; top-1; single-best regret; gap closed = 1 − recommender regret /
single-best regret; Kendall's tau between training and held-out rankings; F2 and F0.5 profiles. Oracle gap
(mean best − mean single best) below `ORACLE_GAP_FLOOR` gives the verdict `benchmark_only`. A
recommendation failed when regret > `RECOMMENDATION_FAILURE_REGRET`; each warning is scored by PPV,
sensitivity and firing rate against those failures, and "could not be applied" where its validity limit
applies. Leave-taxon-out repeats this holding out one genus (sample-sheet `genus`, else the first word
of `organism`) or phylum; `split=holdout` isolates are evaluated once only, with `--confirm-holdout`.

**Recommendation floor (D11).** When the best eligible tool's expected F1 in a scope is below
`RECOMMENDATION_MIN_EXPECTED_SCORE` (0.40), no tool is recommended and the reason says so.

**Failed runs in a recommendation.** On a plasmid-bearing isolate a failed run counts as a run that
predicted nothing: F1, recall and plasmid recall 0 (bin F1 and AMR-gene recall 0 where the isolate has
them), precision blank. `n_scored`, `coverage` and eligibility still count scored runs only, and the
decision score keeps its separate `failure_rate` term. Infrastructure failures are never counted.

**Operational refusal states.** The nearest-reference screen adds `insufficient_sequence` (record
shorter than 1 kb: not compared) and `ambiguous_between_references` (a reference in another cluster
within 0.005 of the nearest distance).

**Assembly QC gate (D13)** (`assembly_qc_gate.py`). Flags an assembly larger than
`ASSEMBLY_QC_MAX_SIZE_MB` or whose long contigs (≥ 10 kb) spread more than `ASSEMBLY_QC_MAX_GC_SPREAD`
in GC between the length-weighted 10th and 90th percentiles. Advisory: stage 8 warns before
recommending; stage 6 writes it for every assembly so its warning can be scored.

**AMR placement** (`score_amr_placement.py`). Per curated gene copy (matched by position, ≥ 90% covered
by one predicted record): correct or wrong plasmid (attribution depends on the tool's evaluation task: a binner's bins are matched one-to-one with the plasmids, a classifier's or
reassembler's records are each attributed to the plasmid they overlap most, so two contigs of one plasmid are both correct), shared or
unassigned contig, or not recovered; level 1 asks whether the matched plasmid shares a replicon type.
Summarised per gene class from `config/amr_gene_classes.tsv` (unmatched genes: `other`).


## Bin agreement, assembly adequacy, copy number and truth quality (PlasEval, plsMD, GAEMR)

All supplementary; none changes `f1`, `lw_bin_f1` or a rank. Reimplemented from published definitions and ideas (no code copied).

**Best-match scores.** Truth bins are the plasmid contigs of the contig labels, grouped by plasmid; shared (`AMBIGUOUS`) and misjoined
(`CHIMERIC`) contigs are excluded and counted. With predicted bins A and truth bins B, precision = sum over P in A of max over T in B of
o(P,T), divided by sum over P of L(P); recall is the mirror image; o is the summed length (or count) of shared contigs; F1 is their
harmonic mean. The match is per bin and not one-to-one. A defined recall with no predicted bin gives precision blank, recall 0.

**Dissimilarity.** Contig cost is len^alpha (`DISSIMILARITY_ALPHA`, 0.5). Extra and missing contigs each cost len^alpha. The non-empty
cells P and T are the intermediate bins; a predicted bin cut into k cells costs the sum of the cell costs minus the largest (split), and a
truth bin built from k cells costs the same way (join), a cell costing L(cell)^alpha over its summed length. The sum is divided by the
sum over both bin sets of the contig costs, giving a value in [0, 1] (0 identical, 1 disjoint; both sets empty is 0, one empty is 1).
A contig that sits in several bins, on either side, is a repeat: by default
(`DISSIMILARITY_REPEATS=aware`) its copies are paired so that the dissimilarity is lowest, as PlasEval does (a capped search says so);
with `drop` only the first copy is scored.

**CHIMERIC.** A contig whose plasmid-aligned and chromosome-aligned segments are each at least `--chimeric-min-segment` (0.20) of it, and
jointly at least `--min-coverage` (0.80), while neither alone reaches 0.80.

**Assembly adequacy.** plasmid_adequacy = assembly-covered truth plasmid bases over truth plasmid bases (the table `label` writes with
`--coverage-out`); adequate when it reaches `MIN_ASSEMBLY_ADEQUACY`.

**Copy number.** Tool copy number of a matched bin = length-weighted mean contig depth (SPAdes `cov_`, Unicycler `depth=`) over the
length-weighted median depth of assembly contigs of at least 10 kb that are in no bin. Truth copy number = plasmid depth over the
length-weighted median chromosome depth of the per-replicon truth depth table. Reported as log2(tool / truth).

**Repeat content.** For canonical k-mers (the smaller of a k-mer and its reverse complement, k = `REPEAT_KMER`) of a replicon:
internal repeat fraction = positions whose k-mer occurs more than once in the replicon; chromosome shared fraction = plasmid k-mers also in
any chromosome replicon (the plasmid k-mers are hashed first and the chromosome streamed, so memory stays bounded by plasmid size).

**Depth anomalies.** Window means of read depth per replicon; centre = median, spread = 1.4826 x MAD (SD when MAD is 0); windows beyond
`DEPTH_ANOMALY_Z` spreads high or low, same-direction windows closer than the cluster distance merged into regions.

**Origin wrap.** Two query-adjacent same-strand blocks of one record on one replicon, the first ending within the indel tolerance of the
reference end and the second starting within it of the reference start (mirrored on the reverse strand), are a rotation. They are counted as
`origin_wraps`, not as a tandem duplication or relocation, and count as collinear.

## Weighted scorecard and circular maps (`report_scorecard.py`, `report_maps.py`)

An additional report view; it never changes a ranking. Thresholds and weights are in `config/scorecard.tsv` (weights sum to 100).

**Score transform.** Per metric, four thresholds (excellent, good, moderate, floor) and a direction. The score is piecewise linear through
(excellent, 100), (good, 85), (moderate, 60), (floor, 0), clamped to [0, 100]; lower-is-better metrics are the mirror image. A1 example: 99.45 percent
lies halfway between good (99.0, 85) and excellent (99.9, 100), so it scores 92.5.

**Band thresholds.** Metric band: excellent, good, moderate or poor by the thresholds, an edge value taking the better band. Overall band: score >= 90
excellent, >= 75 good, >= 55 moderate, else poor. Only the A1 identity thresholds (99.9, 99.0, 95.0, floor 90) are `fixed`; all others are `proposed`
and registered in `config/prereg.tsv`. A4 (SNP concordance) and C2 (structural variant F1) are `undefined`: no thresholds exist because no truth variant
set exists, and none were invented.

**Renormalisation.** `overall = sum(w_i x s_i) / sum(w_i)` over the metrics that could be scored; `scored weight share = sum(w_i scored) / sum(w_i all)`.
An unscorable metric is excluded with its reason, never scored as zero. A share below 0.5 is marked provisional.

**Scenario membership** (non-exclusive, from `benchmark.scenarios.tsv`). complex: tag `multi_plasmid`, `large_plasmid` or `repeat_rich`; annotated: tag
`annotated`; challenging: tag `low_depth` or `read_quality_band` = low; simple: has plasmids, no complex tag, and `read_x` >= 30. A scenario with fewer than
`SCORECARD_MIN_SAMPLES` (5) samples is flagged underpowered. Runtime, memory and success rate are per-tool and not scored per scenario.

**Circular maps.** One per truth plasmid, position 0 at the top, clockwise. Ring order from the outside: kb scale, truth genes (forward strand), truth genes
(reverse strand), features of unknown strand (replicon, mobility, IS, AMR), one ring per tool (at most `MAP_MAX_TOOLS` = 8, in leaderboard order), GC content
(deviation from the replicon mean), GC skew. **GC windows:** `window = max(200, length // 300)` bp; GC is the G+C fraction of each window and skew is
(G-C)/(G+C), 0 for a window without G or C. Plasmids longer than `MAP_MAX_BP` (600,000 bp) are not drawn. The maps show the truth annotation and each tool's
coverage of truth bases, not per-base wrong-replicon placement.

## Alignment-filter sweeps of the binning headline

`python/rank_sensitivity.py` re-scores the base-level F1 under each filter setting (MAPQ 0 and 30, identity 0.80 and 0.95, query coverage 0, minimum length 100 and 500)
and, since the review of 1 December 2026, also **re-matches the bins** under each setting and re-ranks on the length-weighted binning F1 (`headline:<setting>` rows
of `benchmark.rank_robustness.tsv`, compared with `headline:baseline`). Both use `score_bins.collect_bin_intervals`, the function the scorer itself uses, so a sweep at
the configured filters reproduces the recorded score; a difference above 1e-4 is warned about. The per-isolate CPRR is swept separately by threshold (`cprr@t` rows).

## Repeats and filtered predicted sequence (added columns)

The registered scores keep primary alignments that pass the length, identity, MAPQ and query-coverage filters. Predicted
bases outside them are neither credited nor charged, including every repeat that occurs on more than one molecule
(MAPQ 0), chimeric records below the coverage filter, and sequence that aligns nowhere. `python/repeat_resolution.py`
classifies those bases from an all-placements alignment (`minimap2 -c --secondary=yes -N 50`):

| Class | Column | Lower bound | Upper bound | Strict |
|---|---|---|---|---|
| All placements chromosomal | `multimap_chromosome_bp` | false positive | false positive | false positive |
| All placements on plasmids | `multimap_plasmid_bp` | true positive | true positive | true positive |
| Both | `multimap_mixed_bp` | charged to a chromosome | credited to a plasmid | charged to a chromosome |
| No placement | `noalignment_pred_bp` | ignored | ignored | charged against precision |

A predicted base claims one reference placement at most, preferring reference bases not yet covered. Results:
`precision_resolved_lower`, `recall_resolved_lower`, `f1_resolved_lower`, `f1_resolved_upper`, `f1_resolved_strict` and
`lw_bin_f1_resolved_lower`, `_upper`, `_strict`. They are blank when no all-placements alignment was made. The registered
endpoints are unchanged; making a resolved value a headline is a protocol decision
([registration](PROTOCOL_REGISTRATION.md)). `test/test_simulated_truth.py` checks both behaviours on simulated truth.

The expected and observed values on simulated truth (repeats, foreign sequence, chimeras, two chromosomes, merges and splits) are
published in [validation/simulated_truth.tsv](validation/simulated_truth.tsv) and checked by `test/test_simulated_truth.py`.

## Metagenomic track (experimental)

Separate from all methods above: communities are scored on assembly contigs against per-contig truth. Metric definitions, thresholds, their sources and the
statistical rules are in [METAGENOMIC_STANDARDS.md](METAGENOMIC_STANDARDS.md). These methods are not covered by the pre-registration of the isolate benchmark.

## Models: what each assumes and when it is withheld (`calibration_tools.py`)

The evaluation-side models share one toolkit and one gate file. A model reports a number only when its input passes the gates of `config/model_gates.tsv`; otherwise the row says why (`withheld`, `too_few_clusters`, `out_of_domain_uncalibrated`) and carries no number.

* **Calibration.** Platt scaling, temperature scaling and pool-adjacent-violators isotonic regression, all by fixed iteration counts (no random state). Isotonic is used only at or above `isotonic_min_points` points and `isotonic_min_clusters` independent clusters; the size gate comes from `docs/calibration_gate_simulation.tsv` (`python python/calibration_tools.py --check-gates` compares the two). Brier score, reliability bins with Wilson intervals, and ECE per stratum, with the worst stratum as the headline.
* **Splits.** By cluster, never by contig or isolate alone; `assert_no_group_split` is the leakage test every layer runs.
* **Uncertainty.** A cluster bootstrap resamples whole clusters; with fewer than two clusters the interval is empty.
* **Provenance.** `write_model_card` writes sorted JSON with the SHA-256 of each input and no time stamp.

What the simulation can and cannot show: it checks that the code recovers a planted miscalibration and that isotonic catches up with Platt as n grows; it is not evidence about plasmid data.

## Calibrated tier precision (`consensus_calibration.py`)

For isolates that have a reference, every contig with a tier and a truth label of plasmid or chromosome can be checked. `plasbench analysis consensus-calibration` writes, beside the scores: the share of each tier (and rule) that really is plasmid with a cluster-bootstrap interval, beside two simple comparators (the replicon rule, and all tiered contigs); a calibrator from the evidence score (smoothed share of independent families calling the contig plasmid, `(k + 0.5) / (m + 1)`) to a probability, validated **leaving one genus out**; and each contig's out-of-fold probability with a status.

* **No leakage.** A fold trains on other genera only, and every cluster that holds a contig of the held-out genus is removed from training (purged), because a BioProject can span genera. The function raises if a fold ever shares a cluster or a genus.
* **Calibrator.** Platt below `isotonic_min_points` points or `isotonic_min_clusters` clusters, isotonic at or above; both gates are in `config/model_gates.tsv`.
* **Abstention.** A contig whose probability is within `ambiguous_band` of 0.5 is `ambiguous`; one farther from the calibration contigs than `domain_quantile` of their own nearest-neighbour distances (standardised log length and depth ratio) is `out_of_domain_uncalibrated` and gets no probability. Both are counted in the model card.
* **Withheld.** Under `min_clusters` independence clusters or `min_organisms` genera every row is `too_few_clusters` with counts only; a genus under `stratum_min_points` contigs is `withheld`. On the shipped data (10 isolates, 4 bioprojects) this is the answer.
* **What it does not show.** A noise floor: ECE of a few hundred contigs is near 0.05 even for a perfect calibrator, so the claim is improvement over the raw score, per genus and in the worst genus, not an absolute level. Nothing here reads a scorer or changes a score.

## Latent-class error rates of the evidence families (`latent_class_tools.py`)

`plasbench analysis latent-class-tools` fits a Dawid-Skene model to the per-contig votes of the independent evidence families (`config/tool_families.tsv`; a tool that repeats another's evidence adds no family). Each family has a sensitivity and a specificity; the contig's class is latent; EM estimates both for every family and the probability that each contig is plasmid, from the votes alone. Length bands (under 5 kb, 5 to 50 kb, 50 kb and over) borrow `latent_shrink_m` pseudo-observations from the pooled fit.

* **Deterministic EM.** The start is the majority of the votes present (a tie is 0.5); MAP estimates with Beta(2,2) pseudo-counts, so nothing is exactly 0 or 1; at most 200 counted iterations; the maximised objective (log-likelihood plus the prior) never decreases and a test checks it; class 1 is always the class the families agree is plasmid (the classes are swapped if they came out reversed).
* **Conditional, not a population rate.** The table it reads holds only contigs that at least one tool called plasmid, so a family's sensitivity here is among contigs somebody flagged. Every row says so in its `scope` column. It ranks families by how they err on contested contigs.
* **Independence is assumed and tested.** For every pair of families the agreement is compared with what independence given the class predicts (a z score); a pair above `latent_dependence_z` is `dependent`. A family that copies another is flagged at once. Fewer than `latent_min_families` families, or under `latent_min_votes` votes for a family, and the model is `underdetermined`, not guessed.
* **Checked against truth where truth exists.** The card records the true sensitivity and specificity of each family on the same contigs, the rank correlation of estimated and true balanced accuracy across families, and the posterior's accuracy beside the family majority's. The estimate sits beside a tool only if it tracks the truth (the hidden-reference gate's rule); it is read by no scorer and sets no weight.
* **Withheld.** Under `min_clusters` independence clusters every row is `too_few_clusters`. Shipped data is below it.

## Repeat multiplicity from read depth (`repeat_depth_decomposition.py`)

A repeat that lies on several molecules assembles into one contig whose depth is about the sum of its copies: `depth ~ sum_j n_j * depth_j`, `n_j` = 0, 1, 2, ... copies on molecule `j` (the chromosome is a molecule). `plasbench analysis repeat-depth` finds **every** integer assignment the depth supports, not one.

* **Exact and counted.** Enumeration with pruning; the work is counted in search nodes (`repeat_work_limit`), never wall-clock, so the same input gives the same bytes. Reaching the limit is `work_limit_reached` and the ranges describe what was seen.
* **Slack.** A Huber loss on the residual in units of `repeat_rel_sd` times the depth: beyond `repeat_huber_delta` deviations the penalty is linear, so one noisy contig does not force a wrong integer. More than `repeat_hard_z` deviations away is not a solution; with none left the repeat is `infeasible` and the nearest distance is reported.
* **Alternatives, not a point.** Every assignment within `repeat_margin` log-likelihood units of the best is listed with its relative likelihood; each molecule's feasible range is the minimum and maximum over them. The simplest assignment (fewest molecules, then fewest copies, then name order) is labelled the representative and "one of several" whenever more than one exists. Molecules of equal depth give `underdetermined`: depth cannot tell them apart.
* **Cross-checks.** An iterative-subtraction solver is reported beside the exact answer (`subtraction_agrees`). Where a tool's bins place the repeat, its implied assignment (one copy on each molecule that holds it) is `consistent` or `inconsistent` with depth, or `not_evaluable`.
* **Validated on planted truth only.** A test draws 300 repeats on random molecule depths with 5 percent noise: at least 90 percent have the true assignment among the alternatives (or are flagged underdetermined with it inside) and at most 3 percent are a unique, wrong answer. Real read depth is noisier and mapping of repeat reads is ambiguous, which is where this is least reliable. It is not a statement about real data.
* **Bias to know.** A bin's mean depth includes the repeat itself, so a deep repeat inflates the molecule it sits on.

## Conformal reliability bound (`conformal_confidence.py`)

`plasbench analysis conformal-confidence` is split conformal prediction of a loss. A reference-free predictor gives each unit a `predicted` loss (0 perfect, 1 worst); on calibration isolates that have a reference the loss was also measured (`observed`). With the signed residuals `observed - predicted`, for a new unit drawn like the calibration units `P(loss <= predicted + q) >= 1 - alpha`, where `q` is the k-th smallest residual, `k = ceil((n + 1)(1 - alpha))`. The reported `reliability_lower_bound` is `1 - min(1, predicted + q)`.

* **Exact, never capped.** When `k > n` (for alpha 0.05, fewer than 19 units) there is no finite quantile, and nothing is reported for that stratum. Capping at the largest residual would claim coverage the data cannot give.
* **Mondrian strata and backoff.** Strata are `taxon_group / sequencing_mode / size_class`. A stratum supplies a quantile only with `conformal_stratum_min_units` units, `conformal_stratum_min_clusters` independence clusters (units of one cluster are not independent) and a finite quantile. A unit whose own stratum fails takes the first ancestor (mode, then taxon, then all units) that itself passes (`low_support_backoff`); with none, `out_of_domain_uncalibrated`, no number.
* **What the sentence says.** Marginal over units drawn like the calibration set, not conditional on this unit: "of units with a reported reliability of at least X, at least 95% were that reliable (n calibration units in m clusters)". It is called a reliability score, never guaranteed precision.
* **Audit.** With a held-out table the observed coverage per stratum is compared with `1 - alpha` using a binomial standard error that is never zero; more than `conformal_coverage_se` errors below nominal is `stale`, and a coverage claim needs `conformal_min_units` held-out units.
* **Not built.** Cross-conformal for few clusters: the predictor is supplied, not fitted here, so there is nothing to refit per fold; with few clusters the answer is withheld. The reference-free predictor itself (tier, depth uniformity, circularity closure) is an input, and its quality limits how tight the bound is.

## Does a non-linear model predict difficulty better? (`feature_model_comparison.py`)

`plasbench analysis feature-models` compares three deterministic models of an outcome (1 = recovered) from features a tool never sees, by **leave-one-group-out** cross-validation (the group is the plasmid lineage or the independence cluster): the ridge logistic regression of `difficulty_model.py` (the baseline), a Gaussian naive Bayes, and gradient-boosted decision stumps (fixed rounds and learning rate, no early stopping on the data being judged). A unit is predicted only by a model fitted without its group.

* **Adoption rule.** A challenger is `adopted` only when its out-of-fold AUC beats the baseline's with a 95 percent cluster-bootstrap interval of the difference that excludes zero; otherwise `not_adopted` and the ridge stays. Under `min_clusters` groups every row is `too_few_clusters`. The rule exists because a flexible model on a few dozen units can look better by chance.
* **Calibration.** The out-of-fold probabilities are mapped by Platt scaling fitted on the other groups' predictions (cross-fitted), and the expected calibration error before and after is reported.
* **Tested.** On a linear truth neither challenger is adopted; on a non-monotone truth the baseline fails and a challenger is adopted with an interval above zero; when a group fingerprint is the only signal, leave-group-out finds nothing while a unit-level split of the same table finds it, which is the leakage the grouping prevents.
* **Not built.** An order-k Markov composition likelihood-ratio feature: it is a plasmid-versus-chromosome classifier and needs a labelled sequence set to train, which would add a tool that competes with the tools judged (the scope decision of 2026-12-29).

## Shadow-mode ablation and the neutrality guarantee (`model_ablation.py`)

`plasbench analysis model-ablation` runs the evaluation-side layers beside the raw benchmark, never replacing a number, and puts them in one matrix with simple arms on the same labelled contigs: every contig called plasmid (trivial), the replicon rule (naive), the best single evidence family (chosen on the other clusters of a five-fold split by cluster), the majority of the independent families, tier 1 and tiers 1 or 2, the latent-class posterior and the out-of-fold calibrated score (abstentions counted and called not-plasmid).

* **The comparison.** Precision, recall and F1 over the labelled contigs in the table (a contig somebody flagged, so recall is among flagged contigs, not among all plasmid contigs), the F1 in each genus, and the **worst genus** among genera with at least `stratum_min_points` contigs, because a mean can hide a failing stratum. The baseline is the better, by F1, of the trivial and the naive arm.
* **The verdict.** `adds_value` only when the 95 percent cluster-bootstrap interval of the F1 difference from the baseline is above zero; otherwise `does_not_add_value`, reported and **not tuned until it passes**. A layer that is itself withheld is `withheld`; under `min_clusters` clusters every row is `too_few_clusters`.
* **Neutrality is tested, not asserted.** `test_models_neutrality.py` checks that no scorer or report module imports a model layer, that no layer names `scores.tsv` or opens a file for writing outside the shared writers, and that running every layer next to an existing result tree leaves each existing file (the scores, a tool's raw output, a consensus table) byte-identical and writes only its own `benchmark.*` tables. A test that plants a scorer importing a layer must fail.

## Exact dissimilarity beside the registered value (`dissim_exact.py`)

The registered `bin_dissimilarity` pairs the copies of every repeated contig by a branch and bound with a call cap; a search that reaches the cap returns an upper bound and says `capped`. `dissim_exact.py` computes the same quantity with a stronger method and writes both side by side (`benchmark.dissim_exact.tsv`, with a model card). It never replaces the registered value, never writes `scores.tsv` and never changes a rank.

* **Why it is exact.** The dissimilarity is a sum over bins of a cost that depends only on the cells (predicted bin, truth bin) of that bin, so it is additive over the connected components of the graph linking every predicted and truth bin that share a contig. Repeat families in different components cannot affect each other; each component is searched on its own with its own budget and the optimum is the sum of the optima.
* **Budget.** Calls are counted, never timed; the default is 2,000,000 per component (the registered search spends 200,000 on the whole instance). A component that reaches it gives `work_limit_reached` and the value is an upper bound.
* **Measured.** On the 53-isolate PlasEval cohort (`docs/validation/dissim_exact_ecoli53.tsv`): 212 pairs, registered search capped on 2, exact finished on 1 of them (registered minus exact = 0.003047), the other still capped. This is a measurement, not a decision: whether the registered value moves is the owner's, under the scoring-change rule in `docs/FEATURE_FREEZE.md`.

## Reference arm: plasmid bins by exact optimisation (`tools.d/available/reference_arm`)

An optional add-on, off by default and never on the search path, that bins an assembly graph by exact set packing of depth-consistent cycles with a connected-components fallback (the baseline it must beat). Standard library only; work is counted in search nodes; bin labels are canonical. It reads no output of any benchmarked tool, never feeds a score, a rank or a consensus, and is labelled a reference arm in every table. Stated limits: link orientation is ignored, repeats are not shared between bins, a plasmid at the chromosome's depth is not a candidate, and no replicon or marker evidence is used. It has been unit-tested on planted graphs and **has not been run on a real cohort**; until it is, its scores are unmeasured.

## Running the independent-truth cohort, and rebuilding the analyses (`cohort_run_kit.py`, `reproduction_kit.py`)

`cohort_run_kit.py` prepares, and never runs, the cohort: a run plan with the cluster-gate arithmetic and a rough read-volume estimate, a resumable run script, and an after-run script that consolidates and calls every model. `reproduction_kit.py run` rebuilds the unit tests, the validation report and an exact-dissimilarity table for the first isolates of the PlasEval cohort on any machine, compares SHA-256 hashes (line endings normalised) with `docs/reproduction_hashes.tsv`, and writes a pass/fail sheet an outside group can send back. A recorded hash is rewritten only by `reproduction_kit.py record`, after a deliberate change.

### How the models run

Stage 6 starts the consensus-fed models (`consensus-calibration`, `latent-class-tools`, `repeat-depth`) when the consensus tables exist and records a skip with its reason when they do not; the others (`conformal-confidence`, `feature-models`, `model-ablation`, `dissim-exact`) are commands because they need inputs a run does not hold by itself (a frozen calibration set, a feature table, a bins folder). Every table they write has a column contract in `config/table_contracts.tsv`.

### Models under bad input

Every model analysis checks its input files first and exits 2 with a message when one is missing, so a wrong path is never mistaken for "too few clusters". The shared toolkit refuses what it cannot fit honestly: NaN or infinite values, probabilities or labels outside [0, 1], negative weights and lists of different lengths; a fit that saw nothing, one class only, or reached the end of its search range reports `converged = false`. A held-out audit (conformal coverage) must share no unit and no cluster with the calibration set. A taxon group the calibration set never saw is `out_of_domain_uncalibrated`: the pooled strata describe other taxa. The latent-class model fits on contigs voted on by three or more families only, and is withheld when the families never disagree. A repeat is decomposed only when every molecule of its tool has a usable depth. `python/reproduction_kit.py run --quick` skips the two slowest tests and its sheet says it is not a reproduction. The tests are in `test/test_models_adversarial.py` and at the end of each model's own test file.

## The model and bin views of the report (`report_models_view.py`, `report_model_charts.py`, `report_query.py`, `bins_explore.html`, `figure_pack.html`)

Descriptive views over tables the analyses wrote; none feeds a score. The reliability curve is the isotonic fit of the observed plasmid share on the calibrated probability (`calibration_tools.isotonic_fit`), with ten equal-width bins and Wilson intervals. The conformal coverage band is the observed coverage plus and minus 1.96 standard errors. A copy-number range is parsed from `feasible_ranges`. The command-bar query is `column OP value` clauses joined by `and` (`=`, `!=`, `<`, `<=`, `>`, `>=`, `~`); numbers compare as numbers, a blank never satisfies a number test, and nothing is evaluated. The bin ridgeline is a Gaussian kernel density of `log2(median copy number)` with fixed bandwidth 0.3; the treemap's block area is proportional to bases; a brush keeps a bin only when every brushed feature has a value in range. The feature map lays the contigs of a bin end to end, longest first, and draws a circle only when the assembly graph closes the bin. The figure pack is a stored (uncompressed) zip with a CRC-32 per member. Details and limits: [REPORT_MODELS.md](REPORT_MODELS.md), [BIN_SCORECARD.md](BIN_SCORECARD.md).

## Which tool, for what (`report_which_tool.py`)

A report section that reads four tables the run already wrote, side by side, so a reader can ask which tool does well for which plasmids, how it fails, and at what cost:
`benchmark.recovery_by_replicon.tsv` (completeness by plasmid size, replicon, insertion sequences, resistance genes, sequence shared with the chromosome, contiguity of the isolate's own assembly),
`benchmark.plasmid_diagnosis.tsv` (whole, fragmented, duplicated, chimeric, missed), `benchmark.cost_accuracy.tsv` (endpoint per thread-hour with an interval) and, when a stress
simulation was run, `benchmark.stress_thresholds.tsv`.

The cost table follows the ranking: results the ranking leaves out for possible database overlap are left out, tools are compared only on the isolates every one of them was measured on,
and results reused from an earlier run (which have no runtime) are counted, not dropped. A diagnosis row under 5 plasmids is shown as underpowered. The stress thresholds read each tool on
the metric the run's leaderboard ranks it by and score a failed run 0; for `copy_number`, `similarity` and `mixed_strain` a LOWER value is the harder one. Every replicon of a stress isolate is simulated at
the same depth unless the knob is `copy_number`, so tools that separate plasmids from the chromosome by coverage are at a disadvantage in the other conditions.

Nothing is computed that those tables do not already say, and nothing is added up: there is no composite score, no "best tool" and no recommendation, and no ranking, comparison or
recommender reads the section. Each cell carries an evidence word and a shape: **measured** (enough plasmids or genomes to read), **underpowered** (the stratum's own flag, shown and not
hidden), **simulated only** (a controlled condition, not accuracy on real isolates) or **not assessed** (the table or cell was not written, so nothing is claimed). A blank value was not
measured; it is not zero. Many strata are examined, so one stratum is a lead to check, not a finding.


The tool-agreement tables (`consensus_evidence.py`, README section "Tool agreement", docs/CONSENSUS.md) say whether the tools that agree repeat each other's evidence and whether their mistakes differ. Support is counted in independent evidence families (`config/tool_families.tsv`), the assembly every tool ran on is checked against its graph by sequence hash, bins are matched across tools by overlap and not by name, and the diversity of right and wrong calls is Yule's Q and Cohen's kappa over contig bases with an interval resampled over isolates. Descriptive; no score or rank reads it.

**Stress simulation** (`python/simulate_stress.py`, `plasbench analysis simulate-stress`). One real, complete reference is changed in one biological way at a time, reads are simulated from the changed genome, and the tools are run on them. The truth after the change is known exactly, so a drop in a tool's score is attributed to that one change. The conditions are copy number (any positive ratio, including above 100x), plasmid count, similarity between two plasmids, an inserted repeat shared by every replicon, a chromosome region copied into a plasmid, and a second strain of the species mixed into the sample. The answer is simulated and exploratory; it never enters a headline table or a ranking, and the tool-failure thresholds (`stress_thresholds.py`) are read from its scores.

**Tool complementarity** (`python/tool_complementarity.py`, `plasbench analysis tool-complementarity`, `benchmark.tool_complementarity.tsv`). For each truth plasmid it records which tools recover it, which plasmids only one tool recovers, and the upper bounds of combining tools: the best single tool, the union of tools, and the best choice of tool per isolate. The bounds are ceilings for discussion, not tools, and are never ranked. They use the tools' own per-plasmid tables and no new run.
