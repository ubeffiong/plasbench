#!/usr/bin/env python3
"""Run one REAL tool binary on a known input and check what comes out (plan E1; used by .github/workflows/real-tools.yml).

The ordinary tests use stand-in tools, so they cannot notice that a tool's real output format, contig naming or database handling has changed. This
runs the real binary exactly as stage 4 does, passes its output through the real adapter, and checks the result:

  tool          the tool exited 0 (a non-zero exit is a failure, with the tail of its log)
  adapter       the adapter exited 0 and wrote the files adapters/REGISTRY.md promises (pred_<tool>.plasmid.fasta and, for a binning tool, the bins table)
  naming        for a tool whose output is a subset of the input assembly (MOB-suite, Platon): EVERY predicted record id, and every bin member, is a contig id of the
                INPUT (a tool that rewrites contig names breaks scoring silently). A re-assembler (plasmidSPAdes) writes contigs of its own, so this does not apply
  bins          every adapter writes a bins table with the header `bin_id<TAB>sequence_id`, no sequence in two rows, no empty bin
  database      a tool that needs a database reports a clear problem when it is missing, before it runs (never an obscure crash)
  known output  the share of the input called plasmid is compared with test/real_tools/expected.tsv; a floor of 0 means "not yet set": any share above zero passes, a share of zero fails

The input is a plasmid (the fixture is fetched by the workflow), so a tool that calls none of it plasmid is reported, and judged only against the floor in
expected.tsv. The floors start at 0 because no real run had been reviewed when this was written: set each from the first reviewed scheduled run.

geNomad is run on the assembly as stage 4 does. gplas2_mob needs more than a FASTA: a SPAdes assembly graph (--graph), and the plasmid the isolate is known to carry (--truth), because
the input is a whole isolate and "the share of the input called plasmid" would measure the chromosome. With --truth, plasmid_share and plasmid_recovered are measured against that plasmid:
share = predicted bp / plasmid bp, recovered = the plasmid's own 31-mers found in what the tool called plasmid. Its steps are those of run_gplas2_mob() in scripts/04_run_tools.sh.

One TSV row per run (tool, versions, database, exit codes, problems, plasmid share, status) goes to --summary, for the workflow to upload.
"""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python"))
EXPECTED = Path(__file__).with_name("expected.tsv")
SUMMARY_FIELDS = ["tool", "version", "database", "tool_exit", "adapter_exit", "seconds", "plasmid_share", "expected_min_share", "problems", "status", "plasmid_recovered", "expected_min_recovered"]
SUBSET_OF_INPUT = {"mob_recon", "platon", "genomad", "rfplasmid", "plasmidhunter", "plascope", "plasmidec", "plasme"}   # their predictions are contigs of the input assembly; a re-assembler's are not
NEEDS_DATABASE = {"platon": "PLATON_DB", "genomad": "GENOMAD_DB", "plascope": "PLASCOPE_ECOLI_DB", "plasgraph2": "PLASGRAPH2_MODEL_DIR", "plasme": "PLASME_DB"}
FIXTURE_ORGANISM = "Escherichia coli"   # the isolate behind the gplas2_mob fixture; chooses the species model of RFPlasmid, PlasmidEC and PlaScope
SAMPLE_NAME = "fixture"
DATABASE_SUBDIRECTORY = {"genomad": "genomad_db"}   # GENOMAD_DB is the folder that holds genomad_db, as in scripts/04_run_tools.sh
GPLAS_SAMPLE = "fixture"
GPLAS_MIN_CONTIG = "1000"   # GPLAS2_MIN_CONTIG_LENGTH


def fasta_records(path):
    """[(id, length)] in file order; the id is the first word of the header."""
    out, name, length = [], None, 0
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(">"):
                if name is not None:
                    out.append((name, length))
                name, length = (line[1:].split() or [""])[0], 0
            elif name is not None:
                length += len(line.strip())
    if name is not None:
        out.append((name, length))
    return out


def read_bins(path):
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.reader(handle, delimiter="\t"))
    return rows[0] if rows else [], rows[1:]


