# Long reads and web tools: benchmarking them next to the built-in tools

**Short answer.** Yes to both. A tool that takes long reads (Nanopore or PacBio) and the output of a tool you ran elsewhere, such as a web server, can be scored by the same scorer and shown in the same report as the built-in tools. Each tool is ranked **within its input track** (short-read, long-read, hybrid), never across tracks. Each case has one step PlasBench does not do for you, listed below.

This page was checked against the code and docs of this repository. It describes the current release; what is not built yet is in [ROADMAP_NEXT_VERSION.md](ROADMAP_NEXT_VERSION.md).

## 1. Long reads from a sequencing platform

### What to put where

```
data/<sample>/
  <run>_1.fastq.gz, <run>_2.fastq.gz   paired Illumina reads (placed by `plasbench intake stage` / `init-local`)
  reference.fna  (+ truth.tsv)         the complete reference that is the truth
  long_reads.fastq.gz                  your Nanopore or PacBio reads: copy this file in yourself
```

* **PlasBench does not stage long reads for you.** `init-local`, `intake scan` and `intake stage` take paired Illumina reads only; a long-read FASTQ they find is reported as "not used". Copy it to `data/<sample>/long_reads.fastq.gz` (the name can be changed with `LONG_READS_FILE`).
* Use `--local-inputs` (or `LOCAL_INPUTS_ONLY=1`) so PlasBench does not try to download anything for the sample.

### The one decision only you can make: is the truth independent of these long reads?

Long-read and hybrid tools (`flye_mob_recon`, `trycycler_mob_recon`, `hybracter_long`, `plassembler`, `hybracter_hybrid`) are scored on a sample **only if** its truth was not built from the same long reads. Otherwise the tool would be scored against its own input.

Add the column `truth_independent_of_long_reads` to your sample sheet:

| Your situation | Set the column to |
|---|---|
| The reference came from a different run or platform than `long_reads.fastq.gz` (for example PacBio HiFi truth, Nanopore reads for the tool) | `yes` |
| The reference is a hybrid assembly built from these same long reads | leave it blank: the long-read tools skip the sample |
| `truth_source=self_assembled_hybrid` (PlasBench built the truth from your reads) | leave it blank: the schema check refuses `yes` for these rows |

A skipped tool is not an error. `results/tool_status.tsv` says why (`circular truth:` is this rule). If a long-read tool scored nothing, look there first. Splitting one run's reads into a "truth half" and a "tool half" does **not** make the truth independent: both halves share the library and its errors.

### Run

```bash
plasbench install-tools long-read --yes
plasbench run --samples config/local.tsv --local-inputs --data-dir "$PB/data" \
  --flye-mob-recon on --flye-read-type nano-hq
```

`--flye-read-type` is `nano-raw`, `nano-hq`, `pacbio-raw` or `pacbio-hifi`. Other long-read and hybrid tools have their own switches (`--trycycler-mob-recon`, `--hybracter-long`, `--plassembler`, `--hybracter-hybrid`); see [TOOL_COMMANDS.md](TOOL_COMMANDS.md). Steps already finished are reused.

### What you get, and what you do not

* A **long-read track** and a **hybrid track** in the report, each ranked on its own. A long-read tool had more information than a short-read tool, so one merged ranking would be unfair.
* There is **no ready-made published long-read panel yet**, and no study that compares the three tracks on the same isolates. You can benchmark your own isolates today. Those two items are planned in the roadmap.
* The long-read tools have been tested through their adapters, not yet through a real-binary check in CI (`config/tool_capabilities.tsv`, `validation_status`). Treat a first long-read ranking as provisional.

## 2. Results from tools you ran elsewhere (web tools)

PlasBench runs only what you describe in a tool manifest. A web tool cannot be run by PlasBench, but its output can be scored with `mode = import`, in the same report and tables as the built-in tools ([ADDING_TOOLS.md](ADDING_TOOLS.md)).

### Step by step

1. **Build PlasBench's assemblies first**: `plasbench run 1 2 3 --samples config/local.tsv --local-inputs --data-dir "$PB/data"`. This writes `data/<sample>/assembly/contigs.fasta`.
2. **Give the web tool that file**, `data/<sample>/assembly/contigs.fasta`, for each isolate.
3. **Save one output per isolate** in one folder, named by sample (for example `/data/webtool_out/<sample>.tsv`).
4. **Describe the tool**: `plasbench tools new my_webtool`, then edit the manifest:

```ini
[tool]
name = my_webtool
display_name = My web tool
task = binning_reconstruction        # or classification, or sequence_reassembly
analysis_track = short_read

[install]
method = none

[run]
mode = import
dir = /data/webtool_out
pattern = {sample}.tsv

[output]
format = contig_bins                 # or contig_labels, plasmid_fasta, fasta_dir
contig_column = contig
bin_column = plasmid_id
contig_id_from = first_token
```

5. **Check, then run**: `plasbench tools validate my_webtool`, then `plasbench run --samples config/local.tsv --local-inputs --data-dir "$PB/data" --tool my_webtool`. `tools.d/examples/example_contig_labels` is a complete import example.

If the tool searches a plasmid database, also fill `[database]` (`uses_reference_database`, `database`, `release_date`) so the leakage check applies.

### Never give a web tool the reference

> **Run the web tool on PlasBench's own `contigs.fasta`, never on `reference.fna`.** A tool run on the reference is scored against the answer it was given, and its score is inflated without any error message.

### Which output formats need what

| Output | Needs | Notes |
|---|---|---|
| `contig_bins`, `contig_labels` (tables) | contig names that match PlasBench's assembly | An output that names a contig the assembly does not have is skipped as "output unusable for this assembly". |
| `plasmid_fasta`, `fasta_dir` (sequences) | nothing about contig names | Scored by alignment to the truth, as `sequence_reassembly`. |

A web tool that builds its own assembly from reads (for example PLACNETw) cannot be given your contigs. Export its plasmid FASTA and score it as `format = plasmid_fasta`, `task = sequence_reassembly`. Do not rank it against contig-labelling tools for the same task; PlasBench keeps tasks apart.

### How far to trust an imported result

PlasBench records the manifest checksum and that the tool ran in import mode. It does **not** record which version or settings produced the files, and it cannot check that the files came from the tool you name. The score is exactly as trustworthy as whoever ran the tool. Record the web tool's name, version, settings and date yourself next to your results. Recording them in the run is planned (roadmap, phase 4).

### Three routes that are easy to confuse

| Route | What it does | Ranked? |
|---|---|---|
| Import mode (this page) | scores your tool's files in your own run | Yes, in your report, within its track |
| Submission bundle (`plasbench submission ...`) | validates and archives predictions for a panel | **No** ("Nothing is ranked", [BENCHMARK_PANELS_AND_SUBMISSIONS.md](BENCHMARK_PANELS_AND_SUBMISSIONS.md)) |
| `import-external-benchmark` | archives a published result next to native ones | No; native ranks are unchanged |

## Quick reference

| I have | Do |
|---|---|
| Nanopore or PacBio reads for an isolate | copy to `data/<sample>/long_reads.fastq.gz`, set `truth_independent_of_long_reads` correctly, switch on a long-read tool |
| A web tool's output | run the tool on `contigs.fasta`, import with a manifest |
| A web tool that assembles by itself | export its plasmid FASTA, import as `plasmid_fasta` |
| A reference built from my own long reads | expect long-read tools to skip the sample; short-read tools still score |
| A wish to compare short, long and hybrid on the same isolates | not built yet: roadmap, phase 5 |
