#!/usr/bin/env python3
"""Score posterior_graph files: calibrated junctions, selective accuracy, and an identifiability-stratified table.

Truth is a table of closed walks on the same GFA (one row per step: `plasmid`, `order`, `node`, the node
oriented like `utg_12+`). It comes from a closed hybrid or long-read assembly mapped onto the unitigs. A row
whose `plasmid` is `chromosome` is a path through the chromosome: it is not scored, it only tells which
segments the chromosome also passes (the repeat is then shared).

What is scored
  Junction       three oriented nodes (prev, node, next). Truth: the junctions the truth plasmid walks use.
                 Prediction: p from the file (0 when not listed). Scored on every junction at a SWITCH that
                 the truth passes (a plasmid or the chromosome): Brier, expected calibration error.
  Item           one switch the truth passes. Its decision D_u = the junctions at u with p >= 0.5; it is
                 correct when D_u equals the truth set at u (empty when only the chromosome passes). Its
                 uncertainty U_u is the file's switch_entropy for u, or, when the file has none, the largest
                 4 p (1 - p) over u's junctions (1 at p = 0.5, 0 at p = 0 or 1). Declared abstention: U_u >= tau.
  Stratum        `repeat_ambiguous` when the truth passes the segment two or more times (a repeat inside a
                 plasmid, shared by two plasmids, or shared with the chromosome): coverage cannot tell the
                 pairings apart. `unique` otherwise. `all` is both.

Columns (per tool and stratum)
  brier, ece                       calibration of p over the junctions at the stratum's items (lower is better)
  brier_graph                      Brier over every junction at every switch of the graph (all stratum only)
  accuracy_at_80, auc_rc           selective accuracy at 80% coverage, and the area under the risk-coverage
                                   curve (mean risk when items are taken from least to most uncertain; lower is
                                   better). Items with the same U are taken together, so a tool cannot gain by
                                   an arbitrary order inside a tie
  coverage_declared                share of items with U < tau (not abstained)
  false_certainty_rate             among items not abstained, the share that are wrong. On `repeat_ambiguous`
                                   this is the chimera/merge penalty: a confident answer where none can exist
  locked_recall                    share of the truth plasmid junctions at switches that have p >= 0.5 AND are
                                   not abstained (abstaining does not recall anything)
  gate_coverage, gate_recall, gate_chimera, gate_pass   (all stratum only; each judged where it can be)
                                   over-abstaining fails: on `unique` items coverage_declared >= --min-coverage
                                   and locked_recall >= --min-recall (a tool must resolve what can be resolved);
                                   false certainty fails: on `repeat_ambiguous` items false_certainty_rate <=
                                   --max-false-certainty (a tool must not be sure where nothing can be). A gate
                                   with no item to judge is blank, and gate_pass needs every assessable gate

Nothing here ranks a tool: the table is read per stratum. The gate values (config/posterior_graph_gates.tsv) are EXPERIMENTAL and NON-GATING: every row carries gate_status=experimental, and the command exits 0 unless --enforce-gates is given. They stay so until a synthetic IS-swap panel and a clade/time holdout calibration have been run.
Standard library only.
"""
import argparse
import csv
import json
import os
import sys
from collections import Counter, defaultdict

import posterior_graph as pg

GATES_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "posterior_graph_gates.tsv")
GATE_DEFAULTS = {"tau_low": 0.5, "min_coverage": 0.5, "min_recall": 0.5, "max_false_certainty": 0.2}

SUMMARY_FIELDS = ["sample", "tool", "stratum", "status", "problems", "n_plasmids", "n_items", "n_junctions", "brier", "ece", "brier_graph",
                  "accuracy_at_80", "auc_rc", "coverage_declared", "false_certainty_rate", "locked_recall",
                  "gate_coverage", "gate_recall", "gate_chimera", "gate_pass", "gate_status", "producer_flag"]
JUNCTION_FIELDS = ["sample", "tool", "prev", "node", "next", "stratum", "p", "truth", "uncertainty", "abstained"]
PLASMID_FIELDS = ["sample", "tool", "plasmid", "stratum", "switches", "status"]
STRATA = ("all", "unique", "repeat_ambiguous")


def fmt(v):
    return "" if v is None else f"{v:.4f}"


