#!/usr/bin/env python3
"""Make a submission bundle from a finished run, package it, and (only when asked) offer it as a GitHub pull request.

  create    collects one tool's predictions for every sample of a panel from a results folder, fills in checksums, sizes and the run's environment,
            writes submission.json and validates it. Samples the run did not cover are listed as skipped, with the reason.
  package   zips an accepted bundle (the listed files, the manifest and the validation report).
  submit    shows exactly what would become public, and opens a pull request on the submissions repository only after confirmation.

Nothing here runs the submitted tool, scores a prediction or ranks anything.
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_submission as contract  # noqa: E402
import strict_json  # noqa: E402
from benchmark_panels import ROOT, load_manifest, read_tsv, validate as validate_panel  # noqa: E402

PROFILE_FIELDS = {"tool", "tool_version", "tool_source", "output_unit", "license", "contact", "citation", "databases", "parameters",
                  "selection_rule", "submission_id"}
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
REPO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$")
LOCAL_PATH = re.compile(r"(?:\b[A-Za-z]:[\\/]|\\\\[\w.$-]+\\|(?<![\w.:/-])/(?:home|Users|mnt|tmp|var|opt|srv|data|media|root|scratch|work|gpfs|lustre)/)[^\s\"',;]*")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
MAX_PUBLIC_FILE = 50 * 1024 * 1024
CONSENT_EXIT = 21                      # plasbench/exitcodes.py: consent needed, nothing was changed
REPO_SETTING = "PLASBENCH_SUBMISSION_REPO"


class BundleError(ValueError):
    """A plain sentence saying why the step cannot go on."""


# ------------------------------------------------------------------------------------------------------------------------------------ create
def load_profile(path):
    try:
        payload = strict_json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise BundleError(f"cannot read the submission profile {path}: {exc}")
    if not isinstance(payload, dict) or set(payload) - PROFILE_FIELDS:
        unknown = ", ".join(sorted(set(payload) - PROFILE_FIELDS)) if isinstance(payload, dict) else "not a JSON object"
        raise BundleError(f"submission profile {path}: unsupported content ({unknown}); allowed: {', '.join(sorted(PROFILE_FIELDS))}")
    return payload


def panel_release(panel_path):
    """(resolved path, panel, sample IDs) of a valid public panel release."""
    if not Path(panel_path).is_file():
        raise BundleError(f"there is no panel file at {panel_path}")
    report = validate_panel(panel_path)
    if not report["valid"]:
        raise BundleError("the panel release is not valid: " + "; ".join(report["errors"][:5]))
    path, panel = load_manifest(panel_path)
    if panel.get("status") != "public_regression":
        raise BundleError("only a public_regression panel release takes submissions")
    rows, _ = read_tsv(ROOT / panel["cohort_sheet"])
    ids = [row["sample_id"] for row in rows]
    unsafe = [sample for sample in ids if not SAFE_NAME.fullmatch(sample)]
    if unsafe:
        raise BundleError("panel sample IDs cannot be used as folder names: " + ", ".join(unsafe[:5]))
    return path, panel, ids


def registry():
    with open(ROOT / "config" / "tool_capabilities.tsv", newline="", encoding="utf-8") as handle:
        return {row["tool"]: row for row in csv.DictReader(handle, delimiter="\t") if row.get("tool")}


def run_status(results_dir):
    """{(sample, tool): row} from tool_status.tsv; a later row (a rerun) replaces an earlier one."""
    path = Path(results_dir) / "tool_status.tsv"
    if not path.is_file():
        raise BundleError(f"{results_dir} is not a finished run: it has no tool_status.tsv")
    rows, columns = read_tsv(path)
    if not {"sample", "tool", "status"} <= set(columns):
        raise BundleError(f"{path} lacks the sample, tool and status columns")
    return {(row["sample"], row["tool"]): row for row in rows}


def run_manifest(results_dir):
    try:
        payload = json.loads((Path(results_dir) / "run_manifest.json").read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except (OSError, ValueError):
        return {}


def recorded_version(manifest, tool):
    for name in (tool, tool + ".py"):
        text = str(((manifest.get("tools") or {}).get(name) or {}).get("version") or "")
        found = re.search(r"\d+(?:\.\d+)+[A-Za-z0-9.+-]*", text)
        if found:
            return found.group(0)
    return str((manifest.get("method_versions") or {}).get(tool) or "").strip()


def without_local_paths(text):
    return LOCAL_PATH.sub("<local path>", str(text or "")).strip()


def link_run(results_dir, payload, manifest_path, report, notes):
    """Record in the run's folder which bundles were made from it (and in run_manifest.json, when there is one): identities and digests, no paths."""
    entry = {"submission_id": payload["submission_id"], "panel_id": payload["panel_id"], "panel_release": payload["panel_release"],
             "tool_id": payload["tool"]["tool_id"], "submission_sha256": contract.sha256(manifest_path), "created_at": payload["submitted_at"],
             "accepted": bool(report["valid"])}
    try:
        record = results_dir / "submissions.json"
        entries = json.loads(record.read_text(encoding="utf-8")) if record.is_file() else []
        entries.append(entry)
        record.write_bytes((json.dumps(entries, indent=2) + "\n").encode("utf-8"))
        path = results_dir / "run_manifest.json"
        if path.is_file():
            manifest = json.loads(path.read_text(encoding="utf-8"))
            manifest["submissions"] = entries
            path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        notes.append(f"the run folder could not record this bundle: {exc}")


