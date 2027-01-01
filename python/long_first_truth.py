#!/usr/bin/env python3
"""
long_first_truth.py -- the long-read-first route of build_hybrid_truth.py (`--route flye-polish`).

  Flye (platform-aware) -> Medaka (ONT only, the model must be named) -> Polypolish (filter, then polish) -> pypolca (careful)

The aim is a reference whose STRUCTURE comes from the long reads (repeats spanned, plasmids closed) and whose bases are corrected by the short reads. Because the
short reads that polish it are normally the benchmark's own reads, the result is "partially independent": structure independent, bases not. The provenance says so
(`short_read_polished`, `polishers`), and truth_provenance.py reads that.

Rules, none of them a guess:
  * the platform is required (`ont` or `hifi`). ONT gets `--nano-hq` and Medaka; HiFi gets `--pacbio-hifi` and no Medaka (an ONT polisher on HiFi reads would
    make the assembly worse). A Medaka model is required for ONT and is never defaulted: a wrong model quietly degrades the assembly.
  * Flye's `--plasmids` is passed only if the installed Flye still lists it in `--help` (it is a no-op or removed in recent releases).
  * Polypolish must be 0.6 or later (`polypolish filter` / `polypolish polish`); the older insert-size filter script is not supported and the route stops.
  * short-read polishing is optional (no R1/R2 = long-read-only truth); pypolca is run with `--careful` after Polypolish, never POLCA stacked on it.
  * circularity comes from Flye's assembly_info.txt, never from gene content; acceptance is the same strict rule as the Unicycler route (build_hybrid_truth.classify_contigs).
  * polishing must keep the contig set: a polisher that drops or renames a contig rejects the sample.
Every tool, version and command is written to the provenance. Standard library only.
"""

import re
import shutil
import subprocess
from pathlib import Path

from plasbench_common import sha256_file

PLATFORMS = ("ont", "hifi")
MIN_POLYPOLISH = (0, 6)


class RouteError(Exception):
    """A step failed or the result cannot be trusted; the sample is rejected with this reason."""


def parse_flye_info(text):
    """{contig: {"length": int, "circular": bool}} from Flye's assembly_info.txt (tab separated; `#seq_name length cov. circ. ...`)."""
    info = {}
    header = None
    for line in text.splitlines():
        if not line.strip():
            continue
        fields = line.rstrip("\n").split("\t")
        if line.startswith("#"):
            header = [f.strip().lstrip("#").strip() for f in fields]
            continue
        if header is None:
            raise RouteError("assembly_info.txt has no header line")
        row = dict(zip(header, fields))
        try:
            info[row["seq_name"]] = {"length": int(row["length"]), "circular": row["circ."].strip().upper() in ("Y", "YES", "TRUE")}
        except (KeyError, ValueError) as exc:
            raise RouteError(f"cannot read a Flye assembly_info.txt row ({exc}): {line[:80]}")
    return info


def records_with_topology(records, info):
    """read_fasta_records output with ` circular=true` added to the header of every contig Flye closed, so classify_contigs can use it. A contig Flye does not list is an error."""
    out = []
    for header, seq_id, length in records:
        if seq_id not in info:
            raise RouteError(f"contig {seq_id} is in assembly.fasta but not in assembly_info.txt")
        out.append((header + (" circular=true" if info[seq_id]["circular"] else ""), seq_id, length))
    return out


def version_tuple(text):
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return tuple(int(x) for x in match.groups("0")) if match else None


def polypolish_is_modern(version_text):
    v = version_tuple(version_text)
    return v is not None and v[:2] >= MIN_POLYPOLISH


def flye_command(flye, platform, reads, out_dir, threads, with_plasmids):
    if platform not in PLATFORMS:
        raise RouteError(f"--platform must be one of {PLATFORMS}")
    command = [flye, "--nano-hq" if platform == "ont" else "--pacbio-hifi", str(reads), "-o", str(out_dir), "-t", str(threads)]
    if with_plasmids:
        command.append("--plasmids")
    return command


def medaka_command(medaka, reads, assembly, out_dir, threads, model):
    if not model:
        raise RouteError("Medaka needs --medaka-model (the basecaller and flow-cell model); it is never defaulted because a wrong model degrades the assembly")
    return [medaka, "-i", str(reads), "-d", str(assembly), "-o", str(out_dir), "-t", str(threads), "-m", model]


def _run(command, step, steps, timeout, stdout_path=None):
    """Run one step, record it, and raise RouteError with the tail of stderr when it fails."""
    handle = open(stdout_path, "w") if stdout_path else None
    try:
        result = subprocess.run(command, stdout=handle if handle else subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=timeout)
    finally:
        if handle:
            handle.close()
    steps.append({"step": step, "command": [str(c) for c in command], "exit_code": result.returncode})
    if result.returncode != 0:
        raise RouteError(f"{step} failed (exit {result.returncode}): {(result.stderr or '')[-1500:]}")
    return result


def _version(tool_path, args=("--version",)):
    try:
        result = subprocess.run([tool_path, *args], capture_output=True, text=True, timeout=60)
        return ((result.stdout or "") + (result.stderr or "")).strip().splitlines()[0] if (result.stdout or result.stderr) else "unknown"
    except Exception as exc:  # a tool that cannot report a version is recorded as unknown, not hidden
        return f"unknown ({exc})"


def _need(name):
    path = shutil.which(name)
    if not path:
        raise RouteError(f"{name} is not installed (or not on PATH)")
    return path