def database_problem(tool, environ=None):
    """None, or the sentence that says why the tool cannot run: a database it needs is not configured or not there."""
    environ = os.environ if environ is None else environ
    variable = NEEDS_DATABASE.get(tool)
    if not variable:
        return None
    path = environ.get(variable, "")
    if not path:
        return f"{tool} needs a database: {variable} is not set"
    if tool == "plascope":   # a Centrifuge index prefix: the folder must hold <prefix>.1.cf
        if not Path(str(path) + ".1.cf").is_file():
            return f"{tool} needs a database: {variable}={path} has no {Path(path).name}.1.cf index file"
        return None
    if not Path(path).is_dir():
        return f"{tool} needs a database: {variable}={path} is not a directory"
    inner = DATABASE_SUBDIRECTORY.get(tool)
    if inner and not (Path(path) / inner).is_dir():
        return f"{tool} needs a database: {variable}={path} has no {inner} folder"
    return None


def validate_output(tool, predicted, bins, input_ids):
    """The list of problems with an adapter's output, empty when it is sound. `predicted` is the FASTA path, `bins` the bins table path or None."""
    problems = []
    if not Path(predicted).is_file():
        return [f"the adapter wrote no {Path(predicted).name}"]
    ids = [name for name, _length in fasta_records(predicted)]
    if len(ids) != len(set(ids)):
        problems.append("a predicted record id appears twice")
    unknown = sorted(set(ids) - set(input_ids))
    if unknown and tool in SUBSET_OF_INPUT:
        problems.append(f"{len(unknown)} predicted record id(s) are not contigs of the input (the tool renames contigs?): {', '.join(unknown[:3])}")
    # every adapter writes a bins table
    if not bins or not Path(bins).is_file():
        problems.append("the adapter wrote no bins table")
        return problems
    header, rows = read_bins(bins)
    if header != ["bin_id", "sequence_id"]:
        problems.append(f"the bins table header is {header}, not ['bin_id', 'sequence_id']")
    members = [r[1] for r in rows if len(r) > 1]
    if len(members) != len(set(members)):
        problems.append("a sequence is in more than one bin row")
    if any(len(r) < 2 or not r[0] or not r[1] for r in rows):
        problems.append("a bins row has an empty bin or sequence id")
    unknown = sorted(set(members) - set(input_ids))
    if unknown and tool in SUBSET_OF_INPUT:
        problems.append(f"{len(unknown)} bin member(s) are not contigs of the input: {', '.join(unknown[:3])}")
    return problems


def plasmid_share(predicted, input_fasta):
    total = sum(length for _name, length in fasta_records(input_fasta))
    called = sum(length for _name, length in fasta_records(predicted)) if Path(predicted).is_file() else 0
    return called / total if total else None


def read_fasta_sequence(path):
    """The sequences of a FASTA, upper case, one string per record."""
    out, parts = [], []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(">"):
                if parts:
                    out.append("".join(parts))
                parts = []
            else:
                parts.append(line.strip().upper())
    if parts:
        out.append("".join(parts))
    return out


def plasmid_recovered(predicted, input_fasta, k=31):
    """Fraction of the input plasmid's k-mers (either strand) found in the predicted FASTA: how much of the plasmid the tool actually returned.
    plasmid_share only compares sizes, so a tool that calls 50 kb of the wrong sequence scores 7 on a 7 kb plasmid; this does not."""
    if not Path(predicted).is_file():
        return 0.0
    comp = str.maketrans("ACGT", "TGCA")
    have = set()
    for seq in read_fasta_sequence(predicted):
        for i in range(len(seq) - k + 1):
            kmer = seq[i:i + k]
            have.add(kmer)
            have.add(kmer.translate(comp)[::-1])
    wanted = [seq[i:i + k] for seq in read_fasta_sequence(input_fasta) for i in range(len(seq) - k + 1)]
    return sum(1 for kmer in wanted if kmer in have) / len(wanted) if wanted else None


