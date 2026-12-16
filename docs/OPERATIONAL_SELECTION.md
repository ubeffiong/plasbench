# Operational selection and reusable candidates

## What PlasBench selects

PlasBench makes two deliberately different outputs after stage 6:

1. **Benchmark evidence.** `benchmark.leaderboard.tsv` ranks methods across the
   supplied truth-set cohort. It is an evaluation result, not a claim that the
   first row is structurally correct for every isolate.
2. **Reusable per-isolate candidate.** For each sample, PlasBench copies the
   highest-quality *already generated* standardised prediction to
   `results/selected_candidates/<sample>/`. This avoids a second reconstruction
   run and retains the exact source FASTA, bins, maps, and selection rationale.
   Every candidate file is prefixed with its sample id, so the whole cohort's
   candidates can be gathered into one directory without name collisions.

No consensus sequence is fabricated and no external tool is rerun. The copied
sequence remains a computational candidate, not a confirmed plasmid sequence.

## Files produced

```text
results/benchmark.recommendations.tsv
results/benchmark.stratified.tsv
results/selected_candidates/<sample>/<sample>.candidate.plasmid.fasta
results/selected_candidates/<sample>/<sample>.candidate.bins.tsv          # when emitted
results/selected_candidates/<sample>/<sample>.candidate.pred_vs_ref.paf   # truth-set runs
results/selected_candidates/<sample>/<sample>.candidate.pred_vs_ref.all.paf # ambiguity diagnostic, when enabled
results/selected_candidates/<sample>/<sample>.candidate.bin_matches.tsv   # binning tools
results/selected_candidates/<sample>/<sample>.selection_report.json
```

`<sample>.selection_report.json` identifies the selected tool, metrics available for the
truth-set sample, operational recommendation, copied files, rejected tool
candidates, and reasons long-read confirmation is required. For an unknown
sample without truth, the report records an `operational_method_recommendation`
only; it cannot invent a score or structural validation.

## Decision policy

Per-sample truth-set candidates use a transparent quality function balancing
base F1, plasmid recovery, bin F1 where a method genuinely emits bins,
precision, recall, and penalties for unmapped sequence, chromosome
contamination, split/merge diagnostics, and plasmid/chromosome mapping
ambiguity. It is a reproducible prioritisation, not a biological truth oracle.

Operational recommendations are calculated overall and for available strata:
organism, truth technology, sample origin, truth-derived plasmid-size band, and
read-depth band. Only the tools of one task are compared (`--task`, default binning
reconstruction), and that task's leave-one-study-out validation must have been assessed.
On an isolate with plasmids a failed run counts as a run that predicted nothing
(F1, recall and plasmid recall 0); infrastructure failures are not counted, and coverage
still counts scored runs only. A method is withheld unless it meets both configured evidence
gates:

```bash
RECOMMENDATION_MIN_SAMPLES=5
RECOMMENDATION_MIN_COVERAGE=0.80
```

The report uses a multi-objective score only *after* these gates. Therefore a
method tested on a small subset cannot become an operational recommendation.
Change the gates in `config/config.sh` only with a documented study rationale.

For AMR studies, use `--decision-profile amr_context` only when the cohort has
curator-supplied, coordinate-validated `truth_amr.tsv` records. It makes AMR
gene recovery, plasmid recall, bin integrity, and structural penalties
co-primary. Where a stratum has no assessable AMR truth, PlasBench visibly
falls back to `amr_surveillance`; missing evidence is never treated as zero
gene recovery.

## Structural and confidence limits

PlasBench reports **circular-truth recovery**, which means a circular reference
plasmid was sufficiently covered. It does **not** prove that the predicted
sequence is closed or circular. Base F1 likewise does not prove plasmid
architecture. Confirm candidates with long reads, hybrid assembly, assembly
graph inspection, read-support evidence, or targeted laboratory validation when
the selection report says `requires_confirmation`, especially for AMR,
carbapenemase, outbreak, or novel-plasmid claims.

The default short-read workflow uses a primary-only minimap2 PAF for stable
base metrics. When `REPORT_MAPPING_AMBIGUITY=1`, a secondary-mapping PAF also
reports query bases that align to both plasmid and chromosome reference
sequence. This is an ambiguity warning only; it does not change TP, FP, FN, or
F1.

## AMR and long-read tracks

AMR recovery is enabled only when a curator supplies a versioned, coordinate
validated `data/<sample>/truth_amr.tsv`. It must not be inferred from a generic
AMR database scan of the same prediction being evaluated. The long-read and hybrid values in the selection schema now correspond to
real, adapter-backed reconstruction modes, each scored on its own track and
gated by the independent-truth requirement. Scores from different tracks are
still not comparable to one another: aggregation writes one leaderboard per
track and this selection path operates within a single declared track.

## Stand-alone command

Stage 6 runs selection automatically. Re-run it after editing an existing
score table without rerunning reconstruction:

```bash
plasbench select-candidates \
  --scores results/scores.tsv \
  --samples config/accessions.tsv \
  --results-dir results \
  --tool-status results/tool_status.tsv \
  --out-prefix results/benchmark
```

## Reconstructing a new, truth-unknown sample

A sample outside the benchmark cohort -- one arriving for real operational
use, with no complete-reference truth to score it against -- does not need
every benchmarked tool run against it; running the full stage-4 tool set
turns a single-method reconstruction into an N-method one for no evidential
benefit, since there is no truth to compare the extra tools against anyway.
`plasbench reconstruct` runs only ONE method: the evidence-gated
`benchmark.recommendations.tsv` choice for the sample's organism or Gram
group (falling back to the overall recommendation), or an explicit
`--tool` override.

