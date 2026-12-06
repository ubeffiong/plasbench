#!/usr/bin/env python3
"""
registration_bundle.py -- everything a public registration of the protocol needs, in one file, and an honest list of what still blocks it.

Registering a protocol (for example on OSF Registries) means depositing the documents that fix what will be done BEFORE the data are seen. This script
collects them from the repository at one commit and checks, as far as a program can, that they are ready:

  readiness   a list of blockers (each is a decision or a fact only people can supply) and notes
  bundle      <out>/plasbench-protocol-<version>.zip: the files below, an index with SHA-256 for every file, the commit, the version and the scoring version;
              the same commit gives the same bytes, so a reader can rebuild the file and compare checksums
  status      <out>/REGISTRATION_STATUS.md: the blockers and what to do with the bundle

What it does NOT do: submit anything anywhere, decide anything (hypotheses stay "proposed" until a person confirms them with `plasbench analysis prereg`),
or make a registration retroactive. An evaluation that began before registration stays exploratory for anything chosen after its data were seen.

Blockers: an unfrozen or changed pre-registration file; hypotheses not yet "confirmed" (they become "registered" only after the deposit); a ranked tool with no declared developer relationship; a tool whose authors have
not reviewed its configuration (a note, not a blocker: review may follow registration); a sample sheet without a verification lock; uncommitted changes to the
registered files; a commit that is not the one named.

Usage:
  python python/registration_bundle.py --out registration [--cohort cohorts/public-v4.tsv] [--allow-open]

Exit 0 when nothing blocks, 3 when something does (the bundle is still written with --allow-open, and says it is a draft). Standard library only.
"""

import argparse
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import freeze_prereg  # noqa: E402
import plasbench_common  # noqa: E402

# (path, why it is registered)
FILES = (("config/prereg.tsv", "the pre-registered scoring parameters"),
         ("config/prereg.lock.json", "the lock that fixes them"),
         ("config/research_hypotheses.tsv", "the hypotheses and their thresholds"),
         ("config/tool_capabilities.tsv", "which tools, which task each is judged on, which track"),
         ("config/tool_config_provenance.tsv", "who chose each configuration, and whether its authors reviewed it"),
         ("config/tool_database_releases.tsv", "the database release each tool uses"),
         ("config/download_checksums.tsv", "pinned database checksums"),
         ("config/metrics.tsv", "the metric registry, with limitations"),
         ("config/table_contracts.tsv", "the column contracts of the result tables"),
         ("docs/RESEARCH_QUESTION.md", "the question, the claims it can and cannot support"),
         ("docs/METHODS.md", "the methods"),
         ("docs/SCORING_CHANGES.md", "scoring versions and what changed in each"),
         ("docs/PROTOCOL_REGISTRATION.md", "how the protocol is registered, run and rebuilt"),
         ("docs/REGISTRATION_PLAN.md", "the registered tool set and cohort, what had been seen, and the limits"),
         ("docs/registration/trial-isolates.tsv", "the isolates of the trial run made before registration"),
         ("docs/COHORT_RUN.md", "how the registered run is made"),
         ("docs/decisions/2026-12-04-repeat-scoring.md", "the decision on repeats and filtered sequence, and who assesses what"),
         ("docs/decisions/2026-12-06-gplas2-seed.md", "the decision on how gplas2 is seeded and fed (found on a real isolate), to be confirmed with its author"))


from plasbench_common import sha256 as sha256_of  # noqa: E402


def git(*args, cwd=ROOT):
    try:
        done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


from plasbench_common import tsv_reader  # noqa: E402

read_table = tsv_reader()