def expected_recovered(tool, path=EXPECTED):
    """The least fraction of the plasmid the tool must return (optional column min_recovered; 0 = not yet set)."""
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader((line for line in handle if line.strip() and not line.startswith("#")), delimiter="\t"):
            if row["tool"] == tool:
                return float(row.get("min_recovered") or 0)
    return 0.0


def expected_standard(tool, path=EXPECTED):
    """'accuracy' (the floors are a quality standard) or 'smoke_only' (they only prove the tool ran and returned part of the input)."""
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader((line for line in handle if line.strip() and not line.startswith("#")), delimiter="	"):
            if row["tool"] == tool:
                return (row.get("standard") or "accuracy").strip()
    return "accuracy"


def expected_floor(tool, path=EXPECTED):
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader((line for line in handle if line.strip() and not line.startswith("#")), delimiter="\t"):
            if row["tool"] == tool:
                return float(row["min_plasmid_share"])
    return 0.0


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def inventory_identity(path):
    """Cheap directory identity, explicitly not a content checksum."""
    path = Path(path)
    if not path.is_dir():
        return {"available": False, "path": str(path) if str(path) else None, "identity_kind": "unavailable"}
    digest = hashlib.sha256()
    count = 0
    for item in sorted(p for p in path.rglob("*") if p.is_file()):
        stat = item.stat()
        digest.update(f"{item.relative_to(path)}\t{stat.st_size}\t{stat.st_mtime_ns}\n".encode())
        count += 1
    return {"available": True, "path": str(path.resolve()), "file_count": count,
            "identity_sha256": digest.hexdigest(), "identity_kind": "relative-path-size-mtime inventory; not content-hashed"}


def database_archive_evidence(tool):
    if tool == "platon" and os.environ.get("PLATON_DB"):
        marker = Path(os.environ["PLATON_DB"]).parent / "db.tar.gz.sha256"
        if marker.is_file():
            parts = marker.read_text(encoding="utf-8").strip().split()
            if not parts:
                return {"label": "Platon database", "verified": False, "reason": "source archive digest marker is empty"}
            observed = parts[0]
            try:
                with open(ROOT / "config" / "download_checksums.tsv", newline="", encoding="utf-8") as handle:
                    row = next((r for r in csv.DictReader(handle, delimiter="\t") if r.get("label") == "Platon database"), {})
                return {"label": "Platon database", "observed_sha256": observed, "registered_sha256": row.get("sha256"),
                        "status": row.get("status"), "verified": row.get("status") == "pinned" and row.get("sha256") == observed}
            except (OSError, StopIteration):
                pass
    if tool == "mob_recon" and os.environ.get("PLASBENCH_DB_DIR"):
        provenance = Path(os.environ["PLASBENCH_DB_DIR"]) / "mob_suite" / "download_provenance.jsonl"
        if provenance.is_file():
            try:
                rows = [json.loads(line) for line in provenance.read_text(encoding="utf-8").splitlines() if line.strip()]
                if rows:
                    row = rows[-1]
                    return {"label": row.get("label"), "observed_sha256": row.get("sha256"),
                            "registered_verification": row.get("sha256_verified", False), "verified": bool(row.get("sha256_verified"))}
            except (OSError, ValueError):
                pass
    return {"verified": False, "reason": "source archive digest evidence was not captured"}


