#!/usr/bin/env python3
"""Update the bio.tools entry from docs/publishing/biotools.json (.github/workflows/publish-platforms.yml runs this after a release).

  python3 python/publish_biotools.py [--entry FILE] [--force] [--check-only]

The credentials come from the environment (BIOTOOLS_USERNAME, BIOTOOLS_PASSWORD), never from the command line. Nothing is sent when bio.tools already lists the
file's version (--force sends anyway). The entry is validated by bio.tools before it is saved. The file replaces the entry: make changes in the file, not on the website.
--check-only logs in and validates without saving. Standard library only."""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://bio.tools/api"


def request(method: str, url: str, body=None, token: str = "") -> dict:
    headers = {"Accept": "application/json", "Content-Type": "application/json", "User-Agent": "plasbench-release"}
    if token:
        headers["Authorization"] = "Token " + token
    data = None if body is None else json.dumps(body).encode("utf-8")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers, method=method), timeout=60) as reply:
            return json.loads(reply.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as error:
        # The reply names the rejected field; the request (which can hold the password) is never printed.
        raise SystemExit(f"bio.tools refused {method} {url}: HTTP {error.code} {error.read().decode('utf-8', 'replace')[:800]}")


def publish(entry: dict, username: str, password: str, force: bool = False, check_only: bool = False, send=request) -> str:
    url = f"{API}/tool/{entry['biotoolsID']}/"
    listed = send("GET", url + "?format=json").get("version")
    if listed == entry["version"] and not (force or check_only):
        return f"bio.tools already lists {', '.join(listed)}: nothing sent"
    if not (username and password):
        return "BIOTOOLS_USERNAME and BIOTOOLS_PASSWORD are not set: bio.tools was not updated"
    token = send("POST", f"{API}/rest-auth/login/", {"username": username, "password": password})["key"]
    send("PUT", url + "validate/", entry, token)
    if check_only:
        return "bio.tools accepts the entry; nothing was saved"
    send("PUT", url, entry, token)
    return f"bio.tools updated from {listed} to {entry['version']}"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--entry", default=str(ROOT / "docs" / "publishing" / "biotools.json"))
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args(argv)
    entry = json.loads(Path(args.entry).read_text(encoding="utf-8"))
    print(publish(entry, os.environ.get("BIOTOOLS_USERNAME", ""), os.environ.get("BIOTOOLS_PASSWORD", ""), args.force, args.check_only))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