def readiness(cohorts=(), root=ROOT):
    """(blockers, notes): blockers stop a registration, notes are things to say in it."""
    blockers, notes = [], []
    status = freeze_prereg.status(root / "config" / "prereg.tsv", root / "config" / "prereg.lock.json")
    if status["error"]:
        blockers.append(f"the pre-registration cannot be read: {status['error']}")
    elif not status["locked"]:
        blockers.append("config/prereg.tsv is not frozen (plasbench analysis freeze-prereg --write)")
    elif not status["matches"]:
        blockers.append("config/prereg.tsv differs from its lock (plasbench analysis freeze-prereg --verify shows how)")
    if status["to_fix"] or status["proposed"]:
        blockers.append(f"{len(status['to_fix'])} parameter(s) still to fix and {len(status['proposed'])} proposed in config/prereg.tsv")
    proposed = [r["id"] for r in read_table(root / "config" / "research_hypotheses.tsv") if r.get("registration_status") not in ("confirmed", "registered")]      # "registered" can only follow the deposit
    if proposed:
        blockers.append("hypotheses not confirmed by the project owner: " + ", ".join(proposed) + " (a person confirms or changes them; this script never does)")
    registry = {r["tool"]: r for r in read_table(root / "config" / "tool_capabilities.tsv")}
    provenance = {r["tool"]: r for r in read_table(root / "config" / "tool_config_provenance.tsv")}
    real = sorted(t for t, r in registry.items() if r.get("validation_status") != "not_applicable")
    undeclared = [t for t in real if (provenance.get(t, {}).get("developer_relationship") or "not_declared") == "not_declared"]
    if undeclared:
        blockers.append(f"developer relationship not declared for {len(undeclared)} tool(s): {', '.join(undeclared[:6])}{' ...' if len(undeclared) > 6 else ''}")
    unreviewed = [t for t in real if not (provenance.get(t, {}).get("author_review") or "no").startswith("yes")]
    if unreviewed:
        notes.append(f"the tools' authors have not reviewed the configuration of {len(unreviewed)} tool(s); say so in the registration")
    for cohort in cohorts:
        path = root / cohort
        if not path.is_file():
            blockers.append(f"cohort sheet {cohort} not found")
            continue
        lock = Path(str(path)[:-4] + ".lock.json") if str(path).endswith(".tsv") else None
        locks = [p for p in (lock, path.parent / "locks" / (path.stem + ".lock.json"), path.with_suffix(".verification.json")) if p and p.is_file()]
        if not locks:
            blockers.append(f"{cohort} has no verification lock (plasbench validate-cohort --online --write-lock, with your NCBI e-mail)")
    dirty = git("status", "--porcelain", "--", *[p for p, _ in FILES], cwd=root)
    if dirty:
        blockers.append("uncommitted changes to registered files: " + ", ".join(line[3:] for line in dirty.splitlines()[:5]))
    if git("rev-parse", "HEAD", cwd=root) is None:
        notes.append("not inside a git checkout: the commit cannot be recorded, so the bundle names none")
    return blockers, notes


def build(out_dir, cohorts=(), root=ROOT, blockers=()):
    """Write the bundle and the status page; returns the bundle path."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    version = plasbench_common_version(root)
    paths = [(p, why) for p, why in FILES if (root / p).is_file()] + [(c, "the cohort sheet of the registered run") for c in cohorts if (root / c).is_file()]
    index = {"bundle": "plasbench-protocol", "plasbench_version": version, "scoring_version": plasbench_common.SCORING_VERSION, "commit": git("rev-parse", "HEAD", cwd=root) or "",
             "draft": bool(blockers), "blockers": list(blockers),
             "files": [{"path": p, "why": why, "sha256": sha256_of(root / p), "bytes": (root / p).stat().st_size} for p, why in sorted(paths)]}
    target = out_dir / f"plasbench-protocol-{version}.zip"
    fixed = (2026, 1, 1, 0, 0, 0)           # every file gets the same timestamp, so the same commit gives the same bytes
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as bundle:
        for entry in [{"path": "INDEX.json"}] + index["files"]:
            name = entry["path"]
            info = zipfile.ZipInfo(name, fixed)
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            data = (json.dumps(index, indent=2, sort_keys=True) + "\n").encode() if name == "INDEX.json" else (root / name).read_bytes()
            bundle.writestr(info, data)
    status = ["# Registration status", "",
              ("**Draft: not ready to register.**" if blockers else "**Nothing the program can check blocks registration.** A person still reads it before depositing."), "",
              f"Bundle: `{target.name}` (SHA-256 `{sha256_of(target)}`), PlasBench {version}, scoring version {plasbench_common.SCORING_VERSION}, commit `{index['commit'] or 'not recorded'}`.", ""]
    if blockers:
        status += ["## Blockers", ""] + [f"- {b}" for b in blockers] + [""]
    status += ["## What to do with the bundle", "",
               "1. Read `INDEX.json` and the files it lists. Nothing here has been submitted anywhere.",
               "2. Deposit the zip in a public registry that timestamps (for example OSF Registries), before the data of the registered run are seen.",
               "3. Put the registration link in `docs/PROTOCOL_REGISTRATION.md` and in the run's manifest notes.", ""]
    (out_dir / "REGISTRATION_STATUS.md").write_bytes(chr(10).join(status).encode("utf-8"))
    return target


def plasbench_common_version(root):
    import re
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    return re.search(r'^version\s*=\s*"([^"]+)"', text, re.M).group(1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True)
    parser.add_argument("--cohort", action="append", default=[], help="a cohort sheet to include and check (repeatable)")
    parser.add_argument("--allow-open", action="store_true", help="write the bundle as a draft even when something blocks")
    args = parser.parse_args(argv)
    blockers, notes = readiness(args.cohort)
    for item in blockers:
        print(f"BLOCKER: {item}")
    for item in notes:
        print(f"note: {item}")
    if blockers and not args.allow_open:
        print("[registration_bundle] not written: resolve the blockers, or use --allow-open to write a draft")
        return 3
    target = build(args.out, args.cohort, blockers=blockers)
    print(f"[registration_bundle] {target} ({'draft' if blockers else 'ready for a person to read'})")
    return 3 if blockers else 0


if __name__ == "__main__":
    sys.exit(main())