def write_real_record(path, tool, row, assembly, reads, workdir, environment_lock=None, graph=None, truth=None):
    """Write machine-readable evidence that distinguishes a real process from adapter fixtures."""
    record = {"schema_version": "1.0", "evidence_type": "real_tool_run", "validation_tier": "real_tool_run_passed" if row.get("status") == "pass" else "real_tool_run_failed",
              "tool_id": tool, "tool_version": row.get("version") or "unreported", "observed_at": datetime.now(timezone.utc).isoformat(),
              "status": row.get("status"), "problems": row.get("problems") or "", "tool_exit": row.get("tool_exit"),
              "adapter_exit": row.get("adapter_exit"), "duration_seconds": row.get("seconds"),
              "validation_checks": ["real process exit", "adapter output presence", "output naming and bins structure", "fixture recovery guard"],
              "fixture": {"assembly_path": str(Path(assembly).name), "assembly_sha256": file_sha256(assembly),
                          "reads_sha256": [file_sha256(p) for p in reads] if reads else [],
                          "graph_sha256": file_sha256(graph) if graph else None, "truth_plasmid_sha256": file_sha256(truth) if truth else None},
              "database": {"declared": row.get("database") or "unknown",
                           "platon": inventory_identity(os.environ["PLATON_DB"]) if tool == "platon" and os.environ.get("PLATON_DB") else None,
                           "mob_suite": inventory_identity(Path(os.environ["PLASBENCH_DB_DIR"]) / "mob_suite") if tool in ("mob_recon", "gplas2_mob") and os.environ.get("PLASBENCH_DB_DIR") else None,
                           "genomad": inventory_identity(Path(os.environ["GENOMAD_DB"]) / "genomad_db") if tool == "genomad" and os.environ.get("GENOMAD_DB") else None,
                           "source_archive_evidence": database_archive_evidence(tool)},
              "runtime": {"python": sys.version.split()[0], "platform": sys.platform,
                          "container_image": os.environ.get("CONTAINER_IMAGE") or None,
                          "container_digest": os.environ.get("CONTAINER_IMAGE_DIGEST") or None}}
    if environment_lock and Path(environment_lock).is_file():
        record["runtime"]["explicit_environment_lock_sha256"] = file_sha256(environment_lock)
    try:
        revision = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
        if revision.returncode == 0:
            record["plasbench_revision"] = revision.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    if "plasbench_revision" not in record and re.fullmatch(r"[0-9a-f]{40}", os.environ.get("PLASBENCH_REVISION", "")):
        # git cannot read a worktree whose .git file points at a Windows path (a checkout seen from WSL): the caller says which commit it is
        record["plasbench_revision"] = os.environ["PLASBENCH_REVISION"]
        record["plasbench_revision_source"] = "PLASBENCH_REVISION, given by the caller"
    outputs = {}
    for candidate in Path(workdir).glob("pred_*"):
        if candidate.is_file():
            outputs[candidate.name] = {"sha256": file_sha256(candidate), "bytes": candidate.stat().st_size}
    record["adapter_outputs"] = outputs
    def number(text):
        try:
            return float(text)
        except (TypeError, ValueError):
            return None
    record["measured"] = {"plasmid_share": number(row.get("plasmid_share")), "expected_min_share": number(row.get("expected_min_share")),
                          "plasmid_recovered": number(row.get("plasmid_recovered")), "expected_min_recovered": number(row.get("expected_min_recovered")),
                          "standard": expected_standard(tool)}
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def judge(problems, tool_exit, adapter_exit, share, floor, recovered=None, min_recovered=0.0):
    """('pass'|'fail', reasons) from the run: structural problems and exit codes fail; a share under the floor fails; a tool that calls NOTHING as plasmid on an input that is a plasmid fails even where the floor is 0 (a floor of 0 means the value is not yet set, not that zero is acceptable)."""
    reasons = list(problems)
    if tool_exit != 0:
        reasons.append(f"the tool exited {tool_exit}")
    if adapter_exit != 0:
        reasons.append(f"the adapter exited {adapter_exit}")
    if share is not None and share <= 0.0:
        reasons.append("the tool called nothing as plasmid on an input that is a plasmid")
    elif share is not None and share + 1e-12 < floor:
        reasons.append(f"plasmid share {share:.3f} is under the expected {floor:.3f}")
    if recovered is not None and recovered <= 0.0 and (share is None or share > 0.0):
        reasons.append("none of the input plasmid's sequence is in what the tool called plasmid")
    elif recovered is not None and recovered + 1e-12 < min_recovered:
        reasons.append(f"only {recovered:.3f} of the plasmid was recovered; expected at least {min_recovered:.3f}")
    return ("fail" if reasons else "pass"), reasons


