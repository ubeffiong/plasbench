#!/usr/bin/env python3
"""python/consolidate_results.py: the union of batch results (and of results made elsewhere) is faithful, deterministic, fast and never touches a batch folder."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plasbench import batching  # noqa: E402

SCRIPT = ROOT / "python" / "consolidate_results.py"
failures = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'}: {label}{'' if condition else ' -- ' + str(detail)}")
    if not condition:
        failures.append(label)


# Headers as the stage scripts write them (scripts/01_download.sh, 03_assemble.sh, 04_run_tools.sh, 05_score.sh); scores.tsv is shortened.
HEADERS = {
    "download_status.tsv": "sample\tstatus\treason",
    "assembly_status.tsv": "sample\tstatus\tcontigs\treason\truntime_seconds\tcause\tadvice\tmemory_gb_used\tneeded_gb\tattempts\tassembly_mode",
    "short_read_qc.tsv": "sample\tqc_status\treasons\tintegrity",
    "short_read_qc_status.tsv": "sample\tqc_status\treasons\taction",
    "tool_status.tsv": "sample\ttool\tstatus\tprediction_fasta\treason\truntime_seconds\tpeak_rss_kb",
    "tool_outcomes.tsv": "sample\ttool\tstatus\texit_code\tfailure_class\tattempts",
    "tool_run_resources.tsv": "sample\ttool\tthreads\tattempt_seconds\tpeak_rss_kb\trss_note",
    "score_failures.tsv": "sample\ttool\tstage\treason",
    "scores.tsv": "sample\ttool\tanalysis_track\ttrue_plasmid_bp\tTP_bp\tFP_bp\tFN_bp\tplasmid_recall",
    "resource_profile.tsv": "tool\tsample\tsignature\tneeded_gb",
}
SHEET_HEADER = "sample_id\torganism\ttruth_technology\tx"
TOOLS = ("mob_recon", "platon", "genomad")


def row_for(table, sample, tool, salt=""):
    cols = HEADERS[table].split("\t")
    values = {"sample": sample, "tool": tool, "status": "completed", "reason": "", "analysis_track": "short_read", "true_plasmid_bp": "1000", "TP_bp": str(100 + len(sample) + len(salt)),
              "FP_bp": "5", "FN_bp": "7", "plasmid_recall": "0.5", "signature": "sig", "needed_gb": "4", "qc_status": "PASS", "action": "proceeded"}
    return "\t".join(values.get(c, "1") for c in cols)


def make_results(results, sample_ids, tools=TOOLS, salt="", header_override=None, files_per_sample=3):
    """A results folder as a batch run leaves it: stage tables keyed by sample, one folder per sample, some derived benchmark.* files."""
    results = Path(results)
    results.mkdir(parents=True, exist_ok=True)
    for table, header in HEADERS.items():
        header = (header_override or {}).get(table, header)
        lines = [header]
        for sample in sample_ids:
            if table in ("scores.tsv", "tool_status.tsv", "tool_outcomes.tsv", "tool_run_resources.tsv", "score_failures.tsv", "resource_profile.tsv"):
                for tool in tools:
                    lines.append(row_for(table, sample, tool, salt))
            else:
                lines.append(row_for(table, sample, "", salt))
        (results / table).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
    (results / "benchmark.leaderboard.tsv").write_text("derived\n", encoding="utf-8")
    (results / "stage_timing.tsv").write_text("stage\tseconds\n1\t2\n", encoding="utf-8")       # not sample-keyed
    for sample in sample_ids:
        folder = results / sample
        folder.mkdir(exist_ok=True)
        for i in range(files_per_sample):
            (folder / f"file{i}.txt").write_text(f"{sample} {i} {salt}\n", encoding="utf-8")
    (results / "run_manifest.json").write_text(json.dumps({"tool_version": "9.9", "tools": {"mob_recon": {"version": "3.1"}}, "generated_at": "2026-01-01"}), encoding="utf-8")


def sheet_text(ids):
    return SHEET_HEADER + "\n" + "".join(f"{i}\tOrg {n % 3}\thybrid\t{n}\n" for n, i in enumerate(ids))


def make_study(base, ids, size, done=None, states=None, salt="", **kw):
    """A batches folder for `ids` in batches of `size`; batches in `done` get results (state done), the rest stay pending."""
    base = Path(base)
    base.mkdir(parents=True, exist_ok=True)
    sheet = base / "cohort.tsv"
    sheet.write_text(sheet_text(ids), encoding="utf-8", newline="")
    bdir = base / "study" / "batches"
    plan = batching.ensure_plan(bdir, sheet, size, "file", "test", "../results")
    state = batching.State(bdir)
    for entry in plan["batches"]:
        k = entry["index"]
        if done is None or k in done:
            sub = batching.batch_ids_from_sheet(bdir / entry["sheet"])
            make_results(bdir / entry["id"] / "results", sub, salt=salt, **kw)
            state.update(entry["id"], state=(states or {}).get(k, "done"), rows=entry["rows"])
    return bdir, sheet


def run_script(*args, env=None):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], cwd=ROOT, capture_output=True, text=True, env={**os.environ, **(env or {})})


def tree_digest(folder):
    digest = hashlib.sha256()
    for path in sorted(Path(folder).rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(folder).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def lines(path):
    return Path(path).read_text(encoding="utf-8").splitlines()


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    ids = [f"s{n:03d}" for n in range(25)]

    print("two finished batches -> one union")
    bdir, sheet = make_study(tmp / "a", ids, 10)           # 3 batches: 10, 10, 5
    before = tree_digest(bdir)
    out = bdir.parent / "results"
    done = run_script("--batches-dir", bdir, "--no-aggregate")
    check("it exits 0", done.returncode == 0, done.stdout + done.stderr)
    check("the batch folders are not changed by it", tree_digest(bdir) == before)
    scores = lines(out / "scores.tsv")
    check("scores.tsv: one header and a row per sample and tool", scores[0] == HEADERS["scores.tsv"] and len(scores) == 1 + 25 * 3, len(scores))
    check("every sample-keyed stage table was merged", all((out / t).is_file() and len(lines(out / t)) > 1 for t in HEADERS), [t for t in HEADERS if not (out / t).is_file()])
    check("resource_profile.tsv (key in the second column) is merged too", len(lines(out / "resource_profile.tsv")) == 1 + 75)
    check("derived and non-sample tables are not copied", not (out / "benchmark.leaderboard.tsv").exists() and not (out / "stage_timing.tsv").exists())
    check("per-sample folders are present", all((out / s / "file0.txt").is_file() for s in ids))
    a, b = out / "s000" / "file1.txt", bdir / "b0001" / "results" / "s000" / "file1.txt"
    check("they are hard links where the filesystem allows (else copies)", os.path.samestat(a.stat(), b.stat()) or a.read_bytes() == b.read_bytes())
    sheet_out = lines(out / "samples.tsv")
    original = sheet.read_text(encoding="utf-8").splitlines()
    check("samples.tsv is the union of the sheet lines, byte for byte", sheet_out[0].startswith("#") and sheet_out[1:] == original, sheet_out[:3])
    summary = json.loads((out / "consolidation.json").read_text(encoding="utf-8"))
    check("consolidation.json: complete, 3 batches, 25 isolates", not summary["partial"] and summary["label"] is None and len(summary["batches_included"]) == 3 and summary["n_samples"] == 25, summary["label"])
    check("not-merged tables are listed", "stage_timing.tsv" in summary["tables_not_merged"])
    check("the merged manifest carries the consolidation", json.loads((out / "run_manifest.json").read_text(encoding="utf-8"))["consolidation"]["n_samples"] == 25)

    print("idempotent")
    snap = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
    again = run_script("--batches-dir", bdir, "--no-aggregate")
    check("a second run succeeds", again.returncode == 0, again.stderr)
    check("and every merged file is identical", snap == {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()})
    check("batch folders still untouched", tree_digest(bdir) == before)

    print("partial consolidation")
    bdir2, _ = make_study(tmp / "p", ids, 10, done={1, 3})
    done = run_script("--batches-dir", bdir2, "--no-aggregate")
    s2 = json.loads((bdir2.parent / "results" / "consolidation.json").read_text(encoding="utf-8"))
    check("two of three batches: labelled PARTIAL", done.returncode == 0 and s2["partial"] and s2["label"].startswith("PARTIAL: 2 of 3 batches (15 of 25 isolates)"), s2["label"])
    check("the missing batch is named", [m["id"] for m in s2["batches_missing"]] == ["b0002"])
    check("only the finished isolates are in the tables", len(lines(bdir2.parent / "results" / "scores.tsv")) == 1 + 15 * 3)
    check("the union sheet holds only the included batches' rows", len(lines(bdir2.parent / "results" / "samples.tsv")) == 1 + 1 + 15)
    bdir3, _ = make_study(tmp / "p2", ids, 10, done={1, 2, 3}, states={2: "partial"})
    done = run_script("--batches-dir", bdir3, "--no-aggregate")
    check("a partial batch (some isolates unscored) is still included", done.returncode == 0 and json.loads((bdir3.parent / "results" / "consolidation.json").read_text(encoding="utf-8"))["n_samples"] == 25)
    bdir4, _ = make_study(tmp / "p3", ids, 10, done={1, 2, 3}, states={2: "failed"})
    run_script("--batches-dir", bdir4, "--no-aggregate")
    s4 = json.loads((bdir4.parent / "results" / "consolidation.json").read_text(encoding="utf-8"))
    check("a failed batch is excluded and reported missing", s4["partial"] and [m["id"] for m in s4["batches_missing"]] == ["b0002"] and s4["batches_missing"][0]["state"] == "failed")
    nothing, _ = make_study(tmp / "p4", ids, 10, done=set())
    done = run_script("--batches-dir", nothing, "--no-aggregate")
    check("nothing finished is a clear refusal", done.returncode == 2 and "nothing to consolidate" in done.stderr, done.stderr)

    print("a sample added later: the union grows; a stale sample folder of ours goes")
    run_script("--batches-dir", bdir2, "--no-aggregate")
    batching.State(bdir2).update("b0002", state="done")
    make_results(bdir2 / "b0002" / "results", batching.batch_ids_from_sheet(bdir2 / "b0002" / "samples.tsv"))
    run_script("--batches-dir", bdir2, "--no-aggregate")
    s2 = json.loads((bdir2.parent / "results" / "consolidation.json").read_text(encoding="utf-8"))
    check("consolidating again after batch 2 finished is complete", not s2["partial"] and s2["n_samples"] == 25 and (bdir2.parent / "results" / "s010" / "file0.txt").is_file())

    print("results from other computers: --from")
    other = tmp / "other"
    make_results(other / "results", ["x1", "x2"], salt="z")
    (other / "samples.tsv").write_text(sheet_text(["x1", "x2"]), encoding="utf-8")
    done = run_script("--from", other / "results", "--out", tmp / "fromout", "--no-aggregate")
    check("a results folder with a samples.tsv beside it can be merged alone", done.returncode == 0 and len(lines(tmp / "fromout" / "scores.tsv")) == 1 + 6, done.stderr)
    done = run_script("--batches-dir", bdir, "--from", other / "results", "--out", tmp / "mixed", "--no-aggregate")
    check("and together with the study's batches", done.returncode == 0 and json.loads((tmp / "mixed" / "consolidation.json").read_text(encoding="utf-8"))["n_samples"] == 27, done.stderr)
    nosheet = tmp / "nosheet"
    make_results(nosheet, ["y1"])
    done = run_script("--from", nosheet, "--out", tmp / "nsout", "--no-aggregate")
    check("a folder with no sheet is refused with the way out", done.returncode == 2 and "--sheet" in done.stderr, done.stderr)
    pool = tmp / "pool.tsv"
    pool.write_text(sheet_text(["y1", "y2"]), encoding="utf-8")
    done = run_script("--from", nosheet, "--sheet", pool, "--out", tmp / "nsout", "--no-aggregate")
    check("--sheet supplies the rows", done.returncode == 0 and "y1" in (tmp / "nsout" / "samples.tsv").read_text(encoding="utf-8"), done.stderr)
    done = run_script("--from", tmp / "nothing_here", "--out", tmp / "o9", "--no-aggregate")
    check("a missing --from folder is a clear error", done.returncode == 2 and "not a folder" in done.stderr)

    print("duplicates")
    dup_same = tmp / "dup_same"
    make_results(dup_same / "results", ["s000", "s001"])             # same scores as the study's batch 1 (same salt "")
    (dup_same / "samples.tsv").write_text(sheet_text(["s000", "s001"]), encoding="utf-8")
    done = run_script("--batches-dir", bdir, "--from", dup_same / "results", "--out", tmp / "dsame", "--no-aggregate")
    s = json.loads((tmp / "dsame" / "consolidation.json").read_text(encoding="utf-8"))
    check("identical copies: the latest wins and the duplicates are reported", done.returncode == 0 and len(s["duplicates"]) == 2 and s["duplicates"][0]["kept"] == "dup_same"
          and not s["duplicates"][0]["conflicting_scores"], (done.stderr, s["duplicates"]))
    check("the duplicated isolate is in the scores once per tool", sum(1 for l in lines(tmp / "dsame" / "scores.tsv") if l.startswith("s000\t")) == 3)
    dup_diff = tmp / "dup_diff"
    make_results(dup_diff / "results", ["s000"], salt="different")
    (dup_diff / "samples.tsv").write_text(sheet_text(["s000"]), encoding="utf-8")
    done = run_script("--batches-dir", bdir, "--from", dup_diff / "results", "--out", tmp / "ddiff", "--no-aggregate")
    check("different scores for one isolate are refused", done.returncode == 2 and "DIFFERENT scores" in done.stderr and "s000" in done.stderr, done.stderr)
    done = run_script("--batches-dir", bdir, "--from", dup_diff / "results", "--out", tmp / "ddiff", "--no-aggregate", "--prefer", "latest")
    check("--prefer latest resolves it to the later source", done.returncode == 0 and any(l.startswith("s000\tmob_recon") and l.split("\t")[4] == str(100 + 4 + 9) for l in lines(tmp / "ddiff" / "scores.tsv")), done.stderr)
    done = run_script("--batches-dir", bdir, "--from", dup_diff / "results", "--out", tmp / "ddiff2", "--no-aggregate", "--prefer", "first")
    check("--prefer first keeps the earlier one", done.returncode == 0 and any(l.startswith("s000\tmob_recon") and l.split("\t")[4] == str(100 + 4) for l in lines(tmp / "ddiff2" / "scores.tsv")))

    print("header mismatch is an error")
    bad = tmp / "bad"
    make_results(bad / "results", ["q1"], header_override={"scores.tsv": HEADERS["scores.tsv"] + "\textra_column"})
    (bad / "samples.tsv").write_text(sheet_text(["q1"]), encoding="utf-8")
    done = run_script("--batches-dir", bdir, "--from", bad / "results", "--out", tmp / "badout", "--no-aggregate")
    check("different columns in scores.tsv: exit 2 naming the table and the column", done.returncode == 2 and "scores.tsv" in done.stderr and "extra_column" in done.stderr, done.stderr)
    check("and no merged scores.tsv is left half-written", not (tmp / "badout" / "scores.tsv").exists() or lines(tmp / "badout" / "scores.tsv")[0] == HEADERS["scores.tsv"])

    print("different tool sets and versions are warned about")
    ts = tmp / "toolset"
    make_results(ts / "results", ["t1"], tools=("mob_recon", "plasme"))
    (ts / "results" / "run_manifest.json").write_text(json.dumps({"tool_version": "8.0", "tools": {"mob_recon": {"version": "3.2"}}}), encoding="utf-8")
    (ts / "samples.tsv").write_text(sheet_text(["t1"]), encoding="utf-8")
    done = run_script("--batches-dir", bdir, "--from", ts / "results", "--out", tmp / "tsout", "--no-aggregate")
    check("tool set, PlasBench version and tool version differences are warned", done.returncode == 0 and "different set of tools" in done.stderr and "PlasBench 8.0" in done.stderr and "mob_recon 3.1 vs 3.2" in done.stderr, done.stderr)
    check("and recorded", len(json.loads((tmp / "tsout" / "consolidation.json").read_text(encoding="utf-8"))["warnings"]) == 3)

    print("--out inside a batch is refused; stage 6 is run over the union")
    done = run_script("--batches-dir", bdir, "--out", bdir / "b0001" / "results" / "inside", "--no-aggregate")
    check("a consolidated folder inside a batch's results is refused", done.returncode == 2 and "inside" in done.stderr)
    marker = tmp / "stage6_env.json"
    stub = tmp / "stage6_stub.py"
    stub.write_text("import json, os, sys\n"
                    "out = os.environ['RESULTS_DIR']\n"
                    "open(os.environ['STUB_MARKER'], 'w').write(json.dumps({k: os.environ.get(k) for k in ('RESULTS_DIR', 'SAMPLE_SHEET', 'DATA_DIR', 'LOG_DIR')}))\n"
                    "open(out + '/benchmark.report.html', 'w').write('<html><body class=\"x\"><h1>Report</h1></body></html>')\n", encoding="utf-8")
    done = run_script("--batches-dir", bdir4, "--data-dir", tmp / "data", "--log-dir", tmp / "logs",
                      env={"PLASBENCH_STAGE6_CMD": f'"{sys.executable}" "{stub}"', "STUB_MARKER": str(marker)})
    env_seen = json.loads(marker.read_text(encoding="utf-8")) if marker.is_file() else {}
    check("stage 6 ran with RESULTS_DIR, SAMPLE_SHEET (the union), DATA_DIR and LOG_DIR", done.returncode == 0 and env_seen.get("SAMPLE_SHEET", "").endswith("/results/samples.tsv")
          and env_seen.get("RESULTS_DIR", "").endswith("/results") and env_seen.get("DATA_DIR", "").endswith("/data") and env_seen.get("LOG_DIR", "").endswith("/logs"), (done.stderr, env_seen))
    html = (bdir4.parent / "results" / "benchmark.report.html").read_text(encoding="utf-8")
    check("a partial report carries the PARTIAL banner", html.count("<!--plasbench-consolidation-->") == 2 and "PARTIAL: 2 of 3 batches" in html and html.index("PARTIAL") < html.index("<h1>"), html[:300])
    run_script("--batches-dir", bdir4, "--out", bdir4.parent / "results", "--banner-only")
    check("the banner is applied once however often it is refreshed", html.count("<!--plasbench-consolidation-->") == 2 and (bdir4.parent / "results" / "benchmark.report.html").read_text(encoding="utf-8").count("<!--plasbench-consolidation-->") == 2)
    failing = run_script("--batches-dir", bdir4, env={"PLASBENCH_STAGE6_CMD": f'"{sys.executable}" -c "import sys; sys.exit(3)"'})
    check("a failing stage 6 makes the consolidation fail, keeping the merge", failing.returncode == 3 and (bdir4.parent / "results" / "scores.tsv").is_file())

    print("a 7000-isolate consolidation is fast")
    big_ids = [f"iso{n:05d}" for n in range(7000)]
    started = time.time()
    bbig, _ = make_study(tmp / "big", big_ids, 1000, files_per_sample=3)
    built = time.time() - started
    started = time.time()
    done = run_script("--batches-dir", bbig, "--no-aggregate")
    took = time.time() - started
    big_out = bbig.parent / "results"
    check(f"7000 isolates in 7 batches consolidate in {took:.1f}s (fixture took {built:.0f}s)", done.returncode == 0 and took < 90, (took, done.stderr))
    check("with every row and folder", len(lines(big_out / "scores.tsv")) == 1 + 7000 * 3 and sum(1 for _ in big_out.glob("iso*")) == 7000)
    started = time.time()
    again = run_script("--batches-dir", bbig, "--no-aggregate")
    check(f"consolidating again (nothing to do) takes {time.time() - started:.1f}s", again.returncode == 0 and time.time() - started < 90)

print("ALL CONSOLIDATE TESTS PASSED" if not failures else "CONSOLIDATE TESTS FAILED: " + "; ".join(failures))
sys.exit(1 if failures else 0)
