# Evidence-fusion audit (PEFR) for predictions without a reference

For an isolate that has no reference sequence, `plasbench analysis pefr-audit` says what the reads and the assembly graph **support, contradict or leave open** about each tool's prediction, one claim at a time, which explanations remain open, and what evidence would settle them. It is a reference-free assessment mode beside the reference-based scores. It rebuilds nothing, picks no best tool and gives no probability. The formulas, the corrections it adopts and everything not built are in the README section "Evidence-fusion audit (PEFR)"; this page is the reference for commands, tables and columns.

Experimental. The thresholds in `config/pefr_rules.tsv` are starting values, not calibrated on any cohort, and nothing here has been checked against hidden references. Nothing reads these tables to score, rank or recommend (`test/test_pefr_audit.py` enforces that).

## Commands

```bash
plasbench analysis pefr-audit --results-dir results                 # reads results/benchmark.reference_free_evidence.tsv (and the consensus and posterior-graph tables if present)
plasbench analysis pefr-audit --in-prefix results/benchmark --out-prefix out/benchmark
plasbench analysis pefr-audit --results-dir results --independent-reads    # the evidence reads are a second library or long reads, not the reads that built the assembly
plasbench analysis pefr-audit --results-dir results --perturb 0.2          # move the thresholds by 20 % instead of 10 % (0 turns the sensitivity off)
plasbench analysis pefr-audit --evidence E.tsv --consensus C.tsv --posterior-status S.tsv --posterior-switches W.tsv --rules my_rules.tsv --out-prefix out/benchmark
```

In a run, stage 6 does it for you after the reference-free evidence and posterior-graph steps (`RUN_PEFR_AUDIT=1`, the default; it only reads tables stage 6 already wrote, costs seconds and changes no score). For the identifiability row to say more than "not assessed" the posterior-graph track must have run: `RUN_POSTERIOR_GRAPH=1`, with an `assembly_graph.gfa` per sample ([POSTERIOR_GRAPH.md](POSTERIOR_GRAPH.md)). Exit 0 on success; 2 when the evidence table or the rules file is missing or broken (a message, never a traceback).

| Setting | Default | Meaning |
|---|---|---|
| `RUN_PEFR_AUDIT` | 1 | run the audit in stage 6 |
| `REFERENCE_FREE_MAP_MAX_PAIRS`, `REFERENCE_FREE_KMER_MAX_PAIRS` | 500000, 200000 | read pairs the mapping and k-mer checks may use; the evidence table records whether a cap was reached and the audit carries it as a `reads_capped` caveat |

## Stage 2: evidence, joint posterior and the synthetic panel

The audit reads three more kinds of evidence (written by `pefr_evidence.py`, formulas in the README section "Phase two") and a second command scores five explanations of each prediction against each other.

```bash
plasbench analysis pefr-evidence --results-dir results --data-dir data --sample-sheet samples.tsv     # corrected depth, junction likelihoods and masks, recurrence -> benchmark.pefr_*.tsv
plasbench analysis pefr-evidence --results-dir results --data-dir data --no-reads                       # depth and recurrence only (no read mapping)
plasbench analysis pefr-audit --results-dir results                                                    # now also reads benchmark.pefr_extra_evidence.tsv
plasbench analysis pefr-posterior score --results-dir results                                          # benchmark.pefr_posterior.tsv and benchmark.pefr_posterior_summary.tsv
plasbench analysis pefr-posterior calibrate --results-dir results --labels labels.tsv --clusters clusters.tsv   # held-out calibration on predictions whose explanation is known
plasbench analysis pefr-panel --out panel_out --isolates 24 --seed 7                                   # the seeded synthetic repeat panel and its calibration run
```

