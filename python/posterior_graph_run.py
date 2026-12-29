#!/usr/bin/env python3
"""Stage 6 of a run: the posterior-graph track for every sample that has an assembly graph (opt-in: RUN_POSTERIOR_GRAPH=1).

For each sample in the sample sheet, with <data-dir>/<sample>/assembly_graph.gfa:
  * the reference sampler (flow_posterior.py) writes <results-dir>/posterior_graph/<sample>.reference.posterior.json;
  * any file <data-dir>/<sample>/posterior_graph/<tool>.json a tool author put there is validated against the graph;
  * if <data-dir>/<sample>/truth_walks.tsv exists (closed truth walks on the same unitigs) every valid file is scored.

Written (beside scores.tsv, with --out-prefix):
  benchmark.posterior_graph_status.tsv   one row per sample and producer: written, scored, invalid, no_graph, no_depth, too_large or error, with the reason
  benchmark.posterior_switches.tsv       one row per sample, producer and switch: its entropy under the data alone, under the posterior, and whether it abstains.
                                         Needs no reference, so it also works for an isolate with reads only: it names the junctions no tool can settle there
  benchmark.posterior_graph.tsv, benchmark.posterior_junctions.tsv, benchmark.posterior_plasmids.tsv
                                         the scorer's tables (python/posterior_graph_score.py), header only when no sample has truth walks

Descriptive and experimental. It changes no score, ranks nothing, and is read by no scorer or recommender. A sample that fails is
reported and skipped; the others, and the rest of stage 6, are unaffected.
"""
import argparse
import csv
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow_posterior as fp  # noqa: E402
import posterior_graph as pg  # noqa: E402
import posterior_graph_score as ps  # noqa: E402

STATUS_FIELDS = ["sample", "producer", "source", "status", "reason", "replicons", "switches", "abstained", "quality", "file"]
SWITCH_FIELDS = ["sample", "producer", "unitig_id", "switch_entropy", "posterior_entropy", "abstain", "configurations_seen", "quality"]
REFERENCE = "plasbench-flow-reference"


def env_number(name, default, kind=float):
    raw = os.environ.get(name, "")
    try:
        return kind(raw) if raw.strip() else default
    except ValueError:
        return default