def read_truth_walks(path, graph):
    rows = defaultdict(list)
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        for need in ("plasmid", "order", "node"):
            if need not in (reader.fieldnames or []):
                raise ValueError(f"{path}: missing column {need}")
        for r in reader:
            token = r["node"].strip()
            if not pg.is_oriented(token) or pg.segment(token) not in graph.lengths:
                raise ValueError(f"{path}: {token!r} is not an oriented node of the graph")
            rows[r["plasmid"].strip()].append((int(r["order"]), token))
    walks = {}
    for name, steps in rows.items():
        nodes = [t for _, t in sorted(steps)]
        pairs = list(zip(nodes, nodes[1:])) + ([] if name == "chromosome" else [(nodes[-1], nodes[0])])
        for a, b in pairs:
            if not graph.has_edge(a, b):
                raise ValueError(f"{path}: {name}: {a} to {b} is not a link of the graph")
        walks[name] = nodes
    return walks


def truth_tables(walks):
    """(junctions the plasmid walks use, how many times the truth passes each segment, plasmid ids per switch)."""
    junctions, passes, owners = set(), Counter(), defaultdict(set)
    for name, nodes in walks.items():
        n = len(nodes)
        for i, x in enumerate(nodes):
            passes[pg.segment(x)] += 1
            if name == "chromosome":
                continue
            owners[pg.segment(x)].add(name)
            junctions.add(pg.canon_triple(nodes[i - 1], x, nodes[(i + 1) % n]))
    return junctions, passes, owners


def ece(pairs, bins=10):
    if not pairs:
        return None
    grid = defaultdict(list)
    for p, y in pairs:
        grid[min(int(p * bins), bins - 1)].append((p, y))
    return sum(len(v) / len(pairs) * abs(sum(y for _, y in v) / len(v) - sum(p for p, _ in v) / len(v)) for v in grid.values())


def selective(items):
    """items: [(uncertainty, correct)]. Returns (accuracy at 80% coverage, area under the risk-coverage curve)."""
    if not items:
        return None, None
    ordered = sorted(items, key=lambda x: round(x[0], 9))
    n = len(ordered)
    area, errors, taken, acc80, i = 0.0, 0, 0, None, 0
    while i < n:
        j = i
        while j < n and round(ordered[j][0], 9) == round(ordered[i][0], 9):
            j += 1
        errors += sum(1 for _, ok in ordered[i:j] if not ok)
        taken = j
        risk = errors / taken
        area += (j - i) / n * risk
        if acc80 is None and taken / n >= 0.8:
            acc80 = 1.0 - risk
        i = j
    return acc80, area


def score_tool(graph, doc, walks, tau):
    truth_j, passes, owners = truth_tables(walks)
    probs = pg.junction_probabilities(doc)
    reported = {s["unitig_id"]: float(s["switch_entropy"]) for s in doc.get("switches", [])}
    for rep in doc.get("replicons", []):
        for region in rep.get("abstain_regions", []) or []:
            reported.setdefault(region["unitig_id"], float(region["switch_entropy"]))
    items = []
    for u in graph.switches():
        if passes.get(u, 0) == 0:
            continue
        js = graph.junctions_at(u)
        y = {t: 1 if t in truth_j else 0 for t in js}
        decided = {t for t in js if probs.get(t, 0.0) >= 0.5}
        unc = reported.get(u)
        if unc is None:
            unc = max(4 * probs.get(t, 0.0) * (1 - probs.get(t, 0.0)) for t in js)
        items.append({"u": u, "js": js, "y": y, "correct": decided == {t for t in js if y[t]},
                      "unc": unc, "abstained": unc >= tau, "stratum": "repeat_ambiguous" if passes[u] >= 2 else "unique"})
    return probs, items, owners


def stratum_numbers(sel, probs):
    """Coverage, locked recall and false certainty of a set of items."""
    locked = [it for it in sel if not it["abstained"]]
    truth_here = [(t, it) for it in sel for t in it["js"] if it["y"][t]]
    recalled = sum(1 for t, it in truth_here if probs.get(t, 0.0) >= 0.5 and not it["abstained"])
    return {"coverage": len(locked) / len(sel) if sel else None,
            "recall": recalled / len(truth_here) if truth_here else None,
            "false_certainty": sum(1 for it in locked if not it["correct"]) / len(locked) if locked else None}


