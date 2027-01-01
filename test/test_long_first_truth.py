#!/usr/bin/env python3
"""python/long_first_truth.py through python/build_hybrid_truth.py --route flye-polish, with stub tools on PATH.

The stubs (one script under six names) write plausible outputs and append every call to a log, so the test checks the ORDER and the FLAGS of the route as well as
its refusals:
  ONT + short reads   flye --nano-hq, medaka_consensus -m <model>, bwa index/mem, polypolish filter then polish, pypolca run --careful
  HiFi                flye --pacbio-hifi, no Medaka at all
  ONT without model   refused (a model is never defaulted)
  polypolish 0.5      refused (needs `polypolish filter`)
  a polisher renames a contig            refused
  a polisher only reorders the contigs    accepted, same truth
  Flye leaves a contig open               refused by the strict acceptance rule, nothing written
  --plasmids          passed only when the installed Flye lists it in --help
  no short reads      long-read-only truth, short_read_polished false
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import long_first_truth as lft  # noqa: E402

FAILED = []


def check(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"  {detail}"))
    if not cond:
        FAILED.append(name)


STUB = r'''#!/usr/bin/env python3
import os, sys, shutil
name = os.path.basename(sys.argv[0]); a = sys.argv[1:]
with open(os.environ["STUB_LOG"], "a") as log:
    log.write(name + " " + " ".join(a) + "\n")
def opt(flag):
    return a[a.index(flag) + 1] if flag in a else None
env = os.environ.get
if name == "flye":
    if "--help" in a:
        print("usage: flye ... --nano-hq ... --pacbio-hifi" + (" ... --plasmids" if env("FLYE_PLASMIDS") == "1" else "")); sys.exit(0)
    if "--version" in a:
        print("2.9.5-b1801"); sys.exit(0)
    out = opt("-o"); os.makedirs(out)
    open(out + "/assembly.fasta", "w").write(">contig_1\n" + "A" * 3000 + "\n>contig_2\n" + "C" * 500 + "\n")
    open(out + "/assembly_info.txt", "w").write("#seq_name\tlength\tcov.\tcirc.\trepeat\tmult.\talt_group\tgraph_path\n"
        "contig_1\t3000\t40\tY\tN\t1\t*\t1\n" + "contig_2\t500\t90\t" + ("N" if env("OPEN_CONTIG") == "1" else "Y") + "\tN\t1\t*\t2\n")
elif name == "medaka":
    print("medaka 1.11.3")
elif name == "medaka_consensus":
    out = opt("-o"); os.makedirs(out)
    text = open(opt("-d")).read()
    if env("MEDAKA_RENAME") == "1":
        text = text.replace(">contig_2", ">renamed_2")
    open(out + "/consensus.fasta", "w").write(text)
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
        sys.stdout.write(open(a[1]).read())
elif name == "pypolca":
    if "--version" in a:
        print("pypolca 0.3.1"); sys.exit(0)
    out = opt("-o"); os.makedirs(out)
    shutil.copy(opt("-a"), out + "/pypolca_corrected.fasta")
    if env("PYPOLCA_REORDER") == "1":
        recs = open(out + "/pypolca_corrected.fasta").read().split(">")[1:]
        open(out + "/pypolca_corrected.fasta", "w").write("".join(">" + r for r in recs[1:] + recs[:1]))
'''

with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    bindir = td / "bin"
    bindir.mkdir()
    for tool in ("flye", "medaka", "medaka_consensus", "bwa", "polypolish", "pypolca"):
        path = bindir / tool
        path.write_text(STUB)
        path.chmod(path.stat().st_mode | stat.S_IEXEC)
    for name in ("long.fq", "r1.fq", "r2.fq"):
        (td / name).write_text("@r\nACGT\n+\nIIII\n")

    def run(tag, extra, env_extra=None, short=True):
        work = td / tag
        work.mkdir()
        log = work / "calls.log"
        env = dict(os.environ, PATH=str(bindir) + os.pathsep + os.environ["PATH"], STUB_LOG=str(log), **(env_extra or {}))
        cmd = [sys.executable, str(ROOT / "python" / "build_hybrid_truth.py"), "--route", "flye-polish", "--long-reads", str(td / "long.fq"),
               "--out-reference", str(work / "reference.fna"), "--out-truth", str(work / "truth.tsv"), "--out-provenance", str(work / "prov.json"),
               "--min-chromosome-length", "1000", "--threads", "2"]
        if short:
            cmd += ["--r1", str(td / "r1.fq"), "--r2", str(td / "r2.fq")]
        r = subprocess.run(cmd + extra, capture_output=True, text=True, env=env)
        calls = log.read_text().splitlines() if log.exists() else []
        return r, work, calls

    # --- ONT with short reads
    r, w, calls = run("ont", ["--platform", "ont", "--medaka-model", "r1041_e82_400bps_sup_v5.0.0"])
    check("ONT route succeeds", r.returncode == 0, r.stderr[-500:])
    steps = [c for c in calls if "--version" not in c and "--help" not in c and c.strip() != "bwa"]
    order = [" ".join(c.split()[:2]) if c.split()[0] in ("bwa", "polypolish", "pypolca") else c.split()[0] for c in steps]
    check("ONT call order: flye, medaka, bwa index/mem x2, polypolish filter then polish, pypolca",
          order == ["flye", "medaka_consensus", "bwa index", "bwa mem", "bwa mem", "polypolish filter", "polypolish polish", "pypolca run"], str(order))
    flye_call = [c for c in calls if c.startswith("flye ") and "-o" in c.split()][0]
    check("ONT uses --nano-hq and not --pacbio-hifi; no --plasmids when Flye does not list it", "--nano-hq" in flye_call and "--pacbio-hifi" not in flye_call and "--plasmids" not in flye_call, flye_call)
    check("Medaka got the named model", any(c.startswith("medaka_consensus") and "-m r1041_e82_400bps_sup_v5.0.0" in c for c in calls))
    check("pypolca runs with --careful", any(c.startswith("pypolca run") and "--careful" in c for c in calls))
    prov = json.loads((w / "prov.json").read_text())
    check("provenance: route, platform, polishers, short-read polished", prov["route"] == "flye-polish" and prov["platform"] == "ont" and
          prov["polishers"] == ["medaka", "polypolish", "pypolca"] and prov["short_read_polished"] is True and prov["method"] == "self_assembled_hybrid", str(prov)[:400])
    check("provenance records tool versions, the model and the unpolished checksum", prov["tool_versions"]["polypolish"].startswith("polypolish 0.6") and
          prov["medaka_model"] and len(prov["unpolished_assembly_sha256"]) == 64, str(prov["tool_versions"]))
    check("provenance says the Medaka model was declared, not verified", "declared by the user" in prov["medaka_model_source"] and "not verified" in prov["medaka_model_source"], str(prov.get("medaka_model_source")))
    truth = (w / "truth.tsv").read_text().splitlines()
    check("truth.tsv: contig_1 chromosome, contig_2 plasmid, 3 columns", truth[0] == "sequence_id\tmolecule_type\tlength" and "contig_1\tCHROMOSOME\t3000" in truth and "contig_2\tPLASMID\t500" in truth, str(truth))

    manifest = (w / "circularity_manifest.tsv").read_text().splitlines()
    check("circularity manifest: one row per contig with is_circular and the route", manifest[0] == "sequence_id\tlength\tis_circular\tmolecule_type\tsource" and
          "contig_1\t3000\tyes\tCHROMOSOME\tflye-polish" in manifest and "contig_2\t500\tyes\tPLASMID\tflye-polish" in manifest, str(manifest))

    # --- --plasmids only when Flye lists it
    r, w, calls = run("plasmids", ["--platform", "ont", "--medaka-model", "m"], {"FLYE_PLASMIDS": "1"})
    check("--plasmids is passed when the installed Flye lists it", r.returncode == 0 and any(c.startswith("flye ") and "--plasmids" in c and "-o" in c.split() for c in calls), r.stderr[-300:])

    # --- HiFi: no Medaka
    r, w, calls = run("hifi", ["--platform", "hifi"])
    check("HiFi route succeeds with no Medaka call", r.returncode == 0 and not any(c.startswith("medaka") for c in calls), r.stderr[-300:] + str(calls))
    check("HiFi uses --pacbio-hifi", any(c.startswith("flye ") and "--pacbio-hifi" in c and "--nano-hq" not in c for c in calls))
    check("HiFi provenance lists only the short-read polishers", json.loads((w / "prov.json").read_text())["polishers"] == ["polypolish", "pypolca"])

    # --- refusals
    r, w, calls = run("nomodel", ["--platform", "ont"])
    check("ONT without a Medaka model is refused, nothing written", r.returncode != 0 and "Medaka needs --medaka-model" in r.stderr and not (w / "truth.tsv").exists(), r.stderr[-300:])
    check("the refusal comes before any assembly: Flye was never started (the real-isolate run once spent 30 minutes in Flye first)",
          not any(c.startswith("flye ") and "-o" in c.split() for c in calls), str(calls[:4]))
    r, w, calls = run("noplatform", [])
    check("no --platform is refused", r.returncode != 0 and "--platform" in r.stderr and not (w / "truth.tsv").exists())
    r, w, calls = run("oldpoly", ["--platform", "hifi"], {"POLY_OLD": "1"})
    check("polypolish older than 0.6 is refused", r.returncode != 0 and "older than 0.6" in r.stderr and not (w / "truth.tsv").exists(), r.stderr[-300:])
    r, w, calls = run("rename", ["--platform", "ont", "--medaka-model", "m"], {"MEDAKA_RENAME": "1"})
    check("a polisher that renames a contig is refused", r.returncode != 0 and "changed the set of contigs" in r.stderr and not (w / "truth.tsv").exists(), r.stderr[-300:])
    r, w, calls = run("ordered", ["--platform", "ont", "--medaka-model", "m"])
    r2, w2, _ = run("reordered", ["--platform", "ont", "--medaka-model", "m"], {"PYPOLCA_REORDER": "1"})
    check("a polisher that only reorders the contigs is accepted and gives the same truth (the real isolate hit this)",
          r.returncode == 0 and r2.returncode == 0 and sorted((w / "truth.tsv").read_text().splitlines()) == sorted((w2 / "truth.tsv").read_text().splitlines()),
          r2.stderr[-300:])
    r, w, calls = run("open", ["--platform", "hifi"], {"OPEN_CONTIG": "1"})
    check("a contig Flye left open rejects the sample, nothing written", r.returncode != 0 and "non-circular" in r.stderr and not (w / "truth.tsv").exists() and not (w / "prov.json").exists(), r.stderr[-300:])
    r, w, calls = run("halfshort", ["--platform", "hifi", "--r1", str(td / "r1.fq")], short=False)
    check("only one short-read file is refused", r.returncode != 0 and "both --r1 and --r2" in r.stderr, r.stderr[-300:])

    # --- no short reads
    r, w, calls = run("longonly", ["--platform", "ont", "--medaka-model", "m"], short=False)
    prov = json.loads((w / "prov.json").read_text()) if (w / "prov.json").exists() else {}
    check("without short reads: long-read-only truth, no short-read polisher run", r.returncode == 0 and prov.get("short_read_polished") is False and prov.get("polishers") == ["medaka"] and
          not any(c.startswith(("bwa mem", "polypolish", "pypolca")) for c in calls), r.stderr[-300:])

# --- units
info = lft.parse_flye_info("#seq_name\tlength\tcov.\tcirc.\trepeat\tmult.\talt_group\tgraph_path\ncontig_1\t10\t5\tY\tN\t1\t*\t1\ncontig_2\t4\t5\tN\tN\t1\t*\t2\n")
check("assembly_info.txt: circular flag per contig", info == {"contig_1": {"length": 10, "circular": True}, "contig_2": {"length": 4, "circular": False}}, str(info))
check("version parsing: 0.5 old, 0.6 and 0.10 modern, nonsense refused", not lft.polypolish_is_modern("Polypolish v0.5.0") and lft.polypolish_is_modern("polypolish 0.6.0") and
      lft.polypolish_is_modern("0.10.1") and not lft.polypolish_is_modern("unknown (x)"))
try:
    lft.records_with_topology([("x", "x", 1)], {})
    check("a contig missing from assembly_info.txt is an error", False)
except lft.RouteError:
    check("a contig missing from assembly_info.txt is an error", True)
try:
    lft.flye_command("flye", "pacbio", "r", "o", 1, False)
    check("an unknown platform is an error", False)
except lft.RouteError:
    check("an unknown platform is an error", True)

# --- truth_provenance reads the route: long-read-first polished with the benchmark reads is partially independent, not short-read-first
import json as _json  # noqa: E402
import truth_provenance as tp  # noqa: E402
with tempfile.TemporaryDirectory() as d:
    os.makedirs(d + "/s")
    row = {"sample_id": "s", "truth_source": "self_assembled_hybrid"}
    cases = (({}, "short_read_first_hybrid", "same_as_benchmark", "dependent"),
             ({"route": "unicycler"}, "short_read_first_hybrid", "same_as_benchmark", "dependent"),
             ({"route": "flye-polish", "short_read_polished": True, "polishers": ["medaka", "polypolish", "pypolca"]}, "long_read_first_hybrid", "same_as_benchmark", "partially_independent"),
             ({"route": "flye-polish", "short_read_polished": False, "polishers": ["medaka"]}, "long_read_only", "none", "independent"))
    for record, strategy, polish, independence in cases:
        with open(d + "/s/truth_provenance.json", "w") as handle:
            _json.dump(record, handle)
        got = tp.derive(row, d)
        check(f"truth_provenance for {record.get('route', 'no route')}{' short-polished' if record.get('short_read_polished') else ''}: {strategy} / {polish} / {independence}",
              (got["truth_assembly_strategy"], got["truth_polish_reads"], got["evaluation_independence"]) == (strategy, polish, independence), str(got)[:300])
    os.remove(d + "/s/truth_provenance.json")
    check("a missing build record falls back to the Unicycler rule", tp.derive(row, d)["truth_assembly_strategy"] == "short_read_first_hybrid")

print("\nFAILED: " + ", ".join(FAILED) if FAILED else "\nall passed")
sys.exit(1 if FAILED else 0)