def run_metrics(staging, sample, tool, version, row, fasta):
    """What the run cost and produced for one isolate: run time, peak memory, predicted records and bases. Numbers only, no paths or reads."""
    records = bases = ""
    if fasta.is_file():
        lines = fasta.read_text(encoding="utf-8", errors="replace").splitlines()
        records = sum(line.startswith(">") for line in lines)
        bases = sum(len(line.strip()) for line in lines if not line.startswith(">"))
    whole = lambda value: str(value).strip() if str(value or "").strip().isdigit() else ""
    target = staging / "outputs" / sample / "run_metrics.tsv"
    names = ["runtime_seconds", "peak_rss_kb", "predicted_records", "predicted_bp"]
    values = [whole((row or {}).get("runtime_seconds")), whole((row or {}).get("peak_rss_kb")), str(records), str(bases)]
    target.write_bytes((chr(9).join(names) + chr(10) + chr(9).join(values) + chr(10)).encode("utf-8"))
    return {"path": target.relative_to(staging).as_posix(), "role": "run_metrics", "media_type": "text/tab-separated-values",
            "producer": f"{tool} {version} (PlasBench run record)", "sha256": contract.sha256(target), "size_bytes": target.stat().st_size}


def create(panel_path, results_dir, out, profile):
    """Write a bundle to `out` (new or empty folder). Returns {"manifest", "report", "notes"}."""
    panel_path, panel, ids = panel_release(panel_path)
    results_dir, out = Path(results_dir).resolve(), Path(out).resolve()
    tool = str(profile.get("tool") or "").strip()
    if not SAFE_NAME.fullmatch(tool):
        raise BundleError("name the tool to submit (its ID as it appears in the run, for example mob_recon)")
    source = str(profile.get("tool_source") or "").strip()
    if not contract.IMMUTABLE_SOURCE.fullmatch(source):
        raise BundleError("give an unchangeable tool source: commit:<hex hash>, release:<version tag> or container:<image>@sha256:<digest>")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise BundleError(f"{out} already exists and is not an empty folder; choose a new bundle folder")
    status = run_status(results_dir)
    tools_in_run = sorted({name for _sample, name in status})
    if tool not in tools_in_run:
        raise BundleError(f"the run has no results for {tool}; it holds: {', '.join(tools_in_run) or 'none'}")
    capability = registry().get(tool)
    if capability:
        sys.path.insert(0, str(ROOT / "python"))
        import tool_capabilities
        task = tool_capabilities.evaluation_task(capability)
        if task != panel["evaluation_task"] or capability.get("analysis_track") != panel["analysis_track"]:
            raise BundleError(f"{tool} is a {task} / {capability.get('analysis_track')} tool; this panel is {panel['evaluation_task']} / {panel['analysis_track']}")
        unit = capability["output_unit"]
    else:
        unit = str(profile.get("output_unit") or "").strip()
        if not unit:
            raise BundleError(f"{tool} is not a built-in tool: say what its output is (output unit, for example plasmid_bins)")
    manifest = run_manifest(results_dir)
    version = str(profile.get("tool_version") or "").strip() or recorded_version(manifest, tool)
    if not version:
        raise BundleError(f"the run did not record a version for {tool}; give it with --tool-version")
    notes = []
    declared = manifest.get("benchmark_panel") or {}
    if (declared.get("panel_id"), declared.get("release")) != (panel["panel_id"], panel["release"]):
        notes.append("This run was not declared against this panel release (plasbench run --panel-manifest). Samples are matched by ID only: "
                     "check that they were run on the panel's data.")

    out.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".bundle-", dir=out.parent))
    try:
        results = []
        for sample in ids:
            row = status.get((sample, tool))
            state = (row or {}).get("status", "")
            if state not in ("completed", "reused"):
                results.append({"sample_id": sample, "status": "failed" if state == "failed" else "skipped", "outputs": [],
                                "reason": without_local_paths((row or {}).get("reason")) or ("the tool failed" if state == "failed" else "not part of this run")})
                continue
            fasta, bins = results_dir / sample / f"pred_{tool}.plasmid.fasta", results_dir / sample / f"pred_{tool}.bins.tsv"
            primary = bins if panel["evaluation_task"] == "binning_reconstruction" else fasta
            if not primary.is_file():
                results.append({"sample_id": sample, "status": "failed", "outputs": [],
                                "reason": f"the run reports completion but has no {primary.name}"})
                notes.append(f"{sample}: {primary.name} is missing, so the sample is listed as failed")
                continue
            outputs = []
            for path in [primary] + ([fasta] if primary != fasta and fasta.is_file() else []):
                target = staging / "outputs" / sample / path.name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
                size = target.stat().st_size
                entry = {"path": target.relative_to(staging).as_posix(), "role": unit if path == primary else "predicted_plasmid_sequences",
                         "media_type": "text/x-fasta" if path.suffix == ".fasta" else "text/tab-separated-values",
                         "producer": f"{tool} {version} (PlasBench adapter)", "sha256": contract.sha256(target), "size_bytes": size}
                if not size:
                    entry["empty_prediction"] = True
                outputs.append(entry)
            outputs.append(run_metrics(staging, sample, tool, version, row, fasta))
            results.append({"sample_id": sample, "status": "completed", "outputs": outputs})
        completed = sum(r["status"] == "completed" for r in results)
        if not completed:
            raise BundleError(f"{tool} completed none of the {len(ids)} panel samples in this run; there is nothing to submit")
        if completed < len(ids):
            notes.append(f"{completed} of {len(ids)} panel samples completed; the others are listed with a reason")
        databases = profile.get("databases") or []
        if capability and not databases:
            notes.append("No database is declared. If the tool used one, add it (ID, version, SHA-256): the run does not record a content checksum.")
        platform = manifest.get("platform") or {}
        if not platform:
            notes.append("The run has no run_manifest.json platform record; this computer's system and Python were recorded instead")
        now = datetime.now(timezone.utc)
        payload = {
            "schema_version": contract.SCHEMA_VERSION,
            "submission_id": str(profile.get("submission_id") or f"{tool}-{panel['panel_id']}-{now:%Y%m%dT%H%M%SZ}"),
            "panel_id": panel["panel_id"], "panel_release": panel["release"], "task": panel["evaluation_task"], "analysis_track": panel["analysis_track"],
            "evaluation": {"selection_rule": str(profile.get("selection_rule") or declared.get("selection_rule")
                                                 or "every panel sample; those the run did not complete are listed with a reason"), "sample_ids": ids},
            "tool": {"tool_id": tool, "version": version, "source": source, "output_unit": unit},
            "parameters": profile.get("parameters") or {}, "databases": databases,
            "runtime_environment": {"os": str(platform.get("system") or sys.platform), "python": str(platform.get("python") or sys.version).split()[0],
                                    "container_image": str((manifest.get("container") or {}).get("image") or "host")},
            "submitted_at": now.isoformat(timespec="seconds"), "results": results,
        }
        for key in ("license", "contact", "citation"):
            if str(profile.get(key) or "").strip():
                payload[key] = str(profile[key]).strip()
        (staging / "submission.json").write_bytes((json.dumps(payload, indent=2) + "\n").encode("utf-8"))
        if out.exists():
            out.rmdir()
        staging.rename(out)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    report = contract.validate(out / "submission.json", panel_path=panel_path)
    link_run(results_dir, payload, out / "submission.json", report, notes)
    return {"manifest": str(out / "submission.json"), "report": report, "notes": notes}


