#!/usr/bin/env python3
"""
make_sbom.py -- a software bill of materials (CycloneDX 1.5, JSON) for a PlasBench release.

It lists what the release pins: the packages of the locked environment (env/environment.lock.yml, an explicit conda lock: one URL per package with its
checksum), the base image named in the Dockerfile, and the Python packages PlasBench itself requires (none today). It is built from files in the repository, so
it is reproducible: the same commit gives the same bytes (no timestamp; the serial number is derived from the content).

What it is not: a vulnerability scan, and not a list of the secondary tool environments (MOB-suite, gplas2) until those are locked (docs/REVIEW_STATUS.md).

Usage:
  python python/make_sbom.py --out dist/plasbench-0.5.8.sbom.cdx.json [--check]

--check writes nothing and exits 1 if the document is invalid (a component without a name, version or checksum, or a duplicate). Standard library only.
"""

import argparse
import hashlib
import json
import os
import re
import sys
import uuid
from urllib.parse import quote

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LOCK = os.path.join(ROOT, "env", "environment.lock.yml")
# https://conda.anaconda.org/<channel>/<subdir>/<name>-<version>-<build>.<ext>#<md5>
CONDA_URL = re.compile(r"^(?P<base>https?://[^/]+(?:/[^/]+)*?)/(?P<channel>[^/]+)/(?P<subdir>[^/]+)/(?P<file>[^/#]+?)\.(?P<ext>conda|tar\.bz2)(?:#(?P<md5>[0-9a-f]{32}))?$")
FILE_NAME = re.compile(r"^(?P<name>.+)-(?P<version>[^-]+)-(?P<build>[^-]+)$")


def project_version():
    with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as handle:
        match = re.search(r'^version\s*=\s*"([^"]+)"', handle.read(), re.MULTILINE)
    if not match:
        raise SystemExit("ERROR: no version in pyproject.toml")
    return match.group(1)


def read_lock(path=LOCK):
    """[{name, version, build, channel, subdir, md5, url}] from an explicit conda lock, in file order."""
    packages = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or line == "@EXPLICIT":
                continue
            match = CONDA_URL.match(line)
            name = FILE_NAME.match(match.group("file")) if match else None
            if not match or not name:
                raise SystemExit(f"ERROR: cannot read this lock line: {line[:120]}")
            packages.append({**name.groupdict(), "channel": match.group("channel"), "subdir": match.group("subdir"), "md5": match.group("md5") or "",
                             "url": line.split("#")[0]})
    return packages


def base_image(path=os.path.join(ROOT, "Dockerfile")):
    """The first FROM line of the Dockerfile as (image, digest or ''), or None."""
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                match = re.match(r"\s*FROM\s+(?:--platform=\S+\s+)?(\S+)", line, re.IGNORECASE)
                if match:
                    image, _, digest = match.group(1).partition("@")
                    return image, digest
    except OSError:
        return None
    return None


def component(package):
    purl = f"pkg:conda/{quote(package['name'])}@{quote(package['version'])}?build={quote(package['build'])}&channel={quote(package['channel'])}&subdir={quote(package['subdir'])}"
    item = {"type": "library", "bom-ref": purl, "name": package["name"], "version": package["version"], "purl": purl,
            "externalReferences": [{"type": "distribution", "url": package["url"]}]}
    if package["md5"]:
        item["hashes"] = [{"alg": "MD5", "content": package["md5"]}]
    return item


def build(lock=LOCK):
    version = project_version()
    components = [component(p) for p in read_lock(lock)]
    image = base_image()
    if image:
        ref = f"pkg:docker/{quote(image[0], safe='/')}" + (f"@{image[1]}" if image[1] else "")
        item = {"type": "container", "bom-ref": ref, "name": image[0], "version": image[1] or "unpinned tag", "purl": ref}
        if image[1].startswith("sha256:"):
            item["hashes"] = [{"alg": "SHA-256", "content": image[1][7:]}]
        components.append(item)
    document = {"bomFormat": "CycloneDX", "specVersion": "1.5", "version": 1,
                "metadata": {"component": {"type": "application", "bom-ref": f"pkg:generic/plasbench@{version}", "name": "plasbench", "version": version,
                                           "licenses": [{"license": {"id": "GPL-3.0-only"}}], "purl": f"pkg:generic/plasbench@{version}"}},
                "components": components, "dependencies": [{"ref": f"pkg:generic/plasbench@{version}", "dependsOn": [c["bom-ref"] for c in components]}]}
    body = json.dumps(document, sort_keys=True)
    document["serialNumber"] = "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, "plasbench-sbom:" + hashlib.sha256(body.encode()).hexdigest()))
    return document


def problems(document):
    """What would make the document unusable."""
    found, seen = [], set()
    for item in document["components"]:
        if not item.get("name") or not item.get("version"):
            found.append(f"a component has no name or version: {item}")
        if item["bom-ref"] in seen:
            found.append(f"duplicate component {item['bom-ref']}")
        seen.add(item["bom-ref"])
        if item["type"] == "library" and not item.get("hashes"):
            found.append(f"{item['name']} has no checksum in the lock")
    if not [c for c in document["components"] if c["type"] == "library"]:
        found.append("the lock lists no packages")
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", help="where to write the JSON document")
    parser.add_argument("--check", action="store_true", help="validate only; write nothing")
    args = parser.parse_args(argv)
    document = build()
    found = problems(document)
    for message in found:
        print(f"ERROR: {message}", file=sys.stderr)
    if args.check or found:
        print(f"[make_sbom] {len(document['components'])} component(s); {len(found)} problem(s)")
        return 1 if found else 0
    if not args.out:
        raise SystemExit("ERROR: give --out (or --check)")
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"[make_sbom] {len(document['components'])} component(s) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
