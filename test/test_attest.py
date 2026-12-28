#!/usr/bin/env python3
"""attest.py: the hash chain notices a change, a missing file, an unlisted file and a wrong key."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "attest.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import attest  # noqa: E402


def cli(tmp, *args, key=None):
    env = dict(os.environ)
    env.pop("PLASBENCH_ATTEST_KEY", None)
    if key:
        env["PLASBENCH_ATTEST_KEY"] = key
    return subprocess.run([sys.executable, SCRIPT, *args], cwd=tmp, capture_output=True, text=True, env=env)


def main():
    ok = True

    def check(label, good):
        nonlocal ok
        print(f"  {label}: {'PASS' if good else 'FAIL'}")
        ok &= bool(good)

    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "in"))
        os.makedirs(os.path.join(tmp, "out"))
        files = {"in/a.fasta": ">a\nACGT\n", "in/sheet.tsv": "sample\ts1\n", "out/scores.tsv": "sample\ttool\tf1\ns1\tx\t0.9\n"}
        for rel, text in files.items():
            with open(os.path.join(tmp, rel), "w") as fh:
                fh.write(text)

        made = cli(tmp, "create", "--input", "in/*", "--output", "out/*", "--note", "unit test")
        check("create succeeds and prints a root", made.returncode == 0 and "root " in made.stdout)
        record = json.load(open(os.path.join(tmp, "run_attestation.json")))
        check("three files are attested with their roles", [(f["role"], f["path"]) for f in record["files"]] == [("input", "in/a.fasta"), ("input", "in/sheet.tsv"), ("output", "out/scores.tsv")])
        check("each digest is the file's SHA-256", record["files"][0]["sha256"] == attest.sha256_file(os.path.join(tmp, "in/a.fasta")))
        check("the last link is the root", record["files"][-1]["link"] == record["root"])
        check("verify accepts untouched files", cli(tmp, "verify").returncode == 0)

        again = cli(tmp, "create", "--input", "in/*", "--output", "out/*", "--out", "second.json")
        check("the same files give the same root", json.load(open(os.path.join(tmp, "second.json")))["root"] == record["root"] and again.returncode == 0)

        with open(os.path.join(tmp, "out/scores.tsv"), "a") as fh:
            fh.write("s1\ty\t0.1\n")
        changed = cli(tmp, "verify")
        check("a changed file is named and verify fails", changed.returncode == 1 and "changed: out/scores.tsv" in changed.stdout)
        with open(os.path.join(tmp, "out/scores.tsv"), "w") as fh:
            fh.write(files["out/scores.tsv"])
        check("restoring it passes again", cli(tmp, "verify").returncode == 0)

        os.remove(os.path.join(tmp, "in/sheet.tsv"))
        gone = cli(tmp, "verify")
        check("a missing file is named", gone.returncode == 1 and "missing: in/sheet.tsv" in gone.stdout)
        with open(os.path.join(tmp, "in/sheet.tsv"), "w") as fh:
            fh.write(files["in/sheet.tsv"])

        with open(os.path.join(tmp, "out/extra.tsv"), "w") as fh:
            fh.write("x\n")
        check("an extra file is ignored by default", cli(tmp, "verify").returncode == 0)
        strict = cli(tmp, "verify", "--strict", "out/*")
        check("--strict names an unattested file", strict.returncode == 1 and "not attested: out/extra.tsv" in strict.stdout)

        tampered = json.load(open(os.path.join(tmp, "run_attestation.json")))
        tampered["files"][0]["sha256"] = "0" * 64
        json.dump(tampered, open(os.path.join(tmp, "tampered.json"), "w"))
        bad = cli(tmp, "verify", "--attestation", "tampered.json")
        check("an edited digest is caught as a change and a broken chain", bad.returncode == 1 and "changed: in/a.fasta" in bad.stdout and "chain broken" in bad.stdout)
        forged = json.load(open(os.path.join(tmp, "run_attestation.json")))
        forged["root"] = "f" * 64
        json.dump(forged, open(os.path.join(tmp, "forged.json"), "w"))
        check("an edited root is caught", "root does not match" in cli(tmp, "verify", "--attestation", "forged.json").stdout)

        # keyed check
        cli(tmp, "create", "--input", "in/*", "--output", "out/a*", "--out", "keyed.json", key="s3cret")
        keyed = json.load(open(os.path.join(tmp, "keyed.json")))
        check("a key adds an HMAC", "hmac_sha256" in keyed and "hmac_sha256" not in record)
        check("the right key verifies", cli(tmp, "verify", "--attestation", "keyed.json", key="s3cret").returncode == 0)
        check("the wrong key fails", "keyed check failed" in cli(tmp, "verify", "--attestation", "keyed.json", key="wrong").stdout)
        check("no key on a keyed attestation is said, not ignored", "set PLASBENCH_ATTEST_KEY" in cli(tmp, "verify", "--attestation", "keyed.json").stdout)
        check("a key given for an unkeyed attestation is said", "carries no keyed check" in cli(tmp, "verify", key="s3cret").stdout)

        nothing = cli(tmp, "create", "--input", "nothing/*")
        check("no matching files is an error", nothing.returncode == 1)
        outside = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r); import attest; attest.entries_for(%r, [('file', '../x')])" % (os.path.join(ROOT, "python"), tmp)], capture_output=True, text=True)
        check("a file outside --root is refused", outside.returncode != 0)

    print("ALL ATTESTATION CHECKS PASSED" if ok else "ATTESTATION CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
