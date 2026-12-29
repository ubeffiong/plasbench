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

## Next steps

`deeper_short_reads_or_an_independent_library` (sequence contradicted), `inspect_the_junctions_then_span_them_with_long_reads` (structure contradicted), `check_for_chromosomal_sequence_in_the_prediction` (plasmid-ness contradicted), `check_whether_the_bin_merges_molecules_of_different_depth` (molecule membership contradicted), `add_read_level_evidence_of_membership` (plasmid-ness and molecule membership rest on priors, on agreement or on nothing), `long_reads_or_hi_c_or_junction_pcr_to_bridge_the_repeats` (identifiability not resolved), `independent_spanning_evidence_before_calling_the_circle_closed` (closure rests on the graph alone), `do_not_assign_AMR_or_insertion_sequences_to_this_plasmid_without_linkage` (cargo contradicted), `none_needed_for_the_claims_assessed`.

## Changing the rules

`config/pefr_rules.tsv` is a table, one observation per row, with its family, role (`data`, `prior` or `shared`), kind and thresholds; the header comments define each. A copy can be given with `--rules`. Changing a threshold changes states, so a result names the rules that made it by SHA-256 in the provenance file. Do not tune the thresholds on the cohort you then report on.

## Not built (and what it needs)

See the README section for the full list. In short: the joint posterior with learned weights (needs calibration on multi-clade closed-genome holdouts), per-window and per-junction likelihoods and ambiguity masks on the predicted sequence, GC- and mappability-adjusted depth, scoring of the alternatives against each other, simulated-read checks of each hypothesis, an alternative mapper and several k-mer sizes, cross-isolate evidence, and a calibration run through the hidden-reference test. The audit is the first stage of the plan: confidence auditor, then graph hypothesis scorer, then blind and synthetic calibration, and only then reconstruction.
