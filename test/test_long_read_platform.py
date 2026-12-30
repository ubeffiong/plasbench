#!/usr/bin/env python3
"""The platform of the long reads: what ENA records is kept with the isolate, a declared value wins, and nothing is guessed."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import long_read_platform as lrp  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("  PASS " if ok else "  FAIL ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


ont = lrp.lookup("SRR1", fetch=lambda r: {"instrument_platform": "OXFORD_NANOPORE", "instrument_model": "MinION"})
check("a nanopore run is recorded as ont with its instrument model", ont["family"] == "ont" and ont["ena_instrument_model"] == "MinION", ont)
check("the lookup records the day it was made", len(ont["looked_up"]) == 10, ont)
pb = lrp.lookup("SRR2", fetch=lambda r: {"instrument_platform": "PACBIO_SMRT", "instrument_model": "Revio"})
check("PACBIO_SMRT is never read as HiFi", pb["family"] == "pacbio_unspecified" and "declare" in pb["note"], pb)
ill = lrp.lookup("SRR3", fetch=lambda r: {"instrument_platform": "ILLUMINA", "instrument_model": "NovaSeq"})
check("a short-read platform is not a long-read platform", ill["family"] == "" and "not a long-read platform" in ill["note"], ill)


def boom(_run):
    raise OSError("network down")


down = lrp.lookup("SRR4", fetch=boom)
check("a failed lookup is recorded, not raised", down["family"] == "" and "failed" in down["note"], down)

check("a declared platform wins over a missing ENA answer", lrp.resolve(None, "hifi") == ("hifi", "declared"))
check("ENA's nanopore answer is used when nothing is declared", lrp.resolve(ont, "") == ("ont", "ena"), lrp.resolve(ont, ""))
check("a declared value that disagrees with ENA is a conflict", lrp.resolve(ont, "hifi")[0] == "conflict", lrp.resolve(ont, "hifi"))
check("PACBIO_SMRT alone resolves to nothing the route accepts", lrp.usable_for_route(lrp.resolve(pb, "")[0]) == "", lrp.resolve(pb, ""))
check("PACBIO_SMRT with HiFi declared resolves to hifi", lrp.resolve(pb, "hifi") == ("hifi", "declared"), lrp.resolve(pb, "hifi"))
check("nothing known resolves to unknown", lrp.resolve(None, "")[0] == "unknown")
check("only ont and hifi reach the route", [lrp.usable_for_route(p) for p in ("ont", "hifi", "clr", "conflict", "unknown")] == ["ont", "hifi", "", "", ""])

with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "p.json")
    json.dump(ont, open(path, "w"))
    out = subprocess.run([sys.executable, os.path.join(ROOT, "python", "long_read_platform.py"), "resolve", "--json", path, "--for-route"],
                         capture_output=True, text=True)
    check("the command line prints the platform for the shell stage", out.stdout.strip() == "ont", out.stdout + out.stderr)
    out = subprocess.run([sys.executable, os.path.join(ROOT, "python", "long_read_platform.py"), "resolve", "--json", path, "--declared", "hifi"],
                         capture_output=True, text=True)
    check("the command line reports a conflict with its source", out.stdout.split("\t")[0] == "conflict", out.stdout)
    out = subprocess.run([sys.executable, os.path.join(ROOT, "python", "long_read_platform.py"), "resolve", "--json", os.path.join(tmp, "none.json"), "--for-route"],
                         capture_output=True, text=True)
    check("no record and no declaration prints nothing for the route", out.stdout.strip() == "", out.stdout)

print()
if failures:
    print("FAILED:", failures)
    sys.exit(1)
print("all passed")
