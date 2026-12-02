#!/usr/bin/env python3
"""
make_sbom.py -- a CycloneDX-style software bill of materials from the repository's lock files and the installed Python distributions.

Components:
  conda     every package of an `@EXPLICIT` conda lock file (env/environment.lock.yml): name, version, build, URL, and the md5/sha256 the lock records
  python    every Python distribution installed where this runs (importlib.metadata), the runtime the release was built with
  actions   every `uses:` of the GitHub workflows, with the pinned commit when there is one
  files     the SHA-256 of each lock file, so the bill names the exact inputs it was made from

It reads files and metadata; it does not download, and it does not verify that the listed packages are what a build contains. Build
provenance attestation (a signed statement of how and where the artifacts were built) is NOT produced here and is an open item
(docs/RELEASES.md): it needs a pinned third-party action or the platform's attestation service.

Usage: python python/make_sbom.py --out sbom.cdx.json [--lock env/environment.lock.yml] [--workflows .github/workflows] [--version X]
Standard library only (Python 3.9).
"""

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONDA_URL = re.compile(r"^(https?://\S+/([^/\s#]+?))(?:#([0-9a-fA-F]+))?$")
USES = re.compile(r"^\s*-?\s*uses:\s*([^\s#]+)(?:\s*#\s*(\S+))?", re.MULTILINE)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def conda_components(lock):
    out = []
    for line in Path(lock).read_text(encoding="utf-8").splitlines():
        match = CONDA_URL.match(line.strip())
        if not match:
            continue
        url, filename, digest = match.groups()
        stem = re.sub(r"\.(conda|tar\.bz2)$", "", filename)
        parts = stem.rsplit("-", 2)
        name, version, build = (parts + ["", "", ""])[:3] if len(parts) == 3 else (stem, "", "")
        component = {"type": "library", "bom-ref": f"conda:{stem}", "name": name, "version": version,
                     "purl": f"pkg:conda/{name}@{version}", "externalReferences": [{"type": "distribution", "url": url}],
                     "properties": [{"name": "conda:build", "value": build}]}
        if digest:
            component["hashes"] = [{"alg": "MD5" if len(digest) == 32 else "SHA-256", "content": digest.lower()}]
        out.append(component)
    return out


def python_components():
    try:
        from importlib import metadata
    except ImportError:    # pragma: no cover
        return []
    seen, out = set(), []
    for dist in metadata.distributions():
        name = (dist.metadata["Name"] or "").strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        out.append({"type": "library", "bom-ref": f"pypi:{name.lower()}@{dist.version}", "name": name, "version": dist.version,
                    "purl": f"pkg:pypi/{name.lower()}@{dist.version}"})
    return sorted(out, key=lambda c: c["name"].lower())


def action_components(workflows):
    out, seen = [], set()
    for path in sorted(Path(workflows).glob("*.y*ml")):
        for ref, comment in USES.findall(path.read_text(encoding="utf-8")):
            if ref.startswith("./") or ref in seen:
                continue
            seen.add(ref)
            name, _, pin = ref.partition("@")
            out.append({"type": "application", "bom-ref": f"action:{ref}", "name": name, "version": pin,
                        "purl": f"pkg:github/{name}@{pin}", "properties": [{"name": "pinned_to_commit", "value": str(bool(re.fullmatch(r"[0-9a-f]{40}", pin))).lower()},
                                                                         {"name": "tag_comment", "value": comment or ""}]})
    return out


def build(lock, workflows, version):
    lock = Path(lock)
    components = conda_components(lock) if lock.is_file() else []
    components += python_components() + (action_components(workflows) if Path(workflows).is_dir() else [])
    files = [{"type": "file", "name": str(p.relative_to(ROOT)).replace("\\", "/"), "hashes": [{"alg": "SHA-256", "content": sha256(p)}]}
             for p in (lock, ROOT / "pyproject.toml") if p.is_file()]
    return {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
            "metadata": {"timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         "tools": [{"name": "make_sbom.py (PlasBench)"}],
                         "component": {"type": "application", "name": "plasbench", "version": version or ""},
                         "properties": [{"name": "provenance_attestation", "value": "not produced (open item)"}]},
            "components": components + files}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", required=True)
    parser.add_argument("--lock", default=str(ROOT / "env" / "environment.lock.yml"))
    parser.add_argument("--workflows", default=str(ROOT / ".github" / "workflows"))
    parser.add_argument("--version", default="")
    args = parser.parse_args(argv)
    document = build(args.lock, args.workflows, args.version)
    Path(args.out).write_text(json.dumps(document, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"[make_sbom] {len(document['components'])} component(s) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
