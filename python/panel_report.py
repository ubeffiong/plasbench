#!/usr/bin/env python3
"""The panel part of a run's report contract, rebuilt from the run folder alone:

  benchmark.panel_summary.tsv   per tool and stratum: expected, scored, unscored, mean of the task's headline (withheld for small groups)
  benchmark.panel_bundle.json   run card, selection frame, completeness, tool evidence, metric inventory, linked source evidence, download digests

Only a public_regression release gets sample-level or stratum output. For any other state the bundle says that results are withheld, which is
not the same as missing. Source-reported paper numbers are linked, never merged into native values.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_panels as panels  # noqa: E402
import benchmark_policy  # noqa: E402
import metric_audit  # noqa: E402
import metric_registry  # noqa: E402
import panel_summary  # noqa: E402
import release_gate  # noqa: E402

ROOT = panels.ROOT
SUMMARY = "benchmark.panel_summary.tsv"
BUNDLE = "benchmark.panel_bundle.json"
COLUMNS = ["panel_id", "release", "task", "headline", "tool", "stratum", "value", "expected", "scored", "unscored", "mean", "state"]
DOWNLOADS = ["scores.tsv", "tool_status.tsv", "run_manifest.json", SUMMARY, "submissions.json"]


def evidence_links(panel_id, path=None):
    rows, _columns = panels.read_tsv(path or ROOT / "config" / "panel_evidence.tsv")
    out = []
    for row in rows:
        if row["panel_id"] != panel_id:
            continue
        file = ROOT / row["path"]
        out.append({"kind": row["kind"], "path": row["path"], "population": row["population"], "note": row["note"],
                    "sha256": panels.sha256(file) if file.is_file() else None, "state": "available" if file.is_file() else "missing"})
    return out


def tool_evidence(tools, records=None):
    """What is known about each tool in the run. An adapter fixture check is never described as a real-tool validation."""
    found, _bad = release_gate.newest_records(records or release_gate.RECORDS)
    with open(ROOT / "config" / "tool_capabilities.tsv", newline="", encoding="utf-8") as handle:
        capability = {row["tool"]: row for row in csv.DictReader(handle, delimiter="\t")}
    out = {}
    for tool in tools:
        entries = found.get(tool)
        if entries and not release_gate.record_problems(entries[0][2]):
            state = f"real_tool_run_passed ({entries[0][2]['tool_version']}, {entries[0][0].date()}); not evidence about this run"
        elif tool in capability:
            state = f"{capability[tool].get('validation_status') or 'unrecorded'} only: no committed real-tool run record"
        else:
            state = "not a built-in tool: no PlasBench validation"
        out[tool] = state
    return out


def build(results_dir):
    """(bundle, summary rows), or (None, []) when the run declared no panel."""
    results_dir = Path(results_dir)
    manifest = json.loads((results_dir / "run_manifest.json").read_text(encoding="utf-8"))
    declared = manifest.get("benchmark_panel") or {}
    if declared.get("status") != "declared":
        return None, []
    card = {"panel_id": declared.get("panel_id"), "release": declared.get("release"), "task": declared.get("evaluation_task"),
            "track": declared.get("analysis_track"), "visibility": declared.get("visibility"), "claim_scope": declared.get("claim_scope"),
            "lock_sha256": declared.get("lock_sha256"), "selection_rule": declared.get("selection_rule"),
            "source_population": declared.get("source_population"), "evaluable_population": declared.get("evaluated_population"),
            "run_samples": declared.get("run_sample_count"), "plasbench_version": manifest.get("tool_version"),
            "warnings": list(declared.get("warnings") or [])}
    bundle = {"format": "1.0", "run_card": card, "state": "shown", "tools": [], "reason": ""}
    if not declared.get("valid"):
        bundle.update(state="withheld", reason="the declared panel did not validate for this run: " + "; ".join(declared.get("errors") or [])[:1000])
    elif declared.get("visibility") != "public_regression":
        bundle.update(state="withheld", reason="only a public_regression release has published results")
        card["selection_rule"] = "withheld"
    if bundle["state"] == "withheld":
        return bundle, []
    panel_path = ROOT / declared["manifest_path"]
    _path, panel = panels.load_manifest(panel_path)
    cohort, _columns = panels.read_tsv(ROOT / panel["cohort_sheet"])
    wanted = set(declared.get("run_sample_ids") or [])
    rows = [row for row in cohort if row["sample_id"] in wanted]
    summary = panel_summary.summarise(results_dir, rows, panel["evaluation_task"], panel.get("strata", []), int(benchmark_policy.value("min_stratum_size")))
    table = []
    for entry in summary["tools"]:
        cells = [("(all)", "(all)", entry["overall"])] + [(field, level["value"], level) for field, levels in entry["strata"].items() for level in levels]
        for field, value, cell in cells:
            table.append([panel["panel_id"], panel["release"], panel["evaluation_task"], summary["headline"], entry["tool"], field, value, cell["expected"],
                          cell["scored"], cell["unscored"], "" if cell["mean"] is None else f"{cell['mean']:.4f}", cell["state"]])
        bundle["tools"].append({"tool": entry["tool"], "overall": entry["overall"], "outcomes": entry["outcomes"]})
    evidence = tool_evidence([t["tool"] for t in bundle["tools"]])
    for entry in bundle["tools"]:
        entry["validation_evidence"] = evidence[entry["tool"]]
    audit = {row["id"]: row for row in metric_audit.load()}
    bundle.update({"headline": summary["headline"], "minimum_group": summary["minimum_group"], "limitations": panel.get("limitations", []),
                   "metric_inventory": {"registry_sha256": panels.sha256(ROOT / "config" / "metrics.tsv"),
                                        "metrics": [{"id": m["id"], "rankable": m["rankable"],
                                                     "review": audit[m["id"]]["audit_status"] if m["id"] in audit else "not_in_binning_review"}
                                                    for m in metric_registry.load()]},
                   "source_evidence": evidence_links(panel["panel_id"]),
                   "source_evidence_note": "Paper-reported values use the paper's definitions and are not comparable with native values without a reviewed mapping."})
    return bundle, table


def write(results_dir):
    results_dir = Path(results_dir)
    bundle, table = build(results_dir)
    if bundle is None:
        for name in (SUMMARY, BUNDLE):
            (results_dir / name).unlink(missing_ok=True)       # a rerun without a panel must not keep the last panel's table
        return None
    if table:
        with open(results_dir / SUMMARY, "w", encoding="utf-8", newline="\n") as handle:
            writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
            writer.writerow(COLUMNS)
            writer.writerows(table)
    else:
        (results_dir / SUMMARY).unlink(missing_ok=True)
    allowed = DOWNLOADS if bundle["state"] == "shown" else []
    bundle["downloads"] = [{"file": name, "sha256": panels.sha256(results_dir / name)} for name in allowed if (results_dir / name).is_file()]
    (results_dir / BUNDLE).write_text(json.dumps(bundle, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return bundle


def verify(results_dir):
    """Problems of the downloads listed by the bundle: missing or changed since it was written."""
    results_dir = Path(results_dir)
    try:
        bundle = json.loads((results_dir / BUNDLE).read_text(encoding="utf-8"))
        listed = bundle["downloads"]
    except (OSError, ValueError, KeyError) as exc:
        return [f"{BUNDLE} cannot be read: {exc}"]
    problems = []
    for item in listed:
        path = results_dir / item["file"]
        if not path.is_file():
            problems.append(f"{item['file']}: missing")
        elif panels.sha256(path) != item["sha256"]:
            problems.append(f"{item['file']}: changed since the bundle was written")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", type=Path, required=True)
    parser.add_argument("--verify", action="store_true", help="Check the listed downloads against their digests instead of writing.")
    args = parser.parse_args(argv)
    try:
        if args.verify:
            problems = verify(args.results_dir)
            print("\n".join(problems) if problems else "every listed download matches its digest")
            return 1 if problems else 0
        bundle = write(args.results_dir)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"ERROR: panel report: {exc}", file=sys.stderr)
        return 1
    print("[panel_report] no panel declared; nothing written" if bundle is None else f"[panel_report] {bundle['state']}: {len(bundle['tools'])} tool(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
