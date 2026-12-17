#!/usr/bin/env python3
"""Mobile element evaluation end to end on a constructed run: reference tables and alignments, through stage 6, to the report.

  python test/test_is_report.py [folder]     with a folder, the report stays there to look at (constructed data, not a result)
"""
import csv
import json
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


def table(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def paf(path, rows):
    path.write_text("".join(f"{n}\t{b - a}\t0\t{b - a}\t+\t{t}\t{size}\t{a}\t{b}\t{b - a}\t{b - a}\t{q}\n"
                            for n, t, a, b, q, size in rows), encoding="utf-8")


def script(name, *args):
    done = subprocess.run([sys.executable, str(ROOT / "python" / name)] + [str(a) for a in args], capture_output=True, text=True)
    check(f"{name} runs", done.returncode == 0, done.stderr[-1500:])


def section(page, name):
    found = re.search(r"<section id='%s'>.*?</section>" % name, page, re.S)
    return found.group(0) if found else ""


def build(folder):
    """Four isolates, one study each; three tools: keeps everything, breaks at the elements, and one that failed on an isolate."""
    random.seed(7)
    results, data = folder / "results", folder / "data"
    header = ["sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls", "strand", "completeness"]
    samples = ["iso%d" % i for i in range(1, 6)]
    for sample in samples:
        (data / sample).mkdir(parents=True)
        (results / sample).mkdir(parents=True)
        table(data / sample / "truth.tsv", ["sequence_id", "molecule_type", "length"], [["p", "PLASMID", 30000], ["chr", "CHROMOSOME", 50000]])
        table(data / sample / "truth_circular.tsv", ["sequence_id"], [["p"]])
        rows = [["p", 5000, 5800, "insertion_sequence", "IS26", "isescan+isfinder", "1", "IS6", 2, "+", "complete"],
                ["p", 9000, 9800, "insertion_sequence", "IS26", "isescan+isfinder", "1", "IS6", 2, "+", "complete"],
                ["p", 20000, 21300, "insertion_sequence", "ISEcp1", "isescan", "1", "IS1380", 1, "-", "complete"],
                ["p", 25000, 25400, "insertion_sequence", "IS5", "isescan", "1", "IS5", 1, "+", "partial"],
                ["p", 6500, 7400, "amr", "blaKPC", "amrfinder", "1", "", "", "", ""]]
        table(data / sample / "truth_features.tsv", header, rows)
        (data / sample / "annotation_provenance.json").write_text(json.dumps({"callers": {
            "isescan": {"status": "ok", "version": "1.7", "chromosome_searched": True},
            "isfinder": {"status": "ok", "version": "blast", "database": "my_is.fna", "database_sha256": "ab" * 32},
            "amrfinder": {"status": "ok"}}}), encoding="utf-8")
        caller = "integronfinder 2.0, predicted (a caller's prediction, not curated)"       # what import_integronfinder.py / stage 2 write
        table(data / sample / "truth_mobile_elements.tsv", ["sequence_id", "start", "end", "element_type", "name", "parent", "source"],
              [["p", 5000, 9800, "composite_transposon", "TnC", "", ""], ["p", 12000, 15000, "integron", "In1", "", caller],
               ["p", 12500, 13000, "gene_cassette", "cassette1", "In1", caller]])
        jitter = random.randint(0, 200)
        whole = [("w", "p", 2000 + jitter, 28000, 60, 30000)]
        broken = [("a", "p", 2000, 5300, 60, 30000), ("c", "p", 5800, 9000, 60, 30000), ("d", "p", 9800, 20000 + jitter, 60, 30000),
                  ("e", "p", 21300, 28000, 60, 30000)]
        for tool, lines in (("keeper", whole), ("breaker", broken), ("flaky", whole)):
            paf(results / sample / f"{tool}.pred_vs_ref.paf", lines)
            (results / sample / f"{tool}.pred_vs_ref.all.paf").write_text("", encoding="utf-8")
        table(results / sample / "pred_breaker.bins.tsv", ["bin_id", "sequence_id"], [["b1", "a"], ["b1", "c"], ["b2", "d"], ["b2", "e"]])
        table(results / sample / "breaker.bin_matches.tsv", ["bin_id", "true_plasmid", "match_status"], [["b1", "p", "matched"]])
    table(folder / "sheet.tsv", ["sample_id", "cluster_key", "organism"], [[s, "study_" + s, "Escherichia coli"] for s in samples])
    columns = [line for line in (ROOT / "config" / "table_contracts.tsv").read_text(encoding="utf-8").splitlines()
               if line.startswith("scores.tsv\t")][0].split("\t")[2].split(",")
    table(results / "scores.tsv", columns, [[{"sample": s, "tool": t, "analysis_track": "short_read"}.get(c, "1") for c in columns]
                                             for s in samples for t in ("keeper", "breaker", "flaky")])
    table(results / "tool_status.tsv", ["sample", "tool", "status", "reason"], [["iso1", "flaky", "failed", "exit 1"]])
    table(results / "leaderboard.tsv", ["rank", "tool", "mean_precision", "mean_recall", "mean_f1"], [[1, "keeper", 1, 1, 1]])
    return results, data


def stage(results, data, sheet, out):
    prefix = results / "benchmark"
    script("is_truth.py", "--data-dir", data, "--samples", sheet, "--scores", results / "scores.tsv", "--out-prefix", prefix)
    script("is_census.py", "--samples", sheet, "--data-dir", data, "--out-prefix", str(prefix) + ".is_census")
    for name in ("is_retention.py", "is_context.py"):
        script(name, "--results-dir", results, "--data-dir", data, "--samples", sheet, "--scores", results / "scores.tsv",
               "--tool-status", results / "tool_status.tsv", "--out-prefix", prefix)
    script("build_html_report.py", "--project-root", ROOT, "--scores", results / "scores.tsv", "--tool-status", results / "tool_status.tsv",
           "--leaderboard", results / "leaderboard.tsv", "--is-results-prefix", prefix, "--allow-input-mismatch", "--out", out)
    return out.read_text(encoding="utf-8") if out.is_file() else ""


def run(folder):
    results, data = build(folder)
    before = (results / "scores.tsv").read_bytes()
    page = stage(results, data, folder / "sheet.tsv", folder / "mge_sample_report.html")
    check("the primary scores are untouched", (results / "scores.tsv").read_bytes() == before)
    catalogue, retention, context = (section(page, n) for n in ("is-truth", "is-retention", "is-context"))
    check("the report names the callers of the reference", "isescan 1.7" in catalogue and "my_is.fna" in catalogue, catalogue[:600])
    for phrase in ("Uncertain, left out", "Adequately powered", "Recovery rates", "Boundaries:", "Where each recovered copy was put",
                   "Joined share by family", "number of IS copies", "Resistance genes within 1 kb"):
        check(f"retention section shows: {phrase}", phrase in retention)
    check("an element caller's output is reported as a prediction, never as curated", "not curated" in catalogue and "caller's prediction" in catalogue, catalogue[:900])
    check("integrons and cassettes from a caller reach the structural table and the report", "integron" in context and "gene cassette" in context.replace("_", " "), context[:600])
    census = section(page, "is-census")
    check("the census is in the report: decision, counts, groups and independent studies",
          "Decision:" in census and "5 of 5" in census and "Independent studies" in census and "href='#is-census'" in page, census[:700])
    check("composite preservation is drawn", "composite transposon" in context and "preserved" in context, context[:600])
    with open(results / "benchmark.is_retention_summary.tsv", encoding="utf-8") as handle:
        summary = {(r["tool"], r["family"]): r for r in csv.DictReader(handle, delimiter="\t")}
    check("a tool that keeps everything and one that breaks differ",
          (summary[("keeper", "all")]["joined_fraction"], summary[("breaker", "all")]["joined_fraction"]) == ("1.0000", "0.0000"), summary)
    check("the partial reference call is counted apart, not in the headline",
          (summary[("keeper", "all")]["n_copies"], summary[("keeper", "uncertain_annotation")]["n_copies"]) == ("15", "5"), summary)
    check("five plasmids from five studies are not flagged underpowered", summary[("keeper", "all")]["underpowered"] == "false")
    # The maps: drawn from the tables, one panel per plasmid, every tool a row, nothing invented for a run that failed.
    maps = section(page, "mge-maps")
    check("the maps section is in the report and linked", bool(maps) and "href='#mge-maps'" in page, maps[:300])
    check("the linear map has the reference row and a row for each tool", maps.count("<svg") >= 3 and "Reference" in maps
          and all(">%s<" % tool in maps for tool in ("Keeper", "Breaker", "Flaky")))
    check("copies are framed by outcome: joined for the keeper, a dashed frame for a missed copy",
          "stroke='#1b7837'" in maps and "stroke-dasharray='3 2'" in maps)
    check("a tool whose run failed is labelled, not drawn as an empty success", "no record of this tool aligns to this plasmid" in maps)
    check("its copies are framed as not aligned, not as measured misses", "no aligned record on this plasmid" in maps)
    check("the circular map carries a clickable outcome for every tool", "class='mge-hit'" in maps and "data-info=" in maps and "mge-circle" in maps)
    check("the composite transposon is drawn with its flanking copies and cargo", "TnC" in maps and "1 resistance gene(s) between the copies" in maps)
    check("the burden plot states denominators and intervals", "95% interval" in retention and "n=" in retention, retention[-600:])
    check("the maps hold no script that loads anything from the network", "http://" not in maps and "https://" not in maps.replace("http://www.w3.org", ""))
    with open(results / "benchmark.mge_map_blocks.tsv", encoding="utf-8") as handle:
        blocks = list(csv.DictReader(handle, delimiter="\t"))
    check("the alignment blocks table has each tool's records on the plasmid only",
          blocks and {b["sequence_id"] for b in blocks} == {"p"} and {b["tool"] for b in blocks} == {"keeper", "breaker", "flaky"}, blocks[:2])
    metadata = (results / "benchmark.mge_run.tsv").read_text(encoding="utf-8")
    check("run metadata records the version, resolver and settings",
          all(k in metadata for k in ("plasbench_version", "annotation_parser_revision", "evaluation_flank_bp", "cohort_sheet_sha256")))

    # IS calling off: the sections say so and no zero is shown.
    for sample in data.iterdir():
        table(sample / "truth_features.tsv", ["sequence_id", "start", "end", "feature_type", "label", "source", "version"], [])
        (sample / "annotation_provenance.json").write_text(json.dumps({"callers": {"isescan": {"status": "not_evaluated"}}}), encoding="utf-8")
        (sample / "truth_mobile_elements.tsv").unlink()
    page = stage(results, data, folder / "sheet.tsv", folder / "without.html")
    for name in ("is-truth", "is-retention", "is-context"):
        check(f"without IS calls {name} is listed as not run, with no figures", f"data-notrun='{name}'" in page and not section(page, name))
    census = section(page, "is-census")
    check("without IS calls the census says incomplete with no isolate measured, never a zero count of insertion sequences",
          "incomplete" in census and "0 of 5" in census and "Not measured" in census, census[:600])
    check("without IS calls no map is drawn", "<svg" not in section(page, "mge-maps"))


if __name__ == "__main__":
    if len(sys.argv) > 1:
        target = Path(sys.argv[1]).resolve()
        target.mkdir(parents=True)
        run(target)
    else:
        with tempfile.TemporaryDirectory() as temporary:
            run(Path(temporary))
    sys.exit(1 if failures else 0)