def installed_version(tool, command=None):
    """The installed version of a tool that has no usable --version, from how PlasBench installed it, or None. A tool installed from a pinned source commit has
    `plasbench-install.json` (ref and commit) in its own environment; PlasmidHunter is a pip package in its own environment. `command` is the program in the main environment."""
    try:
        program = shutil.which(command or tool)
        if not program:
            return None
        envs = Path(program).resolve().parent.parent.parent    # <envs>/<main environment>/bin/<program>, resolved through any wrapper link
        for prefix in (envs / f"plasbench-{tool}", envs / tool):
            record = prefix / "plasbench-install.json"
            if record.is_file():
                data = json.loads(record.read_text(encoding="utf-8"))
                return f"{tool} {data.get('ref', 'unknown')} (commit {str(data.get('commit', ''))[:12]})"
        if tool == "plasmidhunter":
            done = subprocess.run([str(envs / "plasbench-plasmidhunter" / "bin" / "python"), "-m", "pip", "show", "plasmidhunter"], capture_output=True, text=True, timeout=60)
            for line in done.stdout.splitlines():
                if line.startswith("Version:"):
                    return "plasmidhunter " + line.split(":", 1)[1].strip()
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return None


def version_of(command):
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=120)
        return ((done.stdout or done.stderr).strip().splitlines() or ["unknown"])[0][:120]
    except (OSError, subprocess.TimeoutExpired):
        return "unavailable"


