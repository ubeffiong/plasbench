#!/usr/bin/env python3
"""Take a submission in, and score it.

  ingest    verifies a bundle (a folder's submission.json, or a .zip) and stores a read-only copy in an intake archive, filed by its content digest,
            with an index. The same content twice is reported, not stored twice; a reused submission ID with different content is refused.
  prepare   lays an accepted bundle out as a results folder so that stage 5 (scripts/05_score.sh) can score its predictions against the reference truth
            on this computer. `plasbench submission score` runs prepare, stage 5 and summarise.
  summarise reads what stage 5 wrote into score_summary.json.

Scores computed here describe the submitted files against local truth. They do not show that the named tool produced them, and nothing is ranked.
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import stat
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_submission as contract  # noqa: E402
import strict_json  # noqa: E402
import submission_states as states  # noqa: E402
from benchmark_panels import ROOT, read_tsv  # noqa: E402
from submission_bundle import BundleError, accepted, panel_release, registry  # noqa: E402
sys.path.insert(1, str(Path(__file__).resolve().parents[1]))
from plasbench.batching import BatchBusy, _FileLock  # noqa: E402


def predicted_fasta(outputs, output_unit):
    """The output that holds the predicted plasmid sequences: the FASTA whose role is the tool's output unit or names plasmid
    sequences; failing that, the only FASTA that is not contigs or chromosome. None when there is none or the choice would be a guess."""
    fastas = [o for o in outputs if o["path"].lower().endswith((".fasta", ".fa", ".fna")) and o["role"] != "assembly_contigs"]
    for wanted in (output_unit, "plasmid_records", "plasmid_fasta", "predicted_plasmids"):
        for output in fastas:
            if output["role"] == wanted:
                return output
    others = [o for o in fastas if not any(word in o["role"].lower() for word in ("chromosom", "assembly", "contigs"))]
    return others[0] if len(others) == 1 else None


def derived_fasta(bundle, outputs, destination):
    """Predicted plasmid FASTA from a contig-label table and the submitter's contigs (role assembly_contigs); None when either is absent."""
    table = next((o for o in outputs if o["role"] == "contig_labels" and o["path"].lower().endswith(".tsv")), None)
    contigs = next((o for o in outputs if o["role"] == "assembly_contigs" and o["path"].lower().endswith((".fasta", ".fa", ".fna"))), None)
    if not table or not contigs:
        return None
    rows, _columns = read_tsv(bundle / table["path"])
    called = {r["sequence_id"] for r in rows if str(r.get("label", "")).strip().lower() == "plasmid"}
    records, keep = [], False
    for line in (bundle / contigs["path"]).read_text(encoding="utf-8-sig").splitlines():
        if line.startswith(">"):
            keep = bool(line[1:].split()) and line[1:].split()[0] in called
        if keep:
            records.append(line)
    found = {line[1:].split()[0] for line in records if line.startswith(">")}
    if called - found:
        raise BundleError(f"{table['path']} calls contigs plasmid that {contigs['path']} does not hold: {', '.join(sorted(called - found)[:5])}")
    destination.write_bytes(("".join(line + "\n" for line in records)).encode("utf-8"))
    return destination

MAX_ZIP_BYTES = 1024 * 1024 * 1024
MAX_ZIP_FILES = 20000
INDEX_COLUMNS = ("digest", "submission_id", "panel_id", "panel_release", "tool_id", "tool_version", "ingested_at", "folder")
SUMMARY = "score_summary.json"
# Contig-level metrics compare a prediction with this computer's assembly; a submitter's contigs are another assembly, so they are not computed.
SCORE_SETTINGS = {"RUN_CONTIG_CLASSIFICATION": "0", "RUN_CONTIG_CROSSCHECK": "0", "RUN_BIN_AGREEMENT": "0", "RUN_PROTEIN_ANNOTATION": "0",
                  "RUN_QUAST_DIAGNOSTICS": "0", "RUN_COPY_NUMBER": "0", "KEEP_REPORT_INPUTS": "0"}


