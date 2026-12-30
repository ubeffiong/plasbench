#!/usr/bin/env python3
"""Exact repeat-aware dissimilarity, written beside the registered value (M3a).

The registered `bin_dissimilarity` (python/bin_agreement.py) pairs the copies of every repeated contig by a branch and bound with
a call cap; a search that hits the cap returns the best pairing found, which is an upper bound, and is marked `capped`.
This module computes the same quantity with a stronger exact method and reports both side by side. It never replaces the registered
value, never writes the scores table and never changes a rank or an endpoint: a difference is information for the owner, who decides
whether the registered value should ever move (docs/FEATURE_FREEZE.md, scoring-change rule).

The stronger bound is a decomposition. The dissimilarity is a sum over bins of a cost that depends only on the cells (predicted
bin, truth bin) of that bin, so it is additive over the connected components of the graph that links every predicted bin and truth
bin sharing a contig. Repeat families in different components cannot affect each other, so each component is searched on its own,
with its own call budget, and the optimum of the whole is the sum of the optima. A component with no repeat family needs no search.
The search inside a component is the registered one (cheapest pairing first, partial cost as a lower bound).

Status of a row: `ok` (the search finished for every component, so the value is exact), `work_limit_reached` (a component hit the
call budget; the value is an upper bound and says so) or `not_assembly` when the bins are not an assembly. Work is counted in calls,
never in seconds, so the same input gives the same answer on any machine.

  python3 python/dissim_exact.py scan --bins-dir cohorts/plaseval_ecoli53/bins --out-prefix results/benchmark [--alpha 0.5] [--max-calls 2000000]
"""
import argparse
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bin_agreement as ba  # noqa: E402
import calibration_tools as ct  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
import plaseval_replication as pr  # noqa: E402

FIELDS = ["sample", "tool", "status", "registered_dissimilarity", "registered_search", "exact_dissimilarity", "exact_search",
          "difference", "repeat_families", "components", "largest_component_families", "calls"]
DEFAULT_MAX_CALLS = 2000000   # per component; the registered search spends 200000 on the whole instance


def _find(parent, x):
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def _components(copies):
    """Group every contig present on both sides by the connected component of the bin graph it belongs to.

    Returns {component key: [contig ids]}, with the key the smallest bin label in the component, so the grouping is canonical."""
    parent = {}

    def node(label):
        parent.setdefault(label, label)
        return label

    for contig, (pa, ta) in copies.items():
        if not (pa and ta):
            continue
        labels = [node(("p", b)) for b in pa] + [node(("t", b)) for b in ta]
        root = _find(parent, labels[0])
        for other in labels[1:]:
            r = _find(parent, other)
            if r != root:
                parent[max(r, root)] = min(r, root)
                root = min(r, root)
    groups = {}
    for contig, (pa, ta) in sorted(copies.items()):
        if pa and ta:
            groups.setdefault(_find(parent, ("p", pa[0])), []).append(contig)
    return groups


def _optimise(fixed, families, alpha, max_calls):
    """Lowest split plus join cost of one component: (best items, capped, calls). The registered branch and bound, per component."""
    state = ba._Cells(alpha)
    state.apply(fixed, +1)
    best_items = list(fixed)
    for _, _, pa, ta, n in families:
        best_items.extend((pa[i], ta[j], n) for i, j in next(ba._matchings(len(pa), len(ta))))
    best = sum(ba._bin_costs(best_items, alpha))
    calls, capped = 0, len(families) > ba.MAX_FAMILIES
    chosen = []

    def search(level):
        nonlocal best, best_items, calls, capped
        _, _, pa, ta, n = families[level]
        options = []
        for m in ba._matchings(len(pa), len(ta)):
            if capped:
                return
            calls += 1
            if calls > max_calls:
                capped = True
                return
            added = [(pa[i], ta[j], n) for i, j in m]
            state.apply(added, +1)
            options.append((state.total(), added))
            state.apply(added, -1)
        options.sort(key=lambda o: o[0])
        for total, added in options:
            if capped or total >= best - 1e-9:
                continue
            state.apply(added, +1)
            chosen.append(added)
            if level + 1 == len(families):
                best = state.total()
                best_items = list(fixed) + [item for group in chosen for item in group]
            else:
                search(level + 1)
            chosen.pop()
            state.apply(added, -1)

    if families and not capped:
        search(0)
    return best_items, capped, calls