```bash
plasbench reconstruct --sample new_isolate_01 --sra SRR12345678 \
  --organism "Klebsiella pneumoniae" --gram-group Gram_negative
```

Internally this builds a one-row, truth-less sample sheet for just that
sample and runs stage 1 (reads only -- no reference/sequence-report
download), stage 3 (QC and assembly, unchanged), then stage 4 with
`ONLY_TOOL` set to the chosen tool, which overrides every `RUN_*` flag for
that one invocation. It never touches, rebuilds, or rescans any other
sample's sheet or results, so an already-benchmarked sample's reconstruction
is never repeated by this path. The recommendation lookup itself is also
available stand-alone once a prediction already exists (for example, one
produced by a bespoke pipeline outside PlasBench):

```bash
plasbench select-unknown --recommendations results/benchmark.recommendations.tsv \
  --sample-id new_isolate_01 --results-dir results \
  --organism "Klebsiella pneumoniae" --gram-group Gram_negative
```

Open `results/benchmark.report.html` and use **Operational method
recommendations**, **Sample drill-down**, and the artifact explorer to inspect
or download each retained candidate.

## Nearest-reference screen (experimental, optional)

> **Experimental and unvalidated.** This reports how close each predicted plasmid
> record is, by Mash distance, to a small curated reference set. It is **not** a
> test of whether a plasmid is novel. It was previously labelled "novel-vs-known"; the labels were
> renamed because they claimed more than the method supports.

For a truth-unknown sample, `plasbench reconstruct` can also ask a different
question than tool selection: is this isolate's reconstructed plasmid close to
anything PlasBench has a reference for? It uses Mash, already a direct PlasBench
dependency, against a small curated reference set (a distance to the nearest
reference, then a membership call); see `python/classify_operational_plasmid.py`'s
docstring for exactly what it does and does not do.

This is an **operational-only** signal. It is never computed for a benchmark
isolate that has truth, and its output must never be wired into
`recommendation_model.py`'s training features: a genuinely unknown isolate has no
truth reference, which is the entire reason this signal exists, so feeding it back
into the model would be leakage.

Off by default (`RUN_PLASMID_NOVELTY_CLASSIFICATION=0`). To use it:

```bash
# One-time setup: build the reference set from the committed, curated
# accession list (needs mash and network access; not part of any stage):
python3 python/build_plasmid_reference_set.py     --accessions cohorts/reference_plasmids/curated_accessions.tsv     --out-dir data/db/plasmid_reference

# Then enable it for reconstruction:
RUN_PLASMID_NOVELTY_CLASSIFICATION=1 plasbench reconstruct --sample new_isolate_01   --sra SRR12345678 --organism "Klebsiella pneumoniae" --gram-group Gram_negative
```

The curated set is 16 real NCBI plasmids from five taxa (*E. coli*, *Salmonella
enterica*, *Klebsiella pneumoniae*, *Acinetobacter baumannii*, *Staphylococcus
aureus*); `cohorts/reference_plasmids/curated_accessions.tsv` records which.

### What the calls mean

| Call | Meaning |
|---|---|
| `close_reference_match` | The nearest reference is within `PLASMID_NOVELTY_SIMILARITY_THRESHOLD` (default Mash distance 0.05), the hit is statistically supported (Mash p-value at most 0.001), and that reference's cluster has at least `PLASMID_NOVELTY_MIN_CLUSTER_MEMBERS` members (default 2). |
| `no_close_reference` | Anything else. It means nothing in the 16-plasmid set is close. It is **not** evidence that the plasmid is novel: a fragment of a plasmid that is in the set can land here too. |
| `insufficient_reference` | `mash` or the reference set is missing, or Mash returned nothing for the record. Never guessed either way. |

`distance_margin` is a linear margin against the threshold. It is not a
probability, not calibrated, and not comparable across plasmids of different size.

### Why 0.05 is not "95% similar"

Mash distance is `D = -(1/k) ln(2j/(1+j))` with `k = 21`, an estimate of a
point-mutation rate between colinear sequences. Plasmids gain, lose and rearrange
whole blocks, so the number does not mean what ANI means. For sequences whose
shared k-mers are identical:

| Situation | Mash distance | Result at the 0.05 threshold |
|---|---:|---|
| Two equal-length plasmids sharing 80% of their sequence | 0.011 | close match |
| Two equal-length plasmids sharing 50% | 0.033 | close match |
| Two equal-length plasmids sharing 35% | 0.050 | at the threshold |
| An exact piece covering 25% of a reference plasmid | 0.044 | close match |
| An exact piece covering 15% of a reference plasmid | 0.064 | `no_close_reference` |

Each record is judged on its own and nothing groups records into plasmids, so a
short-read assembly that splits a plasmid into contigs can produce a mix of calls
for one plasmid. These are properties of the arithmetic, shown in
`test/test_classifier_semantics.py`; the screen has not been validated against any
independent plasmid partition. Query and reference are sketched at the same size
(read from the reference's `reference_set_provenance.json`).

The result appears in `results/<sample>/plasmid_similarity.tsv` and under
`plasmid_novelty` in `selection_report.json`. It is a supplementary signal
alongside tool selection, not a gate on it: a failed or skipped classification
never blocks reconstruction or the rest of the report. The HTML report shows it
inside each sample's selection card, under "Nearest-reference screen (experimental,
unvalidated)", with the caveat above and the Mash p-value and shared-hash support for
each record. Reports written before the labels were renamed still display, under the
current wording.
