#!/usr/bin/env python3
"""Leakage controls for a blind holdout: an exposure audit, a tamper-evident access log, and retirement.

A holdout lives OUTSIDE this repository. This script never copies it in, and its report carries no sample identity: overlapping samples are
named by a keyed hash (the steward keeps the key), so the report can be shown to tool developers.

  audit   compares the holdout with the public cohorts and with the accession lists of reference databases, by sample, assembly, BioSample,
          BioProject and read run. A list that is missing or empty makes the verdict "unknown", never "independent".
  log     appends an access or an incident to a hash-chained log; `verify` detects edits and removals within the chain.
  retire  records that a release is compromised; `audit` refuses a retired release.

These controls document and check. They do not provide access control: storage, permissions and a named steward are people's work, and until
they exist the policy keeps holdout_operational = no.
"""
import argparse
import hashlib
import hmac
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_panels as panels  # noqa: E402

ROOT = panels.ROOT
KEYS = ("sample_id", "assembly_accession", "biosample", "bioproject", "sra_run", "long_run", "short_run")
STUDY_KEYS = ("bioproject",)
MISSING = {"", "na", "n/a", "none", "unknown", "-"}
ZERO = "0" * 64


class ExposureError(ValueError):
    pass


def outside_repository(path, what):
    path = Path(path).resolve()
    if path == ROOT.resolve() or ROOT.resolve() in path.parents:
        raise ExposureError(f"{what} must be kept outside the PlasBench folder: {path}")
    return path


def clean(value):
    text = str(value or "").strip()
    if text.lower() in MISSING:
        return ""
    # an assembly accession without its version is the same assembly
    return text.upper().split(".")[0] if text.upper().startswith(("GCA_", "GCF_")) else text.upper()


def identifiers(rows):
    found = {key: set() for key in KEYS}
    for row in rows:
        for key in KEYS:
            value = clean(row.get(key))
            if value:
                found[key].add(value.replace("GCF_", "GCA_") if key == "assembly_accession" else value)
    return found


def read_database_list(path):
    """Accessions a reference database holds: one per line (comments with #)."""
    values = {clean(line.split()[0]).replace("GCF_", "GCA_") for line in Path(path).read_text(encoding="utf-8-sig").splitlines()
              if line.strip() and not line.startswith("#")}
    return values - {""}


def audit(holdout_sheet, key_file, public_sheets=None, databases=None):
    holdout_sheet = outside_repository(holdout_sheet, "the holdout sample sheet")
    key = Path(outside_repository(key_file, "the redaction key")).read_bytes().strip()
    if len(key) < 16:
        raise ExposureError("the redaction key must hold at least 16 random characters")
    rows, columns = panels.read_tsv(holdout_sheet)
    if not rows or "sample_id" not in columns:
        raise ExposureError("the holdout sheet needs a sample_id column and at least one sample")
    redact = lambda sample: hmac.new(key, sample.encode("utf-8"), hashlib.sha256).hexdigest()[:16]
    public_sheets = [Path(p) for p in (public_sheets if public_sheets is not None else sorted((ROOT / "cohorts").glob("*.tsv")))]
    public = {key_: set() for key_ in KEYS}
    unreadable = []
    for sheet in public_sheets:
        try:
            for name, values in identifiers(panels.read_tsv(sheet)[0]).items():
                public[name] |= values
        except (OSError, ValueError) as exc:
            unreadable.append(f"{sheet.name}: {exc}")
    database_sets, gaps = {}, []
    for name, path in (databases or {}).items():
        try:
            database_sets[name] = read_database_list(path)
        except (OSError, UnicodeError, IndexError) as exc:
            database_sets[name] = set()
            unreadable.append(f"database {name}: {exc}")
        if not database_sets[name]:
            gaps.append(f"database {name} has an empty accession list")
    if not databases:
        gaps.append("no reference database accession list was supplied")
    if not public_sheets:
        gaps.append("no public cohort was compared")
    gaps += unreadable
    held = identifiers(rows)
    for key_ in ("assembly_accession", "biosample", "bioproject"):
        if len([r for r in rows if clean(r.get(key_))]) < len(rows):
            gaps.append(f"{key_} is missing for some holdout samples")
    overlaps, direct, study = [], 0, 0
    for row in rows:
        reasons = []
        for key_ in KEYS:
            value = clean(row.get(key_))
            if key_ == "assembly_accession":
                value = value.replace("GCF_", "GCA_")
            if not value:
                continue
            if value in public[key_]:
                reasons.append(f"{key_}:public_cohort")
            for name, accessions in database_sets.items():
                if value in accessions:
                    reasons.append(f"{key_}:database:{name}")
        if reasons:
            is_direct = any(reason.split(":")[0] not in STUDY_KEYS for reason in reasons)
            direct += is_direct
            study += not is_direct
            overlaps.append({"sample": redact(row["sample_id"]), "reasons": sorted(set(reasons)), "level": "sample" if is_direct else "study",
                             "disposition": "pending"})
    verdict = "overlap_detected" if direct else "unknown" if gaps else "partially_independent" if study else "independent"
    return {"format": "1.0", "audited_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "verdict": verdict,
            "holdout_samples": len(rows), "holdout_sheet_sha256": panels.sha256(holdout_sheet),
            "overlap_counts": {"sample_level": direct, "study_level_only": study}, "overlaps": overlaps,
            "compared": {"public_cohorts": sorted(p.name for p in public_sheets),
                         "databases": {n: {"accessions": len(v), "sha256": panels.sha256(databases[n]) if Path(databases[n]).is_file() else None}
                                       for n, v in database_sets.items()}},
            "gaps": gaps, "note": "Sample identities are redacted. Every overlap needs a curator's disposition. This is not access control."}


