#!/usr/bin/env python3
"""The Flye long-read-first truth route against tools that fail, return nothing or lose contigs, and against wrong inputs.

The route builds the reference every score is judged against, so it must stop, say why and leave NO truth file, rather than write a reference from a
half-finished build. The tools are stand-ins on PATH (scripts with a `#!/usr/bin/env python3` line), so this runs where those execute: Linux, macOS, WSL.
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAILED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {str(detail)[:400]}"))
    if not cond:
        FAILED.append(name)


if sys.platform == "win32":
    print("skip: the stand-in tools are scripts with a `#!/usr/bin/env python3` line; run this where those execute (Linux, macOS, WSL)")
    sys.exit(0)

STUB = r'''#!/usr/bin/env python3
import os, sys, shutil
name = os.path.basename(sys.argv[0]); a = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as log:
    log.write(name + " " + " ".join(a) + "\n")
def opt(flag):
    return a[a.index(flag) + 1] if flag in a else None
env = os.environ.get
if env("FAIL_TOOL") == name and "--version" not in a and "--help" not in a and a[:1] != []:
    sys.stderr.write(name + ": simulated failure\n"); sys.exit(3)
if name == "flye":
    if "--help" in a:
        print("usage: flye ... --nano-hq ... --pacbio-hifi" + (" ... --plasmids" if env("FLYE_PLASMIDS") == "1" else "")); sys.exit(0)
    if "--version" in a:
        print("2.9.5-b1801"); sys.exit(0)
    out = opt("-o"); os.makedirs(out)
    open(out + "/assembly.fasta", "w").write("" if env("EMPTY_FLYE") == "1" else ">contig_1\n" + "A" * 3000 + "\n>contig_2\n" + "C" * 500 + "\n")
    if env("NO_INFO") != "1": open(out + "/assembly_info.txt", "w").write("#seq_name\tlength\tcov.\tcirc.\trepeat\tmult.\talt_group\tgraph_path\n"
        "contig_1\t3000\t40\tY\tN\t1\t*\t1\n" + "contig_2\t500\t90\t" + ("N" if env("OPEN_CONTIG") == "1" else "Y") + "\tN\t1\t*\t2\n")
elif name == "medaka":
    print("medaka 1.11.3")
elif name == "medaka_consensus":
    out = opt("-o"); os.makedirs(out)
    text = open(opt("-d")).read()
    if env("MEDAKA_RENAME") == "1":
        text = text.replace(">contig_2", ">renamed_2")
    open(out + "/consensus.fasta", "w").write("" if env("EMPTY_MEDAKA") == "1" else text)
elif name == "bwa":
    if a[:1] == ["mem"]:
        print("@HD\tVN:1.6")
    elif not a:
        sys.stderr.write("Program: bwa\nVersion: 0.7.18-r1243\n")
elif name == "polypolish":
    if "--version" in a:
        print("polypolish " + ("0.5.0" if env("POLY_OLD") == "1" else "0.6.0")); sys.exit(0)
    if a[:1] == ["filter"]:
        open(opt("--out1"), "w").write("x"); open(opt("--out2"), "w").write("x")
    elif a[:1] == ["polish"]:
        sys.stdout.write("" if env("EMPTY_POLYPOLISH") == "1" else open(a[1]).read())
elif name == "pypolca":
    if "--version" in a:
        print("pypolca 0.3.1"); sys.exit(0)
    out = opt("-o"); os.makedirs(out)
    shutil.copy(opt("-a"), out + "/pypolca_corrected.fasta")
    if env("EMPTY_PYPOLCA") == "1": open(out + "/pypolca_corrected.fasta", "w").write("")
'''
MODEL = "r1041_e82_400bps_sup_v5.0.0"

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    bindir = td / "bin"
    bindir.mkdir()
    for tool in ("flye", "medaka", "medaka_consensus", "bwa", "polypolish", "pypolca"):
        path = bindir / tool
        path.write_text(STUB)
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
    reads = td / "reads with spaces"
    reads.mkdir()
    for name in ("long.fq", "r1.fq", "r2.fq"):
        (reads / name).write_text("@r\nACGT\n+\nIIII\n")

    def run(tag, extra=(), env_extra=None, long_reads=None, short=True, stubs_on_path=True):
        work = td / tag
        work.mkdir()
        log = work / "calls.log"
        env = dict(os.environ, STUB_LOG=str(log), **(env_extra or {}))
        if stubs_on_path:
            env["PATH"] = str(bindir) + os.pathsep + env["PATH"]
        cmd = [sys.executable, str(ROOT / "python" / "build_hybrid_truth.py"), "--route", "flye-polish", "--long-reads", str(long_reads or reads / "long.fq"),
               "--out-reference", str(work / "reference.fna"), "--out-truth", str(work / "truth.tsv"), "--out-provenance", str(work / "prov.json"),
               "--min-chromosome-length", "1000", "--threads", "2", "--platform", "ont", "--medaka-model", MODEL]
        if short:
            cmd += ["--r1", str(reads / "r1.fq"), "--r2", str(reads / "r2.fq")]
        r = subprocess.run(cmd + list(extra), capture_output=True, text=True, env=env)
        written = [n for n in ("reference.fna", "truth.tsv", "prov.json") if (work / n).exists()]
        return r, work, written

    def refused(r, written):
        return r.returncode != 0 and "Traceback" not in r.stderr and not written

    r, w, written = run("good")
    check("the good run succeeds and writes the reference, the truth and the provenance", r.returncode == 0 and len(written) == 3, r.stderr[-300:])
    r, w, written = run("spaces", long_reads=reads / "long.fq")
    check("read files in a folder whose name has spaces are handled", r.returncode == 0, r.stderr[-300:])

    for tool in ("flye", "medaka_consensus", "bwa", "polypolish", "pypolca"):
        r, w, written = run("fail_" + tool, env_extra={"FAIL_TOOL": tool})
        check(f"{tool} exiting with an error stops the build: nothing is written, no traceback", refused(r, written), (r.returncode, r.stderr[-300:], written))
        check(f"... and the message names {tool}", tool in r.stderr, r.stderr[-300:])

    for tag, env_extra in (("flye returns an empty assembly", {"EMPTY_FLYE": "1"}), ("Medaka returns an empty file", {"EMPTY_MEDAKA": "1"}),
                           ("Polypolish returns an empty file", {"EMPTY_POLYPOLISH": "1"}), ("pypolca returns an empty file", {"EMPTY_PYPOLCA": "1"}),
                           ("Flye writes no assembly_info.txt", {"NO_INFO": "1"})):
        r, w, written = run(tag.replace(" ", "_"), env_extra=env_extra)
        check(f"{tag}: the build is refused and writes nothing", refused(r, written), (r.returncode, r.stderr[-300:], written))

    r, w, written = run("no_tools", stubs_on_path=False, env_extra={"PATH": "/usr/bin:/bin"})
    check("tools that are not installed stop the build with the name of the missing tool", refused(r, written) and "not installed" in r.stderr, (r.returncode, r.stderr[-300:], written))
    r, w, written = run("missing_reads", long_reads=reads / "absent.fq")
    check("a long-read file that does not exist is refused cleanly", refused(r, written), (r.returncode, r.stderr[-300:], written))
    r, w, written = run("model_chars", extra=["--medaka-model", "x; rm -rf /"])
    check("a Medaka model with shell characters never reaches a shell", "Traceback" not in r.stderr, r.stderr[-300:])
    medaka_calls = [c for c in (w / "calls.log").read_text().splitlines() if c.startswith("medaka_consensus")] if (w / "calls.log").exists() else []
    check("... the whole string reaches Medaka as one argument", all("x; rm -rf /" in c for c in medaka_calls), medaka_calls)
    r, w, written = run("model_hifi", extra=["--platform", "hifi"])
    check("a Medaka model given for HiFi reads is ignored: Medaka never runs on HiFi", r.returncode == 0 and "medaka_consensus" not in (w / "calls.log").read_text(), r.stderr[-300:])
    prov = json.loads((w / "prov.json").read_text()) if (w / "prov.json").exists() else {}
    check("... and the provenance records no Medaka model for HiFi", not prov.get("medaka_model"), prov)

print()
if FAILED:
    print("FAILED:", FAILED)
    sys.exit(1)
print("all passed")