def summarise(sample, tool, graph, probs, items, truth_j, tau, min_cov, min_rec, max_fc, flag):
    rows = []
    for stratum in STRATA:
        sel = [it for it in items if stratum == "all" or it["stratum"] == stratum]
        pairs = [(probs.get(t, 0.0), it["y"][t]) for it in sel for t in it["js"]]
        acc80, auc = selective([(it["unc"], it["correct"]) for it in sel])
        locked = [it for it in sel if not it["abstained"]]
        truth_here = [(t, it) for it in sel for t in it["js"] if it["y"][t]]
        recalled = sum(1 for t, it in truth_here if probs.get(t, 0.0) >= 0.5 and not it["abstained"])
        row = {"sample": sample, "tool": tool, "stratum": stratum, "status": "scored", "problems": 0,
               "n_plasmids": "", "n_items": len(sel), "n_junctions": len(pairs),
               "brier": fmt(sum((p - y) ** 2 for p, y in pairs) / len(pairs)) if pairs else "", "ece": fmt(ece(pairs)),
               "brier_graph": "", "accuracy_at_80": fmt(acc80), "auc_rc": fmt(auc),
               "coverage_declared": fmt(len(locked) / len(sel)) if sel else "",
               "false_certainty_rate": fmt(sum(1 for it in locked if not it["correct"]) / len(locked)) if locked else "",
               "locked_recall": fmt(recalled / len(truth_here)) if truth_here else "",
               "gate_coverage": "", "gate_recall": "", "gate_chimera": "", "gate_pass": "", "gate_status": "experimental", "producer_flag": flag}
        if stratum == "all":
            every = [(probs.get(t, 0.0), 1 if t in truth_j else 0) for t in graph.all_junctions()]
            row["brier_graph"] = fmt(sum((p - y) ** 2 for p, y in every) / len(every)) if every else ""
            uniq = stratum_numbers([it for it in items if it["stratum"] == "unique"], probs)
            amb = stratum_numbers([it for it in items if it["stratum"] == "repeat_ambiguous"], probs)
            gates = {}
            if uniq["coverage"] is not None:
                gates["gate_coverage"] = uniq["coverage"] >= min_cov
                gates["gate_recall"] = uniq["recall"] is not None and uniq["recall"] >= min_rec
            if amb["false_certainty"] is not None:
                gates["gate_chimera"] = amb["false_certainty"] <= max_fc
            elif any(it["stratum"] == "repeat_ambiguous" for it in items):
                gates["gate_chimera"] = True  # every ambiguous switch was abstained: no false certainty
            for k, v in gates.items():
                row[k] = "yes" if v else "no"
            if gates:
                row["gate_pass"] = "yes" if all(gates.values()) else "no"
        rows.append(row)
    return rows


def plasmid_rows(sample, tool, walks, items):
    by_u = {it["u"]: it for it in items}
    rows = []
    for name, nodes in sorted(walks.items()):
        if name == "chromosome":
            continue
        switches = sorted({pg.segment(x) for x in nodes if pg.segment(x) in by_u})
        its = [by_u[u] for u in switches]
        if not its:
            status, stratum = "no_switches", "unique"
        else:
            stratum = "repeat_ambiguous" if any(it["stratum"] == "repeat_ambiguous" for it in its) else "unique"
            if any(not it["abstained"] and not it["correct"] for it in its):
                status = "wrong"
            elif any(it["abstained"] for it in its):
                status = "abstained"
            else:
                status = "resolved"
        rows.append({"sample": sample, "tool": tool, "plasmid": name, "stratum": stratum, "switches": len(switches), "status": status})
    return rows


