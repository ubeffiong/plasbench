"""The setup window's Submit results page: choose a panel, make or open a bundle, read the verdict with its fixes, package it, preview publication.

Publication itself is not here: the page starts `plasbench submission submit ... --yes` as an ordinary job after the person confirms the command, so it is
logged, can be cancelled and goes through the same network check as every online command.
"""
from __future__ import annotations

from pathlib import Path

from . import roots

PREFIX = "submission/"


def _modules():
    roots.ensure_python_on_path()
    import benchmark_panels
    import benchmark_submission
    import submission_bundle
    return benchmark_panels, benchmark_submission, submission_bundle


def _path(root: Path, value, label: str) -> Path:
    text = str(value or "").strip().strip('"')
    if not text:
        raise ValueError(f"choose {label}")
    if "\x00" in text:
        raise ValueError(f"{label}: the path holds a character that is not allowed")
    path = Path(text).expanduser()
    return path if path.is_absolute() else root / path


def options(root: Path) -> dict:
    panels, _contract, bundle = _modules()
    rows = []
    for manifest in sorted((root / "cohorts" / "panels").glob("*/*/panel.json")):
        try:
            report = panels.validate(manifest)
            _p, panel = panels.load_manifest(manifest)
            samples, _columns = panels.read_tsv(root / panel["cohort_sheet"])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            report, panel, samples = {"valid": False, "errors": [str(exc)]}, {}, []
        if panel.get("status", "public_regression") != "public_regression":
            continue
        rows.append({"path": manifest.relative_to(root).as_posix(), "panel_id": panel.get("panel_id", manifest.parent.parent.name),
                     "release": panel.get("release", manifest.parent.name), "title": panel.get("title", ""), "task": panel.get("evaluation_task", ""),
                     "track": panel.get("analysis_track", ""), "samples": len(samples), "valid": bool(report["valid"]), "errors": report["errors"][:5],
                     "cohort": Path(str(panel.get("cohort_sheet", ""))).stem})
    # newest release of a panel first
    rows.sort(key=lambda r: [int(n) if n.isdigit() else 0 for n in r["release"].split("-")[0].split(".")], reverse=True)
    rows.sort(key=lambda r: r["panel_id"])
    try:
        repo = bundle.submissions_repo()
    except bundle.BundleError:
        repo = ""
    return {"panels": rows, "repo": repo, "repo_setting": bundle.REPO_SETTING}


def run_tools(root: Path, results: str) -> dict:
    _panels, _contract, bundle = _modules()
    folder = _path(root, results, "a results folder")
    status = bundle.run_status(folder)
    manifest = bundle.run_manifest(folder)
    tools = {}
    for (_sample, tool), row in status.items():
        entry = tools.setdefault(tool, {"tool": tool, "completed": 0, "samples": 0, "version": bundle.recorded_version(manifest, tool),
                                        "output_unit": (bundle.registry().get(tool) or {}).get("output_unit", "")})
        entry["samples"] += 1
        entry["completed"] += row.get("status") in ("completed", "reused")
    declared = manifest.get("benchmark_panel") or {}
    return {"tools": sorted(tools.values(), key=lambda t: t["tool"]), "panel_id": declared.get("panel_id", ""), "release": declared.get("release", "")}


def get(root: Path, route: str, query: dict) -> dict:
    what = route[len(PREFIX):]
    if what == "options":
        return options(root)
    if what == "run":
        return run_tools(root, query.get("results", ""))
    if what == "offer":                   # reads the run and the panels, and who is signed in to GitHub; sends nothing
        _modules()
        import submission_offer
        results = str(query.get("results", "")).strip()
        if not results:
            return dict(submission_offer.notice(), matches=[], reason="", route=submission_offer.route(submission_offer.github_account(root)))
        return submission_offer.offer(_path(root, results, "a results folder"), root)
    raise KeyError(f"unknown request '{route}'")


def _profile(data: dict) -> dict:
    _panels, _contract, bundle = _modules()
    profile = {key: str(data.get(key)).strip() for key in sorted(bundle.PROFILE_FIELDS - {"databases", "parameters"}) if str(data.get(key) or "").strip()}
    databases = [line.strip() for line in str(data.get("databases") or "").splitlines() if line.strip()]
    if databases:
        profile["databases"] = [dict(zip(("database_id", "version", "sha256"), parts))
                                for parts in bundle._pairs(databases, 3, "database ID=VERSION=SHA256")]
    return profile


def post(root: Path, route: str, data: dict) -> dict:
    _panels, contract, bundle = _modules()
    what = route[len(PREFIX):]
    panel = _path(root, data.get("panel"), "a panel")
    if what == "create":
        profile = _profile(data)
        results = _path(root, data.get("results"), "a results folder")
        out = _path(root, data.get("out"), "a bundle folder") if str(data.get("out") or "").strip() else bundle.default_bundle_dir(profile, panel)
        done = bundle.create(panel, results, out, profile)
        return dict(done, text=contract.render_text(done["report"]))
    manifest = _path(root, data.get("manifest"), "a submission.json")
    if manifest.is_dir():
        manifest = manifest / "submission.json"
    if what == "validate":
        report = contract.validate(manifest, panel_path=panel)
        return {"manifest": str(manifest), "report": report, "text": contract.render_text(report), "notes": []}
    if what == "package":
        done = bundle.package(manifest, panel)
        return {key: done[key] for key in ("archive", "sha256", "files")}
    if what == "ingest":
        roots.ensure_python_on_path()
        import submission_intake
        done = submission_intake.ingest(manifest, panel, root / "submissions" / "archive")
        return {key: done[key] for key in ("state", "folder", "digest", "submission_id")}
    if what == "score":
        argv = ["submission", "score", str(manifest), "--panel", str(panel)]
        if str(data.get("data_dir") or "").strip():
            argv += ["--data-dir", str(_path(root, data.get("data_dir"), "a data folder"))]
        bundle.accepted(manifest, panel)
        return {"argv": argv}
    if what == "preview":
        plan = bundle.plan_submission(manifest, panel, str(data.get("repo") or "").strip() or None)
        argv = ["submission", "submit", str(manifest), "--panel", str(panel), "--repo", plan["repo"], "--yes"]
        return {"text": bundle.render_plan(plan), "argv": argv}
    raise KeyError(f"unknown request '{route}'")
