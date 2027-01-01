# Adapter Registry

Every PlasBench tool adapter must produce `pred_<tool>.plasmid.fasta`. An empty
FASTA is a valid completed prediction; an adapter must exit non-zero only when
its output cannot be interpreted safely. The pipeline then records a failure
rather than assigning an artificial zero score.

User-added tools need no adapter here: a `plasbench-tool.ini` manifest maps their output onto these files through
`python/user_tool_adapter.py` (contig-bin tables, contig labels with scores, plasmid FASTA, a FASTA folder, or the
tool's own adapter script). See [docs/ADDING_TOOLS.md](../docs/ADDING_TOOLS.md).

| Tool | Method class | Bin diagnostics | Input | Adapter | Status |
|---|---|---|---|---|---|
| MOB-suite | binning | applicable | short-read assembly | `adapt_mob_recon.sh` | supported |
| Platon | classification | not applicable | short-read assembly | `adapt_platon.sh` | supported |
| plasmidSPAdes | reassembly | applicable (each contig is its own bin) | paired reads | `adapt_plasmidspades.sh` | supported |
| gplas2_mob | binning | applicable | GFA graph plus MOB-recon hard-label seed TSV | native mode | optional |
| gplas2_external | binning | applicable | GFA graph plus user classifier TSV | native mode | optional |
| flye_mob_recon | binning | applicable | long reads | `adapt_mob_recon.sh` | optional |
| plassembler | reassembly | applicable | long + short reads (hybrid) | `adapt_plassembler.sh` | optional |
| hybracter_long | reassembly | applicable | long reads | `adapt_hybracter.sh` | optional |
| hybracter_hybrid | reassembly | applicable | long + short reads (hybrid) | `adapt_hybracter.sh` | optional |
| trycycler_mob_recon | binning | applicable | long reads | `adapt_mob_recon.sh` | optional |
| geNomad | ml_classification | not applicable | short-read assembly | `adapt_genomad.sh` | optional |
| PLASMe | ml_classification | not applicable | short-read assembly | `adapt_plasme.sh` | optional |
| plASgraph2 | ml_classification | not applicable | assembly graph | `adapt_plasgraph2.sh` | optional |
| RFPlasmid | ml_classification | not applicable | short-read assembly | `adapt_rfplasmid.sh` | optional |
| PlasmidHunter | ml_classification | not applicable | short-read assembly | `adapt_plasmidhunter.sh` | optional |
| Plasmer | ml_classification | not applicable | short-read assembly | `adapt_plasmer.sh` | optional |
| PlaScope | classification | not applicable | short-read assembly (E. coli/Klebsiella only) | `adapt_plascope.sh` | optional |
| PlasmidEC | classification | not applicable | short-read assembly (eight species only) | `adapt_plasmidec.sh` | optional |
| PlasBin-flow | binning | applicable | assembly graph; PlasBench adapts the tool's own output | `adapt_plasbin_flow.sh` | optional |
| plsMD | reassembly | applicable | short-read Unicycler assembly plus a PLSDB BLAST index | `adapt_plsmd.sh` | optional |

## Evaluation tasks

`config/tool_capabilities.tsv` gives every tool an `evaluation_task`. It decides where the tool is ranked and by which endpoint; `binning_capable` does not.

| `evaluation_task` | What the tool does | Primary endpoint |
|---|---|---|
| `classification` | labels sequence as plasmid-derived or not (Platon, geNomad, PLASMe, RFPlasmid, PlaScope, PlasmidEC, the baselines) | base-level F1 |
| `binning_reconstruction` | groups the contigs of an existing assembly into plasmids (MOB-recon, gplas2, PlasBin-flow, Flye + MOB-recon) | length-weighted binning F1 |
| `sequence_reassembly` | produces plasmid sequences of its own (plasmidSPAdes, Plassembler, Hybracter, plsmd) | isolate-level CPRR |

`binning_capable` is `yes` for the last two (their output is a set of per-plasmid units, scored with the bin metrics: a reassembler's records are its own bins) and `no` for classification;
the registry reader refuses a row where the two disagree. A registry without the column (an older one, a user registry) falls back to `binning_capable`, telling a reassembler (`method_class = reassembly`)
from a binner. A user tool states `task = binning_reconstruction`, `sequence_reassembly` or `classification` in its manifest; the old `task = reconstruction` still means binning.

## Validation tiers and the interface a tool must meet

`config/tool_capabilities.tsv` records, for every tool, a `validation_status` and the file that is the evidence:

| Tier | Meaning |
|---|---|
| `real_binary_checked` | A real binary ran on a known input, its output passed validation, and a reviewed JSON record is committed under `test/real_tools/records/`. A CI artifact alone does not promote this tier. |
| `adapter_tested` | the adapter is tested against recorded or stand-in output; the real binary is not checked |
| `untested` | an adapter or recipe exists with no test |
| `not_applicable` | not a third-party tool (PlasBench's own baselines, the synthetic demo methods) |

A new tool starts at `untested`. `test/test_tool_validation_tiers.py` fails when a tool is added at that tier without being listed as acknowledged, so write
the adapter test first: an adapter is not supported until its output can be shown to be read correctly.

The real-tool workflow checks the binaries for `mob_recon`, `platon`, and `plasmidspades` weekly, on request, and on version tags. On a tag it fails while the MOB-suite or Platon database lacks a verified SHA-256 pin; the release workflow's gate requires its reviewed, committed records before publishing. The rest of the supported integrations are not yet covered by that real-binary matrix. On 29 December 2026 eight more tools were run for real by hand on one computer (geNomad, gplas2_mob, PlasmidHunter, RFPlasmid, PlaScope, PlasmidEC, plASgraph2, gplas2_external) and their records committed for review; they are not in the workflow and do not change a tool's level until a person reviews them ([`docs/TOOL_COVERAGE.md`](../docs/TOOL_COVERAGE.md)). Details and artifact-review steps are in [`test/real_tools/records/README.md`](../test/real_tools/records/README.md).

The interface a tool must meet to be scored and shown: write `pred_<tool>.plasmid.fasta` (an empty file is a valid prediction) and, for a bins table, `pred_<tool>.bins.tsv`
with the header `bin_id<TAB>sequence_id` (see [BINS.md](BINS.md)); for tools that score contigs, [SCORES.md](SCORES.md). A tool whose output is a subset of the input assembly must keep
the input's contig names. Stage 5 scores whatever is declared in `config/tool_capabilities.tsv`; the report then lists the tool in the leaderboard, the tool
drill-down and *Tool and database provenance* with no further change.

The machine-readable source is `config/tool_capabilities.tsv`. Stage 5 only
computes bin metrics for declared binning methods; the report labels all other
tools as not applicable rather than assigning a misleading low bin score.

## gplas2 contract

`gplas2` is graph based and requires both an assembly graph and a binary
classifier prediction table. `gplas2_mob` generates this table only when the
successful MOB-recon output and graph use the same contig identifiers. MOB
plasmid membership becomes deterministic 1/0 seed labels; these values are not
calibrated probabilities. The generated provenance JSON records input checksums,
eligible graph-node counts, and label counts. A mismatch fails safely rather
than relabelling an incompatible graph.

`gplas2_external` still requires a classifier table generated from the same
graph's extracted nodes, with documented classifier/database versions.

This contract supports current and future external methods without coupling
the core benchmark to unstable third-party command-line interfaces. Enable
`RUN_GPLAS2_MOB=1` or `RUN_GPLAS2_EXTERNAL=1`. The MOB mode requires gplas,
an assembly graph, and successful `mob_recon`; it writes its evidence under
`results/<sample>/gplas2_mob/`. External mode reads
`$GPLAS2_EXTERNAL_PREDICTIONS_DIR/<sample>.tsv`.

## adapt_plassembler.sh

`plassembler run` writes `<prefix>_plasmids.fasta`, one contig per assembled
plasmid. Unlike a contig classifier the output is already plasmid-level, so each
record becomes its own bin. Headers carry copy-number fields
(`>1 len=2000 copy_number_short_read=2.5`); the first whitespace-delimited token
is taken as the sequence id.

Plassembler deliberately writes an EMPTY `_plasmids.fasta` when it finds no
plasmids, so that workflow managers see a file either way. That is a real
prediction -- "this isolate has no plasmids" -- and the adapter succeeds on it,
emitting an empty prediction to be scored as such. Treating it as a failure would
drop the isolate from the denominator and flatter the tool.

    adapt_plassembler.sh <plassembler_out_dir> <unused_base_asm> <out_fasta>

## adapt_hybracter.sh

`hybracter long-single`/`hybracter hybrid-single` write a `<prefix>_plasmid.fasta`
(singular) per sample, one contig per assembled plasmid -- Hybracter uses
Plassembler internally for plasmid recovery, so the output shape and header
convention (copy-number fields, first whitespace token as id) match
`adapt_plassembler.sh`'s. Unlike Plassembler's fixed output directory, the exact
path under Hybracter's `FINAL_OUTPUT/` varies (`complete/` vs `incomplete/`
depending on assembly completeness), so this adapter searches recursively for
`*_plasmid.fasta` rather than assuming one fixed location. An empty result is a
valid "no plasmids" prediction, scored as such, same as Plassembler.

    adapt_hybracter.sh <hybracter_out_dir> <unused_base_asm> <out_fasta>

## adapt_genomad.sh (ML classifier, see adapters/SCORES.md)

`genomad end-to-end` writes `<prefix>_summary/<prefix>_plasmid.fna` (the
tool's own hard call, taken unchanged) and
`<prefix>_aggregated_classification/<prefix>_aggregated_classification.tsv`
(one row per INPUT contig -- not just the hard call -- with a `plasmid_score`
column). The adapter takes the hard call as-is, and additionally emits
`pred_genomad.candidates.fasta` + `pred_genomad.scores.tsv` (the wider
candidates universe, extracted from the base assembly FASTA by matching
`seq_name` in the aggregated classification table) so stage 5 can sweep a
PR-curve alongside the point estimate. geNomad is a per-contig classifier
with no grouping output, so `bins.tsv` is always header-only (matching
`adapt_platon.sh`'s convention) -- `binning_capable=no` in
`config/tool_capabilities.tsv` is what actually decides "not applicable",
not the adapter.

    adapt_genomad.sh <genomad_out_dir> <base_assembly_fasta> <out_fasta>

## adapt_plasme.sh (ML classifier, see adapters/SCORES.md)

`PLASMe.py INPUT_CONTIG OUTPUT_PLASMIDS` writes an explicit output FASTA
(the tool's own hard call, per its `-p/--probability` threshold) and a
sibling `OUTPUT_PLASMIDS_report.csv` (`contig, length, reference, order,
evidence, score, amb_region`) covering every contig PLASMe's alignment+
transformer pipeline scored, not just the ones passing the threshold --
PLASMe's own docs describe this `score` column as meant for exactly this
kind of PR-curve sweep. `scripts/04_run_tools.sh`'s `run_plasme()` invokes
PLASMe with a fixed, adapter-known output filename
(`plasme_output.fasta`) inside its own per-tool directory so this adapter
can find both files reliably. Like Platon and geNomad, PLASMe is a
per-contig classifier with no grouping output, so `bins.tsv` is always
header-only.

PLASMe itself is distributed as a git checkout with its own conda
environment, not a bioconda package -- `PLASMe.py` is expected on PATH
after manual setup, the same convention this project already documents for
gplas2 (see INSTALL.md).

    adapt_plasme.sh <plasme_out_dir> <base_assembly_fasta> <out_fasta>

## adapt_plasgraph2.sh (ML classifier, see adapters/SCORES.md)

`plASgraph2_classify.py gfa <graph.gfa.gz> <model_dir> <output.csv>` writes a
single CSV, one row per contig above the tool's own 100bp length cutoff:
`sample,contig,length,plasmid_score,chrom_score,label` (label in {plasmid,
chromosome, ambiguous, unlabeled}). Unlike geNomad/PLASMe, plASgraph2 writes
no separate hard-call FASTA of its own -- the CSV is the only output -- so
this adapter derives the hard call itself (`label == "plasmid"` rows,
sequences extracted from the base assembly FASTA by contig id) rather than
taking a tool-written FASTA unchanged. Every scored row is the candidates
universe the PR-curve sweep needs. plASgraph2 needs the same
`assembly_graph.gfa` gplas2 uses (gzipped first, since plASgraph2's own
examples only ever show a `.gfa.gz` input); `scripts/04_run_tools.sh`'s
`run_plasgraph2()` handles that gzip step before invoking the classifier.

plASgraph2 is a per-node classifier: it emits no bins/clusters/connected-
components output of its own, so -- like Platon/geNomad/PLASMe -- bins.tsv is
written header-only; `binning_capable=no` is what actually decides "not
applicable", not this adapter.

plASgraph2 itself is distributed as a git checkout (not a bioconda package)
with its own dependency set (TensorFlow, Spektral) and its pretrained model
shipped inside the checkout -- `PLASGRAPH2_MODEL_DIR` must point at it (e.g.
the checkout's `model/ESKAPEE_model/`) after manual setup; see INSTALL.md.

    adapt_plasgraph2.sh <plasgraph2_output_csv> <assembly_graph.gfa> <out_fasta>

## adapt_rfplasmid.sh (ML classifier, see adapters/SCORES.md)

`rfplasmid --species SPECIES --input <dir-of-fasta> --out OUT_DIR` requires a
DIRECTORY of `*.fasta` files as input, not a single file, unlike
geNomad/PLASMe -- `scripts/04_run_tools.sh`'s `run_rfplasmid()` therefore
stages this sample's own `contigs.fasta` alone into a per-sample temp
directory before invoking it. RFPlasmid also auto-appends a timestamp to
`--out` if that path already exists, so `run_rfplasmid()` removes `OUT`
first and lets RFPlasmid create it fresh, rather than pre-creating it.

RFPlasmid writes one file, `prediction.csv` (an R `write.csv` table: header
names and string-typed cells double-quoted, numeric cells not), with a
`prediction` column (`"p"`/`"c"` hard call), a `votes plasmid` column (the
underlying random forest's plasmid vote fraction, in [0,1] -- the
continuous score the PR-curve sweep needs), and a `contigID` column (the
original input FASTA record's own description, confirmed directly from
RFPlasmid's own source since its docs do not spell out these column names
precisely). RFPlasmid writes no separate hard-call FASTA of its own, so this
adapter reconstructs `pred_rfplasmid.plasmid.fasta` itself from the `"p"`
rows, rather than taking a tool-written FASTA unchanged (unlike
`adapt_genomad.sh`/`adapt_plasme.sh`). Like Platon/geNomad/PLASMe, RFPlasmid
is a per-contig classifier with no grouping output, so `bins.tsv` is always
header-only.

RFPlasmid's species/genus model is chosen per isolate from the sample sheet's
organism (`RFPLASMID_SPECIES=auto`, the default; `python/rfplasmid_species.py`;
`Generic` when RFPlasmid has no model). Naming a model in `RFPLASMID_SPECIES`
applies it to every isolate; an unsupported name is RFPlasmid's own error. RFPlasmid is a
real bioconda package, but bundles CheckM as a transitive dependency, and
CheckM always needs its own reference data directory configured once
post-install (`checkm data setRoot`) regardless of how it was installed --
see `env/install_tools.sh`'s `rfplasmid` case and INSTALL.md.

    adapt_rfplasmid.sh <rfplasmid_out_dir> <base_assembly_fasta> <out_fasta>

## adapt_plasmidhunter.sh (ML classifier, see adapters/SCORES.md)

`plasmidhunter -i <assembly.fasta> -c <cpu> -o OUT_DIR` takes a single FASTA
file as input (simpler than RFPlasmid's directory-of-fasta requirement), and
errors if `OUT_DIR` already exists, so `run_plasmidhunter()` removes `OUT`
first and lets PlasmidHunter create it fresh, matching PLASMe/RFPlasmid.

PlasmidHunter writes one file, `predictions.tsv` (a plain pandas
`to_csv(sep='\t')` table with no `index_label`, so its first column is an
UNNAMED row index), with columns `Prediction (0: chromosome, 1: plasmid)`
(a float hard call) and `Probability of 1` (the plasmid-class probability in
[0,1] -- the continuous score the PR-curve sweep needs; confirmed directly
from PlasmidHunter's own source, `functions.py`'s `predict()`, since its
README does not spell out these exact header strings). The unnamed index
column IS the original input FASTA's contig id: PlasmidHunter derives it by
running Prodigal on each contig (gene names `<contig_id>_<genenum>`, Prodigal's
own convention) and stripping the trailing `_<genenum>` suffix
(`functions.py`'s `daa_to_hits()`), so it always matches the FASTA header's
first whitespace-delimited token exactly -- confirmed by tracing that
function, never assumed. PlasmidHunter writes no separate hard-call FASTA of
its own, so this adapter reconstructs `pred_plasmidhunter.plasmid.fasta`
itself from the rows where the prediction column is `>= 0.5`, rather than
taking a tool-written FASTA unchanged (unlike `adapt_genomad.sh`/
`adapt_plasme.sh`). Like Platon/geNomad/PLASMe/RFPlasmid, PlasmidHunter is a
per-contig classifier with no grouping output, so `bins.tsv` is always
header-only.

Unlike RFPlasmid, PlasmidHunter has no per-species/genus model choice -- one
species-agnostic Naive Bayes model is used for every organism. It is a PyPI
package (`pip install plasmidhunter`), not a bioconda package; only its
`diamond`/`prodigal` dependencies are conda packages -- see
`env/install_tools.sh`'s `plasmidhunter` case and INSTALL.md.

    adapt_plasmidhunter.sh <plasmidhunter_out_dir> <base_assembly_fasta> <out_fasta>

## adapt_plasmer.sh (ML classifier, see adapters/SCORES.md)

`Plasmer -g <assembly> -p <prefix> -d <db> -t <threads> -m <min_length> -l
<length> -o OUT_DIR` writes, under `OUT_DIR/results/` (confirmed directly
from Plasmer's own `scripts/Plasmer` driver source, since its README does
not spell out these exact filenames):

- `<prefix>.plasmer.predPlasmids.fa` -- Plasmer's OWN hard-call plasmid-only
  FASTA (its own `extract_predPlasmids_seqs.py`, filtering `predClass.tsv`'s
  label column strictly on `"plasmid"`, no extra cutoff) -- taken unchanged
  here, like `adapt_platon.sh`/`adapt_plascope.sh`, not reconstructed.
- `<prefix>.plasmer.predClass.tsv` -- a HEADERLESS 2-column table
  (`contig_id`, `label`), assembled by concatenating three different
  intermediate sources. `label` is one of THREE values: `"chromosome"`/
  `"plasmid"` (from Plasmer's random-forest model), a hard `"chromosome"`
  call for any sequence at or above the `-l` length threshold (never
  RF-scored), or `"shorter_than_<N>"` for any sequence at or below the `-m`
  minimum length (also never RF-scored). Not used directly by this adapter.
- `<prefix>.plasmer.predProb.tsv` -- a REAL 3-column table WITH a header
  (`Contig`, `chromosome`, `plasmid`), covering ONLY the contigs that
  actually went through the random-forest model (excludes both the
  length-rule and too-short classes above). The `plasmid` column is the
  continuous score the PR-curve sweep needs. Row ids match the input FASTA
  header's first whitespace-delimited token exactly (Biopython's own
  `SeqIO` `record.id` convention) -- no Prodigal-style renaming needed,
  unlike PlasmidHunter.

Per `adapters/SCORES.md`, `.candidates.fasta`'s record set must EXACTLY
equal `.scores.tsv`'s -- so both are built here from `predProb.tsv`'s
contig set only, never `predClass.tsv`'s wider set (which would include
un-scored, length-filtered contigs `predProb.tsv` never mentions).

`scripts/04_run_tools.sh`'s `run_plasmer()` passes the raw `-o` value as
this adapter's `out_dir`; results live under `out_dir/results/` with a
`${prefix}.plasmer.*` naming convention, found here by glob so the prefix
does not need to be passed separately (same idea as `adapt_plascope.sh`).
Plasmer is a per-contig classifier with no grouping/bin output, so (like
Platon/geNomad/PLASMe/RFPlasmid/PlasmidHunter) `bins.tsv` is header-only.

Unlike PLASMe/RFPlasmid/PlasmidHunter, real Plasmer does NOT error on an
existing `-o` directory (a plain `mkdir`, no `set -e` in its own driver
script) -- `run_plasmer()` still removes it first for a clean, idempotent
rerun. Plasmer is published under a custom conda channel
(`-c iskoldt -c bioconda -c conda-forge -c defaults`), needs a separately
downloaded database (Zenodo/Google Drive, not bundled -- see
`env/install_tools.sh`'s `plasmer` case and INSTALL.md), and documents a
real 32GB system-RAM minimum for its kmer-db step (`PLASMER_MEMORY_GB` in
`config/config.sh`).

    adapt_plasmer.sh <plasmer_out_dir> <base_assembly_fasta> <out_fasta>

## adapt_plasmidec.sh

`plasmidEC.sh -i <assembly.fasta> -o <out> -s "<species>" -t <threads> -l <min_length> [-c <classifiers>] -f` (Paganini et al., MIT; maintained at
gitlab.com/mmb-umcu/plasmidec, an earlier copy at github.com/lisavader/plasmidEC) calls a contig plasmid by majority vote of RFPlasmid, PlaScope and Platon
(`-m`: minority vote). It writes, in `<out>`: `ensemble_output.csv` (every classified contig: each classifier's call, `Plasmid_count` votes,
`Combined_prediction`), `plasmid_contigs.fasta` (its own hard call, taken unchanged) and `all_predictions.csv`.

`plasmid_contigs.fasta` may be absent or empty when no contig is called plasmid. That is "predicted none" **only when `ensemble_output.csv` exists**,
because that file is written for every classified contig. A run without it did not finish: the adapter exits non-zero and `run_plasmidec()` records
`failed`, so a crash never looks like "no plasmids found" (the silent-empty-prediction failure mode other adapters had).

PlasmidEC has no continuous score (a vote count), so it is a hard classification (`method_class=classification`): no `candidates.fasta`/`scores.tsv`, and
`bins.tsv` is header-only. Contigs shorter than `PLASMIDEC_MIN_LENGTH` (its `-l`, default 1000) are not classified by it.

**Species gate:** PlasmidEC ships models for eight species only (*E. coli*, *K. pneumoniae*, *A. baumannii*, *S. enterica*, *P. aeruginosa*, *E. faecium*,
*E. faecalis*, *S. aureus*). `run_plasmidec()` maps each sample's `organism` to `-s` and records any other organism as `skipped` with the reason, not as a
failure. Like PlaScope's, this is a structural gap: read the shared-sample rule before ranking it against tools that run on every organism.

Off by default (`RUN_PLASMIDEC=1`, `plasbench run --plasmidec on`). `PLASMIDEC_CMD` is how `plasmidEC.sh` is started (it builds its own conda environments and
downloads the classifiers' databases on first use, about 20 minutes). Because it contains PlaScope and Platon, a PlasmidEC result is not independent of
theirs when both are in a run: read them together.

    adapt_plasmidec.sh <plasmidec_out_dir> <base_assembly_fasta> <out_fasta>

## adapt_plascope.sh

`plaScope.sh --fasta <assembly> -a <spades|unicycler> -o <out> --sample
<prefix> --db_dir ... --db_name ...` writes, under
`<out>/<prefix>_PlaScope/`, a `PlaScope_predictions/` directory containing
up to three FASTA files -- `<prefix>_plasmid.fasta`, `<prefix>_chromosome.fasta`,
`<prefix>_unclassified.fasta` -- from its own Centrifuge-based hard call, and
a `Centrifuge_results/` directory with the underlying classification table.
Each predictions file is written lazily and simply does not exist when zero
contigs landed in that class -- a missing `*_plasmid.fasta` is scored as
"predicted none", same policy as `adapt_platon.sh`/`adapt_plassembler.sh`.
`run_plascope()` passes `<out>/<prefix>_PlaScope` (not the raw `-o` value) as
this adapter's out_dir, so the sample prefix does not need to be known here
-- the plasmid FASTA is found by glob.

PlaScope produces no continuous per-contig score, only a hard
chromosome/plasmid/unclassified call, so `method_class=classification` (the
Platon/MOB-suite shape) -- no `candidates.fasta`/`scores.tsv`, and `bins.tsv`
is always header-only.

**Species gate (the tool's defining constraint):** PlaScope needs a
species-specific Centrifuge database, and only *E. coli* and *Klebsiella*
pre-built databases exist (Zenodo). `run_plascope()` looks up each sample's
`organism` column (`config/accessions.tsv` via `scripts/lib.sh`'s
`sample_column()`) and skips every other organism with a distinct
`"no PlaScope database for organism <X>"` reason in `tool_status.tsv` --
visibly different from a generic `"command unavailable"` skip, so a reader
understands it is a structural limitation of the tool, not a broken install.
See `env/download_plascope_db.sh` and `config/config.sh`'s
`PLASCOPE_ECOLI_DB`/`PLASCOPE_KLEBSIELLA_DB`.

    adapt_plascope.sh <plascope_prefix_dir> <unused_base_asm> <out_fasta>

## trycycler_mob_recon (no new adapter)

Trycycler is a reconciler, not an assembler: `scripts/07_long_read_reconstruct.sh`
runs several independent Flye assemblies, reconciles them into one consensus
FASTA per replicon, concatenates the surviving clusters' consensus sequences
into one assembly FASTA, then runs `mob_recon` on that assembly exactly as
`flye_mob_recon` does on Flye's own single assembly -- so it reuses
`adapt_mob_recon.sh` completely unchanged. A cluster that fails to reconcile
is dropped rather than failing the whole sample; see `docs/USER_GUIDE.md`'s
Long-Read Reconstruction section for the exact policy.

## adapt_plsmd.sh

`plsMD --preprocessing` then `--processing` write `plasmid_files/<sample>_plasmid_contigs.fasta`: one record per reconstructed
plasmid (`<sample>_plsMD<N>`), the contigs of one PLSDB-guided reconstruction concatenated in reference order with assembly
overlaps trimmed. Like Plassembler, each record is its own bin. The per-sample `report.tsv` (replicon type, coverage, copy number,
mob-typer columns) is kept beside the prediction as `pred_plsmd.plsmd_report.tsv`. An empty output is a valid completed prediction;
the adapter exits non-zero only for a record without an id, duplicate ids across files, or non-nucleotide characters.

plsMD needs a Unicycler assembly (it reads `circular=` and `depth=` headers), so stage 4 skips it, with the reason recorded, under
`ASSEMBLER=spades`; it also skips when `PLSMD_DB` (the PLSDB BLAST index prefix) or the `plsMD` command is missing. A skip is
not a failure. plsMD reconstructs against PLSDB, so set its release date in `config/tool_database_releases.tsv` and list the PLSDB
FASTA in `TOOL_DATABASE_FASTAS` (`plsmd=/path/plsdb.fasta`) to see recovery inside versus outside its database. `env/download_plsdb.sh`
downloads a PLSDB FASTA you name with `PLSDB_URL` and records its provenance (the URL in plsMD's Dockerfile redirects to an HTML page, so the script refuses anything that is not a FASTA; the Figshare file of release 2024_05_31_v2, `PLSDB_URL=https://ndownloader.figshare.com/files/49859772`, is pinned in `config/download_checksums.tsv` and unpacked from its `.bz2`); it is used only as a tool's database and as an optional
reference for the trivial baseline, never as a search feature.

## baseline_replicon

A contig is called plasmid when it carries a replicon marker (Abricate `REPLICON_ABRICATE_DBS`, default `plasmidfinder`; identity and
coverage thresholds in `baseline_predictors.py replicon`). plsMD's Col-versus-Inc rule is the default: a Col hit is dropped when an Inc hit
is on the same contig, because that signals a co-integrate rather than a separate plasmid (`--keep-col-with-inc` disables it).
Not applicable, not failed, when Abricate or its database is missing.

## adapt_plasbin_flow.sh

PlasBin-flow bins contigs of an assembly graph with a flow-based mixed-integer program. It needs a Gurobi licence (free for academics), a
gzipped GFA with `dp` (Unicycler) or `KC` (SKESA) tags, a contig plasmid-score file and a GC-probability file, so PlasBench does not run it;
like `gplas2_external` it adapts the tool's own output. Set `RUN_PLASBIN_FLOW=1` and `PLASBIN_FLOW_OUTPUTS_DIR`; the file for a sample is
`PLASBIN_FLOW_OUTPUTS_DIR/<sample>.tsv`, the output of `plasbin_flow.py -outfile`, made from **the same assembly** PlasBench uses.

The output has the header `#Pls_ID  Flow  GC_bin  Contigs` and one plasmid bin per line; `Contigs` is `contig:multiplicity,...`. The adapter writes
the sequences of the listed contigs (each once) to `pred_plasbin_flow.plasmid.fasta` and one bin per PlasBin-flow plasmid to
`pred_plasbin_flow.bins.tsv`. PlasBin-flow may list one contig in several bins; the contract needs each contig exactly once, so the contig stays
in the first bin it is listed in and the others are recorded under `contigs_in_multiple_bins` in `pred_plasbin_flow.plasbin_flow.provenance.json`,
with the bin count, per-bin flow and GC bin, and the sha256 of the output. An empty or header-only output is a valid completed prediction. A
contig id the assembly does not have means the output came from a different assembly: stage 4 records a skip with the reason and never relabels.
Its plasmid scores usually come from a classifier such as plASgraph2; if that classifier is database-trained, record its release date separately
in `config/tool_database_releases.tsv`.