def run_tool(tool, assembly, workdir, reads=None, threads=2, graph=None, classifier=None):
    """(command, version command, adapter script, output folder, predicted fasta, bins path) for `tool`; the commands are those of scripts/04_run_tools.sh.
    `command` is one argv, or for a tool of several steps (gplas2_mob) a list of (argv, working folder or None) run in order, stopping at the first failure."""
    out = Path(workdir) / tool
    pred = Path(workdir) / f"pred_{tool}.plasmid.fasta"
    if tool == "mob_recon":
        return (["mob_recon", "--infile", str(assembly), "--outdir", str(out), "--num_threads", str(threads), "--force"], ["mob_recon", "--version"],
                "adapt_mob_recon.sh", out, pred, Path(str(pred).replace(".plasmid.fasta", ".bins.tsv")))
    if tool == "platon":
        # --meta: the fixture is a ~4 kb plasmid, too short for Platon's single-genome gene-finder training (it fails with "ORF prediction failed!").
        # Real assemblies are megabases and run without it in scripts/04_run_tools.sh.
        return (["platon", "--db", os.environ.get("PLATON_DB", ""), "--threads", str(threads), "--output", str(out), "--prefix", "fixture", "--meta", str(assembly)],
                ["platon", "--version"], "adapt_platon.sh", out, pred, Path(str(pred).replace(".plasmid.fasta", ".bins.tsv")))
    if tool == "plasmidspades":
        if not reads:
            raise SystemExit("ERROR: plasmidspades needs --reads-1 and --reads-2")
        return (["plasmidspades.py", "-1", reads[0], "-2", reads[1], "-o", str(out), "--threads", str(threads), "--memory", "4"], ["plasmidspades.py", "--version"],
                "adapt_plasmidspades.sh", out, pred, Path(str(pred).replace(".plasmid.fasta", ".bins.tsv")))
    if tool == "genomad":
        # splits: scripts/04_run_tools.sh picks it from the free memory; this fixes it so the record says what ran
        splits = os.environ.get("GENOMAD_SPLITS", "4")
        return (["genomad", "end-to-end", "--threads", str(threads), "--splits", splits, str(assembly), str(out),
                 str(Path(os.environ.get("GENOMAD_DB", "")) / "genomad_db")], ["genomad", "--version"],
                "adapt_genomad.sh", out, pred, Path(str(pred).replace(".plasmid.fasta", ".bins.tsv")))
    if tool == "gplas2_mob":
        if not graph:
            raise SystemExit("ERROR: gplas2_mob needs --graph (a SPAdes assembly graph)")
        work = Path(workdir)
        nodes, gplas_graph, mob_nodes = work / "graph_nodes.fasta", work / "gplas_graph.gfa", work / "mob_recon_on_graph_nodes"
        classifier, provenance = work / f"{GPLAS_SAMPLE}.mob_classifier.tsv", work / f"{GPLAS_SAMPLE}.mob_classifier.provenance.json"
        python = sys.executable or "python3"
        steps = [([python, str(ROOT / "python" / "gfa_nodes_to_fasta.py"), "--graph", str(graph), "--gplas-graph", str(gplas_graph), "--min-length", GPLAS_MIN_CONTIG,
                   "--out", str(nodes)], None),
                 (["gplas", "-i", str(gplas_graph), "-c", "extract", "-n", GPLAS_SAMPLE], work),
                 (["mob_recon", "--infile", str(nodes), "--outdir", str(mob_nodes), "--num_threads", str(threads), "--force"], None),
                 ([python, str(ROOT / "python" / "mob_to_gplas_classifier.py"), "--graph", str(graph), "--mob-output", str(mob_nodes),
                   "--gplas-nodes", str(work / "gplas_input" / f"{GPLAS_SAMPLE}_contigs.fasta"), "--out", str(classifier), "--provenance", str(provenance),
                   "--min-contig-length", GPLAS_MIN_CONTIG], None),
                 (["gplas", "-i", str(gplas_graph), "-c", "predict", "-P", str(classifier), "-n", GPLAS_SAMPLE], work)]
        return (steps, ["gplas", "--version"], "adapt_gplas.sh", work / "results", pred, Path(str(pred).replace(".plasmid.fasta", ".bins.tsv")))
    work = Path(workdir)
    bins = Path(str(pred).replace(".plasmid.fasta", ".bins.tsv"))
    if tool == "rfplasmid":
        # a directory of *.fasta as input, and an output folder that must not exist yet (scripts/04_run_tools.sh)
        import rfplasmid_species
        stage = work / "rfplasmid_input"
        stage.mkdir(parents=True, exist_ok=True)
        shutil.copy(assembly, stage / f"{SAMPLE_NAME}.fasta")
        model = rfplasmid_species.choose(FIXTURE_ORGANISM, "skip")
        return (["rfplasmid", "--species", model, "--input", str(stage), "--out", str(out), "--threads", str(threads), "--jelly"], ["rfplasmid", "--version"],
                "adapt_rfplasmid.sh", out, pred, bins)
    if tool == "plasme":
        # PLASMe.py has no database option: it reads "DB" in its WORKING folder, so it runs in `out` with DB linked to PLASME_DB (as run_plasme() in scripts/04_run_tools.sh)
        out.mkdir(parents=True, exist_ok=True)
        db = os.environ.get("PLASME_DB", "")
        steps = [(["bash", "-c", f'ln -sfn "{db}" "{out}/DB"'], None),
                 (["PLASMe.py", str(Path(assembly).resolve()), str(out / "plasme_output.fasta"), "-p", "0.5", "-t", str(threads)], out)]
        return steps, ["PLASMe.py", "--help"], "adapt_plasme.sh", out, pred, bins
    if tool == "plasmidhunter":
        return (["plasmidhunter", "-i", str(assembly), "-o", str(out), "-c", str(threads)], ["plasmidhunter", "--version"], "adapt_plasmidhunter.sh", out, pred, bins)
    if tool == "plascope":
        db = os.environ.get("PLASCOPE_ECOLI_DB", "")
        return (["plaScope.sh", "--fasta", str(assembly), "-o", str(out), "--sample", SAMPLE_NAME, "--db_dir", str(Path(db).parent), "--db_name", Path(db).name, "-t", str(threads)],
                ["plaScope.sh", "--version"], "adapt_plascope.sh", out / f"{SAMPLE_NAME}_PlaScope", pred, bins)
    if tool == "plasmidec":
        stage = work / "plasmidec_in"
        stage.mkdir(parents=True, exist_ok=True)
        shutil.copy(assembly, stage / f"{SAMPLE_NAME}.fasta")
        return (["plasmidEC.sh", "-i", str(stage / f"{SAMPLE_NAME}.fasta"), "-o", str(out), "-s", FIXTURE_ORGANISM, "-l", "1000", "-f"], ["plasmidEC.sh", "-h"],
                "adapt_plasmidec.sh", out, pred, bins)
    if tool == "plasgraph2":
        if not graph:
            raise SystemExit("ERROR: plasgraph2 needs --graph (an assembly graph)")
        out.mkdir(parents=True, exist_ok=True)
        gz, csv_out = out / "assembly_graph.gfa.gz", out / f"{SAMPLE_NAME}_output.csv"
        steps = [(["bash", "-c", f'gzip -c "{graph}" > "{gz}"'], None),
                 (["plASgraph2_classify.py", "gfa", str(gz), os.environ.get("PLASGRAPH2_MODEL_DIR", ""), str(csv_out)], None)]
        return steps, ["plASgraph2_classify.py", "--help"], ("adapt_plasgraph2.sh", str(csv_out), str(graph)), out, pred, bins
    if tool == "gplas2_external":
        if not graph or not classifier:
            raise SystemExit("ERROR: gplas2_external needs --graph and --classifier (the table of another classifier)")
        out.mkdir(parents=True, exist_ok=True)
        # as run_gplas2_external() in scripts/04_run_tools.sh: gplas reads a copy of the graph without the DP tags SPAdes 4 writes (on the raw graph it stops with "Error in contig names")
        gplas_graph = out / "gplas_graph.gfa"
        python = sys.executable or "python3"
        steps = [([python, str(ROOT / "python" / "validate_gplas_classifier.py"), "--graph", str(graph), "--classifier", str(classifier), "--min-contig-length", GPLAS_MIN_CONTIG], None),
                 ([python, str(ROOT / "python" / "gfa_nodes_to_fasta.py"), "--graph", str(graph), "--gplas-graph", str(gplas_graph), "--min-length", GPLAS_MIN_CONTIG,
                   "--out", str(out / "graph_nodes.fasta")], None),
                 (["gplas", "-i", str(gplas_graph), "-c", "predict", "-P", str(classifier), "-n", SAMPLE_NAME], out)]
        return steps, ["gplas", "--version"], "adapt_gplas.sh", out / "results", pred, bins
    raise SystemExit(f"ERROR: no real-run recipe for {tool}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tool", required=True, choices=("mob_recon", "platon", "plasmidspades", "genomad", "gplas2_mob", "rfplasmid", "plasmidhunter", "plascope", "plasmidec", "plasgraph2", "gplas2_external", "plasme"))
    parser.add_argument("--assembly", required=True, help="the input assembly FASTA (the known plasmid)")
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--summary", required=True)
    parser.add_argument("--graph", help="gplas2_mob: the SPAdes assembly graph (GFA) of the assembly")
    parser.add_argument("--classifier", help="gplas2_external: the classifier table of another tool, in gplas's format")
    parser.add_argument("--truth", help="gplas2_mob: the plasmid the isolate is known to carry; share and recovery are measured against it, not against the whole assembly")
    parser.add_argument("--reads-1")
    parser.add_argument("--reads-2")
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--record", help="Optional machine-readable real-run evidence JSON output.")
    parser.add_argument("--environment-lock", help="Optional explicit conda package list to hash into the record.")
    args = parser.parse_args()
    # absolute paths: a step that runs in its own folder (gplas) must not read them relative to that folder
    for name in ("assembly", "workdir", "graph", "truth", "classifier", "reads_1", "reads_2"):
        if getattr(args, name):
            setattr(args, name, str(Path(getattr(args, name)).resolve()))
    workdir = Path(args.workdir)
    shutil.rmtree(workdir, ignore_errors=True)
    workdir.mkdir(parents=True)
    reads = (args.reads_1, args.reads_2) if args.reads_1 and args.reads_2 else None
    problem = database_problem(args.tool)
    database_label = ("MOB-suite database (checksum-gated download)" if args.tool == "mob_recon" else
                      "MOB-suite database, used by MOB-recon on the graph segments (the tool's own, as in stage 4)" if args.tool == "gplas2_mob" else
                      os.environ.get(NEEDS_DATABASE[args.tool], "") if args.tool in NEEDS_DATABASE else "none required")
    row = {"tool": args.tool, "version": "", "database": database_label,
           "tool_exit": "", "adapter_exit": "", "seconds": "", "plasmid_share": "", "expected_min_share": "", "problems": "", "status": ""}
    if problem:
        row.update(problems=problem, status="fail")
    else:
        command, version, adapter, out, pred, bins = run_tool(args.tool, args.assembly, workdir, reads, graph=args.graph, classifier=args.classifier)
        row["version"] = (installed_version(args.tool, version[0]) if args.tool in ("plasmidhunter", "plasmidec", "plasgraph2", "plasme") else None) or version_of(version)
        started = time.time()
        log = workdir / f"{args.tool}.log"
        with open(log, "w", encoding="utf-8") as handle:
            steps = command if command and isinstance(command[0], tuple) else [(command, None)]
            tool_exit = 0
            for argv, cwd in steps:
                handle.write("$ " + " ".join(argv) + "\n")
                handle.flush()
                try:
                    tool_exit = subprocess.run(argv, stdout=handle, stderr=subprocess.STDOUT, timeout=args.timeout, cwd=cwd).returncode
                except subprocess.TimeoutExpired:
                    tool_exit = 124       # the exit code of timeout(1): a summary row is still written, with the reason
                if tool_exit != 0:
                    break
        adapter_script, adapter_input, adapter_base = adapter if isinstance(adapter, tuple) else (adapter, str(out), str(args.assembly))
        adapter_exit = subprocess.run(["bash", str(ROOT / "adapters" / adapter_script), adapter_input, adapter_base, str(pred)], capture_output=True, text=True).returncode if tool_exit == 0 else -1
        row.update(tool_exit=tool_exit, adapter_exit=adapter_exit, seconds=f"{time.time() - started:.0f}")
        input_ids = [name for name, _length in fasta_records(args.assembly)]
        problems = validate_output(args.tool, pred, bins, input_ids) if tool_exit == 0 and adapter_exit == 0 else []
        measured_against = args.truth or args.assembly   # a whole-isolate input needs its known plasmid, else share and recovery measure the chromosome
        share, floor = plasmid_share(pred, measured_against), expected_floor(args.tool)
        recovered, min_recovered = plasmid_recovered(pred, measured_against), expected_recovered(args.tool)
        status, reasons = judge(problems, tool_exit, adapter_exit, share, floor, recovered, min_recovered)
        if tool_exit != 0:
            reasons.append("log tail: " + " | ".join(log.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-3:]))
        row.update(plasmid_share="" if share is None else f"{share:.4f}", expected_min_share=f"{floor:.4f}", problems="; ".join(reasons), status=status,
                   plasmid_recovered="" if recovered is None else f"{recovered:.4f}", expected_min_recovered=f"{min_recovered:.4f}")
    with open(args.summary, "a+", newline="", encoding="utf-8") as handle:
        handle.seek(0)
        fresh = not handle.read(1)
        writer = csv.DictWriter(handle, fieldnames=SUMMARY_FIELDS, delimiter="\t", lineterminator="\n")
        if fresh:
            writer.writeheader()
        writer.writerow(row)
    if args.record:
        write_real_record(args.record, args.tool, row, args.assembly, reads, workdir, args.environment_lock, graph=args.graph, truth=args.truth)
    print(f"[{args.tool}] {row['status']}: {row['problems'] or 'no problems'} (plasmid share {row['plasmid_share'] or 'n/a'}, recovered {row['plasmid_recovered'] or 'n/a'})")
    sys.exit(0 if row["status"] == "pass" else 1)


if __name__ == "__main__":
    main()
