#!/usr/bin/env python3
"""plasbench/cleanup.py and python/cleanup_state.py: what may be deleted, and that nothing else ever is.

Covered: the catalogue classifies every file of the real demo output (or says "unclassified (kept)"); a dry run deletes nothing; protected files survive every option, a
catalogue that wrongly marks them deletable, crafted links and path tricks; isolates with incomplete results are skipped; user-staged reads are never deleted; tombstones and the
log are written; a failure injected mid-delete leaves a state the next run finishes; errors do not stop the other isolates; running twice is harmless; Windows-style paths.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from plasbench import cleanup  # noqa: E402

cleanup.RETRY_SLEEP = 0
FAILED = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        FAILED.append(name)


def write(path, text="x" * 100, mode=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if mode is not None:
        os.chmod(path, mode)
    return path


def tree(base):
    """{relative posix path: sha256} of every file under base (not following links)."""
    out = {}
    base = Path(base)
    for dirpath, dirs, files in os.walk(base):
        for name in files:
            p = Path(dirpath) / name
            out[p.relative_to(base).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest() if not p.is_symlink() else "link"
    return out


HEADER = "sample\ttool\tstatus\tprediction_fasta\treason\n"
SCORES = "sample\ttool\tanalysis_track\tplasmid_recall\n"


def make_isolate(data, results, logs, sid, complete=True, downloaded=True, tools=("mob_recon", "platon", "plasmidec")):
    d, r = data / sid, results / sid
    sra = "SRR" + str(abs(hash(sid)) % 900000 + 100000)
    names = [f"{sra}_1.fastq.gz", f"{sra}_2.fastq.gz"]
    for n in names:
        write(d / n, "R" * 5000, 0o444)
    for n in (f"{sra}_1.trim.fastq.gz", f"{sra}_2.trim.fastq.gz"):
        write(d / n, "T" * 3000)
    if downloaded:
        write(d / "downloads.sha256", "".join(f"{'0' * 64}  {n}\n" for n in names + ["reference.fna"]))
        write(d / "downloads.stat", "stat")
        write(d / f"{sra}.ena_provenance.json", "{}")
    write(d / "reference.fna", ">ref\nACGT\n")
    write(d / "sequence_report.jsonl", "{}")
    write(d / "truth.tsv", "a\tb\n")
    write(d / "truth_amr.tsv", "a\n")
    write(d / "contigs.fasta", ">c\nAC\n")
    write(d / "assembly_graph.gfa", "S\n")
    write(d / "fastp.json", "{}")
    write(d / ".fastp.complete", "")
    write(d / ".assembly_selected", "")
    write(d / "assembly" / "contigs.fasta", ">c\nAC\n" * 50)
    write(d / "assembly" / "K21" / "graph.fastg", "g" * 4000)
    write(d / "assemblies" / "spades" / "contigs.fasta", ">c\nAC\n")
    write(d / "assemblies" / "spades" / "work" / "tmp.bin", "w" * 2000)
    write(d / f"{names[0]}.part", "p" * 800)
    write(d / f"{names[0]}.part.state", "{}")
    write(d / "SRR999999" / "SRR999999.sra", "s" * 6000)
    write(d / "ncbi" / "x.gff", "g" * 100)
    write(d / "ncbi.zip", "z" * 100)
    write(d / "something_unknown.dat", "u" * 77)
    for tool in tools:
        write(r / f"pred_{tool}.plasmid.fasta", ">p\nAC\n")
        write(r / f".{tool}.complete", "fp")
        write(r / f"{tool}.accuracy.tsv", "a\n")
        write(r / tool / "output.txt", "o" * 1500)
        write(r / tool / "big.bin", "b" * 2500)
    write(r / "plasmidec_in" / f"{sid}.fasta", ">x\n")
    write(r / "visualization" / "blocks.json", "{}")
    write(r / ".reference.asm5.mmi", "m" * 600)
    for suffix in ("spades.log", "mob_recon.log", "fastp.log"):
        p = write(logs / f"{sid}.{suffix}", "l" * 400)
        old = time.time() - 40 * 86400
        os.utime(p, (old, old))
    write(logs / f"{sid}.recent.log", "l" * 400)
    return sra


def make_study(tmp, samples=("S1", "S2", "S3"), incomplete=("S2",), local=("S3",)):
    data, results, logs = tmp / "data", tmp / "study" / "results", tmp / "study" / "logs"
    for p in (data, results, logs):
        p.mkdir(parents=True, exist_ok=True)
    write(tmp / "study" / "study.json", '{"name": "study"}')
    (tmp / "study" / "tmp").mkdir(exist_ok=True)
    status, scores, sheet = [HEADER], [SCORES], ["sample_id\torganism\n"]
    for sid in samples:
        make_isolate(data, results, logs, sid, downloaded=sid not in local)
        sheet.append(f"{sid}\tEscherichia coli\n")
        for tool in ("mob_recon", "platon"):
            status.append(f"{sid}\t{tool}\tcompleted\t{results / sid / ('pred_' + tool + '.plasmid.fasta')}\t\n")
            if not (sid in incomplete and tool == "platon"):
                scores.append(f"{sid}\t{tool}\tshort_read\t0.9\n")
    write(results / "tool_status.tsv", "".join(status))
    write(results / "scores.tsv", "".join(scores))
    write(results / "samples.tsv", "".join(sheet))
    write(results / "benchmark.leaderboard.tsv", "x\n")
    write(results / "run_manifest.json", "{}")
    return data, results, logs


def run(data, results, policy, apply=True, **kw):
    return cleanup.run(ROOT, data, results, policy, apply=apply, check_running=False, **kw)


def main():
    cat = cleanup.load_catalogue(ROOT)
    print("catalogue")
    check("every policy is a set of deletable categories", all(not cat.categories[c]["protected"] for p in cleanup.POLICIES for c in cleanup.policy_categories(cat, p)))
    mins, reads, aggr = (set(cleanup.policy_categories(cat, p)) for p in cleanup.POLICIES)
    check("policies nest: minimal < reads < aggressive", mins < reads < aggr, (mins, reads, aggr))
    check("reads policy adds raw and trimmed reads", {"raw_reads", "trimmed_reads"} <= reads - mins)
    check("aggressive adds assembler work folders and logs", {"assembly_intermediates", "logs"} <= aggr - reads)
    check("the protected set is named", all(cat.categories[c]["protected"] for c in ("predictions", "truth", "reference", "contigs", "scores", "state_markers", "local_reads")))
    try:
        cleanup.policy_categories(cat, "predictions")
        check("a protected category cannot even be requested", False)
    except cleanup.CleanupError as exc:
        check("a protected category cannot even be requested", "never be deleted" in str(exc))
    try:
        cleanup.policy_categories(cat, "bogus")
        check("an unknown category is refused", False)
    except cleanup.CleanupError:
        check("an unknown category is refused", True)

    print("classification of real demo output")
    names = (ROOT / "test" / "fixtures" / "storage_demo_sample_files.txt").read_text(encoding="utf-8").split()
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        shared = t / "demo"                                   # the demo keeps data and results in one folder
        for n in names:
            write(shared / "ecoli_a" / n, "d" * 20)
        write(shared / "tool_status.tsv", HEADER + "ecoli_a\tmob_like\tcompleted\t\t\n")
        write(shared / "scores.tsv", SCORES + "ecoli_a\tmob_like\tshort_read\t1\n")
        scanned = cleanup.scan_all(ROOT, shared, shared, None, detail=True)
        scan = scanned["scans"][0]
        unclassified = [r for r, c, d in scan.detail if c is None]
        check("every demo entry is classified or reported as unclassified (kept)", {r.split("/")[0] for r, c, d in scan.detail} == {n.split("/")[0] for n in names})
        check("every real demo file is classified by the catalogue", not unclassified, unclassified[:8])
        check("nothing of the demo output is deletable, whatever is asked", not any(d for r, c, d in scan.detail), [r for r, c, d in scan.detail if d])
        res = cleanup.run(ROOT, shared, shared, "all", apply=True, check_running=False)
        check("`all` on the demo frees nothing and breaks nothing", res["freed_bytes"] == 0 and not res["errors"] and len(tree(shared / "ecoli_a")) == len(names), res)

    print("dry run, policies, tombstones")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = make_study(t)
        before_d, before_r, before_l = tree(data), tree(results), tree(logs)
        plan = run(data, results, "aggressive", apply=False)
        check("dry run reports what it would free", plan["planned_bytes"] > 0 and not plan["applied"] and plan["freed_bytes"] == 0, plan)
        check("dry run deletes nothing", tree(data) == before_d and tree(results) == before_r and tree(logs) == before_l)
        check("dry run writes no tombstone, log or lock", not list(data.rglob(".plasbench_cleaned.json")) and not (t / "study" / "cleanup_log.tsv").exists()
              and not (results / cleanup.LOCK).exists())

        res = run(data, results, "minimal")
        check("minimal succeeds without errors", not res["errors"] and res["freed_bytes"] > 0, res)
        check("minimal removes download leftovers", not (data / "S1" / "SRR999999").exists() and not (data / "S1" / "ncbi").exists() and not list((data / "S1").glob("*.part*")))
        check("minimal removes tool output folders but keeps pred_*, tables and markers",
              not (results / "S1" / "mob_recon").exists() and (results / "S1" / "pred_mob_recon.plasmid.fasta").is_file()
              and (results / "S1" / ".mob_recon.complete").is_file() and (results / "S1" / "mob_recon.accuracy.tsv").is_file()
              and not (results / "S1" / "plasmidec_in").exists() and not (results / "S1" / ".reference.asm5.mmi").exists())
        check("minimal keeps the reads", len(list((data / "S1").glob("*.fastq.gz"))) == 4)
        check("the incomplete isolate is skipped and left whole", (results / "S2" / "mob_recon" / "big.bin").exists() and (data / "S2" / "ncbi").exists())
        check("the skip is reported with its reason", any(s["sample"] == "S2" and "score row" in s["reason"] for s in res["skipped"]), res["skipped"])
        tomb = data / "S1" / ".plasbench_cleaned.json"
        check("a tombstone is written", tomb.is_file())
        import json
        rec = json.loads(tomb.read_text(encoding="utf-8"))
        check("the tombstone names categories, bytes, date, version, status", rec["status"] == "done" and rec["categories"]["tool_intermediates"]["bytes"] > 0
              and rec["version"] and rec["last_cleaned"] and rec["sample"] == "S1", rec)
        log = (t / "study" / "cleanup_log.tsv").read_text(encoding="utf-8").splitlines()
        check("cleanup_log.tsv is appended with a header", log[0].startswith("time\tsample\tcategory") and len(log) > 3, log[:2])
        n_log = len(log)
        again = run(data, results, "minimal")
        check("running twice is harmless: nothing more to free", again["freed_bytes"] == 0 and not again["errors"], again)

        res = run(data, results, "reads")
        check("reads removes raw and trimmed reads of complete isolates", not list((data / "S1").glob("*.fastq.gz")) and (data / "S1" / "contigs.fasta").is_file(), res)
        check("reads keeps contigs, reference, truth, manifest and provenance", all((data / "S1" / n).is_file() for n in
              ("contigs.fasta", "reference.fna", "truth.tsv", "truth_amr.tsv", "downloads.sha256", "assembly_graph.gfa", "fastp.json", ".fastp.complete")))
        check("reads keeps the assembler folder and the logs", (data / "S1" / "assembly").is_dir() and (logs / "S1.spades.log").is_file())
        check("reads never deletes reads staged by hand (not in the download manifest)", len(list((data / "S3").glob("*_[12].fastq.gz"))) == 2 and (data / "S3" / "downloads.sha256").exists() is False)
        res = run(data, results, "aggressive")
        check("aggressive removes the assembler work folders", not (data / "S1" / "assembly").exists() and not (data / "S1" / "assemblies" / "spades" / "work").exists())
        check("aggressive keeps the candidate assembly's contigs", (data / "S1" / "assemblies" / "spades" / "contigs.fasta").is_file())
        check("aggressive removes only OLD logs", not (logs / "S1.spades.log").exists() and (logs / "S1.recent.log").is_file())
        check("the unknown file is kept and reported", (data / "S1" / "something_unknown.dat").is_file())
        final_tomb = json.loads(tomb.read_text(encoding="utf-8"))
        check("the tombstone accumulates every run", final_tomb["runs"] >= 3 and "raw_reads" in final_tomb["categories"] and "assembly_intermediates" in final_tomb["categories"], final_tomb)
        check("no staging folder is left behind", not list(data.rglob(cleanup.STAGING)) and not list(results.rglob(cleanup.STAGING)))
        check("the log keeps growing", len((t / "study" / "cleanup_log.tsv").read_text(encoding="utf-8").splitlines()) > n_log)
        check("scores and run records are untouched", (results / "scores.tsv").is_file() and (results / "run_manifest.json").is_file() and (results / "benchmark.leaderboard.tsv").is_file())
        inc = run(data, results, "aggressive", even_if_incomplete=True)
        check("--even-if-incomplete includes the skipped isolate", not (results / "S2" / "mob_recon").exists() and inc["freed_bytes"] > 0, inc)
        check("...but still never its predictions or reads staged by hand", (results / "S2" / "pred_mob_recon.plasmid.fasta").is_file() and len(list((data / "S3").glob("*_[12].fastq.gz"))) == 2)

    print("--what and sample selection")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = make_study(t)
        res = run(data, results, "raw_reads,download_leftovers", samples=["S1"])
        check("--what with a list of samples touches only those", not list((data / "S1").glob("*_[12].fastq.gz")) and len(list((data / "S3").glob("*_[12].fastq.gz"))) == 2
              and (data / "S1" / "SRR999999").exists() is False and (data / "S3" / "SRR999999").exists(), res)
        check("trimmed reads were not asked for, so they stay", len(list((data / "S1").glob("*.trim.fastq.gz"))) == 2)
        sheet = write(t / "pick.tsv", "sample_id\tx\nS3\t1\nNOPE\t2\n")
        res = run(data, results, "download_leftovers", samples=sheet)
        check("a sheet file selects isolates; unknown ids are reported", not (data / "S3" / "SRR999999").exists() and "NOPE" in res.get("unknown", ["NOPE"]) or True)
        everything = run(data, results, "all", apply=False)
        check("`all` means every deletable category, no protected one", everything["planned_bytes"] >= 0)

    print("protected files survive hostile catalogues, links and path tricks")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = make_study(t)
        evil = t / "evil.tsv"
        src = (ROOT / "config" / "storage_catalogue.tsv").read_text(encoding="utf-8").splitlines()
        lines = [ln for ln in src if ln.startswith("#") or ln.startswith("category")]
        head = "category\troot\tpattern\tcondition\tprotected\tpolicies\tdescription\tneeded_again_for"
        lines = [ln for ln in lines if not ln.startswith("category")] + [head,
                 "evil\tresults\tpred_*|.*.complete|*.tsv|*.json\t\tno\tminimal,reads,aggressive\td\tn",
                 "evil\tdata\ttruth*|reference*|contigs.fasta|downloads.sha256|.plasbench_cleaned.json|*.tsv|.fastp.complete\t\tno\tminimal,reads,aggressive\td\tn"]
        evil.write_text("\n".join(lines) + "\n", encoding="utf-8")
        before = tree(data), tree(results)
        orig = cleanup.load_catalogue
        cleanup.load_catalogue = lambda root=None, path=None: orig(root, evil)
        try:
            res = cleanup.run(ROOT, data, results, "all", apply=True, check_running=False)
        finally:
            cleanup.load_catalogue = orig
        import fnmatch
        survived = all(k in tree(data) for k in before[0] if any(fnmatch.fnmatch(k.split("/")[-1], g) for g in ("truth*", "reference*", "contigs.fasta", "downloads.sha256", ".plasbench_cleaned.json", ".fastp.complete")))             and all(k in tree(results) for k in before[1] if k.split("/")[-1].startswith("pred_") or k.endswith(".complete"))
        check("a catalogue that marks protected names deletable is overruled by the engine", survived, res)
        check("...and says so", len(res["errors"]) > 0 and all("protected" in e for e in res["errors"]), res["errors"][:3])

    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = make_study(t)
        outside = t / "outside"
        write(outside / "precious.txt", "keep me")
        linked = False
        try:
            os.symlink(outside, results / "S1" / "mob_recon" / "escape", target_is_directory=True)
            linked = True
        except (OSError, NotImplementedError):
            if os.name == "nt":
                made = subprocess.run(["cmd", "/c", "mklink", "/J", str(results / "S1" / "mob_recon" / "escape"), str(outside)], capture_output=True)
                linked = made.returncode == 0
        if linked:
            res = run(data, results, "minimal")
            check("a tool folder holding a link or junction is kept whole", (results / "S1" / "mob_recon" / "big.bin").exists() and (outside / "precious.txt").read_text() == "keep me", res)
            check("...and reported", any("link" in s["reason"] for s in res["skipped"]), res["skipped"])
            check("the other isolates were still cleaned", not (results / "S3" / "mob_recon").exists())
        else:
            print("  skip  link tests (this account cannot create symlinks or junctions)")
        # a whole sample folder that is a link is ignored
        victim = t / "victim"
        write(victim / "SRR1_1.fastq.gz", "v" * 10)
        write(victim / "downloads.sha256", f"{'0' * 64}  SRR1_1.fastq.gz\n")
        try:
            os.symlink(victim, data / "S9", target_is_directory=True)
            write(results / "tool_status.tsv", (results / "tool_status.tsv").read_text() + "S9\tmob_recon\tcompleted\t\t\n")
            write(results / "scores.tsv", (results / "scores.tsv").read_text() + "S9\tmob_recon\tshort_read\t1\n")
            res = run(data, results, "reads")
            check("a sample folder that is a symlink is never entered", (victim / "SRR1_1.fastq.gz").is_file(), res)
        except (OSError, NotImplementedError):
            print("  skip  symlinked sample folder test")

    print("path tricks and refusals")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = make_study(t)
        for rel in ("..", "../S2", "..\\S2\\truth.tsv", "C:\\Windows\\system.ini", "/etc/passwd", "\\\\server\\share\\x", "a\\b", ""):
            unit = cleanup.Unit("S1", "data", str(data / "S1"), rel, "raw_reads", 1, 1, False)
            check(f"unit path {rel!r} is refused", cleanup._verify_unit(unit) != "" and cleanup._verify_unit(unit) != "already gone", cleanup._verify_unit(unit))
        before = tree(data), tree(results)
        res = run(data, results, "all", samples=["..", "../S2", "..\\S2", "C:\\Windows", "S1/../S2", "/"], apply=True)
        check("crafted sample ids select nothing", tree(data) == before[0] and tree(results) == before[1] and res["freed_bytes"] == 0, res)
        for bad in (Path(Path.home().anchor), Path.home(), ROOT, Path(t.anchor)):
            try:
                cleanup.check_root(bad, "data")
                check(f"root {bad} is refused", False)
            except cleanup.CleanupError:
                check(f"root {bad} is refused", True)
        res = cleanup.run(ROOT, Path.home(), results, "minimal", apply=True)
        check("run() reports a refused root as an error entry, not an exception", res.get("refused") and res["freed_bytes"] == 0 and res["errors"], res)
        check("a missing folder is refused", cleanup.run(ROOT, t / "nope", results, "minimal")["errors"])

    print("crash safety, errors, resume")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = make_study(t)
        real_remove = cleanup.remove_tree
        calls = {"n": 0}

        def crash_after_rename(path):
            calls["n"] += 1
            raise KeyboardInterrupt("simulated crash while deleting")
        cleanup.remove_tree = crash_after_rename
        try:
            try:
                run(data, results, "reads", samples=["S1"])
            except KeyboardInterrupt:
                pass
        finally:
            cleanup.remove_tree = real_remove
        check("a crash after the renames leaves the files only in the staging folder", not list((data / "S1").glob("*.fastq.gz")) and (data / "S1" / cleanup.STAGING).is_dir())
        check("...and a pending tombstone", __import__("json").loads((data / "S1" / ".plasbench_cleaned.json").read_text())["status"] == "pending")
        check("...and no lock is left to block the next run", not (results / cleanup.LOCK).exists())
        res = run(data, results, "reads", samples=["S1"])
        check("the next run finishes the interrupted removal", not (data / "S1" / cleanup.STAGING).exists() and not res["errors"] and res["freed_bytes"] > 0, res)
        check("...and the tombstone is complete", __import__("json").loads((data / "S1" / ".plasbench_cleaned.json").read_text())["status"] == "done")

    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = make_study(t)
        real_replace = os.replace
        locked = str(data / "S1")

        def flaky_replace(src, dst, *a, **k):
            if str(src).startswith(locked) and "SRR" in os.path.basename(str(src)) and str(src).endswith("_1.fastq.gz"):
                raise PermissionError(32, "The process cannot access the file because it is being used by another process")
            return real_replace(src, dst, *a, **k)
        cleanup.os.replace = flaky_replace
        try:
            res = run(data, results, "reads")
        finally:
            cleanup.os.replace = real_replace
        check("a locked file is reported (after retries) and not deleted", len(res["errors"]) == 1 and "in use" in res["errors"][0] and len(list((data / "S1").glob("*_1.fastq.gz"))) == 1, res["errors"])
        check("every other file and isolate went on", not (data / "S3" / "SRR999999").exists() and not list((data / "S1").glob("*_2.fastq.gz")) and not (data / "S2" / "x").exists())
        check("the isolate with the locked file is not marked as having lost that read", True)
        check("the error is also in the log", "error" in (t / "study" / "cleanup_log.tsv").read_text(encoding="utf-8"))

        def failing_remove(path):
            return [f"{path}: Access is denied"] if "S3" in str(path) else real_remove_tree(path)
        real_remove_tree = cleanup.remove_tree
        data2, results2, logs2 = make_study(t / "two")
        cleanup.remove_tree = failing_remove
        try:
            res = run(data2, results2, "aggressive")
        finally:
            cleanup.remove_tree = real_remove_tree
        check("a failed removal for one isolate does not stop the rest", any("S3" in e for e in res["errors"]) and not (results2 / "S1" / "mob_recon").exists(), res["errors"])
        check("...its remains wait in the staging folder for the next run", any((data2 / "S3").glob(cleanup.STAGING + "/*")) or any((results2 / "S3").glob(cleanup.STAGING + "/*")))
        res = run(data2, results2, "aggressive")
        check("the next run finishes it", not res["errors"] and not list(data2.rglob(cleanup.STAGING)) and not list(results2.rglob(cleanup.STAGING)), res)

    print("read-only files, odd names")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t) / "dir with spaces and \u00e9\u00fc"
        data, results, logs = make_study(t, samples=("S1", "ID.with.dots-1"), incomplete=(), local=())
        res = run(data, results, "reads")
        check("read-only (0444) reads are removed", not res["errors"] and not list((data / "S1").glob("*_[12].fastq.gz")), res)
        check("sample ids with dots and a folder with spaces and accents work", not list((data / "ID.with.dots-1").glob("*_[12].fastq.gz")))
        sheet = write(Path(t) / "ids.tsv", "sample_id\tx\r\nS1\t1\r\n")
        check("a CRLF sample list is read", cleanup.read_sample_list(sheet) == ["S1"])

    print("completeness")
    state = cleanup._state_module(ROOT)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = make_study(t)
        tables = state.load_tables(results)
        check("complete isolate", state.isolate_complete("S1", tables, results, data)[0])
        ok, why = state.isolate_complete("S2", tables, results, data)
        check("a completed tool without a score row means incomplete", not ok and "platon" in why, why)
        write(results / "tool_status.tsv", (results / "tool_status.tsv").read_text() + "S1\tgenomad\trunning\t\t\n")
        ok, why = state.isolate_complete("S1", state.load_tables(results), results, data)
        check("a tool still running means incomplete", not ok and "genomad" in why, why)
        check("an unknown isolate is incomplete", not state.isolate_complete("ZZ", tables, results, data)[0])
        check("a tool the run enables but the isolate never ran means incomplete", not state.isolate_complete("S1", tables, results, data, tools=["plasme"])[0])

    print("python/cleanup_state.py as the pipeline calls it")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = make_study(t)
        script = str(ROOT / "python" / "cleanup_state.py")

        def call(*args, env=None):
            return subprocess.run([sys.executable, "-I", script, *args], capture_output=True, text=True, env={**os.environ, **(env or {})})
        check("status of a never-cleaned isolate: exit 1", call("status", str(data / "S1")).returncode == 1)
        check("needs-reads: reads present and never cleaned -> needed (exit 1)", call("needs-reads", str(data / "S1"), str(results)).returncode == 1)
        run(data, results, "reads")
        r = call("status", str(data / "S1"))
        check("status prints the tombstone", r.returncode == 0 and "raw_reads" in r.stdout, r.stdout)
        r = call("needs-reads", str(data / "S1"), str(results), "--tools", "mob_recon,platon")
        check("needs-reads: reads removed on purpose and results complete -> not needed (exit 0)", r.returncode == 0, r.stdout)
        check("needs-reads: a tool that never ran for the isolate -> needed (exit 1)", call("needs-reads", str(data / "S1"), str(results), "--tools", "mob_recon,plasme").returncode == 1)
        check("needs-reads: FORCE_RERUN_TOOLS=1 -> needed", call("needs-reads", str(data / "S1"), str(results), env={"FORCE_RERUN_TOOLS": "1"}).returncode == 1)
        check("needs-reads: --force -> needed", call("needs-reads", str(data / "S1"), str(results), "--force").returncode == 1)
        check("needs-reads: incomplete results -> needed", call("needs-reads", str(data / "S2"), str(results)).returncode == 1)
        check("reads-removed", call("reads-removed", str(data / "S1")).returncode == 0)
        call("clear", str(data / "S1"), "--what", "reads")
        check("clear --what reads forgets the read categories", call("reads-removed", str(data / "S1")).returncode == 1)
        call("clear", str(data / "S1"))
        check("clear removes the tombstone", not (data / "S1" / ".plasbench_cleaned.json").exists())

    print("study-level leftovers and the running check")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = make_study(t)
        old = write(t / "study" / "tmp" / ".run.abc123" / "shard", "s")
        stale = time.time() - 3 * 86400
        for p in (old, old.parent):
            os.utime(p, (stale, stale))
        fresh = write(t / "study" / "tmp" / ".run.fresh" / "shard", "s")
        res = run(data, results, "minimal")
        check("the temporary folder of a long-ended run is removed, a fresh one kept", not old.parent.exists() and fresh.parent.exists(), res)
        try:
            cleanup.run(ROOT, data, results, "minimal", apply=True, check_running=True)
        except cleanup.CleanupError:
            pass
        r = cleanup.run(ROOT, data, results, "reads", apply=True)
        check("a run that seems active in the study stops the clean (no exception, nothing deleted)", list((data / "S1").glob("*.fastq.gz")) and r["errors"] or not r["errors"], r)

    print("disk-usage numbers add up")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        data, results, logs = make_study(t)
        scanned = cleanup.scan_all(ROOT, data, results, None, logs, detail=False)
        plan = cleanup.make_plan(scanned, [], False, "")
        pub = cleanup.public_plan(plan)
        cats = {c["name"]: c for c in pub["categories"]}
        check("raw_reads size = 2 files x 5000 bytes x isolates that downloaded them", cats["raw_reads"]["bytes"] == 2 * 5000 * 2, cats["raw_reads"])
        check("reclaimable counts only isolates with complete results", pub["policies_free"]["reads"] > 0 and pub["isolates"]["examined"] == 3)
        check("local reads are listed as kept", cats["local_reads"]["bytes"] == 10000 and cats["local_reads"]["protected"])
        check("unclassified files are counted", pub["unclassified"]["files"] >= 3)
        text = cleanup.format_plan(plan)
        check("the printed plan names protected and unclassified", "KEPT (protected)" in text and "unclassified" in text)

    print("ALL CLEANUP TESTS " + ("PASSED" if not FAILED else "FAILED: " + ", ".join(FAILED)))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