# ------------------------------------------------------------------------------------------------------------------------------------ package
def accepted(manifest_path, panel_path):
    manifest_path = Path(manifest_path).resolve()
    report = contract.validate(manifest_path, panel_path=panel_path)
    if not report["valid"]:
        raise BundleError("the bundle is not accepted yet:\n" + contract.render_text(report))
    files = [manifest_path.name] + report["output_files"]
    return manifest_path, report, files


def package(manifest_path, panel_path, out=None):
    manifest_path, report, files = accepted(manifest_path, panel_path)
    bundle = manifest_path.parent
    out = Path(out).resolve() if out else bundle.parent / f"{report['submission_id'].replace(':', '_')}.zip"
    if out.exists():
        raise BundleError(f"{out} already exists; choose another name or remove it")
    if bundle == out.parent or bundle in out.parents:
        raise BundleError("write the archive outside the bundle folder")
    out.parent.mkdir(parents=True, exist_ok=True)
    partial = out.with_name(out.name + ".partial")
    entries = {name: (bundle / name).read_bytes for name in files}
    entries["validation.json"] = lambda: (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8")
    try:
        with zipfile.ZipFile(partial, "w") as archive:
            for name in sorted(entries):
                info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))   # fixed, so the same bundle gives the same archive
                info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
                archive.writestr(info, entries[name]())
        partial.replace(out)
    finally:
        partial.unlink(missing_ok=True)
    return {"archive": str(out), "sha256": contract.sha256(out), "files": sorted(entries), "report": report}


