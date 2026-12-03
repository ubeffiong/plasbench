"""Command line of the metagenomic track: the `plasbench metagenomics` actions and `plasbench run --mode meta`.

The scientific work is in python/metagenomics.py (and scripts/meta/meta_run.sh for the workflow); this module declares the options and passes them on."""
from __future__ import annotations

import os
import sys
from pathlib import Path

NAMES = ("metagenomics", "meta", "beta")
REPORT_NAME = "metagenomics.report.html"
TOOLS = ("genomad", "genomad_contigs", "metaplasmidspades", "scapp", "metabat2_genomad", "flye_circular", "plasmaag")
STAGES = ("0", "2", "3", "4", "5", "6")
# options of `run` that mean something for the metagenomic track; anything else is refused instead of being silently ignored
RUN_ACCEPTS = {"command", "mode", "stages", "samples", "cohort", "predictions_dir", "results_dir", "study", "study_location", "write_script",
               "open_report", "no_report_prompt", "log_dir", "threads", "memory_gb", "genomad_db", "force_rerun_tools", "runtime", "meta_tools",
               "meta_assembler", "project_root", "verbose", "quiet"}
RENAMES = {"score": {"results_dir": "--out-dir"}}


def add_parser(sub) -> None:
    parser = sub.add_parser("metagenomics", aliases=NAMES[1:], help="The separate metagenomic track: sheets, truth, scoring, report (experimental).")
    actions = parser.add_subparsers(dest="action", required=True, metavar="ACTION")

    def action(name, help_text):
        return actions.add_parser(name, help=help_text, description=help_text)

    def sheet(p):
        p.add_argument("-s", "--manifest", "--samples", dest="manifest", type=Path, required=True, help="Community sheet TSV; see docs/METAGENOMICS.md.")

    def predictions(p, required):
        p.add_argument("-p", "--predictions-dir", type=Path, required=required, help="Folder of <tool>/<community>.bins.tsv or .classification.tsv.")

    def results(p, required=True):
        p.add_argument("-o", "--results-dir", "--out-dir", dest="results_dir", type=Path, required=required, help="Metagenomic result folder.")

    def opening(p):
        p.add_argument("--open-report", action="store_true", help="Open metagenomics.report.html when done.")
        p.add_argument("--no-report-prompt", action="store_true", help="Do not offer to open the report.")

    p = action("validate", "Check a community sheet and the files it names.")
    sheet(p)
    p.add_argument("--release-ready", action="store_true", help="Also require the provenance fields of a public, truth-backed release.")
    p = action("score", "Score normalized tool tables against community truth and write the report.")
    sheet(p)
    predictions(p, True)
    results(p)
    opening(p)
    p = action("report", "Rebuild the report of a result folder.")
    sheet(p)
    results(p)
    opening(p)

    p = action("init-sheet", "Write a community sheet from a folder of paired reads.")
    p.add_argument("--reads-dir", type=Path, required=True, help="Folder of paired FASTQ files (_R1/_R2 or _1/_2).")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--regime", choices=("single_sample", "multisample", "graph_aware", "long_read_supported"), default="single_sample",
                   help="Information regime written for every row.")
    p.add_argument("--community", help="Put every sample in this one community (co-assembly).")
    p.add_argument("--environment", default="unknown", help="Source environment, e.g. wastewater.")
    p = action("simulate", "Simulate paired reads of a community with known replicons (synthetic truth).")
    p.add_argument("--replicons", type=Path, required=True, help="Replicon table (replicon_id, fasta, biological_class, ...).")
    p.add_argument("--out-dir", type=Path, required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--community")
    p.add_argument("--depth", type=float, help="Chromosome depth of the most abundant genome (default 30).")
    p.add_argument("--read-length", type=int, help="Read length in bases (default 150).")
    p.add_argument("--insert", type=int, help="Mean fragment length (default 350).")
    p.add_argument("--error-rate", type=float, help="Substitution error rate (default 0.002; long reads 0.02).")
    p.add_argument("--long-reads", action="store_true", help="Simulate long reads (mean about 8 kb) instead of short pairs.")
    p = action("build-truth", "Label assembly contigs by aligning them to complete reference replicons.")
    p.add_argument("--assembly", type=Path, required=True, help="The community assembly FASTA.")
    p.add_argument("--replicons", type=Path, required=True, help="Replicon table (replicon_id, fasta, biological_class, ...).")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--paf", type=Path, help="Use this alignment instead of running minimap2.")
    p.add_argument("--min-identity", type=float, help="Minimum alignment identity, 0-1 (default 0.97).")
    p.add_argument("--min-coverage", type=float, help="Minimum aligned fraction of a contig, 0-1 (default 0.90).")
    p.add_argument("--threads", type=int, help="Threads for minimap2 (default 4).")
    p.add_argument("--novelty-database", type=Path, help="Plasmid database FASTA (e.g. PLSDB): label each truth plasmid known, related or novel.")
    p = action("fetch-references", "Download the checksum-pinned reference panel of the synthetic community (NCBI).")
    p.add_argument("--out-dir", type=Path, required=True, help="Folder for the references and the replicon table.")
    p.add_argument("--panel", type=Path, help="Another pinned panel (default config/metagenomic_reference_panel.tsv).")
    p = action("coverage", "Per-sample contig depth of a community assembly (for multisample binning).")
    p.add_argument("--assembly", type=Path, required=True, help="The community assembly FASTA.")
    p.add_argument("--sample", action="append", required=True, help="NAME,READS_1,READS_2 (repeatable).")
    p.add_argument("--out", type=Path, required=True, help="Coverage table to write.")
    p.add_argument("--metabat-depth", type=Path, help="Also write MetaBAT2's depth table.")
    p.add_argument("--threads", type=int, help="Threads for minimap2 (default 4).")
    p = action("import-host-evidence", "Add host claims (contig_id, host, method) as evidence that is never scored.")
    p.add_argument("--table", type=Path, required=True, help="TSV with contig_id, host, method.")
    p.add_argument("--community", required=True, help="Community the claims belong to.")
    p.add_argument("--source", required=True, help="Where the claims come from (tool or experiment).")
    p.add_argument("--out", type=Path, required=True, help="<results>/metagenomics.host_evidence.tsv")
    p = action("replicons-from-genomes", "Replicon table from a folder of reference genomes (plasmids recognised from record headers).")
    p.add_argument("--genomes", type=Path, required=True, help="Folder of reference FASTA files, one genome per file.")
    p.add_argument("--out", type=Path, required=True, help="Replicon table to write; a .review.tsv lists every call.")
    p.add_argument("--overrides", type=Path, help="TSV with record_id and biological_class that settles calls.")
    p = action("camisim-truth", "Contig truth from a CAMISIM (CAMI II) gold-standard assembly mapping.")
    p.add_argument("--mapping", type=Path, required=True, help="gsa_mapping.tsv or gsa_pooled_mapping.tsv (may be gzipped).")
    p.add_argument("--genomes", type=Path, required=True, help="CAMISIM's source_genomes folder.")
    p.add_argument("--out", type=Path, required=True, help="Truth table to write.")
    p.add_argument("--sequence-id-map", type=Path, help="CAMISIM's sequence_id_map.txt, when record ids were renamed.")
    p.add_argument("--overrides", type=Path, help="TSV with record_id and biological_class.")
    action("scenarios", "List the controlled scenarios (one factor changes in each).")
    p = action("stress-design", "Write run folders that vary one factor of a simulated community.")
    p.add_argument("--replicons", type=Path, required=True, help="Base replicon table.")
    p.add_argument("--scenario", required=True, help="A name from `plasbench meta scenarios`.")
    p.add_argument("--out-dir", type=Path, required=True, help="Folder for the design and its run scripts.")
    p.add_argument("--seeds", type=int, help="Repeats per value (default 1).")
    p.add_argument("--meta-tools", nargs="+", choices=TOOLS, metavar="TOOL", help="Tools each run script runs (default genomad).")
    p = action("consensus", "Combine the bins of several tools into a new tool; the originals stay.")
    predictions(p, True)
    p.add_argument("--tools", nargs="+", required=True, help="Tool folders to combine.")
    p.add_argument("--community", required=True, help="Community id.")
    p.add_argument("--name", help="Name of the consensus tool (default consensus).")
    p.add_argument("--min-support", type=int, help="Tools that must agree (default 2).")
    p = action("replay", "Verify a run's recorded inputs, score again and report every difference.")
    p.add_argument("--results-dir", type=Path, required=True, help="The run to reproduce.")
    p.add_argument("--out-dir", type=Path, required=True, help="Folder for the replay (not the original).")
    p = action("combine", "Put several result folders side by side and compare the order of tools.")
    p.add_argument("--results", type=Path, nargs="+", required=True, help="Result folders.")
    p.add_argument("--out-dir", type=Path, required=True, help="Folder for the combined tables.")
    p = action("scaling", "Time and memory of PlasBench's own scoring at growing sizes.")
    p.add_argument("--sizes", type=int, nargs="+", help="Contig counts (default 1000 10000 100000).")
    p.add_argument("--out", type=Path, required=True, help="Table to write.")
    p = action("import-plasmaag", "Bins table from a PlasMAAG run's candidate_plasmids.tsv.")
    p.add_argument("--candidates", type=Path, required=True, help="PlasMAAG's results/candidate_plasmids.tsv.")
    p.add_argument("--assembly", type=Path, required=True, help="The community assembly PlasMAAG was run on.")
    p.add_argument("--out", type=Path, required=True, help="<predictions>/plasmaag/<community>.bins.tsv")
    action("tools", "List the runnable metagenomic tools and whether each has run on real software.")
    p = action("hpc-script", "Write a SLURM, PBS or SGE script that runs one metagenomic workflow.")
    sheet(p)
    predictions(p, False)
    results(p)
    p.add_argument("--scheduler", choices=("slurm", "pbs", "sge"), required=True, help="Batch scheduler.")
    p.add_argument("--meta-tools", nargs="+", choices=TOOLS, metavar="TOOL", help="Tools to run.")
    p.add_argument("--cpus", type=int, default=16, help="CPUs of the job (default 16).")
    p.add_argument("--mem-gb", type=int, default=64, help="Memory of the job in GB (default 64).")
    p.add_argument("--time", default="1-00:00:00", help="Walltime (default one day).")
    p.add_argument("--partition", help="Partition or queue.")
    p.add_argument("--account", help="Account to charge.")
    p.add_argument("--conda-env", default="plasbench", help="Conda environment the job activates.")
    p.add_argument("--out", type=Path, required=True, help="Script to write.")
    p = action("compare", "Compare two metagenomic result folders.")
    p.add_argument("--first", type=Path, required=True, help="First result folder.")
    p.add_argument("--second", type=Path, required=True, help="Second result folder; differences are second minus first.")
    p.add_argument("--out", type=Path)
    p = action("export-bioboxes", "Write truth and bins in the CAMI/AMBER binning format.")
    sheet(p)
    predictions(p, False)
    p.add_argument("--out-dir", type=Path, required=True)
    p = action("import-bioboxes", "Turn a Bioboxes file of plasmid bins into bins tables.")
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--tool", required=True, help="Name of the tool folder to write.")
    predictions(p, True)
    p.add_argument("--community")
    p = action("normalize-plasmids", "Bins table from a tool's plasmid sequences, by mapping assembly contigs onto them.")
    p.add_argument("--assembly", type=Path, required=True, help="The community assembly FASTA.")
    p.add_argument("--plasmids", type=Path, required=True, help="FASTA of predicted plasmid sequences (may be empty).")
    p.add_argument("--circular", action="store_true", help="The tool states every sequence is circular (checked against truth).")
    p.add_argument("--tool", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--paf", type=Path, help="Use this alignment instead of running minimap2.")
    p.add_argument("--threads", type=int, help="Threads for minimap2 (default 4).")
    p = action("bin-classifier", "Bins table from contig clusters that a plasmid classifier supports.")
    p.add_argument("--clusters", type=Path, required=True, help="Bin and contig, tab-separated.")
    p.add_argument("--classification", type=Path, required=True, help="Normalized .classification.tsv of the same contigs.")
    p.add_argument("--assembly", type=Path, required=True, help="The community assembly FASTA.")
    p.add_argument("--tool", required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--min-score", type=float, help="Length-weighted plasmid probability a cluster needs (default 0.75).")


def add_run_options(run_parser) -> None:
    group = run_parser.add_argument_group("metagenomic mode (--mode meta; docs/METAGENOMICS.md)")
    group.add_argument("-p", "--predictions-dir", type=Path,
                       help="Metagenomics only: folder of your own <tool>/<community>.bins.tsv or .classification.tsv tables. Alone, it scores them.")
    group.add_argument("--meta-tools", nargs="+", choices=TOOLS, metavar="TOOL",
                       help="Metagenomics only: tools to run from the reads or assembly: " + ", ".join(TOOLS) + " (plasmaag imports an external run).")
    group.add_argument("--meta-assembler", choices=("metaspades", "megahit"), help="Metagenomics only: short-read assembler (default metaspades).")


def forward(args, root, parser, run, announce_report) -> int:
    """`plasbench metagenomics ACTION` -> python/metagenomics.py."""
    if args.action == "tools":
        for row in tool_status(root).values():
            proof = "not yet run on real software" if row["real_run"] == "no" else f"run on real software {row['real_run']}: {row['real_run_detail']}"
            print(f"{row['tool']:<20} {row['kind']:<24} {proof}")
        return 0
    if args.action == "hpc-script":
        return hpc_script(args, parser)
    command = [sys.executable, "python/metagenomics.py", args.action]
    renames = RENAMES.get(args.action, {})
    for name, value in vars(args).items():
        if name in ("command", "action", "project_root", "open_report", "no_report_prompt") or value is None or value is False:
            continue
        if name not in ACTION_OPTIONS.get(args.action, ()):
            continue
        command.append(renames.get(name, "--" + name.replace("_", "-")))
        if value is not True:
            # paths are made absolute: the script runs from the PlasBench folder
            command.append(str(value.expanduser().resolve()) if isinstance(value, Path) else str(value))
    for name in ("tools", "meta_tools", "results", "sizes"):          # lists
        values = getattr(args, name, None)
        if values:
            command.append("--" + name.replace("_", "-"))
            command += [str(v.expanduser().resolve()) if isinstance(v, Path) else str(v) for v in values]
    for item in getattr(args, "sample", None) or []:
        if args.action == "coverage":
            parts = item.split(",")
            command += ["--sample", ",".join([parts[0]] + [str(Path(p).expanduser().resolve()) for p in parts[1:]])]
    code = run(command, root)
    if code == 0 and args.action in ("score", "report"):
        announce_report(args.results_dir.resolve() / REPORT_NAME, args.open_report, not args.no_report_prompt)
    return code


ACTION_OPTIONS = {
    "import-plasmaag": ("candidates", "assembly", "out"), "scenarios": (), "stress-design": ("replicons", "scenario", "out_dir", "seeds"), "consensus": ("predictions_dir", "community", "name", "min_support"),
    "replay": ("results_dir", "out_dir"), "combine": ("out_dir",), "scaling": ("out",),
    "replicons-from-genomes": ("genomes", "out", "overrides"), "camisim-truth": ("mapping", "genomes", "out", "sequence_id_map", "overrides"),
    "fetch-references": ("out_dir", "panel"), "import-host-evidence": ("table", "community", "source", "out"),
    "coverage": ("assembly", "out", "metabat_depth", "threads"),
    "validate": ("manifest", "release_ready"), "score": ("manifest", "predictions_dir", "results_dir"), "report": ("manifest", "results_dir"),
    "init-sheet": ("reads_dir", "out", "regime", "community", "environment"),
    "simulate": ("replicons", "out_dir", "seed", "community", "depth", "read_length", "insert", "error_rate", "long_reads"),
    "build-truth": ("assembly", "replicons", "out", "paf", "min_identity", "min_coverage", "threads", "novelty_database"),
    "compare": ("first", "second", "out"), "export-bioboxes": ("manifest", "predictions_dir", "out_dir"),
    "import-bioboxes": ("input", "tool", "predictions_dir", "community"),
    "normalize-plasmids": ("assembly", "plasmids", "tool", "out", "paf", "threads", "circular"),
    "bin-classifier": ("clusters", "classification", "assembly", "tool", "out", "min_score")}


def tool_status(root: Path) -> dict[str, dict]:
    """config/metagenomic_tools.tsv: what each runnable tool is, and whether PlasBench has ever run it on real software."""
    import csv
    with open(root / "config" / "metagenomic_tools.tsv", newline="", encoding="utf-8") as handle:
        return {row["tool"]: row for row in csv.DictReader(handle, delimiter="\t")}


def unproven(root: Path, tools) -> list[str]:
    status = tool_status(root)
    return [t for t in tools if status.get(t, {}).get("real_run", "no") == "no"]


def hpc_script(args, parser) -> int:
    """A batch-scheduler script that runs one metagenomic workflow; resubmitting it resumes finished steps."""
    import shlex
    from . import cmd_hpc
    try:
        seconds = cmd_hpc.parse_time(args.time)
        words = {"--partition": args.partition, "--account": args.account, "--conda-env": args.conda_env}
        for option, value in words.items():
            if value:
                cmd_hpc._safe_words(value, option)
    except ValueError as exc:
        parser.error(str(exc))
    if args.cpus < 1 or args.mem_gb < 1:
        parser.error("--cpus and --mem-gb must be at least 1")
    walltime = cmd_hpc.fmt_time(seconds, args.scheduler)
    name = "plasbench-meta"
    if args.scheduler == "slurm":
        header = [f"#SBATCH --job-name={name}", f"#SBATCH --cpus-per-task={args.cpus}", f"#SBATCH --mem={args.mem_gb}G", f"#SBATCH --time={walltime}"]
        header += [f"#SBATCH --{k}={v}" for k, v in (("partition", args.partition), ("account", args.account)) if v]
    elif args.scheduler == "pbs":
        header = [f"#PBS -N {name}", f"#PBS -l select=1:ncpus={args.cpus}:mem={args.mem_gb}gb", f"#PBS -l walltime={walltime}"]
        header += [f"#PBS -{k} {v}" for k, v in (("q", args.partition), ("A", args.account)) if v]
    else:
        per_slot = max(1, -(-args.mem_gb // args.cpus))
        header = [f"#$ -N {name}", f"#$ -pe smp {args.cpus}", f"#$ -l h_vmem={per_slot}G", f"#$ -l h_rt={walltime}", "#$ -cwd"]
        header += [f"#$ -{k} {v}" for k, v in (("q", args.partition), ("A", args.account)) if v]
    command = ["plasbench", "run", "--mode", "meta", "--samples", args.manifest.expanduser().resolve().as_posix(),
               "--results-dir", args.results_dir.expanduser().resolve().as_posix(), "--threads", str(args.cpus), "--memory-gb", str(args.mem_gb),
               "--no-report-prompt"]
    if args.predictions_dir:
        command += ["--predictions-dir", args.predictions_dir.expanduser().resolve().as_posix()]
    if args.meta_tools:
        command += ["--meta-tools", *args.meta_tools]
    activate = ['eval "$(conda shell.bash hook)"', f"conda activate {args.conda_env}"] if args.conda_env else []
    text = "\n".join(["#!/usr/bin/env bash", *header, "", "set -euo pipefail", "export PLASBENCH_OFFLINE=1 KEEP_AWAKE=0", *activate,
                      " ".join(shlex.quote(word) for word in command)]) + "\n"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(text.encode("utf-8"))
    submit = {"slurm": "sbatch", "pbs": "qsub", "sge": "qsub"}[args.scheduler]
    print(f"{text}\nWrote {args.out}. Review it, then submit with: {submit} {args.out}")
    return 0


def cohort_sheet(root: Path, name: str) -> Path:
    """A metagenomic cohort by its file name (metagenomics-real-v1) or the short name (real-v1)."""
    folder = root / "cohorts"
    for candidate in (name, f"metagenomics-{name}"):
        path = folder / f"{candidate}.tsv"
        if candidate.startswith("metagenomics") and not candidate.endswith(".accessions") and path.is_file():
            return path
    available = sorted(p.stem for p in folder.glob("metagenomics-*.tsv") if not p.stem.endswith(".accessions"))
    raise ValueError(f"no such metagenomic cohort '{name}'; available: bmock12, {', '.join(available)}")


def docker_mounts(sheet: Path, predictions: Path | None) -> list[tuple[str, bool]]:
    """Read-only folders the container needs: the sheet's, those of every file it names, the replicon tables' references and the predictions."""
    import csv
    folders = {sheet.parent}
    with open(sheet, newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            for name, value in row.items():
                if not value or not name:
                    continue
                if name.startswith(("reads_", "long_reads", "assembly", "truth_", "replicons", "coverage", "mobilome", "graph")):
                    path = Path(value).expanduser()
                    path = path if path.is_absolute() else sheet.parent / path
                    if path.is_file():
                        folders.add(path.resolve().parent)
                        if name == "replicons_tsv":
                            with open(path, newline="", encoding="utf-8-sig") as table:
                                for entry in csv.DictReader(table, delimiter="\t"):
                                    fasta = Path(entry.get("fasta", ""))
                                    fasta = fasta if fasta.is_absolute() else path.parent / fasta
                                    if fasta.is_file():
                                        folders.add(fasta.resolve().parent)
    if predictions:
        folders.add(predictions)
    return [(str(folder), False) for folder in sorted(folders)]


def run_in_docker(root: Path, sheet: Path, predictions: Path | None, results: Path, env: dict, workflow: bool, h) -> int:
    """Only in an image BUILT FROM THIS CHECKOUT (`plasbench runtime build`): published images have not been tried for this mode."""
    from . import docker_runtime as dr
    image = dr.configured_image(root, exe=dr.docker_exe())[0] if dr.docker_exe() else None
    if image != dr.local_tag():
        print("[plasbench] ERROR: --mode meta under Docker needs an image built from this folder: run `plasbench runtime build`, then "
              f"`plasbench runtime use docker`. (Configured image: {image or 'none; is Docker running?'})", file=sys.stderr)
        return 2
    results.mkdir(parents=True, exist_ok=True)
    mounts = docker_mounts(sheet, predictions) + [(str(results), True)]
    if workflow:
        command = ["bash", "scripts/meta/meta_run.sh"]
    else:
        command = ["python3", "python/metagenomics.py", "score", "--manifest", dr.to_container(str(sheet)), "--predictions-dir",
                   dr.to_container(str(predictions)), "--out-dir", dr.to_container(str(results))]
    translated = {key: dr.translate_value(value) for key, value in env.items()}
    return dr.execute(root, command, translated, assume_yes=False, out=lambda text: print(text, flush=True), extra_mounts=mounts)


def run_mode(args, root: Path, argv, parser, h) -> int:
    """`plasbench run --mode meta`. h: the cli helpers (run, bash_command, write_run_script, announce_report, configured_data_dir, defaults)."""
    refused = sorted(name for name, value in vars(args).items() if name not in RUN_ACCEPTS and value != h["defaults"].get(name))
    if refused:
        parser.error("these options belong to isolate runs and would be ignored with --mode meta: "
                     + ", ".join("--" + name.replace("user_tools", "tool").replace("_", "-") for name in refused))
    if args.meta_tools:
        names = unproven(root, args.meta_tools)
        if names:
            print(f"[plasbench] NOTE: not yet run on real software by PlasBench: {', '.join(names)}. Check their output before relying on it "
                  "(plasbench meta tools).", flush=True)
    runtime = args.runtime or h["runtime"](args, root)
    if runtime == "apptainer":
        parser.error("--mode meta does not run under Apptainer yet: it needs a published image that contains this workflow. Use conda or Docker.")
    stages = list(args.stages or [])
    unknown = [s for s in stages if s not in STAGES]
    if unknown:
        parser.error(f"metagenomic stages are {' '.join(STAGES)}; not: {' '.join(unknown)}")
    workflow = bool(args.meta_tools or stages)
    if not workflow and not args.predictions_dir:
        parser.error("plasbench run --mode meta needs --predictions-dir (score your own tables) or --meta-tools (run tools from reads or an assembly)")
    if args.cohort and args.samples:
        parser.error("give --samples or --cohort, not both")
    if args.study and args.results_dir:
        parser.error("give --study or --results-dir, not both")
    if args.study_location and args.results_dir:
        parser.error("--study-location needs a study folder: give it without --results-dir")
    cohort = args.cohort
    if cohort == "bmock12":
        if args.write_script:
            parser.error("--write-script with --cohort bmock12 is not supported: materialize it first with `plasbench materialize-meta-bmock12`")
        control = h["configured_data_dir"](root) / "metagenomics" / "controls"
        print(f"[plasbench] Preparing the BMock12 physical truth control in {control}")
        code = h["run"]([sys.executable, "python/materialize_bmock12_truth.py", "--out-dir", str(control),
                         "--source-manifest", str(root / "config" / "metagenomic_truth_sources.tsv")], root)
        if code:
            return code
        args.samples = control / "bmock12" / "metagenomics-bmock12-verified.tsv"
        print(f"[plasbench] Using verified community manifest: {args.samples}")
    elif cohort:
        try:
            args.samples = cohort_sheet(root, cohort)
        except ValueError as exc:
            parser.error(str(exc))
    if not args.samples:
        parser.error("plasbench run --mode meta needs --samples SHEET or --cohort NAME")
    sheet = Path(args.samples).expanduser().resolve()
    study_folder = None
    if args.results_dir:
        results = args.results_dir.expanduser().resolve()
    else:
        from . import studies
        try:
            study_folder = studies.prepare(root, args.study or studies.default_name(cohort, sheet, meta=True), sheet, cohort, argv,
                                           location=args.study_location)
        except ValueError as exc:
            parser.error(str(exc))
        results = study_folder / "results"
        print(f"[plasbench] Study folder: {study_folder}")
    predictions = args.predictions_dir.expanduser().resolve() if args.predictions_dir else None

    if not workflow:
        command = [sys.executable, "python/metagenomics.py", "score", "--manifest", str(sheet), "--predictions-dir", str(predictions),
                   "--out-dir", str(results)]
        env = {}
        portable = command
    else:
        env = {"META_SHEET": sheet.as_posix(), "RESULTS_DIR": results.as_posix()}
        if args.meta_tools:
            env["META_TOOLS"] = " ".join(args.meta_tools)
        if stages:
            env["META_STAGES"] = " ".join(stages)
        elif not args.meta_tools:
            env["META_STAGES"] = "5"
        if args.meta_assembler:
            env["META_ASSEMBLER"] = args.meta_assembler
        if predictions:
            env["META_PREDICTIONS"] = predictions.as_posix()
        log_dir = args.log_dir or (study_folder / "logs" if study_folder else results / "logs")
        env["LOG_DIR"] = Path(log_dir).resolve().as_posix()
        if study_folder:
            env["TMP_DIR"] = (study_folder / "tmp").resolve().as_posix()
        for key, value in (("THREADS", args.threads), ("MEMORY_GB", args.memory_gb), ("GENOMAD_DB", args.genomad_db)):
            if value:
                env[key] = str(value)
        if args.force_rerun_tools:
            env["FORCE_RERUN_TOOLS"] = "1"
        command = [h["bash_command"](), "scripts/meta/meta_run.sh"]
        portable = ["bash", "scripts/meta/meta_run.sh"]

    if runtime == "docker" and args.write_script:
        parser.error("--write-script writes a script for the conda environment; use it with --runtime conda")
    if args.write_script:
        h["write_run_script"](args.write_script, root, portable, env)
        return 0
    if runtime == "docker":
        code = run_in_docker(root, sheet, predictions, results, env, workflow, h)
    else:
        code = h["run"](command, root, {**os.environ, **env} if env else None)
    report = results / REPORT_NAME
    if code == 0 and report.is_file():
        h["announce_report"](report, args.open_report, not args.no_report_prompt)
    return code


def report_in(results_dir: Path) -> Path:
    """The report of a result folder: the metagenomic one when that is what the folder holds."""
    isolate = Path(results_dir) / "benchmark.report.html"
    meta = Path(results_dir) / REPORT_NAME
    return meta if meta.is_file() and not isolate.is_file() else isolate


def is_meta_results(results_dir: Path) -> bool:
    return (Path(results_dir) / "metagenomics.run_manifest.json").is_file()


def rebuild_report(results_dir: Path, root: Path, run) -> int:
    """`plasbench report` on a metagenomic study: rebuild from the tables with the sheet the run recorded."""
    import json
    results_dir = Path(results_dir)
    sheet = results_dir / "metagenomics.run_sheet.tsv"
    if not sheet.is_file():
        record = json.loads((results_dir / "metagenomics.run_manifest.json").read_text(encoding="utf-8"))
        sheet = Path(record.get("input_manifest", ""))
    if not sheet.is_file():
        print(f"[plasbench] ERROR: the community sheet of this run is no longer there ({sheet}); use `plasbench meta report -s SHEET -o {results_dir}`",
              file=sys.stderr)
        return 2
    return run([sys.executable, "python/metagenomics.py", "report", "--manifest", str(sheet), "--results-dir", str(results_dir.resolve())], root)
