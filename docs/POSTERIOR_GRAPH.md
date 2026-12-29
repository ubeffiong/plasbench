# Posterior-graph track

*Experimental. Nothing here changes `scores.tsv`, a headline or a rank.* The formulas and the method, with everything that is not built, are in the
[README section "Posterior-graph track"](../README.md#posterior-graph-track-calibrated-junctions-identifiability-and-abstention). This page is the file format and the commands.

## What it is for

A FASTA or a bin table gives one answer. Where an identical repeat sits on two molecules, short reads cannot pair the flanks, so one answer is a guess. In this track a tool submits,
for an assembly graph (GFA), a probability for each junction and a mask of the switches it will not resolve. PlasBench scores whether those probabilities are calibrated and whether the tool
abstained where no tool could know. It needs a truth you trust (a closed hybrid or long-read assembly mapped onto the unitigs); it does not score isolates with no reference.

Words used: an **oriented node** is a segment and a strand (`utg_12+`); a **junction** is three oriented nodes (prev, node, next) that follow each other in the graph, the pairing of one way in with one way out; a junction and its reverse complement
are the same junction; a **switch** is a segment with more than one way in or out (the only place a pairing can be ambiguous).

## Commands

```bash
plasbench analysis flow-posterior --gfa G.gfa --sample ID --out ID.posterior.json            # the reference sampler (writes a file)
plasbench analysis posterior-graph-validate ID.posterior.json --gfa G.gfa                     # does any file follow the contract?
plasbench analysis posterior-graph-score --gfa G.gfa --truth-walks truth_walks.tsv \
  --pred toolA=a.json --pred toolB=b.json --out benchmark.posterior_graph.tsv \
  --junctions-out benchmark.posterior_junctions.tsv --plasmids-out benchmark.posterior_plasmids.tsv
```

`flow-posterior` options: `--depth` (TSV `node`, `depth`; otherwise `dp:f:`/`DP:f:` tags or a SPAdes `_cov_` name), `--bio` (TSV `node`, `replicon_loci`, `relaxase_loci`, `core_genes`), `--links` (TSV `prev`, `node`, `next`, `support`; oriented nodes),
`--link-rate` (expected bridging reads per copy, default 4), `--chromosome-nodes` (default: the largest connected component), `--rho` (single-copy depth, default: the chromosome component's length-weighted median), `--dispersion` (default 0.03),
`--read-length` (default 150), `--tau-low` (default 0.5), `--chains`/`--steps`/`--burn`/`--thin`/`--seed`, and bounds `--max-cycles` (default 600), `--max-walks` (1200), `--min-bp` (500) and `--max-bp` (600,000: longer closed walks are not candidates, so a megaplasmid needs a larger value). When a bound is reached the file records `enumeration_truncated` and every switch abstains; a graph with a repeat-rich chromosome usually reaches it.
Exit codes: 0 written, 2 unreadable input, 3 the file it would write fails the contract (a bug; please report it).

`posterior-graph-score` options: `--tau-low` (abstain at or above this uncertainty, default 0.5), `--min-coverage` and `--min-recall` (default 0.5), `--max-false-certainty` (default 0.2). A file that does not follow the contract, or refers to another graph, is reported as `invalid` and not scored.

## The file (`plasbench.posterior_graph/1`)

| Key | Required | Meaning |
|---|---|---|
| `contract` | yes | `"plasbench.posterior_graph/1"` |
| `sample_id` | yes | the isolate |
| `graph_digest` | yes | `"sha256:"` and the 64 hex digits of the GFA file's SHA-256; checked against the GFA |
| `posterior_samples` | yes | integer ≥ 1: how many samples the probabilities rest on |
| `replicons` | yes | list (may be empty): `replicon_id`, `circular`, `posterior_prob` in [0, 1], `copy_number_est`, `copy_number_ci95` `[low, high]` with the estimate inside, `unitigs` (segment names), optional `walk` (oriented nodes in order, `length_bp`), `abstain_regions` |
| `abstain_regions[]` | no | `unitig_id` (one of the replicon's), `switch_entropy` in [0, 1], `reason`, `candidate_junctions` `[[prev, node, next], ...]` that follow the graph's links |
| `junctions` | yes | list: `prev`, `node`, `next` (oriented), `p` in [0, 1]: the probability that a plasmid walk uses the junction. **A junction not listed has p = 0.** List the junctions at switches; a segment with one way in and one out has one junction and nothing to decide. Optional: `p_posterior`, `p_equivalence`, `locked` |
| `switches` | no | list: `unitig_id`, `switch_entropy` in [0, 1], optional `posterior_entropy`, `abstain`. Absent: the scorer uses the largest `4p(1-p)` over the segment's junctions |
| `method`, `diagnostics` | no | free-form: who produced the file and with what settings; the reference sampler records enumeration limits, chain disagreement and `converged` |

Differences from a bare unitig-id sketch: junctions carry strands (`utg_12+`), because a walk has a direction and a segment can be passed in both; and a junction is stored once whichever strand it was written on.
An invalid file is refused with the reason (`INVALID: ...`), never silently repaired.

## The truth table

`truth_walks.tsv`, tab-separated: `plasmid`, `order`, `node` (oriented), one row per step of each closed walk of the truth, in the graph's unitigs. A plasmid's last step links back to its first, and every step must follow a link of the graph (the command says which does not).
Rows whose `plasmid` is `chromosome` are a path through the chromosome: they are not scored and only mark segments the chromosome also passes (a repeat shared with the chromosome is ambiguous too).
You build it by mapping the closed reference replicon onto the unitigs; PlasBench does not align anything here.

## What is written

`benchmark.posterior_graph.tsv`, one row per tool and stratum (`all`, `unique`, `repeat_ambiguous`; a segment the truth passes twice or more is `repeat_ambiguous`):

| Column | Meaning |
|---|---|
| `status`, `problems` | `scored`, or `invalid` with how many contract problems |
| `n_plasmids`, `n_items`, `n_junctions` | truth plasmids, truth-traversed switches (items) and the junctions at them |
| `brier`, `ece`, `brier_graph` | calibration of p over the junctions at the items (lower is better); `brier_graph` over every junction at every switch of the graph |
| `accuracy_at_80`, `auc_rc` | selective accuracy at 80 % coverage; mean risk over the risk-coverage curve (lower is better) |
| `coverage_declared` | share of items not abstained |
| `false_certainty_rate` | among items not abstained, the wrong share; on `repeat_ambiguous` the chimera and merge penalty |
| `locked_recall` | truth plasmid junctions with p ≥ 0.5 at a switch that was not abstained |
| `gate_coverage`, `gate_recall`, `gate_chimera`, `gate_pass` | `all` row: coverage and recall on `unique` items, false certainty on `repeat_ambiguous` items; blank when there is nothing to judge |
| `producer_flag` | `unreliable` when the file says enumeration was cut short or its chains did not agree |

`benchmark.posterior_junctions.tsv` lists every scored junction (tool, junction, stratum, p, truth, uncertainty, abstained) so any number can be re-derived; `benchmark.posterior_plasmids.tsv` gives each truth plasmid as `resolved`, `abstained`, `wrong` or `no_switches`.

## In the pipeline

Stage 6 can run the track for every sample (`RUN_POSTERIOR_GRAPH=1`; default off, an advisory job that cannot fail the run). For each sample it reads `<data-dir>/<sample>/assembly_graph.gfa`, runs the reference sampler, validates and scores any `<data-dir>/<sample>/posterior_graph/*.json` files a tool left there (against `<data-dir>/<sample>/truth_walks.tsv` when it exists) and writes `benchmark.posterior_graph_status.tsv` (one row per producer, with a status), `benchmark.posterior_switches.tsv`, `benchmark.posterior_graph.tsv`, `benchmark.posterior_junctions.tsv` and `benchmark.posterior_plasmids.tsv`, plus a switch block in the report. The statuses are `written`, `scored`, `invalid`, `no_graph`, `no_depth`, `too_large` (more segments than `POSTERIOR_GRAPH_MAX_SEGMENTS`) and `error`; a sample never stops the others. A SPAdes 3 graph with `KC:i:` read counts and no `DP:f:` depth is read through its counts and lengths. When enumeration is truncated (a repeat-rich chromosome) the file says `enumeration_truncated` and every switch abstains with the reason `unreliable_inference`: read that as "not resolved", not as an error. A `demo/posterior_graph/` oracle graph and truth table ship with the repository for a first run.

## Reading it

* Read the strata apart. A tool that abstains at every switch looks safe on `repeat_ambiguous` and fails on `unique`; a tool that is always sure fails on `repeat_ambiguous`. The gates exist to catch each.
* A confident answer that happens to be right at one repeat is not credit: on a graph with two repeats and a different truth at each, the always-the-same-pairing tool has half its sure answers wrong and a worse Brier than honest uncertainty.
* The gate values (0.5, 0.5, 0.2) are **experimental and non-gating**. They live in `config/posterior_graph_gates.tsv` with `status = experimental`, every scored row carries `gate_status = experimental`, and `posterior-graph-score` exits 0 whatever `gate_pass` says unless you pass `--enforce-gates` (exit 4). They stay that way until a synthetic IS-swap panel and a clade/time holdout calibration have been run and the values are registered. The table is not a ranking and has no rank column; the project does not rank tools until the registered protocol says so.
* `producer_flag = unreliable` means the producer says its own sampling did not settle: read its numbers as abstentions.

## Limits

No result has been checked against a real isolate. The reference sampler is a baseline: bounded closed-walk candidates, depth taken as given, no sequence model, plain Metropolis. See the README section for what is and is not built, and for the check that exists
(`test/test_posterior_graph.py`, a graph whose identifiability is known by construction). Scores are only as good as the truth walks.
