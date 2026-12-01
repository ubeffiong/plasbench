#!/usr/bin/env python3
"""For the curator: add a submission that did not arrive as a pull request (a Zenodo record, or a zip sent to you) to the submissions repository.

  1. takes a local zip, or downloads the zip of one Zenodo record version and checks it against Zenodo's size and checksum;
  2. verifies it exactly as `submission ingest` does, and keeps the read-only copy in your intake archive;
  3. writes the one submission folder and a record of where it came from into your checkout of the repository, and runs the repository's check;
  4. with --open-pr, shows what becomes public and, after confirmation, opens the pull request from your own account.

You must have the contributor's permission to publish (--permission-confirmed). Nothing submitted is ever run.
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_submission_pr  # noqa: E402
import strict_json  # noqa: E402
import submission_intake as intake  # noqa: E402
import sync_submissions  # noqa: E402
from benchmark_panels import ROOT  # noqa: E402
from submission_bundle import CONSENT_EXIT, BundleError  # noqa: E402

DOI = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:)?(10\.5281/zenodo\.(\d+))$", re.IGNORECASE)
RECORD_URL = re.compile(r"^https://zenodo\.org/(?:records|record)/(\d+)(?:[/?#].*)?$")
SAFE_PART = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
MAX_BYTES = intake.MAX_ZIP_BYTES
VIA = ("zenodo", "email", "other")


# ------------------------------------------------------------------------------------------------------------------------------------ source
def zenodo_record_id(source):
    """The record number of a Zenodo DOI or record address, or None when the source is neither."""
    found = DOI.match(source.strip())
    if found:
        return found.group(2)
    found = RECORD_URL.match(source.strip())
    return found.group(1) if found else None


def _open(url):
    import urllib.request
    response = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "PlasBench-submission-intake"}), timeout=60)
    final = urlsplit(response.geturl())
    if final.scheme != "https" or not (final.hostname == "zenodo.org" or str(final.hostname).endswith(".zenodo.org")):
        response.close()
        raise BundleError(f"Zenodo redirected somewhere else ({final.hostname}); nothing was downloaded")
    return response


def fetch_zenodo(record_id, folder, file_name=None, opener=None):
    """Download the submission zip of one record version. Returns (path, origin facts)."""
    opener = opener or _open
    try:
        with opener(f"https://zenodo.org/api/records/{record_id}") as response:
            record = strict_json.loads(response.read(4 * 1024 * 1024).decode("utf-8"))
        if str(record.get("id")) != str(record_id):
            raise BundleError(f"{record_id} is not one version of a record (a 'cite all versions' DOI?): give the DOI of the exact version")
        files = [f for f in record.get("files") or [] if str(f.get("key", "")).lower().endswith(".zip")]
        if file_name:
            files = [f for f in files if f["key"] == file_name]
        if len(files) != 1:
            names = ", ".join(str(f.get("key")) for f in record.get("files") or []) or "none"
            raise BundleError(f"the record must have exactly one .zip to take (name it with --file); it holds: {names}")
        entry = files[0]
        size, checksum, link = int(entry["size"]), str(entry["checksum"]), str(entry["links"]["self"])
        algorithm, _sep, expected = checksum.partition(":")
        if algorithm not in ("md5", "sha256", "sha512") or not expected:
            raise BundleError(f"the record gives no checksum this tool can verify ({checksum})")
        if not link.startswith("https://zenodo.org/"):
            raise BundleError(f"the record points its file somewhere else: {link[:100]}")
        if not 0 < size <= MAX_BYTES:
            raise BundleError(f"the file is {size} bytes; the limit is {MAX_BYTES}")
        target = Path(folder) / "submission.zip"
        digest, read = hashlib.new(algorithm), 0
        with opener(link) as response, open(target, "wb") as handle:
            for block in iter(lambda: response.read(1024 * 1024), b""):
                read += len(block)
                if read > size:
                    raise BundleError("the download is larger than the record says")
                digest.update(block)
                handle.write(block)
        if read != size or digest.hexdigest() != expected.lower():
            raise BundleError("the downloaded file does not match the record's size and checksum; try again")
        license_id = str(((record.get("metadata") or {}).get("license") or {}).get("id") or "")
        return target, {"doi": str(record.get("doi") or f"10.5281/zenodo.{record_id}"), "zenodo_license": license_id}
    except BundleError:
        raise
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise BundleError(f"cannot read Zenodo record {record_id}: {exc}")


def panel_of(archive):
    """The panel.json the zip's manifest names, from this PlasBench."""
    try:
        with zipfile.ZipFile(archive) as handle:
            info = handle.getinfo("submission.json")
            if info.file_size > 16 * 1024 * 1024:
                raise BundleError("submission.json is too large")
            payload = strict_json.loads(handle.read(info).decode("utf-8"))
        panel_id, release = str(payload["panel_id"]), str(payload["panel_release"])
    except KeyError as exc:
        raise BundleError(f"the zip must hold submission.json at its top level, naming its panel (missing {exc})")
    except (zipfile.BadZipFile, OSError, ValueError, TypeError, UnicodeError, RuntimeError) as exc:
        raise BundleError(f"cannot read the submission zip: {exc}")
    path = ROOT / "cohorts" / "panels" / panel_id / release / "panel.json"
    if not SAFE_PART.fullmatch(panel_id) or not SAFE_PART.fullmatch(release) or not path.is_file():
        raise BundleError(f"this PlasBench has no panel {panel_id} {release}")
    return path


