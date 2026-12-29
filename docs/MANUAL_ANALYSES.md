# Analyses that stay commands, and what each one needs

Stage 6 runs every analysis of [GOLD_STANDARD_PLAN.md](GOLD_STANDARD_PLAN.md) that a finished run already holds the inputs for (see [PLAN_WIRING.md](PLAN_WIRING.md)). The nine below stay commands because they need something a single run does not hold: a second run, new reads, a graph, a table of candidates, a tool to execute, or a person. This page says what each needs, gives the shape of the inputs, and links a template where the input is a table.

Every one of them is descriptive and exploratory: none changes a registered score or rank.

| Command | Needs | Template |
|---|---|---|
| `arm-gap` | a second run on the same isolates | none (two ordinary `scores.tsv` files) |
| `digital-twin` | InSilicoSeq and the real cohort's folder; builds new data | none |
| `adaptive-design` | the IRT isolate table, the existing isolates' features and a table of candidate isolates | [features](templates/adaptive_features.tsv), [candidates](templates/adaptive_candidates.tsv) |
| `graph-eval` | an assembly graph, which segment is which plasmid, and each tool's bins by segment | [truth nodes](templates/graph_truth_nodes.tsv), [truth lengths](templates/graph_truth_lengths.tsv), [predicted bins](templates/graph_pred_bins.tsv) |
| `metamorphic-audit` | a tool to run on the transformed inputs | none |
| `defect-injection` | a tool to run on damaged assemblies | none |
| `simulate-stress` | a real complete genome; builds new isolates | none |
| `cite` | a manifest or cohort lock to quote, on request | none |
| `claim-tiers` | nothing; prints the claim levels, on request | none |

## `arm-gap`: a second run

Compares two runs of the same isolates: real reads against their digital twins, or one reference database against an older one. Run the pipeline twice into separate results folders, then:

```
plasbench analysis arm-gap --scores-a runA/results/scores.tsv --scores-b runB/results/scores.tsv \
    --label-a real --label-b twin --sample-sheet samples.tsv --out benchmark.arm_gap.tsv
```

Samples must have the same ids in both runs; those present in only one are not compared.

## `digital-twin`: simulate each real isolate from its own truth

Needs InSilicoSeq on the PATH and the real cohort's folder (`<sample>/reference.fna`, `truth.tsv` and the reads whose depth is measured). It writes new isolates to a different folder, never over the real data.

```
plasbench analysis digital-twin --sample-sheet samples.tsv --data-dir data/ --out-dir twins/ --model novaseq --seed 1
```

Then run the pipeline on `twins/` and compare with the real run through `arm-gap`. `--no-reads` writes only the plan and the twin references, which is a cheap way to check what would be built.

## `adaptive-design`: which isolate to sequence next

Ranks candidate isolates by how much they would tell about the tool pairs the data cannot yet separate. It needs three tables:

- `benchmark.irt_isolates.tsv` from `plasbench analysis irt-rank`;
- the features of the isolates already in the cohort: `sample_id` and numeric columns (for example genome length, plasmid count, GC) in [adaptive_features.tsv](templates/adaptive_features.tsv);
- the candidates: `sample_id`, `cluster` (the study or BioProject they would come from) and the same feature columns in [adaptive_candidates.tsv](templates/adaptive_candidates.tsv).

```
plasbench analysis adaptive-design --irt-isolates benchmark.irt_isolates.tsv --features adaptive_features.tsv \
    --candidates adaptive_candidates.tsv --n 5 --out benchmark.adaptive_design.tsv
```

A candidate far outside the feature range of the existing isolates (`--extrapolation`) is flagged, not trusted.

## `graph-eval`: scoring on the assembly graph

Scores a tool on the graph's segments and bounds what any tool could do from that graph. It needs a GFA (`S` lines with a sequence or `LN:i`, `L` lines) and three tables, all tab-separated with the header shown:

- truth nodes, [graph_truth_nodes.tsv](templates/graph_truth_nodes.tsv): `node`, `truth` (a plasmid id, or `chromosome`);
- truth lengths (optional), [graph_truth_lengths.tsv](templates/graph_truth_lengths.tsv): `plasmid`, `length_bp`;
- one table of predicted bins per tool, [graph_pred_bins.tsv](templates/graph_pred_bins.tsv): `node`, `bin` (empty, `0`, `chromosome` or `unbinned` means not plasmid).

```
plasbench analysis graph-eval --gfa assembly_graph.gfa --truth-nodes graph_truth_nodes.tsv --truth-lengths graph_truth_lengths.tsv \
    --pred gplas2=gplas2_bins.tsv --out benchmark.graph_eval.tsv --paths-out benchmark.graph_paths.tsv
```

The truth label of each segment is something you supply (for example by aligning the segments to the closed reference yourself); `graph-eval` does not align anything.

## `metamorphic-audit` and `defect-injection`: running a tool on changed inputs

Both build changed copies of one assembly, run a tool command on each and compare. Because they execute a tool, they are not part of stage 6. Give the assembly and the command that runs your tool on one assembly (see `plasbench analysis metamorphic-audit --help` and `plasbench analysis defect-injection --help` for the exact flags).

## `simulate-stress`: isolates with one condition changed

Takes a real complete genome (`--reference`, optionally its `truth.tsv`) and a short `--base` name and writes simulated isolates that differ from it in one knob at a time (`copy_number`, `plasmid_count`, `similarity`, `inserted_repeats`, `contamination`, `mixed_strain`). Run the pipeline on the result, then `stress-thresholds` shows where each tool stops working. Simulated results stay out of the headline tables.

## `cite` and `claim-tiers`

`plasbench analysis cite` prints the citation block (release DOI, cohort lock, tool versions) to put in a tool paper; `plasbench analysis claim-tiers --check` prints and checks the claim level each analysis may carry. Neither is a result.
