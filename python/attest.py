#!/usr/bin/env python3
"""Tamper-evident record of what a run read and wrote: a hash chain over files, checkable later by anyone.

`create` hashes every named file with SHA-256, in sorted path order, and links the hashes into a chain: each link hashes the previous
link together with the file's role, path and digest. The last link is the `root`. Change, add, remove or reorder-by-rename any file and
the root changes. `verify` recomputes everything and names each file that is missing, changed or (with --strict) not listed.

What this proves and what it does not:
  * It proves the files are the ones that were attested: a recipient who trusts the root (published, or sent separately) can check a run.
  * It does not prove who made the attestation or when. Anyone can write a fresh attestation for altered files. With the environment
    variable PLASBENCH_ATTEST_KEY set, `create` also writes an HMAC-SHA256 of the root under that shared secret and `verify` requires the
    same secret to accept it; that authenticates the holder of the secret to another holder, not to the public. Public-key signatures need
    a library the standard library does not have, so none is attempted. The recorded time and host are the author's claim.

Roles: files given with --input are marked `input`, files with --output `output`; --file files are `file`. Paths are stored relative to --root.
Standard library only. It never changes a run, a score or a rank.
"""
import argparse
import hashlib
import hmac
import json
import os
import platform
import sys
import time

SCHEMA = "plasbench.attestation.v1"
GENESIS = "0" * 64
KEY_VARIABLE = "PLASBENCH_ATTEST_KEY"


def sha256_file(path, block=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(block), b""):
            h.update(chunk)
    return h.hexdigest()


def link(previous, role, relpath, digest):
    return hashlib.sha256(f"{previous}\n{role}\n{relpath}\n{digest}".encode("utf-8")).hexdigest()


def entries_for(root, listed):
    """listed: [(role, path)] -> sorted [{role, path, sha256, bytes, link}] and the root hash."""
    seen = {}
    for role, path in listed:
        absolute = path if os.path.isabs(path) else os.path.join(root, path)
        if not os.path.isfile(absolute):
            raise FileNotFoundError(f"not a file: {path}")
        rel = os.path.relpath(absolute, root).replace(os.sep, "/")
        if rel.startswith(".."):
            raise ValueError(f"{path} is outside --root {root}")
        if rel in seen and seen[rel][0] != role:
            raise ValueError(f"{rel} is given with two roles")
        seen[rel] = (role, absolute)
    entries, previous = [], GENESIS
    for rel in sorted(seen):
        role, absolute = seen[rel]
        digest = sha256_file(absolute)
        previous = link(previous, role, rel, digest)
        entries.append({"role": role, "path": rel, "sha256": digest, "bytes": os.path.getsize(absolute), "link": previous})
    return entries, previous


def mac(root_hash, key):
    return hmac.new(key.encode("utf-8"), root_hash.encode("utf-8"), hashlib.sha256).hexdigest()


def create(root, listed, note="", key=None):
    entries, root_hash = entries_for(root, listed)
    record = {"schema": SCHEMA, "root": root_hash, "files": entries, "note": note,
              "claimed": {"created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "python": platform.python_version(),
                          "platform": platform.platform()}}
    if key:
        record["hmac_sha256"] = mac(root_hash, key)
    return record


def verify(record, root, key=None, strict_listing=None):
    """Return (ok, problems). strict_listing: an iterable of paths that must all be in the attestation."""
    problems = []
    if record.get("schema") != SCHEMA:
        return False, [f"unknown schema {record.get('schema')!r}"]
    previous = GENESIS
    for entry in record.get("files", []):
        absolute = os.path.join(root, entry["path"])
        if not os.path.isfile(absolute):
            problems.append(f"missing: {entry['path']}")
        elif sha256_file(absolute) != entry["sha256"]:
            problems.append(f"changed: {entry['path']}")
        previous = link(previous, entry["role"], entry["path"], entry["sha256"])
        if previous != entry["link"]:
            problems.append(f"chain broken at: {entry['path']}")
    if previous != record.get("root"):
        problems.append("root does not match the chain")
    if "hmac_sha256" in record:
        if not key:
            problems.append(f"the attestation is keyed; set {KEY_VARIABLE} to check it")
        elif not hmac.compare_digest(record["hmac_sha256"], mac(record.get("root", ""), key)):
            problems.append("the keyed check failed (wrong key or altered root)")
    elif key:
        problems.append("a key was given but the attestation carries no keyed check")
    if strict_listing is not None:
        listed = {e["path"] for e in record.get("files", [])}
        for path in sorted(set(strict_listing) - listed):
            problems.append(f"not attested: {path}")
    return not problems, problems


def collect(root, patterns):
    import glob
    found = []
    for pattern in patterns:
        for path in sorted(glob.glob(os.path.join(root, pattern), recursive=True)):
            if os.path.isfile(path):
                found.append(path)
    return found


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create", help="hash files into an attestation")
    c.add_argument("--root", default=".", help="paths are stored relative to this folder")
    c.add_argument("--input", action="append", default=[], help="glob (relative to --root) of input files; repeatable")
    c.add_argument("--output", action="append", default=[], help="glob of output files; repeatable")
    c.add_argument("--file", action="append", default=[], help="glob of other files; repeatable")
    c.add_argument("--note", default="")
    c.add_argument("--out", default="run_attestation.json")
    v = sub.add_parser("verify", help="check files against an attestation")
    v.add_argument("--attestation", default="run_attestation.json")
    v.add_argument("--root", default=".")
    v.add_argument("--strict", action="append", default=[], help="glob of files that must all be attested; repeatable")
    args = ap.parse_args(argv)
    key = os.environ.get(KEY_VARIABLE) or None
    if args.cmd == "create":
        listed = [(role, p) for role, pats in (("input", args.input), ("output", args.output), ("file", args.file)) for p in collect(args.root, pats)]
        if not listed:
            print("no files matched; nothing attested", file=sys.stderr)
            return 1
        record = create(args.root, listed, args.note, key)
        with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(record, handle, indent=2, sort_keys=True)
            handle.write("\n")
        print(f"{len(record['files'])} files, root {record['root']}" + (" (keyed)" if key else ""))
        return 0
    with open(args.attestation, encoding="utf-8") as handle:
        record = json.load(handle)
    strict = [os.path.relpath(p, args.root).replace(os.sep, "/") for p in collect(args.root, args.strict)] if args.strict else None
    ok, problems = verify(record, args.root, key, strict)
    for problem in problems:
        print(problem)
    print("OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