# ------------------------------------------------------------------------------------------------------------------------------------ ingest
def extract_zip(archive, destination):
    """Extract a submission archive, refusing anything that could write outside `destination` or exhaust the disk."""
    try:
        with zipfile.ZipFile(archive) as handle:
            members = [m for m in handle.infolist() if not m.is_dir()]
            names = [m.filename for m in members]
            if len(members) > MAX_ZIP_FILES or sum(m.file_size for m in members) > MAX_ZIP_BYTES:
                raise BundleError(f"{archive}: more than {MAX_ZIP_FILES} files or {MAX_ZIP_BYTES // (1024 * 1024)} MiB unpacked")
            if len({n.lower() for n in names}) != len(names):
                raise BundleError(f"{archive}: holds the same file name twice")
            for member in members:
                path = PurePosixPath(member.filename)
                if path.is_absolute() or ".." in path.parts or "\\" in member.filename or ":" in member.filename or "\x00" in member.filename:
                    raise BundleError(f"{archive}: unsafe file name {member.filename!r}")
                if stat.S_ISLNK(member.external_attr >> 16):
                    raise BundleError(f"{archive}: holds a symbolic link ({member.filename})")
            for member in members:
                target = Path(destination, *PurePosixPath(member.filename).parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with handle.open(member) as source, open(target, "xb") as out:
                    shutil.copyfileobj(source, out)
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError) as exc:
        raise BundleError(f"cannot unpack {archive}: {exc}")


def content_digest(bundle, files):
    lines = "".join(f"{contract.sha256(bundle / name)}  {name}\n" for name in sorted(files))
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def read_index(archive):
    path = Path(archive) / "index.tsv"
    if not path.is_file():
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def uses_database(tool):
    rows, _columns = read_tsv(ROOT / "config" / "tool_database_releases.tsv")
    return any(r["tool"] == tool and r["uses_reference_database"] == "yes" for r in rows)


def normalise(folder, payload):
    """normalized.tsv: one row per sample, derived from the archived files (which stay as submitted); each row names its source file's hash."""
    folder = Path(folder)
    unit = payload["tool"]["output_unit"]
    lines = ["sample_id\tstatus\treason\tmain_output\tmain_output_sha256\trecords\tbases"]
    for result in payload["results"]:
        main = next((o for o in result.get("outputs", []) if o.get("role") == unit), None)
        records = bases = ""
        if main:
            path = folder / main["path"]
            if path.suffix.lower() in (".fasta", ".fa", ".fna"):
                records = bases = 0
                for line in path.read_text(encoding="utf-8-sig").splitlines():
                    if line.startswith(">"):
                        records += 1
                    else:
                        bases += len(line.strip())
            elif path.suffix.lower() == ".tsv":
                records = max(0, len([x for x in path.read_text(encoding="utf-8-sig").splitlines() if x.strip()]) - 1)
        cells = (result["sample_id"], result["status"], " ".join(str(result.get("reason", "")).split()), main["path"] if main else "",
                 main["sha256"] if main else "", records, bases)
        lines.append("\t".join(str(c) for c in cells))
    return "\n".join(lines) + "\n"


def record_rejection(archive, source, reason):
    """An auditable record of a refused intake: what arrived and why it was refused, never its content."""
    digest = contract.sha256(source)
    folder = Path(archive) / "rejected" / digest
    if not folder.exists():
        folder.mkdir(parents=True)
        (folder / "record.json").write_bytes((json.dumps({"source_name": Path(source).name, "source_sha256": digest, "reason": reason[:4000]}, indent=2) + "\n").encode("utf-8"))
        states.change(folder, "rejected", "intake", reason[:500] or "refused")
    return folder


def listing(archive):
    rows = []
    for row in read_index(archive):
        folder = Path(archive) / row["folder"]
        try:
            entries = states.history(folder)
            state, at = (entries[-1]["to"], entries[-1]["at"]) if entries else ("unknown", "")
        except states.StateError:
            state, at = "history_damaged", ""
        rows.append(dict(row, state=state, state_at=at))
    return rows


def find(archive, submission_id):
    for row in read_index(archive):
        if row["submission_id"] == submission_id:
            return Path(archive) / row["folder"]
    raise BundleError(f"{submission_id} is not in the archive {archive}")


def set_state(archive, submission_id, to, actor, reason):
    folder = find(archive, submission_id)
    if to == "published":
        payload = strict_json.loads((folder / "submission.json").read_text(encoding="utf-8"))
        missing = states.missing_provenance(payload, uses_database(payload["tool"]["tool_id"]))
        if missing:
            raise BundleError("it cannot be published: missing " + ", ".join(missing))
    return states.change(folder, to, actor, reason)