| Table | What it holds |
|---|---|
| `benchmark.pefr_extra_evidence.tsv` | the new observations (categories `copy_number`, `junction_reads`, `cross_isolate`) in the evidence table's own columns |
| `benchmark.pefr_depth.tsv` | per contig: GC, depth, corrected depth, copy ratio to the chromosome, copy-number class |
| `benchmark.pefr_junctions.tsv` | per candidate junction between record ends: spanning pairs, pairs expected if joined and if not, LLR, probability |
| `benchmark.pefr_masks.tsv` | per stretch the reads cannot vouch for: record, start, end, reason (uncovered, low_depth, excess_depth, ambiguous) |
| `benchmark.pefr_cross_isolate.tsv` | per prediction: sketch size, recurrence fraction, clusters sharing it |
| `benchmark.pefr_posterior.tsv`, `..._summary.tsv` | five probabilities per prediction; the leading explanation, margin, entropy and `resolved` or `unresolved: A or B` |
| `benchmark.pefr_calibration.tsv`, `benchmark.pefr_weights.tsv` | only from `calibrate`: held-out metrics with the gate, and the fitted weights |
| `benchmark.pefr_panel.tsv`, `..._panel_graph.tsv`, `..._labels.tsv` | only from the panel: each prediction's label, leading explanation and claim states; the identifiability check; the labels |

| Setting | Default | Meaning |
|---|---|---|
| `RUN_PEFR_EVIDENCE` | 1 | run `pefr_evidence.py` in stage 6 (maps at most `REFERENCE_FREE_MAP_MAX_PAIRS` pairs onto each prediction; skipped for an isolate with no reads) |
| `RUN_PEFR_POSTERIOR` | 1 | run `pefr_posterior.py score` in stage 6 (reads tables only) |

The new rules are in `config/pefr_rules.tsv` (`mem_corrected_depth_spread`, `mem_copy_classes`, `mem_linked`, `clo_read_pairs`, `str_masked`, `mem_recurrence`) and the posterior's tables in `config/pefr_hypotheses.tsv`; both files' SHA-256 go into the provenance records. Everything is experimental and uncalibrated. The synthetic panel is the maintainer's own simulation: it shows that the chain runs and what it finds on a simulated world, not how it behaves on real isolates, and the claims ledger records it as `software_only`. The first run of the panel (24 isolates, seed 7) is described in the README section "Phase two": the expert values name the right explanation for 47 % of the predictions and resolve none; with weights learned by held-out cluster the figure is 78.7 % but the calibration gate is not passed; the posterior-graph track called 6 of 24 shared-repeat graphs resolved.

## Stage 3: graph model, orthogonal evidence, encoder, conditional reconstruction

```bash
plasbench analysis pefr-structure --results-dir results --data-dir data --sample-sheet samples.tsv   # graph model; long reads and Hi-C if the isolate folder holds long_reads.fastq / hic_R1.fastq + hic_R2.fastq
plasbench analysis pefr-structure --results-dir results --no-long-reads --no-hic                      # short reads and the graph only
plasbench analysis pefr-encoder train --labels labels.tsv --model encoder.json                        # labels: isolate, class (plasmid|chromosome), fasta
plasbench analysis pefr-encoder score --model encoder.json --results-dir results
plasbench analysis pefr-posterior calibrate-real --scores results/scores.tsv --sample-sheet samples.tsv
```

Setting `RUN_PEFR_STRUCTURE=1` (default) runs the structure step in stage 6; `PEFR_ENCODER_MODEL` names a validated model (none ships). Tables: `benchmark.pefr_switches`, `pefr_walks`, `pefr_bridges`, `pefr_hic`, `pefr_reconstruction`, `pefr_graph_identifiability`, `pefr_orthogonal_evidence`, `pefr_encoder_evidence`, `pefr_encoder_cv`, `pefr_calibration_real`. Formulas and the synthetic-panel result are in the README section "Phase three". New rules: `mem_walk`, `mem_hic`, `clo_long_reads`, `mem_encoder`; `test/test_pefr_stage3.py` checks each on inputs whose answer is known.

## Stage 4: soft sequence evidence, Bayes factor, target-decoy, perturbation, exports