def settings():
    d = fp.defaults()
    d.update(steps=env_number("POSTERIOR_GRAPH_STEPS", d["steps"], int), chains=env_number("POSTERIOR_GRAPH_CHAINS", d["chains"], int),
             max_bp=env_number("POSTERIOR_GRAPH_MAX_BP", d["max_bp"], int), tau_low=env_number("POSTERIOR_GRAPH_TAU", d["tau_low"]))
    d["burn"] = min(d["burn"], d["steps"] // 5)
    d["thin"] = max(1, min(d["thin"], (d["steps"] - d["burn"]) // 100 or 1))
    return d, env_number("POSTERIOR_GRAPH_MAX_SEGMENTS", 20000, int)


def read_samples(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return [r["sample_id"].strip() for r in csv.DictReader(handle, delimiter="\t") if (r.get("sample_id") or "").strip()]


def quality_of(doc):
    d = doc.get("diagnostics") or {}
    return "unreliable" if d.get("enumeration_truncated") or d.get("converged") is False else "ok"


def status_row(sample, producer, source, status, reason="", doc=None, file=""):
    row = {"sample": sample, "producer": producer, "source": source, "status": status, "reason": reason, "replicons": "", "switches": "",
           "abstained": "", "quality": "", "file": file}
    if doc is not None:
        sw = doc.get("switches", [])
        row.update(replicons=len(doc.get("replicons", [])), switches=len(sw), abstained=sum(1 for s in sw if s.get("abstain")), quality=quality_of(doc))
    return row


def switch_rows(sample, producer, doc):
    q = quality_of(doc)
    return [{"sample": sample, "producer": producer, "unitig_id": s["unitig_id"], "switch_entropy": f"{s['switch_entropy']:.4f}",
             "posterior_entropy": "" if s.get("posterior_entropy") is None else f"{s['posterior_entropy']:.4f}",
             "abstain": "yes" if s.get("abstain") else "no", "configurations_seen": s.get("configurations_seen", ""), "quality": q}
            for s in doc.get("switches", [])]


def write_table(path, fields, rows):
    ps.write(path, fields, rows)


def run_sample(sample, data_dir, results_dir, params, max_segments, gates):
    """(status rows, switch rows, scored summary, scored junctions, scored plasmids) for one sample; never raises."""
    sdir = Path(data_dir) / sample
    gfa = sdir / "assembly_graph.gfa"
    if not gfa.is_file() or gfa.stat().st_size == 0:
        return [status_row(sample, REFERENCE, "reference_sampler", "no_graph", "no assembly_graph.gfa for this sample")], [], [], [], []
    try:
        graph = pg.read_gfa(str(gfa))
    except (OSError, ValueError) as exc:
        return [status_row(sample, REFERENCE, "reference_sampler", "error", f"the graph could not be read: {exc}")], [], [], [], []
    status, switches, preds = [], [], []
    if len(graph.lengths) > max_segments:
        status.append(status_row(sample, REFERENCE, "reference_sampler", "too_large",
                                 f"{len(graph.lengths)} segments, above POSTERIOR_GRAPH_MAX_SEGMENTS={max_segments}"))
    else:
        try:
            doc = fp.run(graph, sample, params)
            out = Path(results_dir) / "posterior_graph" / f"{sample}.reference.posterior.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            with open(out, "w", encoding="utf-8") as handle:
                json.dump(doc, handle, indent=1)
                handle.write("\n")
            status.append(status_row(sample, REFERENCE, "reference_sampler", "written", doc=doc, file=out.name))
            switches += switch_rows(sample, REFERENCE, doc)
            preds.append((REFERENCE, doc))
        except ValueError as exc:
            reason = str(exc)
            status.append(status_row(sample, REFERENCE, "reference_sampler", "no_depth" if "single-copy depth" in reason else "error", reason))
        except Exception as exc:  # noqa: BLE001  one sample must never stop the others
            status.append(status_row(sample, REFERENCE, "reference_sampler", "error", f"{type(exc).__name__}: {exc}"))
    for path in sorted((sdir / "posterior_graph").glob("*.json")) if (sdir / "posterior_graph").is_dir() else []:
        tool = path.stem
        try:
            with open(path, encoding="utf-8") as handle:
                doc = json.load(handle)
        except (OSError, ValueError) as exc:
            status.append(status_row(sample, tool, "user_file", "invalid", f"not readable JSON: {exc}", file=path.name))
            continue
        problems = pg.validate(doc, graph)
        if not problems and doc.get("sample_id") != sample:
            problems = [f"sample_id is {doc.get('sample_id')!r} but the file is in the folder of sample {sample!r}"]
        if problems:
            more = f" (+{len(problems) - 1} more)" if len(problems) > 1 else ""
            status.append(status_row(sample, tool, "user_file", "invalid", problems[0] + more, file=path.name))
            continue
        status.append(status_row(sample, tool, "user_file", "written", doc=doc, file=path.name))
        switches += switch_rows(sample, tool, doc)
        preds.append((tool, doc))
    truth = sdir / "truth_walks.tsv"
    summary, junctions, plasmids = [], [], []
    if preds and truth.is_file():
        try:
            walks = ps.read_truth_walks(str(truth), graph)
            summary, junctions, plasmids = ps.score_graph(graph, walks, preds, gates)
            scored = {r["tool"] for r in summary if r["status"] == "scored"}
            for row in status:
                if row["status"] == "written" and row["producer"] in scored:
                    row["status"] = "scored"
        except (OSError, ValueError) as exc:
            status.append(status_row(sample, "-", "truth_walks", "error", f"truth walks not used: {exc}"))
    return status, switches, summary, junctions, plasmids


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sample-sheet", required=True)
    ap.add_argument("--data-dir", required=True)
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--out-prefix", required=True, help="e.g. results/benchmark")
    args = ap.parse_args(argv)
    try:
        samples = read_samples(args.sample_sheet)
    except (OSError, KeyError) as exc:
        print(f"ERROR: sample sheet: {exc}", file=sys.stderr)
        return 2
    params, max_segments = settings()
    gates = ps.load_gates()
    gates["tau_low"] = params["tau_low"]
    tables = {"status": [], "switches": [], "summary": [], "junctions": [], "plasmids": []}
    for sample in samples:
        got = run_sample(sample, args.data_dir, args.results_dir, params, max_segments, gates)
        for key, rows in zip(tables, got):
            tables[key].extend(rows)
    p = args.out_prefix
    write_table(p + ".posterior_graph_status.tsv", STATUS_FIELDS, tables["status"])
    write_table(p + ".posterior_switches.tsv", SWITCH_FIELDS, tables["switches"])
    write_table(p + ".posterior_graph.tsv", ps.SUMMARY_FIELDS, tables["summary"])
    write_table(p + ".posterior_junctions.tsv", ps.JUNCTION_FIELDS, tables["junctions"])
    write_table(p + ".posterior_plasmids.tsv", ps.PLASMID_FIELDS, tables["plasmids"])
    counts = {}
    for r in tables["status"]:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(f"posterior graph: {len(samples)} sample(s); " + (", ".join(f"{n} {k}" for k, n in sorted(counts.items())) or "nothing to do"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