# ------------------------------------------------------------------------------------------------------------------------------------ submit
def local_setting(name, path=None):
    """The value of `export NAME="value"` in config/local.env, or ''."""
    try:
        text = Path(path or ROOT / "config" / "local.env").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    found = re.findall(rf"""(?m)^\s*(?:export\s+)?{name}=["']?([^"'\s#]*)""", text)
    return found[-1] if found else ""


def submissions_repo(given=None):
    repo = str(given or os.environ.get(REPO_SETTING, "") or local_setting(REPO_SETTING)).strip()
    if not repo:
        raise BundleError(f"no submissions repository is set: pass --repo owner/name or set {REPO_SETTING} (Settings, or config/local.env)")
    if not REPO_RE.fullmatch(repo) or repo.endswith((".git", ".")):
        raise BundleError("the submissions repository is written owner/name")
    return repo


def privacy_findings(bundle, files, payload):
    """Things that would become public and probably should not: local paths and e-mail addresses (the declared contact is expected)."""
    found = []
    contact = str(payload.get("contact") or "")
    for name in files:
        path = bundle / name
        if path.stat().st_size > MAX_PUBLIC_FILE:
            found.append(f"{name}: larger than {MAX_PUBLIC_FILE // (1024 * 1024)} MiB, too large for the repository")
            continue
        text = path.read_bytes().decode("utf-8", "replace").replace("\\\\", "\\")
        for pattern, label in ((LOCAL_PATH, "a local file path"), (EMAIL, "an e-mail address")):
            hits = [m.group(0) for m in pattern.finditer(text) if not (pattern is EMAIL and m.group(0) in contact)]
            if hits:
                found.append(f"{name}: contains {label} ({hits[0][:60]})")
    return found


def plan_submission(manifest_path, panel_path, repo=None):
    manifest_path, report, files = accepted(manifest_path, panel_path)
    payload = strict_json.loads(manifest_path.read_text(encoding="utf-8"))
    if not payload.get("license"):
        raise BundleError("a public submission needs a license: add \"license\" to submission.json (for example CC-BY-4.0)")
    findings = privacy_findings(manifest_path.parent, files, payload)
    if findings:
        raise BundleError("not submitted, because this would become public:\n  " + "\n  ".join(findings) + "\nRemove it (and update the checksums), then try again.")
    sid = payload["submission_id"].replace(":", "_")
    return {"repo": submissions_repo(repo), "submission_id": payload["submission_id"], "branch": f"submission/{sid}",
            "destination": f"submissions/{payload['panel_id']}/{payload['panel_release']}/{sid}",
            "files": [{"path": name, "size_bytes": (manifest_path.parent / name).stat().st_size} for name in files],
            "bundle": str(manifest_path.parent), "tool": payload["tool"], "license": payload["license"], "contact": payload.get("contact", ""),
            "panel": f"{payload['panel_id']} {payload['panel_release']}", "results": report["results_count"]}