```bash
plasbench analysis pefr-inference --results-dir results --data-dir data --sample-sheet samples.tsv      # evidence, structure, audit, posterior, export in order
plasbench analysis pefr-inference --results-dir results --data-dir data --labels labels.tsv             # also calibration and the target-decoy table
plasbench analysis pefr-export --results-dir results --data-dir data                                    # equivalence_classes.json + bandage_nodes.csv per isolate with a graph
plasbench analysis pefr-posterior decoy-fdr --in-prefix results/benchmark --labels labels.tsv           # benchmark.pefr_decoy_fdr.tsv
plasbench analysis pefr-panel --out panel --isolates 24 --seed 7 --perturb 6                           # also judge 6 isolates on 50 / 20 / 10 % of the reads
```

New evidence (in `benchmark.pefr_extra_evidence.tsv`): `kmer_read_completeness` (rule `seq_kmer_incomplete`, same reads family), over solid k-mers whose count cutoff follows the k-mer depth (`pefr_composition.solid_threshold`: errors repeat by chance at high depth, so a fixed cutoff of 2 read 0.23 against a true plasmid), `bin_gc_spread_z` (rule `mem_gc_spread`, a guard row that can only contradict) and `gc_offset_z` (reported, no rule). New columns and tables: `log10_bayes_factor_plasmid` in `pefr_posterior_summary`, `pefr_decoy_fdr`, `pefr_exports`, and in the panel's folder `pefr_panel_perturbation`. Setting: `RUN_PEFR_EXPORT=1`. Formulas, the choices not adopted from the fourth plan (no required rep or partition gene, no heavy chromosome-marker penalty, no circular completeness, no independent k-mer and depth factors) and the bounds are in the README section "Phase four". `test/test_pefr_stage4.py` checks each part on inputs whose answer is known.

## The six claims

| Claim | Asks | Families that speak to it |
|---|---|---|
| `sequence_supported` | do the bases of the prediction exist in the reads? | reads (mapping, k-mer support) |
| `plasmid_derived` | is it plasmid and not chromosome or an artefact? | annotation (prior): replicon and relaxase markers support, rRNA and universal markers contradict |
| `molecule_membership` | do the pieces of one bin belong to one molecule? | assembly depth (contradicts only), tool agreement (shared) |
| `structure_order` | is the order of the pieces what the reads show? | reads (discordant pairs, depth drops, collapsed or duplicated k-mers) |
| `circular_closure` | do the ends join? | graph, orthogonal (a validated closure file) |
| `cargo_context` | are its AMR genes and insertion sequences placed by more than one tool? | tool agreement (shared) |

States: `contradicted` (some family contradicts it; contradicting evidence counts whatever its role), `supported` (a family of read or graph observations supports it, none contradicts), `prior_only` (only annotation supports it), `shared_only` (only agreement between tools that bin the same assembly supports it), `neutral` (measured, nothing for or against), `not_measured`. A blank is "not measured", never zero. On the evidence PlasBench holds today `plasmid_derived` and `molecule_membership` are at best `prior_only` or `shared_only`: no row can show from reads alone that a sequence is a plasmid molecule.

### Independence

| Column | Meaning |
|---|---|
| `tool_uses_evidence` | yes, no or unknown: does the tool's own method use the evidence the supporting families rest on (`config/tool_evidence_use.tsv`). Unknown is never read as independent. |
| `independent_support` | `yes` only if a supporting data family comes from data other than the reads the assembly was built from (a spanning technology, or reads declared with `--independent-reads`) **and** the tool does not use it; `unknown` if the data is separate but the tool's use is unknown; `no` otherwise, which is the case for every read-based claim unless the reads are declared independent |
| `threshold_stable` | `no` when the state changes if the claim's thresholds move by `--perturb` (default 10 %), jointly or one rule at a time |

## Tables (`benchmark.pefr_*.tsv`, beside the evidence)