def dissimilarity_exact(pred_bins, truth, lengths, alpha=0.5, max_calls=DEFAULT_MAX_CALLS):
    """The repeat-aware dissimilarity with the search split over independent components.

    Returns the dict of bin_agreement.dissimilarity_aware plus `components`, `largest_component_families` and `search` in
    ('none', 'exact', 'capped'). `calls` is the total over components; `max_calls` is the budget of each component."""
    if not 0.0 <= alpha <= 1.0:
        raise ValueError(f"alpha must lie in [0, 1], got {alpha!r}")
    if max_calls < 1:
        raise ValueError(f"max_calls must be at least 1, got {max_calls!r}")
    copies = {}
    for side, bins in enumerate((pred_bins, truth)):
        for b in sorted(bins):
            for c in sorted(set(bins[b])):
                copies.setdefault(c, ([], []))[side].append(b)
    extra = missing = norm = 0.0
    for c in sorted(copies):
        pa, ta = copies[c]
        w = lengths[c] ** alpha
        extra += max(len(pa) - len(ta), 0) * w
        missing += max(len(ta) - len(pa), 0) * w
        norm += (len(pa) + len(ta)) * w
    split = join = 0.0
    capped_any, calls_total, n_families, largest = False, 0, 0, 0
    groups = _components(copies)
    for key in sorted(groups):
        fixed, families = [], []
        for c in groups[key]:
            pa, ta = copies[c]
            if len(pa) == 1 and len(ta) == 1:
                fixed.append((pa[0], ta[0], lengths[c]))
            else:
                families.append((math.perm(max(len(pa), len(ta)), min(len(pa), len(ta))), c, pa, ta, lengths[c]))
        families.sort(key=lambda f: (f[0], f[1]))
        items, capped, calls = _optimise(fixed, families, alpha, max_calls)
        s, j = ba._bin_costs(items, alpha)
        split += s
        join += j
        capped_any = capped_any or capped
        calls_total += calls
        n_families += len(families)
        largest = max(largest, len(families))
    total = split + join + extra + missing
    search = "none" if not n_families else ("capped" if capped_any else "exact")
    return {"split": split, "join": join, "extra": extra, "missing": missing, "norm": norm,
            "dissim": 0.0 if norm == 0 else total / norm, "repeat_families": n_families, "search": search, "calls": calls_total,
            "components": len(groups), "largest_component_families": largest}


def compare_row(sample, tool, pred, truth, lengths, alpha, registered_calls, exact_calls):
    """One row: the registered value and the exact one for the same bins. The registered path is bin_agreement.dissim_row."""
    labels = pr.labels_for(truth, pred, lengths)
    row = {"sample": sample, "tool": tool, "status": "ok", "registered_dissimilarity": "", "registered_search": "",
           "exact_dissimilarity": "", "exact_search": "", "difference": "", "repeat_families": "", "components": "",
           "largest_component_families": "", "calls": ""}
    reg = ba.dissim_row(pred, labels, alpha, 0, "aware", registered_calls)
    if reg["status"] != "ok":
        row["status"] = "not_assembly"
        return row
    exact = dissimilarity_exact(ba._filter_pred(pred, labels, 0), ba.truth_bins(labels, 0), ba.lengths_of(labels), alpha, exact_calls)
    row.update(registered_dissimilarity=ba._fmt(reg["dissim"]), registered_search=reg["search"],
               exact_dissimilarity=ba._fmt(exact["dissim"]), exact_search=exact["search"],
               difference="" if exact["search"] == "capped" else ba._fmt(reg["dissim"] - exact["dissim"]), repeat_families=exact["repeat_families"],
               components=exact["components"], largest_component_families=exact["largest_component_families"], calls=exact["calls"])
    if exact["search"] == "capped":
        row["status"] = "work_limit_reached"
    return row


