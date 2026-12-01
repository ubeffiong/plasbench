#!/usr/bin/env python3
"""The intake check of a submissions repository: a pull request adds exactly one new submission folder, and the folder meets the rules.

Reads files only. A changed or removed earlier file, a file outside submissions/, more than one submission, a folder whose name or place disagrees
with its manifest, a license that is not accepted, missing attribution, an oversized file, or anything the validator or the privacy screen
rejects fails the check. With --maintenance (the curator's own pull requests) changes that do not touch submissions/ pass.

A pull request can edit the workflow that runs this, so a passing check is never enough on its own: the curator reviews what changed, and
python/sync_submissions.py validates every accepted folder again before it is listed.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark_policy  # noqa: E402
import benchmark_submission as contract  # noqa: E402
import strict_json  # noqa: E402
from benchmark_panels import ROOT  # noqa: E402
from submission_bundle import privacy_findings  # noqa: E402


def changed_files(repo, base):
    done = subprocess.run(["git", "-C", str(repo), "diff", "--no-renames", "--name-status", "-z", f"{base}...HEAD"], capture_output=True, text=True)
    if done.returncode:
        raise ValueError(f"cannot compare with {base}: {done.stderr.strip()}")
    parts = done.stdout.split("\0")
    return [(parts[i], parts[i + 1]) for i in range(0, len(parts) - 1, 2)]


def folder_problems(repo, panel_id, release, folder_name):
    """(problems, payload or None) for submissions/<panel_id>/<release>/<folder_name>: the rules a listed submission must meet."""
    repo = Path(repo).resolve()
    label = f"submissions/{panel_id}/{release}/{folder_name}"
    folder = repo / label
    if any(part.is_symlink() for part in (folder, folder.parent, folder.parent.parent)):
        return [f"{label}: symbolic links are not accepted"], None
    panel = ROOT / "cohorts" / "panels" / panel_id / release / "panel.json"
    if not panel.is_file() or ROOT.resolve() not in panel.resolve().parents:
        return [f"{label}: this PlasBench version has no panel {panel_id} {release}"], None
    limit = int(benchmark_policy.value("max_submission_file_mib")) * 1024 * 1024
    large = [p.relative_to(repo).as_posix() for p in folder.rglob("*") if p.is_file() and p.stat().st_size > limit]
    if large:
        return [f"{name}: larger than the {limit // (1024 * 1024)} MiB limit" for name in large], None
    manifest = folder / "submission.json"
    report = contract.validate(manifest, panel_path=panel)
    if not report["valid"]:
        return [f"{label}:\n{contract.render_text(report)}"], None
    payload = strict_json.loads(manifest.read_text(encoding="utf-8"))
    problems = []
    if folder_name != payload["submission_id"].replace(":", "_"):
        problems.append(f"{label}: the folder must be named after submission_id {payload['submission_id']}")
    accepted = benchmark_policy.value("accepted_submission_licenses").split(",")
    if benchmark_policy.value("submission_license_required") == "yes" and payload.get("license") not in accepted:
        problems.append(f"{label}: license must be one of {', '.join(accepted)}")
    if not (str(payload.get("contact") or "").strip() or str(payload.get("citation") or "").strip()):
        problems.append(f"{label}: a contact or a citation is required")
    problems += [f"{label}: {item}" for item in privacy_findings(manifest.parent, ["submission.json"] + report["output_files"], payload)]
    return problems, payload


ORIGIN_FIELDS = {"submission_id", "received_via", "submitter", "source_sha256", "added_on", "permission_to_publish", "doi"}
ZENODO_DOI = re.compile(r"^10\.5281/zenodo\.\d+$")


def origin_problems(repo, name):
    """(problems, record) of origins/<name>.json: where a submission the curator added came from."""
    label = f"origins/{name}.json"
    path = Path(repo) / label
    try:
        if path.is_symlink() or path.stat().st_size > 64 * 1024:
            raise ValueError("not a small regular file")
        record = strict_json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(record, dict) or set(record) - ORIGIN_FIELDS or any(not isinstance(v, str) or not v.strip() for v in record.values()):
            raise ValueError("unknown or blank field")
        missing = ORIGIN_FIELDS - {"doi"} - set(record)
        if missing:
            raise ValueError("missing " + ", ".join(sorted(missing)))
        if record["submission_id"].replace(":", "_") != name:
            raise ValueError("it names another submission")
        if record["received_via"] not in ("zenodo", "email", "other"):
            raise ValueError("received_via must be zenodo, email or other")
        if (record["received_via"] == "zenodo") != ("doi" in record) or ("doi" in record and not ZENODO_DOI.fullmatch(record["doi"])):
            raise ValueError("a Zenodo submission, and only that, names its 10.5281/zenodo DOI")
        if "@" in "".join(record.values()):
            raise ValueError("no e-mail addresses in this public record")
    except (OSError, UnicodeError, ValueError) as exc:
        return [f"{label}: {exc}"], None
    return [], record


def check(repo, changes, maintenance=False):
    """Problems of a list of (git status, path) changes in the submissions repository `repo`; [] when acceptable."""
    if maintenance and changes and not any(Path(name).as_posix().split("/")[0] in ("submissions", "origins") for _status, name in changes):
        return []
    repo, problems, folders, origins = Path(repo).resolve(), [], set(), []
    for status, name in changes:
        parts = Path(name).as_posix().split("/")
        if maintenance and status == "A" and len(parts) == 2 and parts[0] == "origins" and parts[1].endswith(".json"):
            origins.append(parts[1][:-5])
        elif status != "A":
            problems.append(f"{name}: only new files may be submitted (this one is {status})")
        elif len(parts) < 5 or parts[0] != "submissions":
            problems.append(f"{name}: files belong in submissions/<panel>/<release>/<submission_id>/")
        else:
            folders.add(tuple(parts[1:4]))
            path = repo / name
            if path.is_symlink() or not path.is_file():
                problems.append(f"{name}: not a regular file")
    if not changes:
        problems.append("the pull request adds no submission")
    if len(folders) > 1:
        problems.append(f"one submission per pull request; this one adds {len(folders)}")
    if origins and [f[2] for f in folders] != origins:
        problems.append("an origin record must be for the one submission this change adds")
    if problems:
        return problems
    for name in origins:
        problems += origin_problems(repo, name)[0]
    for parts in sorted(folders):
        problems += folder_problems(repo, *parts)[0]
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", type=Path, required=True, help="Checkout of the submissions repository.")
    parser.add_argument("--base", required=True, help="Commit the pull request is based on.")
    parser.add_argument("--maintenance", action="store_true", help="The author maintains the repository: allow changes that do not touch submissions/.")
    args = parser.parse_args(argv)
    try:
        problems = check(args.repo, changed_files(args.repo, args.base), args.maintenance)
    except (OSError, ValueError, KeyError) as exc:
        problems = [str(exc)]
    if problems:
        print("REJECTED:\n" + "\n".join(problems))
        return 1
    print("The check passed. Passing does not mean accepted, scored or ranked: the curator reviews every pull request.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