# ------------------------------------------------------------------------------------------------------------------------------------ repository
def _run(argv, cwd=None):
    done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=600)
    return done.returncode, done.stdout.strip(), done.stderr.strip()


def _step(run, what, argv, cwd):
    code, out, err = run(argv, cwd)
    if code:
        raise BundleError(f"{what} failed: {(err or out or 'no message')[-600:]}")
    return out


def prepare(source, checkout, submitter, via=None, file_name=None, archive=None, opener=None, today=None):
    """Verify the submission and write it into the checkout. Returns the plan; on any refusal the checkout is left as it was."""
    checkout = Path(checkout).resolve()
    if not (checkout / "submissions").is_dir() or not (checkout / "WITHDRAWN.tsv").is_file():
        raise BundleError(f"{checkout} is not a checkout of the submissions repository (submissions/ and WITHDRAWN.tsv)")
    submitter = " ".join(str(submitter or "").split())
    if not submitter or "@" in submitter or len(submitter) > 120:
        raise BundleError("--submitter is the public name of who made the results (no e-mail address, at most 120 characters)")
    record_id = zenodo_record_id(str(source))
    with tempfile.TemporaryDirectory(prefix="pb-add-", ignore_cleanup_errors=True) as temporary:
        facts = {}
        if record_id:
            via = "zenodo"
            if opener is None:
                from plasbench_common import net_require
                net_require(["zenodo"], action="Downloading the submission from Zenodo")
            package, facts = fetch_zenodo(record_id, temporary, file_name, opener)
        else:
            if str(source).lower().startswith(("http:", "https:", "ftp:")):
                raise BundleError("only Zenodo records are downloaded; for anything else, download the zip yourself and give its path")
            package = Path(source).expanduser().resolve()
            if package.suffix.lower() != ".zip" or not package.is_file():
                raise BundleError(f"give a .zip file or a Zenodo DOI: {source}")
            via = via or "other"
        if via not in VIA or (via == "zenodo") != bool(record_id):
            raise BundleError("--received-via is email or other for a file (zenodo is set from a DOI)")
        panel = panel_of(package)
        taken = intake.ingest(package, panel, archive or ROOT / "submissions" / "archive", actor="curator")
        stored = Path(taken["folder"])
        payload = strict_json.loads((stored / "submission.json").read_text(encoding="utf-8"))
        source_sha = intake.contract.sha256(package)
    sid = payload["submission_id"]
    name = sid.replace(":", "_")
    listed, _skipped = sync_submissions.collect(checkout)
    if sid in sync_submissions.withdrawn(checkout):
        raise BundleError(f"{sid} was withdrawn; a corrected submission needs a new ID")
    relative = f"submissions/{payload['panel_id']}/{payload['panel_release']}/{name}"
    origin = f"origins/{name}.json"
    if (checkout / relative).exists() or (checkout / origin).exists() or any(row["submission_id"] == sid for row in listed):
        raise BundleError(f"{sid} is already in the repository")
    files = json.loads((stored / "intake.json").read_text(encoding="utf-8"))["files"]
    if any(row["digest"] == intake.content_digest(stored, files) for row in listed):
        raise BundleError("the same content is already in the repository under another ID")
    try:
        for item in files:
            target = checkout / relative / item
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(stored / item, target)
        record = {"submission_id": sid, "received_via": via, "submitter": submitter, "source_sha256": source_sha,
                  "added_on": (today or date.today()).isoformat(), "permission_to_publish": "confirmed by the curator"}
        if facts.get("doi"):
            record["doi"] = facts["doi"]
        (checkout / "origins").mkdir(exist_ok=True)
        (checkout / origin).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        changes = [("A", p.relative_to(checkout).as_posix()) for p in (checkout / relative).rglob("*") if p.is_file()] + [("A", origin)]
        problems = check_submission_pr.check(checkout, changes, maintenance=True)
        if problems:
            raise BundleError("the repository's check rejects it, so nothing was added:\n" + "\n".join(problems))
    except BaseException:
        shutil.rmtree(checkout / relative, ignore_errors=True)
        (checkout / origin).unlink(missing_ok=True)
        raise
    warnings = []
    zenodo_license = facts.get("zenodo_license", "").lower()
    if zenodo_license and zenodo_license != str(payload.get("license", "")).lower():
        warnings.append(f"the Zenodo record states license {zenodo_license} but the submission states {payload.get('license')}: resolve this with the contributor")
    return {"submission_id": sid, "branch": f"add/{name}", "folder": relative, "origin": origin, "record": record, "files": sorted(c[1] for c in changes),
            "title": f"Submission: {payload['tool']['tool_id']} {payload['tool']['version']} on {payload['panel_id']} {payload['panel_release']}",
            "license": payload.get("license", ""), "archive_copy": str(stored), "warnings": warnings}