| Table | Columns |
|---|---|
| `pefr_claims` | sample, tool, claim, state, families_supporting, families_contradicting, families_neutral, tool_uses_evidence, independent_support, orthogonal_validation (closure only: yes or not_supplied), threshold_stable, basis (each family with its sign and values), caveats, status (why a claim is not measured) |
| `pefr_identifiability` | sample, producer, state, switches, abstained, reason, status |
| `pefr_alternatives` | sample, tool, alternative, because: `chromosomal_segment`, `repeat_ambiguous_path`, `fusion_of_replicons_or_chimeric_join`, `integrated_element`, `novel_or_unplaced_sequence`, each with the observations behind it; hypotheses, not findings |
| `pefr_next_steps` | sample, tool, step, because |
| `pefr_ablation` | sample, tool, claim, dropped_family, state_full, state_without, changed |
| `pefr_sensitivity` | rule_id, claim, factor, predictions_assessed, predictions_changed, changed; one row per rule and direction, and `ALL:<claim>` rows that move every threshold of a claim together. Whole-number thresholds (none, at least one, all) are not moved |
| `benchmark.pefr.provenance.json` | the rules file's SHA-256, input SHA-256s, the read caps, whether independent reads were declared, the perturbation, and the statement that nothing is calibrated |

Caveats: `internal_consistency` (the evidence is the reads, graph or depth of the data the assembly was built from), `no_graph` (no assembly graph, so closure is not measured), `not_assembly_contigs` (the tool writes sequences that are not contigs of this assembly, so graph and agreement evidence cannot be tied to it), `no_prediction`, `reads_capped(map=…,kmer=…)` (a check stopped at its cap; depth and junction figures for a low-copy plasmid are lower bounds), `reads_cap_unknown(...)` (an older evidence table that does not say whether a cap was reached), `tool_uses_this_evidence`.

## Hidden-reference test

`hidden_reference_validation.py` adds each claim as a metric of category `pefr`, the state as an ordered score (contradicted < neutral < shared_only < prior_only < supported); a claim that is not measured for a tool is left out. They meet the same registered statistic, split and statuses as every other reference-free metric, so a claim is `validated` only when its discovery and held-out intervals agree. No cohort has been run through it yet, and with the cohorts so far the expected status is `too_few_clusters`.

## Identifiability

From the posterior-graph track's own tables: `resolved` (no switch the data leave open, or no switch at all), `supported_not_unique` (some switches the data cannot settle), `not_identifiable` (every switch is one), `not_assessed` (the track did not run, there is no graph or depth, or the sampler did not settle: truncated enumeration or chains that disagree, in which case the abstentions are not evidence about the data). Short reads cannot say which molecule owns a repeat longer than the fragment; where that is so the next step is long reads, Hi-C or junction PCR, not a more confident guess.

## The per-bin check beside it

PEFR judges a tool's prediction as a whole. [`docs/BIN_SCORECARD.md`](BIN_SCORECARD.md) judges each predicted bin on its own: replicons, mobility, partition and
toxin-antitoxin genes, chromosomal markers, copy-number spread and structure, with a flag, a reason and "not measured" where the evidence is absent. It reads the
same annotation and read evidence, writes only descriptive tables, and feeds no score, rank or recommendation. A bin it marks `suspect` does not change any
PEFR claim, and the reverse also holds.

## Next steps

`deeper_short_reads_or_an_independent_library` (sequence contradicted), `inspect_the_junctions_then_span_them_with_long_reads` (structure contradicted), `check_for_chromosomal_sequence_in_the_prediction` (plasmid-ness contradicted), `check_whether_the_bin_merges_molecules_of_different_depth` (molecule membership contradicted), `add_read_level_evidence_of_membership` (plasmid-ness and molecule membership rest on priors, on agreement or on nothing), `long_reads_or_hi_c_or_junction_pcr_to_bridge_the_repeats` (identifiability not resolved), `independent_spanning_evidence_before_calling_the_circle_closed` (closure rests on the graph alone), `do_not_assign_AMR_or_insertion_sequences_to_this_plasmid_without_linkage` (cargo contradicted), `none_needed_for_the_claims_assessed`.

## Changing the rules

`config/pefr_rules.tsv` is a table, one observation per row, with its family, role (`data`, `prior` or `shared`), kind and thresholds; the header comments define each. A copy can be given with `--rules`. Changing a threshold changes states, so a result names the rules that made it by SHA-256 in the provenance file. Do not tune the thresholds on the cohort you then report on.