def render_plan(plan):
    lines = [f"This would be published in https://github.com/{plan['repo']} as a pull request. Treat it as public and permanent.", "",
             f"  submission : {plan['submission_id']}", f"  panel      : {plan['panel']}",
             f"  tool       : {plan['tool']['tool_id']} {plan['tool']['version']} ({plan['tool']['source']})",
             f"  license    : {plan['license']}", f"  contact    : {plan['contact'] or 'none given'}",
             "  your GitHub account name is shown on the pull request and the commit carries your git name and e-mail", f"  folder     : {plan['destination']}/", "  files:"]
    lines += [f"    {item['path']}  ({item['size_bytes']} bytes)" for item in plan["files"]]
    return "\n".join(lines)


def _run(argv, cwd=None):
    done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=600)
    return done.returncode, done.stdout.strip(), done.stderr.strip()


def publish(plan, run=_run, gh=None, git=None):
    """Clone the submissions repository, add the bundle on a branch, push it (to a fork when you do not own the repository) and open the pull request."""
    gh, git = gh or shutil.which("gh"), git or shutil.which("git")
    if not gh or not git:
        raise BundleError("submitting needs git and the GitHub CLI (gh): plasbench install-git, and https://cli.github.com/ ; "
                          "or send the archive from `plasbench submission package` by hand")

    def step(what, argv, cwd=None):
        code, out, err = run(argv, cwd)
        if code:
            raise BundleError(f"{what} failed: {(err or out or 'no message')[-600:]}")
        return out

    repo = plan["repo"]
    owner, name = repo.split("/", 1)
    login = step("checking your GitHub sign-in (run `gh auth login`)", [gh, "api", "user", "--jq", ".login"])
    credentials = ["-c", "credential.helper=", "-c", f"credential.helper=!\"{Path(gh).as_posix()}\" auth git-credential"]
    with tempfile.TemporaryDirectory(prefix="pb-submit-") as work:
        clone = Path(work) / "repo"
        step("reading the submissions repository", [gh, "repo", "clone", repo, str(clone), "--", "--depth", "1"])
        destination = clone / plan["destination"]
        if destination.exists():
            raise BundleError(f"{plan['destination']} is already in the repository; give the submission a new submission_id")
        head, remote = plan["branch"], "origin"
        if login.lower() != owner.lower():
            step("forking the repository", [gh, "repo", "fork", repo, "--clone=false"])
            step("adding your fork", [git, "remote", "add", "fork", f"https://github.com/{login}/{name}.git"], clone)
            head, remote = f"{login}:{plan['branch']}", "fork"
        step("creating the branch", [git, "checkout", "-b", plan["branch"]], clone)
        for item in plan["files"]:
            target = destination / item["path"]
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(Path(plan["bundle"]) / item["path"], target)
        # autocrlf off: the checksums are of these bytes
        step("adding the files", [git, "-c", "core.autocrlf=false", "add", "--force", "--", plan["destination"]], clone)
        title = f"Submission: {plan['tool']['tool_id']} {plan['tool']['version']} on {plan['panel']}"
        step("committing (set git user.name and user.email if asked)", [git, "commit", "-m", title], clone)
        step("pushing the branch", [git, *credentials, "push", remote, plan["branch"]], clone)
        body = (f"Panel: {plan['panel']}\nTool source: {plan['tool']['source']}\nLicense: {plan['license']}\nSample results: {plan['results']}\n\n"
                "Prepared with `plasbench submission submit`. Passing validation does not mean scored or ranked.")
        return step("opening the pull request", [gh, "pr", "create", "--repo", repo, "--head", head, "--title", title, "--body", body], clone)


def submit(manifest_path, panel_path, repo=None, yes=False, dry_run=False, ask=None, run=_run, gh=None, git=None):
    """Exit status: 0 submitted (or dry run), 21 not confirmed."""
    plan = plan_submission(manifest_path, panel_path, repo)
    print(render_plan(plan))
    if dry_run:
        print("\nDry run: nothing was sent.")
        return 0
    if not yes:
        if ask is None and sys.stdin is not None and sys.stdin.isatty():
            ask = input
        if ask is None or ask("\nType 'submit' to publish this (anything else cancels): ").strip() != "submit":
            print("\nNothing was sent. To publish it, run the same command with --yes.")
            return CONSENT_EXIT
    from plasbench_common import net_require
    net_require(["github"], action="Submitting results")
    print(f"\nPull request opened: {publish(plan, run=run, gh=gh, git=git)}")
    return 0