# ------------------------------------------------------------------------------------------------------------------------- access log
def read_log(path):
    path = Path(path)
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _digest(entry):
    return hashlib.sha256(json.dumps({k: v for k, v in entry.items() if k != "hash"}, sort_keys=True).encode("utf-8")).hexdigest()


def verify_log(path):
    previous = ZERO
    try:
        entries = read_log(path)
    except (OSError, ValueError) as exc:
        return [f"the log cannot be read: {exc}"]
    for number, entry in enumerate(entries, 1):
        if entry.get("previous") != previous or entry.get("hash") != _digest(entry):
            return [f"entry {number} was edited, inserted or follows a removed entry"]
        previous = entry["hash"]
    return []


def append_log(path, panel, actor, action, reason):
    path = outside_repository(path, "the access log")
    if not all(str(v).strip() for v in (panel, actor, action, reason)):
        raise ExposureError("a log entry names the release, who, what and why")
    problems = verify_log(path)
    if problems:
        raise ExposureError("the log is damaged, so nothing is appended: " + problems[0])
    entries = read_log(path)
    entry = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "panel": panel, "actor": actor, "action": action, "reason": reason,
             "previous": entries[-1]["hash"] if entries else ZERO}
    entry["hash"] = _digest(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry


def retired(path, panel):
    return any(e["panel"] == panel and e["action"] == "retire" for e in read_log(path))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    check = sub.add_parser("audit")
    check.add_argument("--holdout", type=Path, required=True, help="Holdout sample sheet, outside the PlasBench folder.")
    check.add_argument("--panel", required=True, help="Release name, panel_id@release.")
    check.add_argument("--key-file", type=Path, required=True, help="Secret used to redact sample identities.")
    check.add_argument("--database", action="append", default=[], help="NAME=FILE of accessions a reference database holds (repeatable).")
    check.add_argument("--log", type=Path, required=True, help="The release's access log.")
    check.add_argument("--actor", required=True)
    check.add_argument("--out", type=Path, required=True)
    for name in ("record", "retire"):
        entry = sub.add_parser(name)
        entry.add_argument("--log", type=Path, required=True)
        entry.add_argument("--panel", required=True)
        entry.add_argument("--actor", required=True)
        entry.add_argument("--reason", required=True)
        if name == "record":
            entry.add_argument("--event", required=True, help="access, incident, release, ...")
    verify = sub.add_parser("verify")
    verify.add_argument("--log", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "verify":
            problems = verify_log(args.log)
            print("\n".join(problems) if problems else f"{len(read_log(args.log))} entries, chain intact")
            return 1 if problems else 0
        if args.action in ("record", "retire"):
            append_log(args.log, args.panel, args.actor, "retire" if args.action == "retire" else args.event, args.reason)
            print("recorded")
            return 0
        if verify_log(args.log):
            raise ExposureError("the access log is damaged; resolve it before auditing")
        if retired(args.log, args.panel):
            raise ExposureError(f"{args.panel} is retired; a compromised holdout is not audited back into use")
        databases = {}
        for item in args.database:
            name, sep, path = item.partition("=")
            if not sep or not name or not path:
                raise ExposureError("--database is written NAME=FILE")
            databases[name] = Path(path)
        out = outside_repository(args.out, "the audit report")
        result = audit(args.holdout, args.key_file, databases=databases or None)
        result["panel"] = args.panel
        out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
        append_log(args.log, args.panel, args.actor, "exposure_audit", f"verdict {result['verdict']}")
        print(f"verdict: {result['verdict']}  ({result['overlap_counts']['sample_level']} sample-level, "
              f"{result['overlap_counts']['study_level_only']} study-only overlap(s), {len(result['gaps'])} gap(s))\nWrote {out}")
        return 0 if result["verdict"] == "independent" else 3
    except (ExposureError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