## Real data: the fitted composition model and the long-read check

```bash
plasbench analysis pefr-training-data --out-dir training --per-genus 6                 # complete RefSeq genomes, split into plasmid and chromosome sequence (needs the network)
plasbench analysis pefr-encoder train --labels training/labels.tsv --model encoder.json --max-windows 60
plasbench analysis pefr-orthogonal-check --contigs contigs.fasta --long-reads ont.fastq.gz --truth truth.fasta --out-prefix out/benchmark
```

**The composition model, fitted on real genomes.** `pefr-training-data` asks the NCBI Datasets API for complete RefSeq genomes of twelve genera (Escherichia, Klebsiella, Salmonella, Enterobacter, Citrobacter, Acinetobacter, Pseudomonas, Staphylococcus, Enterococcus, Bacillus, Vibrio, Shigella), skips every assembly accession and BioSample named anywhere under `cohorts/` (version numbers ignored, so a newer version of a benchmark assembly is skipped too) and any second assembly of a BioSample already taken, keeps a genome only if it has a chromosome of at least 500 kb and a plasmid of at least 3 kb, and splits each into `<accession>.plasmid.fasta` and `<accession>.chromosome.fasta` by the record header (a header naming a plasmid is a plasmid; a header naming neither is skipped, not guessed). It writes `labels.tsv` (isolate, class, fasta, group = genus) and `manifest.tsv` with the SHA-256 of every file. What it does not remove: a training genome can still be a near-relative of a benchmark isolate, and the label is the record header's word, not a curated review.

`pefr-encoder train` now validates twice. The isolate is held out as before; when every isolate has a `group` and there are at least 3 genera it also holds out whole genera, so a relative of a training isolate is never in the test fold. A model is marked `validated` only if **both** held-out AUROCs reach 0.85 (and there are 10 isolates). The model records `windows_per_class`, the genera it was trained on and both AUROCs. `--max-windows` lowers the windows kept per isolate and class (default 400) to fit faster.

*Result (30 Dec 2026).* 55 isolates in 10 genera, 9.4 Mb of plasmid and 247 Mb of chromosome. The fetch asked for 12 genera and up to 6 isolates each from the first 80 reports; Salmonella and Bacillus gave none (every candidate in the first 80 was a cohort assembly or lacked a plasmid under the filters), and Escherichia, Klebsiella and Pseudomonas gave 3, 5 and 5. The manifest lists what was taken. Held-out AUROC leaving isolates out **0.717**, leaving genera out **0.630** at 60 windows per class (5,725 windows), and **0.717** and **0.610** at 150 (12,488 windows), against the bar of 0.85. **The model did not validate, so none ships and the scorer refuses it.** The 2 kb, 4-mer composition signal is weak on real genomes: a plasmid is closer in composition to its host than to other plasmids, and the genus-held-out figure, the one that matters for a novel isolate, is lower still. The synthetic panel's encoder AUROC was never evidence for this; the real figure is. Trying more window sizes or k until one passes on the same held-out genomes would be fitting to the test, so no variant was tried; a different feature set needs a fresh set of genomes held back for it (the manifest names the ones used).

**Long reads on a real isolate.** `pefr-orthogonal-check` places each contig on the isolate's closed assembly (minimap2 `-x asm5`; the replicon that holds at least 80 % of the contig, else `unplaced`, or `multi` when the contig's bases are spread over replicons), maps the long reads to the contigs and chains them into bridges as the audit does, and judges each bridge: `same_molecule` (all three contigs on one replicon), `crosses` (placed on different replicons) or `not_judged` (a contig is unplaced or multi). It writes `benchmark.pefr_orthogonal_check.tsv` (descriptive; not read by any score).

*Result (30 Dec 2026), two real isolates from the registration trial, each with real nanopore reads from the ENA and the trial's shared SPAdes assembly, judged against the isolate's closed RefSeq assembly (one run each).*

