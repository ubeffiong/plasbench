#!/usr/bin/env python3
"""Write a ready-to-push submissions repository from docs/submissions-repo-template, pinned to one PlasBench commit and one curator.

It creates files on this computer only. Creating the repository on GitHub and protecting its branch are separate steps, printed at the end.
"""
import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "docs" / "submissions-repo-template"
SHA = re.compile(r"^[0-9a-f]{40}$")
LOGIN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
REPOSITORY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$")


def commit_has_validator(ref, root=ROOT):
    """True/False when this checkout knows the commit, None when it cannot tell."""
    try:
        known = subprocess.run(["git", "-C", str(root), "cat-file", "-e", f"{ref}^{{commit}}"], capture_output=True, timeout=30)
        if known.returncode:
            return None
        return all(subprocess.run(["git", "-C", str(root), "cat-file", "-e", f"{ref}:python/{name}"], capture_output=True, timeout=30).returncode == 0
                   for name in ("check_submission_pr.py", "benchmark_submission.py"))
    except (OSError, subprocess.TimeoutExpired):
        return None


def make(out, plasbench_ref, curator, repository, plasbench_repository="ubeffiong/plasbench", submissions_address=""):
    out = Path(out).resolve()
    if not SHA.fullmatch(plasbench_ref):
        raise ValueError("--plasbench-ref is the full 40-character commit hash (a branch or tag could change under the check)")
    if not LOGIN.fullmatch(curator):
        raise ValueError("--curator is a GitHub user name")
    for value in (repository, plasbench_repository):
        if not REPOSITORY.fullmatch(value):
            raise ValueError(f"a repository is written owner/name: {value}")
    address = " ".join(str(submissions_address).split())
    if address and (len(address) > 200 or any(c in address for c in "<>`*|")):
        raise ValueError("--submissions-address is a plain address or form link")
    if commit_has_validator(plasbench_ref) is False:
        raise ValueError(f"commit {plasbench_ref[:12]} does not hold the validator; pin a commit made after it was added")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ValueError(f"{out} already exists and is not an empty folder")
    shutil.copytree(TEMPLATE, out, dirs_exist_ok=True)
    replacements = {"PLASBENCH_REF": plasbench_ref, "PLASBENCH_REPOSITORY": plasbench_repository, "CURATOR/REPOSITORY": repository,
                    "SUBMISSIONS_ADDRESS": address or "not announced yet (open an issue to ask)"}
    for path in out.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            for old, new in replacements.items():
                text = text.replace(old, new)
            path.write_text(text, encoding="utf-8", newline="\n")
    (out / ".github" / "CODEOWNERS").write_text(f"* @{curator}\n", encoding="utf-8", newline="\n")
    (out / ".gitattributes").write_text("# Checksums are of these bytes.\n* -text\n", encoding="utf-8", newline="\n")
    (out / "submissions").mkdir()
    (out / "submissions" / "README.md").write_text("One folder per accepted submission: `<panel_id>/<release>/<submission_id>/`.\n", encoding="utf-8", newline="\n")
    return out


def next_steps(out, repository):
    return "\n".join([
        f"Wrote {out}. Nothing has been sent anywhere. To publish it, after reading RULES.md:",
        f"  git -C \"{out}\" init -b main", f"  git -C \"{out}\" add -A", f"  git -C \"{out}\" commit -m \"Submissions repository\"",
        f"  gh repo create {repository} --public --source \"{out}\" --push",
        "Then on GitHub: protect main (require the 'validate' check and code owner review; no force pushes), and add no secrets.",
        f"In PlasBench: set the repository variable PLASBENCH_SUBMISSION_REPO={repository} and allow Actions to create pull requests,",
        f"and set PLASBENCH_SUBMISSION_REPO={repository} in config/local.env to submit to it by default."])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True, help="New folder to write.")
    parser.add_argument("--plasbench-ref", required=True, help="Full commit hash of PlasBench the intake check runs.")
    parser.add_argument("--curator", required=True, help="GitHub user who reviews submissions.")
    parser.add_argument("--repository", required=True, help="The repository's future name, owner/name.")
    parser.add_argument("--plasbench-repository", default="ubeffiong/plasbench")
    parser.add_argument("--submissions-address", default="", help="Public e-mail address or form link for people without GitHub (blank: none announced).")
    args = parser.parse_args(argv)
    try:
        out = make(args.out, args.plasbench_ref, args.curator, args.repository, args.plasbench_repository, args.submissions_address)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(next_steps(out, args.repository))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