def scan(bins_dir, alpha, registered_calls, exact_calls, limit=0):
    if not os.path.isdir(bins_dir):
        raise FileNotFoundError(f"input folder not found - bins_dir: {bins_dir}")
    rows = []
    for sample in pr.samples_in(bins_dir)[:limit or None]:
        truth, tl = pr.read_bins(os.path.join(bins_dir, sample, "ground_truth_bins.tsv"))
        tools, lengths = {}, dict(tl)
        for tool, name in pr.TOOL_FILES.items():
            path = os.path.join(bins_dir, sample, name)
            if os.path.isfile(path):
                tools[tool], tool_lengths = pr.read_bins(path)
                lengths.update(tool_lengths)
        for tool in sorted(tools):
            rows.append(compare_row(sample, tool, tools[tool], truth, lengths, alpha, registered_calls, exact_calls))
    return rows


def summarise(rows):
    """Counts the owner needs for the M3a decision: how many rows the registered search capped, and how far exact differs."""
    done = [r for r in rows if r["exact_dissimilarity"] != ""]
    diffs = [float(r["difference"]) for r in done if r["difference"] != ""]       # a capped exact value is only an upper bound: it says nothing about how far the registered value is
    return {"rows": len(rows), "compared": len(done),
            "registered_capped": sum(1 for r in done if r["registered_search"] == "capped"),
            "registered_exact": sum(1 for r in done if r["registered_search"] in ("exact", "none")),
            "exact_capped": sum(1 for r in done if r["exact_search"] == "capped"),
            "max_abs_difference": max((abs(d) for d in diffs), default=0.0),
            "registered_above_exact": sum(1 for d in diffs if d > 1e-9),
            "registered_below_exact": sum(1 for d in diffs if d < -1e-9)}


def write(rows, out_prefix, alpha, registered_calls, exact_calls, bins_dir):
    path = out_prefix + ".dissim_exact.tsv"
    write_tsv(path, FIELDS, rows)
    s = summarise(rows)
    status = "ok" if s["compared"] else "withheld"
    inputs = {d + "/ground_truth_bins.tsv": os.path.join(bins_dir, d, "ground_truth_bins.tsv")
              for d in pr.samples_in(bins_dir)} if os.path.isdir(bins_dir) else {}
    ct.write_model_card(out_prefix + ".dissim_exact.card.json", "dissim_exact (component-decomposed branch and bound)", "1",
                        params={"alpha": alpha, "registered_max_calls": registered_calls, "exact_max_calls_per_component": exact_calls},
                        converged=s["exact_capped"] == 0, work={"rows": s["rows"], "compared": s["compared"],
                                                              "registered_capped": s["registered_capped"],
                                                              "exact_capped": s["exact_capped"]},
                        inputs=inputs, status=status,
                        notes="Written beside bin_dissimilarity; never replaces it and never feeds the scores table or a rank.")
    return path, s


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    scan_p = sub.add_parser("scan", help="registered and exact dissimilarity for every tool and isolate in a PlasEval-format bins folder")
    scan_p.add_argument("--bins-dir", default=pr.DEFAULT_BINS)
    scan_p.add_argument("--out-prefix", required=True)
    scan_p.add_argument("--alpha", type=float, default=0.5)
    scan_p.add_argument("--max-calls", type=int, default=DEFAULT_MAX_CALLS, help="exact search budget per component")
    scan_p.add_argument("--registered-max-calls", type=int, default=200000, help="the registered search's budget (its default)")
    scan_p.add_argument("--limit", type=int, default=0, help="only the first N isolates in sorted order (0 = all); for quick reproduction checks")
    args = parser.parse_args(argv)
    if not 0.0 <= args.alpha <= 1.0 or args.max_calls < 1 or args.registered_max_calls < 1 or args.limit < 0:
        parser.error("--alpha must lie in [0, 1]; --max-calls, --registered-max-calls must be at least 1; --limit must not be negative")
    rows = scan(args.bins_dir, args.alpha, args.registered_max_calls, args.max_calls, args.limit)
    path, s = write(rows, args.out_prefix, args.alpha, args.registered_max_calls, args.max_calls, args.bins_dir)
    print(f"[dissim_exact] {s['compared']}/{s['rows']} compared; registered capped {s['registered_capped']}; exact capped "
          f"{s['exact_capped']}; max |registered - exact| {s['max_abs_difference']:.6f} -> {path}")
    return 0


if __name__ == "__main__":
    sys.exit(ct.run_main(main, "dissim_exact"))