def render_plan(plan):
    record = plan["record"]
    lines = [f"Verified: {plan['submission_id']}", f"  from      : {record['received_via']}" + (f" ({record['doi']})" if record.get("doi") else ""),
             f"  submitter : {record['submitter']}", f"  license   : {plan['license']}", f"  archive   : {plan['archive_copy']}", "  adds to the repository:"]
    lines += [f"    {name}" for name in plan["files"]]
    return "\n".join(lines + [f"WARNING: {item}" for item in plan["warnings"]])


def open_pull_request(plan, checkout, run=_run, gh=None, git=None):
    gh, git = gh or shutil.which("gh"), git or shutil.which("git")
    if not gh or not git:
        raise BundleError("opening the pull request needs git and the GitHub CLI (gh)")
    start = _step(run, "reading the current branch", [git, "rev-parse", "--abbrev-ref", "HEAD"], checkout)
    _step(run, "creating the branch", [git, "checkout", "-b", plan["branch"]], checkout)
    try:
        _step(run, "adding the files", [git, "-c", "core.autocrlf=false", "add", "--force", "--", plan["folder"], plan["origin"]], checkout)
        _step(run, "committing", [git, "commit", "-m", plan["title"], "--", plan["folder"], plan["origin"]], checkout)
        _step(run, "pushing the branch", [git, "push", "-u", "origin", plan["branch"]], checkout)
        record = plan["record"]
        body = (f"Added by the curator.\nSubmitter: {record['submitter']}\nReceived: {record['received_via']}" + (f" ({record['doi']})" if record.get("doi") else "")
                + f"\nLicense: {plan['license']}\nPermission to publish: confirmed by the curator.\nAccepted does not mean scored or ranked.")
        return _step(run, "opening the pull request", [gh, "pr", "create", "--base", start, "--head", plan["branch"], "--title", plan["title"], "--body", body], checkout)
    finally:
        run([git, "checkout", start], checkout)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", help="A submission .zip, or a Zenodo version DOI or record address.")
    parser.add_argument("--checkout", type=Path, required=True, help="Your clean checkout of the submissions repository, on its main branch.")
    parser.add_argument("--submitter", required=True, help="Public name of who made the results.")
    parser.add_argument("--permission-confirmed", action="store_true", help="You hold the contributor's permission to publish under the stated license.")
    parser.add_argument("--received-via", choices=VIA, help="How a file reached you (default: other).")
    parser.add_argument("--file", help="Which .zip of a Zenodo record, when it holds several.")
    parser.add_argument("--archive", type=Path, help="Intake archive (default: submissions/archive).")
    parser.add_argument("--open-pr", action="store_true", help="Also commit, push and open the pull request, after confirmation.")
    parser.add_argument("--yes", action="store_true", help="With --open-pr: do not ask.")
    args = parser.parse_args(argv)
    try:
        if not args.permission_confirmed:
            raise BundleError("confirm that you hold the contributor's written permission to publish: --permission-confirmed")
        checkout = args.checkout.resolve()
        git = shutil.which("git")
        if args.open_pr:
            if not git:
                raise BundleError("--open-pr needs git")
            if _step(_run, "reading the checkout", [git, "status", "--porcelain"], checkout):
                raise BundleError("the checkout has uncommitted changes; start from a clean one")
            if _step(_run, "reading the current branch", [git, "rev-parse", "--abbrev-ref", "HEAD"], checkout) != "main":
                raise BundleError("switch the checkout to its main branch first")
        plan = prepare(args.source, checkout, args.submitter, args.received_via, args.file, args.archive)
        print(render_plan(plan))
        if not args.open_pr:
            print(f"\nWritten into {checkout}; nothing was sent. Review it, then commit it on a branch and open a pull request.")
            return 0
        if not args.yes:
            typed = input("\nType 'add' to publish this in a pull request (anything else leaves it local): ").strip() if sys.stdin and sys.stdin.isatty() else ""
            if typed != "add":
                print(f"\nNothing was sent. The files are in {checkout}; run `git -C <checkout> clean` on them to discard, or add --yes after reviewing.")
                return CONSENT_EXIT
        from plasbench_common import net_require
        net_require(["github"], action="Opening the pull request")
        print(f"\nPull request opened: {open_pull_request(plan, checkout)}")
        return 0
    except BundleError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
