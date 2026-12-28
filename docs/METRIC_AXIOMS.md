# Metric axioms: what the bin-agreement metrics do and do not guarantee

`plasbench analysis metric-axioms` ([python/metric_axioms.py](../python/metric_axioms.py)) encodes sensible properties of a plasmid-binning metric as executable tests and runs them on the base-pair-weighted normalised mutual information (NMI), Variation of Information (VI) and Adjusted Rand Index (ARI) that PlasBench computes in `python/score_bins.py`. It writes `benchmark.metric_axioms.tsv`. Nothing here changes a score or a rank.

"Satisfied" means no counterexample in the random trials made (default 2000 per property and metric; configurations of two to four plasmids, two to five bins, some sequence unassigned, some chromosome claimed). It is not a proof. "Violated" comes with the smallest counterexample found.

## The properties

| Property | Statement | Source |
|---|---|---|
| `label_invariance` | Renaming bins does not change the score | basic |
| `perfect_is_best` | A perfect answer attains the maximum (NMI 1, VI 0, ARI 1) and nothing scores above it | basic |
| `homogeneity` | Merging two clean bins that hold different plasmids lowers the score | Amigo et al. 2009, constraint 1 |
| `completeness` | Merging two clean bins that hold the same plasmid raises the score | Amigo et al. 2009, constraint 2 |
| `rag_bag` | A foreign piece costs less in a mixed ("rag bag") bin than in a clean bin | Amigo et al. 2009, constraint 3 |
| `unassigned_costs` | Leaving a plasmid unassigned scores below giving it its own bin | PlasBench (the 17 November 2026 audit) |
| `chromosome_costs` | A bin that claims chromosome scores below the same answer without the claim | PlasBench |
| `correction_never_hurts` | Moving a minority piece of a plasmid out of a mixed bin into a clean bin of that plasmid never lowers the score | PlasBench |

Not encoded: Amigo's fourth constraint (a small error in a large cluster beats many small errors in small clusters), because its two configurations are not uniquely defined for weighted items.

## Findings (seed 1, 1500 trials; `test/test_metric_axioms.py` keeps them from drifting)

| Property | NMI | VI (negated) | ARI |
|---|---|---|---|
| label_invariance | satisfied | satisfied | satisfied |
| perfect_is_best | satisfied | satisfied | satisfied |
| homogeneity | satisfied | satisfied | satisfied |
| completeness | satisfied | satisfied | satisfied |
| rag_bag | **violated** | **violated** | **violated** |
| unassigned_costs | satisfied | satisfied | satisfied |
| chromosome_costs | satisfied | satisfied | satisfied |
| correction_never_hurts | satisfied | satisfied | satisfied |

The one finding is the rag bag. In the smallest case (a clean bin of `k` pieces of plasmid A, a mixed bin of `k` pieces each from a different plasmid, and one foreign piece Z) the three metrics give **exactly the same score** whether Z is added to the clean bin or to the mixed bin. They do not prefer the mixed bin, so they cannot tell a tool that dumps stray sequence into a miscellaneous bin from one that contaminates a clean plasmid. That is a known weakness of information-theoretic and pair-counting cluster metrics, now measured on PlasBench's own implementation. It does not make a score wrong; it means the three metrics are blind to *where* a foreign piece lands, so a contaminated clean plasmid has to be caught by the per-plasmid outcomes (purity and the chromosome and merge columns), not by NMI, VI or ARI. The base-level and per-plasmid measures are not covered by this tool.

## Using it

```bash
plasbench analysis metric-axioms --trials 5000 --seed 7 --out benchmark.metric_axioms.tsv
```

To test another metric, add it to `METRICS` in the module (a function from a list of `(truth, bin)` pieces to a number, higher is better) and give its perfect value in `MAXIMUM`; the properties run on it unchanged. The optimal-transport distance over a pan-plasmid graph and graph-aware metrics (work packages B4 and B8 of the [gold-standard plan](GOLD_STANDARD_PLAN.md)) are not built.