def write(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def load_gates(path=GATES_FILE):
    """{gate: float} from config/posterior_graph_gates.tsv; the built-in proposals when the file is absent."""
    gates = dict(GATE_DEFAULTS)
    try:
        with open(path, encoding="utf-8") as handle:
            lines = [ln for ln in handle if ln.strip() and not ln.startswith("#")]
        for row in csv.DictReader(lines, delimiter="\t"):
            if row["gate"] in gates:
                gates[row["gate"]] = float(row["value"])
    except (OSError, KeyError, ValueError):
        pass
    return gates


def score_graph(graph, walks, preds, gates):
    """Score every posterior_graph document in `preds` ([(tool, doc)]) on one graph. Returns (summary rows, junction rows, plasmid rows).
    A document that does not follow the contract, or names another graph, gets one `invalid` row and is not scored."""
    truth_j = truth_tables(walks)[0]
    summary, junction_rows, plasmid_out = [], [], []
    for tool, doc in preds:
        sample = doc.get("sample_id", "") if isinstance(doc, dict) else ""
        problems = pg.validate(doc, graph)
        if problems:
            summary.append({f: "" for f in SUMMARY_FIELDS} | {"sample": sample, "tool": tool, "stratum": "all", "status": "invalid",
                                                                "problems": len(problems), "gate_status": "experimental"})
            print(f"WARNING: {tool}: {len(problems)} problem(s), not scored; first: {problems[0]}", file=sys.stderr)
            continue
        diag = doc.get("diagnostics") or {}
        flag = "unreliable" if diag.get("enumeration_truncated") or diag.get("converged") is False else ""
        probs, items, _ = score_tool(graph, doc, walks, gates["tau_low"])
        rows = summarise(sample, tool, graph, probs, items, truth_j, gates["tau_low"], gates["min_coverage"], gates["min_recall"],
                         gates["max_false_certainty"], flag)
        plasmids = plasmid_rows(sample, tool, walks, items)
        counts = {"all": len([k for k in walks if k != "chromosome"])}
        for stratum in ("unique", "repeat_ambiguous"):
            counts[stratum] = sum(1 for p in plasmids if p["stratum"] == stratum)
        for r in rows:
            r["n_plasmids"] = counts[r["stratum"]]
        summary.extend(rows)
        plasmid_out.extend(plasmids)
        for it in items:
            for t in it["js"]:
                junction_rows.append({"sample": sample, "tool": tool, "prev": t[0], "node": t[1], "next": t[2], "stratum": it["stratum"],
                                      "p": f"{probs.get(t, 0.0):.4f}", "truth": it["y"][t], "uncertainty": f"{it['unc']:.4f}",
                                      "abstained": "yes" if it["abstained"] else "no"})
    return summary, junction_rows, plasmid_out


def main(argv=None):
    gates = load_gates()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gfa", required=True)
    ap.add_argument("--truth-walks", required=True, help="TSV: plasmid, order, node (oriented). plasmid 'chromosome' = context only")
    ap.add_argument("--pred", action="append", required=True, help="tool=posterior_graph JSON; repeatable")
    ap.add_argument("--out", required=True, help="summary table: one row per tool and stratum")
    ap.add_argument("--junctions-out", help="audit table: one row per tool and junction")
    ap.add_argument("--plasmids-out", help="one row per tool and truth plasmid")
    ap.add_argument("--tau-low", type=float, default=gates["tau_low"], help="a switch with uncertainty >= this is abstained (config/posterior_graph_gates.tsv)")
    ap.add_argument("--min-coverage", type=float, default=gates["min_coverage"])
    ap.add_argument("--min-recall", type=float, default=gates["min_recall"])
    ap.add_argument("--max-false-certainty", type=float, default=gates["max_false_certainty"])
    ap.add_argument("--enforce-gates", action="store_true",
                    help="exit with status 4 if any tool fails a gate. Off by default: the gates are experimental and gate nothing")
    args = ap.parse_args(argv)
    gates.update(tau_low=args.tau_low, min_coverage=args.min_coverage, min_recall=args.min_recall, max_false_certainty=args.max_false_certainty)
    try:
        graph = pg.read_gfa(args.gfa)
        walks = read_truth_walks(args.truth_walks, graph)
        preds = []
        for item in args.pred:
            tool, _, path = item.partition("=")
            if not path:
                raise ValueError(f"--pred expects tool=JSON, got {item!r}")
            with open(path, encoding="utf-8") as handle:
                preds.append((tool, json.load(handle)))
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    summary, junction_rows, plasmid_out = score_graph(graph, walks, preds, gates)
    write(args.out, SUMMARY_FIELDS, summary)
    if args.junctions_out:
        write(args.junctions_out, JUNCTION_FIELDS, junction_rows)
    if args.plasmids_out:
        write(args.plasmids_out, PLASMID_FIELDS, plasmid_out)
    failed = sorted({r["tool"] for r in summary if r.get("gate_pass") == "no"})
    print(f"wrote {args.out} ({len(summary)} rows, {len(preds)} tool(s)); gates are experimental"
          + (f"; would fail: {', '.join(failed)}" if failed else ""))
    return 4 if (args.enforce_gates and failed) else 0


if __name__ == "__main__":
    sys.exit(main())