| Isolate | Replicons in the closed assembly | Long reads used | Contigs: one replicon / a repeat on several / not found whole | Bridges judged | On one molecule | Crossing molecules | Not judged |
|---|---|---|---|---|---|---|---|
| *Salmonella enterica* SAMN40557195 | 1 chromosome, 1 plasmid | all of SRR28399429 (714 MB file) | 74 / 0 / 5 of 79 | 207 (9,678 reads) | 207 | 0 | 0 |
| *Escherichia coli* SAMN39992786 | 1 chromosome, 8 plasmids | the first 300,000 reads of SRR28036862 (the file is 3.2 GB; the download was stopped early) | 179 / 28 / 49 of 256 | 526 (14,768 reads) | 447 (0.850; 0.886 with at least 2 reads) | 79 (852 reads) | 46 |

Reading: on the one-plasmid isolate every bridge joins one molecule, and 10 of 10 plasmid contigs and 49 of 64 chromosome contigs sit in a bridge. On the eight-plasmid isolate **about 15 % of the judged bridges cross molecules** even after a repeat found whole on two replicons is allowed to belong to both (28 such contigs). A long-read bridge is therefore evidence for a join, not proof of one, which is how the audit already uses it (a data family that can support a claim, never settle it alone); the crossing share is the figure to read the audit's closure and membership thresholds against once a cohort exists. Limits: two isolates, one run each; the closed assemblies were built from long reads of the same BioSamples (the trial's truth is a hybrid assembly), so agreement shows the bridges are real joins of the molecules the reads came from, not that they were found without the reads the truth used; the SPAdes assembly is the trial's, not one made here (a fresh SPAdes run on the full short-read set did not finish in the time available on a loaded machine); a cut-short read file is a prefix of the run, not a random sample.

**Real-isolate calibration** is unchanged: `pefr-posterior calibrate-real` and the gate (10 independence clusters) exist and say `too_few_clusters` below it. What is missing is a set of isolates that has both the reads (for the evidence tables) and scored predictions: the 10-isolate real cohort run on the maintainer's machine has the scores but not the reads, and the four trial isolates have the reads but no scored tools, so no real calibration number is claimed. **Hi-C:** no public isolate with a Hi-C library, short reads and a plasmid-bearing closed assembly was found in a search of the ENA for *E. coli* Hi-C (the one study found, PRJNA844206, is a single-strain K-12-type study with no matching whole-genome run), so the Hi-C arm is still tested on constructed files only.

## Not built (and what it needs)

See the README section for the full list. Stage 3 built the graph model, the fitted insert model, long-read and Hi-C evidence, the encoder (no model shipped) and the conditional reconstruction; real-isolate calibration is a command with no real cohort run. Built in stage 2: GC-corrected depth and copy-number classes, per-junction likelihoods and masks, cross-isolate recurrence, the five-explanation posterior with abstention, learned weights with a held-out calibration command, and the synthetic repeat panel with a calibration run on it. Still not built: calibration on real isolates (needs multi-clade closed-genome holdouts with hidden truth; until then every probability is `uncalibrated`), a graph-level cycle-decomposition model inside the audit (the posterior-graph track holds the sampler; the audit reads its switches), a fitted insert-size and orientation model for junctions, mappability- and repeat-corrected depth beyond the masks, simulated reads from each hypothesis on the real isolate, a second mapper and several k-mer sizes, learned mobilome encoders with leakage control, orthogonal evidence beyond a supplied structural-validation file (long-read spanning molecules, a second library, Hi-C, junction PCR), and conditional reconstruction.

## Hardening

Stage 1 to 4 were fed bad input on purpose (a 252-case fuzz of every evidence table, and `test/test_pefr_adversarial.py`, about 150 checks). The faults found and the rule that replaced each are in the README section "Hardening of the evidence-fusion work". In short: an impossible value is `invalid_value`, not evidence; an unreadable input ends with one line and exit 2; a name from a table is never a path; link overlaps are taken off when a walk is written; a few chimeric long reads cannot bridge a repeat; a calibration gate cannot pass on one class; the encoder never scores the isolates it was trained on. `pefr_guard.py` holds the shared guards.