def run_route(work, long_reads, r1, r2, platform, medaka_model, threads, timeout, read_fasta_records):
    """Run the route in `work` (a Path). Returns (final_fasta, records_with_topology, provenance_fragment). Raises RouteError."""
    work = Path(work)
    steps, tools = [], {}
    polish_short = bool(r1 and r2)
    if bool(r1) != bool(r2):
        raise RouteError("give both --r1 and --r2 for short-read polishing, or neither")

    # Refuse before the hours-long assembly, not after it: a missing Medaka model or a missing Medaka binary would otherwise surface only at the polish step.
    if platform == "ont":
        if not medaka_model:
            raise RouteError("Medaka needs --medaka-model (the basecaller and flow-cell model); it is never defaulted because a wrong model degrades the assembly")
        _need("medaka_consensus")

    flye = _need("flye")
    tools["flye"] = _version(flye)
    help_text = subprocess.run([flye, "--help"], capture_output=True, text=True, timeout=60)
    with_plasmids = "--plasmids" in ((help_text.stdout or "") + (help_text.stderr or ""))
    flye_dir = work / "flye"
    _run(flye_command(flye, platform, long_reads, flye_dir, threads, with_plasmids), "flye", steps, timeout)
    assembly = flye_dir / "assembly.fasta"
    info_path = flye_dir / "assembly_info.txt"
    if not assembly.is_file() or not info_path.is_file():
        raise RouteError("flye reported success but wrote no assembly.fasta / assembly_info.txt")
    info = parse_flye_info(info_path.read_text())
    flye_records = read_fasta_records(assembly)
    if not flye_records:
        raise RouteError("flye's assembly.fasta has no records")
    topology = records_with_topology(flye_records, info)
    expected_ids = [r[1] for r in flye_records]
    current = assembly
    polishers = []

    if platform == "ont":
        medaka = _need("medaka_consensus")
        tools["medaka"] = _version(shutil.which("medaka") or medaka)
        out = work / "medaka"
        _run(medaka_command(medaka, long_reads, current, out, threads, medaka_model), "medaka", steps, timeout)
        current = out / "consensus.fasta"
        if not current.is_file():
            raise RouteError("medaka reported success but wrote no consensus.fasta")
        polishers.append("medaka")

    if polish_short:
        bwa, polypolish, pypolca = _need("bwa"), _need("polypolish"), _need("pypolca")
        tools["polypolish"], tools["pypolca"], tools["bwa"] = _version(polypolish), _version(pypolca), _version(bwa, ())
        if not polypolish_is_modern(tools["polypolish"]):
            raise RouteError(f"polypolish {tools['polypolish']!r} is older than {'.'.join(map(str, MIN_POLYPOLISH))}: this route needs `polypolish filter` and `polypolish polish`")
        _run([bwa, "index", str(current)], "bwa index", steps, timeout)
        sam1, sam2 = work / "aln_1.sam", work / "aln_2.sam"
        _run([bwa, "mem", "-a", "-t", str(threads), str(current), str(r1)], "bwa mem R1", steps, timeout, stdout_path=sam1)
        _run([bwa, "mem", "-a", "-t", str(threads), str(current), str(r2)], "bwa mem R2", steps, timeout, stdout_path=sam2)
        f1, f2 = work / "filtered_1.sam", work / "filtered_2.sam"
        _run([polypolish, "filter", "--in1", str(sam1), "--in2", str(sam2), "--out1", str(f1), "--out2", str(f2)], "polypolish filter", steps, timeout)
        polished = work / "polypolish.fasta"
        _run([polypolish, "polish", str(current), str(f1), str(f2)], "polypolish polish", steps, timeout, stdout_path=polished)
        polishers.append("polypolish")
        out = work / "pypolca"
        _run([pypolca, "run", "-a", str(polished), "-1", str(r1), "-2", str(r2), "-t", str(threads), "-o", str(out), "--careful"], "pypolca", steps, timeout)
        current = out / "pypolca_corrected.fasta"
        if not current.is_file():
            raise RouteError("pypolca reported success but wrote no pypolca_corrected.fasta")
        polishers.append("pypolca")
        for big in (sam1, sam2, f1, f2):
            big.unlink(missing_ok=True)

    final_records = read_fasta_records(current)
    # pypolca writes its records in a different order (seen on the real isolate: contig_2 moved last). The order carries no
    # meaning, because everything downstream goes by contig id, so a reorder is accepted; a renamed, dropped or added contig is not.
    if sorted(r[1] for r in final_records) != sorted(expected_ids):
        raise RouteError("polishing changed the set of contigs (expected "
                         f"{sorted(expected_ids)[:5]}, got {sorted(r[1] for r in final_records)[:5]}): not accepted")
    final_topology = [(h + (" circular=true" if info[i]["circular"] else ""), i, n) for (h, i, n) in final_records]
    fragment = {"route": "flye-polish", "platform": platform, "assembler": "flye", "assembler_version": tools["flye"],
                "flye_plasmids_flag": with_plasmids, "medaka_model": medaka_model if platform == "ont" else "",
                "medaka_model_source": "declared by the user with --medaka-model; not verified against the run's metadata" if platform == "ont" else "",
                "polishers": polishers, "short_read_polished": polish_short, "tool_versions": tools, "steps": steps,
                "flye_contigs": [{"sequence_id": i, "length": info[i]["length"], "circular": info[i]["circular"]} for i in expected_ids],
                "unpolished_assembly_sha256": sha256_file(assembly)}
    return current, final_topology, fragment