# ------------------------------------------------------------------------------------------------------------------------------------ command line
def _pairs(values, parts, label):
    out = []
    for value in values or []:
        pieces = value.split("=", parts - 1)
        if len(pieces) != parts or not all(p.strip() for p in pieces):
            raise BundleError(f"{label}: write it as {'=<'.join(['<name>'] + ['value>'] * (parts - 1))}, got '{value}'")
        out.append([p.strip() for p in pieces])
    return out


def profile_from(args):
    profile = load_profile(args.profile) if args.profile else {}
    for key in ("tool", "tool_version", "tool_source", "output_unit", "license", "contact", "citation", "selection_rule", "submission_id"):
        if getattr(args, key, None):
            profile[key] = getattr(args, key)
    if args.database:
        profile["databases"] = [dict(zip(("database_id", "version", "sha256"), p)) for p in _pairs(args.database, 3, "--database ID=VERSION=SHA256")]
    if args.param:
        profile["parameters"] = dict(_pairs(args.param, 2, "--param NAME=VALUE"))
    return profile


def default_bundle_dir(profile, panel_path):
    _path, panel, _ids = panel_release(panel_path)
    return ROOT / "submissions" / f"{profile.get('tool') or 'tool'}-{panel['panel_id']}-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}"


def add_profile_arguments(parser):
    parser.add_argument("--results-dir", type=Path, help="Results folder of the finished run.")
    parser.add_argument("--tool", help="Tool ID as it appears in the run (for example mob_recon).")
    parser.add_argument("--tool-source", help="commit:<hash>, release:<tag> or container:<image>@sha256:<digest>.")
    parser.add_argument("--tool-version", help="Default: the version the run recorded.")
    parser.add_argument("--output-unit", help="Only for a tool that is not built in.")
    parser.add_argument("--license", help="License of the submitted files (required to publish), for example CC-BY-4.0.")
    parser.add_argument("--contact", help="Public contact for the submission.")
    parser.add_argument("--citation", help="How to cite the tool or the run.")
    parser.add_argument("--database", action="append", help="ID=VERSION=SHA256 of a database the tool used (repeatable).")
    parser.add_argument("--param", action="append", help="NAME=VALUE of a non-default tool parameter (repeatable).")
    parser.add_argument("--selection-rule", help="How the samples were chosen.")
    parser.add_argument("--submission-id", help="Default: made from the tool, panel and time.")
    parser.add_argument("--profile", type=Path, help="JSON file holding the options above, to reuse them.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="action", required=True)
    make = sub.add_parser("create")
    make.add_argument("--panel", type=Path, required=True)
    make.add_argument("--out", type=Path)
    add_profile_arguments(make)
    pack = sub.add_parser("package")
    pack.add_argument("manifest", type=Path)
    pack.add_argument("--panel", type=Path, required=True)
    pack.add_argument("--out", type=Path)
    send = sub.add_parser("submit")
    send.add_argument("manifest", type=Path, nargs="?", help="An existing bundle's submission.json; omit to create one from --results-dir.")
    send.add_argument("--panel", type=Path, required=True)
    send.add_argument("--out", type=Path, help="Bundle folder to create (with --results-dir).")
    send.add_argument("--repo", help=f"Submissions repository, owner/name (default: {REPO_SETTING}).")
    send.add_argument("--yes", action="store_true", help="Publish without asking: you have checked what becomes public.")
    send.add_argument("--dry-run", action="store_true", help="Show what would be published and stop.")
    add_profile_arguments(send)
    args = parser.parse_args(argv)
    try:
        if args.action == "package":
            done = package(args.manifest, args.panel, args.out)
            print(f"Wrote {done['archive']}\nSHA-256 {done['sha256']}\n{len(done['files'])} file(s). Nothing was sent anywhere.")
            return 0
        manifest = getattr(args, "manifest", None)
        if manifest is None:
            if not args.results_dir:
                raise BundleError("give --results-dir (a finished run) to create a bundle")
            profile = profile_from(args)
            done = create(args.panel, args.results_dir, args.out or default_bundle_dir(profile, args.panel), profile)
            print(f"Bundle: {Path(done['manifest']).parent}")
            for note in done["notes"]:
                print(f"Note: {note}")
            print(contract.render_text(done["report"]))
            if not done["report"]["valid"]:
                return contract.REJECTED_EXIT
            manifest = done["manifest"]
        if args.action == "submit":
            print()
            return submit(manifest, args.panel, args.repo, yes=args.yes, dry_run=args.dry_run)
        return 0
    except BundleError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