def export(archive, submission_id, out):
    """A zip of an archived submission with its history, so the state survives a move to another archive."""
    folder, out = find(archive, submission_id), Path(out).resolve()
    if out.exists():
        raise BundleError(f"{out} already exists")
    states.history(folder)          # never export a damaged history
    files = json.loads((folder / "intake.json").read_text(encoding="utf-8"))["files"]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as handle:
        for name in sorted(files) + [states.HISTORY]:
            handle.write(folder / name, name)
    return out


def ingest(source, panel_path, archive, trust_history=False, actor="intake"):
    """{"state": "ingested" | "already ingested", "folder", "digest", "submission_id"}.

    `trust_history` restores the states of an export of your own archive; a sender's history is otherwise ignored."""
    source, archive = Path(source).resolve(), Path(archive).resolve()
    if not source.is_file():
        raise BundleError(f"there is no submission at {source}")
    archive.mkdir(parents=True, exist_ok=True)
    lock = archive / ".lock"
    busy = f"another intake is using {archive} (remove {lock} only if none is running)"
    held = _FileLock(lock)          # takes over the lock of an intake on this computer that was killed
    if lock.is_file() and not lock.stat().st_size:
        raise BundleError(busy)     # an earlier version wrote no owner into its lock, so whether it still runs cannot be told
    try:
        held.acquire()
    except BatchBusy:
        raise BundleError(busy)
    try:
        for leftover in archive.glob(".incoming-*"):     # staging of a killed intake; only one intake holds the lock, so none of it is in use
            shutil.rmtree(leftover, ignore_errors=True)
            print(f"[intake] removed the unfinished staging folder {leftover.name} of an earlier, interrupted intake", file=sys.stderr)
        with tempfile.TemporaryDirectory(prefix=".incoming-", dir=archive) as temporary:
            temporary = Path(temporary)
            if source.suffix.lower() == ".zip":
                unpacked = temporary / "unpacked"
                extract_zip(source, unpacked)
                (unpacked / "validation.json").unlink(missing_ok=True)     # the sender's verdict is not evidence; this intake writes its own
                carried = unpacked / states.HISTORY
                if carried.is_file():
                    if trust_history:
                        shutil.move(str(carried), str(temporary / states.HISTORY))
                    else:
                        carried.unlink()
                manifest = unpacked / "submission.json"
            else:
                manifest = source
            try:
                manifest, report, files = accepted(manifest, panel_path)
            except BundleError as exc:
                record_rejection(archive, source, str(exc))
                raise
            payload = strict_json.loads(manifest.read_text(encoding="utf-8"))
            digest = content_digest(manifest.parent, files)
            sid = payload["submission_id"]
            rows = read_index(archive)
            for row in rows:
                if row["digest"] == digest and row["submission_id"] == sid:
                    return {"state": "already ingested", "folder": str(archive / row["folder"]), "digest": digest, "submission_id": sid}
                if row["submission_id"] == sid:
                    raise BundleError(f"submission_id {sid} was already ingested with different content ({row['folder']}); a changed submission needs a new ID")
            outputs = sorted((name, contract.sha256(manifest.parent / name)) for name in report["output_files"])
            for row in rows:
                try:
                    earlier = json.loads((archive / row["folder"] / "intake.json").read_text(encoding="utf-8"))["output_digests"]
                except (OSError, ValueError, KeyError):
                    continue
                if (row["panel_id"], row["panel_release"]) == (payload["panel_id"], payload["panel_release"]) and earlier == [d for _n, d in outputs] and any(
                        (manifest.parent / name).stat().st_size for name, _d in outputs):
                    raise BundleError(f"these output files were already ingested as {row['submission_id']} ({row['folder']})")
            relative = f"{payload['panel_id']}/{payload['panel_release']}/{digest}"
            staging = temporary / "stored"
            for name in files:
                target = staging / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(manifest.parent / name, target)
            if content_digest(staging, files) != digest:
                raise BundleError("the bundle changed while it was being read; try again")
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            (staging / "validation.json").write_bytes((json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8"))
            (staging / "intake.json").write_bytes((json.dumps({"state": "ingested", "digest": digest, "ingested_at": now, "files": sorted(files),
                                                             "output_digests": [d for _n, d in outputs]}, indent=2) + "\n").encode("utf-8"))
            final = archive / relative
            final.parent.mkdir(parents=True, exist_ok=True)
            if final.exists():
                raise BundleError(f"{final} exists but is not in the index; inspect it before ingesting again")
            (staging / "normalized.tsv").write_bytes((normalise(staging, payload)).encode("utf-8"))
            carried = temporary / states.HISTORY
            if carried.is_file():
                shutil.copyfile(carried, staging / states.HISTORY)
                states.history(staging)
            else:
                states.change(staging, "received", actor, f"content digest {digest}")
                missing = states.missing_provenance(payload, uses_database(payload["tool"]["tool_id"]))
                states.change(staging, "provenance_incomplete" if missing else "schema_valid", actor,
                              "missing " + ", ".join(missing) if missing else "contract and provenance checks passed")
            staging.rename(final)
            for item in final.rglob("*"):
                if item.is_file() and item.name != states.HISTORY:
                    item.chmod(0o444)
            index = archive / "index.tsv"
            fresh = not index.is_file()
            with open(index, "a", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, INDEX_COLUMNS, delimiter="\t", lineterminator="\n")
                if fresh:
                    writer.writeheader()
                writer.writerow(dict(zip(INDEX_COLUMNS, (digest, sid, payload["panel_id"], payload["panel_release"], payload["tool"]["tool_id"],
                                                         payload["tool"]["version"], now, relative))))
        return {"state": "ingested", "folder": str(final), "digest": digest, "submission_id": sid}
    finally:
        held.release()


# ------------------------------------------------------------------------------------------------------------------------------------ score
def prepare(manifest_path, panel_path, out):
    """Write results/ (with the sheet and tool registry stage 5 reads) under `out` (new or empty). Returns the environment stage 5 needs, paths relative to `out`."""
    manifest_path, report, _files = accepted(manifest_path, panel_path)
    _p, panel, _ids = panel_release(panel_path)
    payload = strict_json.loads(manifest_path.read_text(encoding="utf-8"))
    tool, task = payload["tool"]["tool_id"], panel["evaluation_task"]
    if not contract.ID_RE.fullmatch(tool) or ":" in tool or ".." in tool:
        raise BundleError(f"tool ID {tool!r} cannot be used as a file name")
    out = Path(out).resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise BundleError(f"{out} already exists and is not an empty folder; choose a new scoring folder")
    results = out / "results"
    results.mkdir(parents=True)
    status_rows, runnable = [], []
    for result in payload["results"]:
        sample, state = result["sample_id"], result["status"]
        if state == "completed":
            outputs = result["outputs"]
            fasta = predicted_fasta(outputs, payload["tool"]["output_unit"])
            folder = results / sample
            folder.mkdir()
            target = folder / f"pred_{tool}.plasmid.fasta"
            derived = None if fasta is not None else derived_fasta(manifest_path.parent, outputs, target)
            if fasta is None and derived is None:
                folder.rmdir()
                state, reason = "skipped", ("not scorable here: no predicted plasmid FASTA, and no contig-label table with the assembly contigs "
                                            "(role assembly_contigs) to derive one from")
            else:
                if fasta is not None:
                    shutil.copyfile(manifest_path.parent / fasta["path"], target)
                bins = next((o for o in outputs if o["role"] == "plasmid_bins" and o["path"].lower().endswith(".tsv")), None)
                if task == "binning_reconstruction" and bins is not None:
                    shutil.copyfile(manifest_path.parent / bins["path"], folder / f"pred_{tool}.bins.tsv")
                (folder / f".{tool}.complete").write_text("submitted\n", encoding="utf-8")
                runnable.append(sample)
                reason = "submitted result" if fasta is not None else "predicted FASTA derived from the contig labels and assembly contigs"
        else:
            reason = " ".join(str(result.get("reason", "")).split())
        status_rows.append((sample, tool, state, "", reason))
    if not runnable:
        raise BundleError("no sample of this submission has a predicted plasmid FASTA, so there is nothing to score")
    with open(results / "tool_status.tsv", "w", encoding="utf-8", newline="\n") as handle:
        handle.write("sample\ttool\tstatus\tprediction_fasta\treason\n")
        handle.writelines("\t".join(row) + "\n" for row in status_rows)
    cohort = (ROOT / panel["cohort_sheet"]).read_text(encoding="utf-8-sig").splitlines()
    lines = [line for line in cohort if line.strip() and not line.lstrip().startswith("#")]
    column = lines[0].split("\t").index("sample_id")
    (results / "sheet.tsv").write_bytes(("\n".join([lines[0]] + [line for line in lines[1:] if line.split("\t")[column] in runnable]) + "\n").encode("utf-8"))
    # A tool the registry does not know is declared from the panel, so stage 5 scores its bins when the panel's task is binning.
    registry_path = ROOT / "config" / "tool_capabilities.tsv"
    text = registry_path.read_text(encoding="utf-8").rstrip("\n")
    if tool not in registry():
        header = text.splitlines()[0].split("\t")
        binning = task == "binning_reconstruction"
        row = {"tool": tool, "method_class": "binning" if binning else task, "binning_capable": "yes" if binning else "no", "primary_input": "assembly",
               "description": "External submission", "analysis_track": panel["analysis_track"], "requires_independent_long_read_truth": "no",
               "validation_status": "untested", "validation_evidence": "", "evaluation_task": task, "output_unit": payload["tool"]["output_unit"]}
        text += "\n" + "\t".join(" ".join(str(row.get(name, "")).split()) for name in header)
    (results / "capabilities.tsv").write_bytes((text + "\n").encode("utf-8"))
    context = {"submission_id": payload["submission_id"], "panel_id": panel["panel_id"], "panel_release": panel["release"], "task": task,
               "analysis_track": panel["analysis_track"], "tool": tool, "manifest_sha256": report["manifest_sha256"],
               "samples": [{"sample_id": s, "submitted_status": state, "reason": reason} for s, _t, state, _f, reason in status_rows]}
    (out / "context.json").write_bytes((json.dumps(context, indent=2) + "\n").encode("utf-8"))
    return dict(SCORE_SETTINGS, SAMPLE_SHEET="results/sheet.tsv", RESULTS_DIR="results", LOG_DIR="logs", PLASBENCH_CAPABILITIES="results/capabilities.tsv",
                ANALYSIS_TRACK=panel["analysis_track"], ANALYSIS_TRACK_FILTER=panel["analysis_track"])


def _table(path):
    if not path.is_file() or not path.stat().st_size:
        return []
    rows, _columns = read_tsv(path)
    return rows


def summarise(out):
    """Write and return score_summary.json: one entry per panel sample, scored or not, with the reason."""
    out = Path(out).resolve()
    try:
        context = json.loads((out / "context.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BundleError(f"{out} is not a scoring folder: {exc}")
    results = out / "results"
    scores = {row.get("sample") or row.get("sample_id"): row for row in _table(results / "scores.tsv")}
    failures = {}
    for row in _table(results / "score_failures.tsv"):
        failures.setdefault(row.get("sample") or row.get("sample_id"), []).append(f"{row.get('stage', '')}: {row.get('reason', '')}".strip(": "))
    samples = []
    for item in context.pop("samples"):
        sample = item["sample_id"]
        entry = dict(item, scored=sample in scores)
        if sample in scores:
            entry["scores"] = scores[sample]
            bins = _table(results / sample / f"{context['tool']}.bin_summary.tsv")
            if bins:
                entry["bin_summary"] = bins[0] if len(bins) == 1 else bins
        if sample in failures:
            entry["scoring_problems"] = failures[sample]
        elif item["submitted_status"] == "completed" and sample not in scores:
            entry["scoring_problems"] = ["no score was written: check that the data folder holds reference.fna and truth.tsv for this sample "
                                         "(plasbench run 1 2 --cohort <panel cohort>)"]
        samples.append(entry)
    # The run tables must agree (stage 6 refuses a "completed" run with neither a score nor a recorded failure): a sample that could not be scored here
    # is not a completed run of this scoring.
    unscorable = {e["sample_id"] for e in samples if e["submitted_status"] == "completed" and not e["scored"] and e["sample_id"] not in failures}
    status = results / "tool_status.tsv"
    if unscorable and status.is_file():
        lines = status.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines[1:], 1):
            cells = line.split("\t")
            if cells[0] in unscorable:
                lines[number] = "\t".join([cells[0], cells[1], "skipped", "", "submitted, but not scored here: no reference/truth on this computer"])
        status.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))
    scored = sum(entry["scored"] for entry in samples)
    summary = dict(context, panel_samples=len(samples), scored_samples=scored, samples=samples, ranking_eligible=False,
                   note="Recomputed from the submitted files against the truth on this computer. It does not show that the tool produced them. "
                        "Contig-level metrics are not computed. Samples that were not scored are not counted as zero; compare only with the denominator in view.")
    (out / SUMMARY).write_bytes((json.dumps(summary, indent=2) + "\n").encode("utf-8"))
    return summary


def render_summary(summary):
    lines = [f"Scored {summary['scored_samples']} of {summary['panel_samples']} panel samples: {summary['tool']} on {summary['panel_id']} {summary['panel_release']}", ""]
    for entry in summary["samples"]:
        if entry["scored"]:
            row = entry["scores"]
            values = "  ".join(f"{name}={row[name]}" for name in ("precision", "recall", "f1") if row.get(name))
            lines.append(f"  {entry['sample_id']}: {values or 'scored'}")
        else:
            why = "; ".join(entry.get("scoring_problems", [])) or f"submitted as {entry['submitted_status']}: {entry.get('reason', '')}"
            lines.append(f"  {entry['sample_id']}: not scored ({why})")
    return "\n".join(lines + ["", summary["note"]])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    take = sub.add_parser("ingest")
    take.add_argument("source", type=Path)
    take.add_argument("--panel", type=Path, required=True)
    take.add_argument("--archive", type=Path, default=ROOT / "submissions" / "archive")
    ready = sub.add_parser("prepare")
    ready.add_argument("manifest", type=Path)
    ready.add_argument("--panel", type=Path, required=True)
    ready.add_argument("--out", type=Path, required=True)
    ready.add_argument("--env-out", type=Path, required=True)
    take.add_argument("--trust-history", action="store_true")
    take.add_argument("--actor", default="intake")
    state = sub.add_parser("state")
    state.add_argument("submission_id")
    state.add_argument("--to", required=True, choices=states.STATES)
    state.add_argument("--actor", required=True)
    state.add_argument("--reason", required=True)
    state.add_argument("--archive", type=Path, default=ROOT / "submissions" / "archive")
    shown = sub.add_parser("list")
    shown.add_argument("--archive", type=Path, default=ROOT / "submissions" / "archive")
    shown.add_argument("--write-doc", action="store_true")
    shown.add_argument("--doc", type=Path, help="Default: LISTING.md in the archive.")
    out = sub.add_parser("export")
    out.add_argument("submission_id")
    out.add_argument("--out", type=Path, required=True)
    out.add_argument("--archive", type=Path, default=ROOT / "submissions" / "archive")
    done = sub.add_parser("summarise")
    done.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "ingest":
            result = ingest(args.source, args.panel, args.archive, trust_history=args.trust_history, actor=args.actor)
            print(f"{result['state'].upper()}: {result['submission_id']}\nStored (read-only): {result['folder']}\nContent digest: {result['digest']}")
        elif args.action == "state":
            entry = set_state(args.archive, args.submission_id, args.to, args.actor, args.reason)
            print(f"{args.submission_id}: {entry['from']} -> {entry['to']}")
        elif args.action == "list":
            rows = listing(args.archive)
            if args.write_doc:
                doc = args.doc or args.archive / "LISTING.md"
                doc.write_bytes((states.render_listing(rows)).encode("utf-8"))
                print(f"wrote {doc}")
            else:
                print("submission_id\tpanel\ttool\tstate\tchanged")
                for row in rows:
                    print(f"{row['submission_id']}\t{row['panel_id']} {row['panel_release']}\t{row['tool_id']} {row['tool_version']}\t{row['state']}\t{row['state_at']}")
        elif args.action == "export":
            print(f"wrote {export(args.archive, args.submission_id, args.out)}")
        elif args.action == "prepare":
            env = prepare(args.manifest, args.panel, args.out)
            args.env_out.write_text(json.dumps(env), encoding="utf-8")
        else:
            summary = summarise(args.out)
            print(render_summary(summary))
            print(f"\nWrote {Path(args.out) / SUMMARY}")
            return 0 if summary["scored_samples"] else 1
        return 0
    except BundleError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
