#!/usr/bin/env python3
"""Baseline snapshots of a panel run, and what differs between two of them.

A snapshot records the identities a result depends on (panel lock, cohort sheet, truth tables, PlasBench version, tool versions, database
identities, metric registry) and the per-tool values. It holds no raw inputs and no local paths. It is evidence about one run: it does not
make a tool "best", and paper-reported numbers never enter it.

`compare` sorts every difference into input, tool, database, metric or code, and flags a changed result that none of those explains.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_panels as panels  # noqa: E402
import benchmark_policy  # noqa: E402
import panel_summary  # noqa: E402
import strict_json  # noqa: E402

ROOT = panels.ROOT
FORMAT = "1.0"
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
TOLERANCE = 1e-9


class BaselineError(ValueError):
    pass


def file_digest(path):
    return panels.sha256(path) if Path(path).is_file() else None


def snapshot(panel_path, results_dir, allow_synthetic=False):
    results_dir = Path(results_dir)
    report = panels.validate(panel_path)
    if not report["valid"]:
        raise BaselineError("the panel release is not valid: " + "; ".join(report["errors"][:5]))
    panel_path, panel = panels.load_manifest(panel_path)
    try:
        manifest = json.loads((results_dir / "run_manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BaselineError(f"{results_dir} has no readable run_manifest.json: {exc}")
    declared = manifest.get("benchmark_panel") or {}
    if (declared.get("panel_id"), declared.get("release")) != (panel["panel_id"], panel["release"]) or not declared.get("valid"):
        raise BaselineError("the run did not declare this panel release validly (plasbench run --panel-manifest)")
    lock = panel_path.parent / panels.LOCK_NAME
    if declared.get("lock_sha256") != file_digest(lock):
        raise BaselineError("the run was made against a different lock of this release")
    if manifest.get("synthetic") and not allow_synthetic:
        raise BaselineError("the run is synthetic; a baseline records real runs only")
    cohort, _columns = panels.read_tsv(ROOT / panel["cohort_sheet"])
    wanted = set(declared.get("run_sample_ids") or [])
    rows = [row for row in cohort if row["sample_id"] in wanted]
    if not rows:
        raise BaselineError("the run manifest lists no panel sample")
    summary = panel_summary.summarise(results_dir, rows, panel["evaluation_task"], panel.get("strata", []),
                                      int(benchmark_policy.value("min_stratum_size")))
    if not summary["tools"] or not any(t["overall"]["scored"] for t in summary["tools"]):
        raise BaselineError("the run holds no scored result")
    tools = {}
    for entry in summary["tools"]:
        name = entry["tool"]
        seen = manifest.get("tools") or {}
        info = seen.get(name) or seen.get(name + ".py") or {}
        tools[name] = {"version": info.get("version") or (manifest.get("method_versions") or {}).get(name) or "unknown",
                       "overall": entry["overall"], "outcomes": entry["outcomes"],
                       "per_sample": {s: (None if v is None else round(v, 10)) for s, v in sorted(entry["per_sample"].items())}}
    databases = {name: {key: info.get(key) for key in ("available", "identity_sha256", "version", "file_count") if key in info}
                 for name, info in sorted((manifest.get("databases") or {}).items()) if isinstance(info, dict)}
    truth = {sample: (record or {}).get("sha256") for sample, record in sorted(((manifest.get("input_checksums") or {}).get("truth_tables") or {}).items())}
    return {"format": FORMAT, "panel_id": panel["panel_id"], "release": panel["release"], "task": panel["evaluation_task"],
            "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "synthetic": bool(manifest.get("synthetic")),
            "input": {"lock_sha256": file_digest(lock), "cohort_sheet_sha256": declared.get("cohort_sheet_sha256"),
                      "sample_ids": sorted(wanted), "truth_sha256": truth},
            "code": {"plasbench_version": manifest.get("tool_version")},
            "metric": {"registry_sha256": file_digest(ROOT / "config" / "metrics.tsv"), "headline": summary["headline"]},
            "database": databases, "tool": {name: t["version"] for name, t in tools.items()}, "results": tools,
            "evidence": {"run_manifest_sha256": file_digest(results_dir / "run_manifest.json"),
                         "scores_sha256": file_digest(results_dir / "scores.tsv")}}


def write(panel_path, results_dir, name, allow_synthetic=False, out_dir=None):
    if not NAME.fullmatch(name):
        raise BaselineError("name the baseline with letters, digits, dot, underscore or hyphen")
    data = snapshot(panel_path, results_dir, allow_synthetic)
    target = Path(out_dir or Path(panel_path).resolve().parent / "baselines") / f"{name}.json"
    if target.exists():
        raise BaselineError(f"{target} exists; a recorded baseline is not overwritten")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return target


def load(path):
    try:
        data = strict_json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BaselineError(f"cannot read baseline {path}: {exc}")
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise BaselineError(f"{path}: not a baseline of format {FORMAT}")
    return data


def compare(old, new):
    """{"differences": {category: [text]}, "results_changed": [...], "explained": bool}."""
    if (old["panel_id"], old["task"]) != (new["panel_id"], new["task"]):
        raise BaselineError("the two baselines are of different panels or tasks")
    found = {}
    if old["release"] != new["release"]:
        found.setdefault("input", []).append(f"panel release {old['release']} -> {new['release']}")
    for category in ("input", "code", "metric", "database", "tool"):
        before, after = old.get(category) or {}, new.get(category) or {}
        for key in sorted(set(before) | set(after)):
            if before.get(key) != after.get(key):
                shown = f"{before.get(key)} -> {after.get(key)}"
                found.setdefault(category, []).append(f"{key}: {shown if len(shown) < 120 else 'changed'}")
    changed = []
    for tool in sorted(set(old["results"]) | set(new["results"])):
        a, b = (old["results"].get(tool) or {}).get("per_sample"), (new["results"].get(tool) or {}).get("per_sample")
        if a is None or b is None:
            changed.append(f"{tool}: only in the {'new' if a is None else 'old'} baseline")
            continue
        for sample in sorted(set(a) | set(b)):
            x, y = a.get(sample), b.get(sample)
            if (x is None) != (y is None) or (x is not None and abs(x - y) > TOLERANCE):
                changed.append(f"{tool} {sample}: {x} -> {y}")
    return {"differences": found, "results_changed": changed, "explained": not changed or bool(found)}


def render(result):
    lines = []
    for category, items in result["differences"].items():
        lines += [f"{category} drift:"] + [f"  {item}" for item in items[:20]]
    lines.append(f"results changed: {len(result['results_changed'])}")
    lines += [f"  {item}" for item in result["results_changed"][:20]]
    if not result["explained"]:
        lines.append("UNEXPLAINED: results changed while inputs, tools, databases, metrics and version are recorded as identical.")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    make = sub.add_parser("create")
    make.add_argument("--panel", type=Path, required=True)
    make.add_argument("--results-dir", type=Path, required=True)
    make.add_argument("--name", required=True)
    make.add_argument("--out-dir", type=Path)
    make.add_argument("--allow-synthetic", action="store_true", help="For rehearsals only; the snapshot is marked synthetic.")
    two = sub.add_parser("compare")
    two.add_argument("old", type=Path)
    two.add_argument("new", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.action == "create":
            print(f"Recorded baseline: {write(args.panel, args.results_dir, args.name, args.allow_synthetic, args.out_dir)}")
            return 0
        result = compare(load(args.old), load(args.new))
        print(render(result))
        return 0 if result["explained"] else 3
    except (BaselineError, ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
