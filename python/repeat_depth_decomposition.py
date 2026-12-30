#!/usr/bin/env python3
"""
repeat_depth_decomposition.py -- how many copies of a repeat does the read depth support, and on which molecules? (descriptive; never a score)

A repeat that lies on several molecules (an insertion sequence on two plasmids and the chromosome) assembles into ONE contig whose depth is about the sum of the copies:

    depth(repeat) ~ sum_j n_j * depth(molecule_j),     n_j = 0, 1, 2, ... copies of the repeat on molecule j

This finds every integer assignment n that the depth supports, not just one. Exact enumeration with counted work (never wall-clock), so the same input gives the same bytes:

  * a Huber loss on the residual in units of the measurement's standard deviation (`repeat_rel_sd` times the depth), so one noisy contig is a small penalty, not an
    infeasible system; an assignment more than `repeat_hard_z` deviations away is not a solution;
  * every assignment within `repeat_margin` log-likelihood units of the best is an alternative, with its relative likelihood; the feasible range of each n_j is the minimum
    and maximum over them; the simplest one (fewest molecules, then the fewest copies, then molecule name order) is labelled the representative and is one of several
    whenever more than one alternative exists;
  * status: ok (one alternative), underdetermined (several: molecules of equal depth, or a depth two assignments explain equally well), infeasible (no assignment within
    `repeat_hard_z`), work_limit_reached (the search stopped at `repeat_work_limit` nodes; ranges describe what was seen);
  * an independent cross-check by iterative subtraction (take the deepest molecule, subtract copies while the remainder stays positive), reported as agreeing or not;
  * where a tool's own bins place the repeat, its implied assignment (one copy on each molecule that holds it) is scored against the same model: consistent when it is
    among the alternatives, inconsistent when depth says otherwise.

What it cannot do: molecules of equal depth cannot be told apart by depth, so the answer is underdetermined and says so. Bin depth includes the repeat itself, which biases a
molecule's depth upward when the repeat is deep. Depth ratios are only as good as the read mapping; a repeat whose reads map ambiguously is the case this exists for, and also
the case where depth is least reliable.

    repeat_depth_decomposition.py --repeats repeats.tsv --molecules molecules.tsv --out-prefix results/benchmark
      repeats.tsv    sample, tool, repeat, depth, assigned (optional: the molecules the tool puts it on, ';'-separated)
      molecules.tsv  sample, tool, molecule, depth        (include the chromosome as a molecule)
    repeat_depth_decomposition.py --from-consensus --contigs benchmark.consensus_contigs.tsv --bins benchmark.consensus_bins.tsv --out-prefix results/benchmark

Standard library only.
"""
import argparse
import math
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibration_tools as ct  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from plasbench_common import number, read_tsv_rows  # noqa: E402

VERSION = "1"
MULT_FIELDS = ["sample", "tool", "repeat", "depth", "molecules", "status", "feasible_ranges", "representative", "representative_relative_likelihood", "alternatives",
               "subtraction", "subtraction_agrees", "tool_assignment", "tool_assignment_status", "work_nodes", "reason"]
ALT_FIELDS = ["sample", "tool", "repeat", "rank", "assignment", "misfit_z", "relative_likelihood", "representative"]
TOP_K = 5


def huber(z, delta):
    z = abs(z)
    return 0.5 * z * z if z <= delta else delta * (z - 0.5 * delta)


def solve(depth, molecules, gates):
    """All integer assignments within the margin of the best. molecules: list of (name, depth) with depth > 0, sorted by name here. Returns a dict (see keys below)."""
    mols = sorted(molecules)
    names = [m for m, _ in mols]
    depths = [d for _, d in mols]
    sd = max(gates["repeat_rel_sd"] * depth, 1e-9)
    hard = gates["repeat_hard_z"]
    nmax = int(gates["repeat_nmax"])
    limit = int(gates["repeat_work_limit"])
    ceiling = depth + hard * sd
    found, nodes, stopped = [], [0], [False]
    nearest = [None]            # the assignment closest to the depth even when none is within hard z, so an infeasible repeat still says how far off it is

    def visit(j, vec, total):
        if stopped[0]:
            return
        nodes[0] += 1
        if nodes[0] > limit:
            stopped[0] = True
            return
        if j == len(depths):
            if sum(vec) == 0:
                return
            z = (depth - total) / sd
            if nearest[0] is None or abs(z) < nearest[0][0]:
                nearest[0] = (abs(z), tuple(vec))
            if abs(z) <= hard:
                found.append((tuple(vec), z))
            return
        c = depths[j]
        for n in range(0, nmax + 1):
            t = total + n * c
            if t > ceiling:
                break
            vec.append(n)
            visit(j + 1, vec, t)
            vec.pop()

    visit(0, [], 0.0)
    out = {"names": names, "depths": depths, "nodes": nodes[0], "stopped": stopped[0], "sd": sd, "solutions": [], "nearest": nearest[0]}
    if not found:
        if out["nearest"] is None and depths:      # the search prunes everything above the ceiling, so say how far the closest single copy is
            j = min(range(len(depths)), key=lambda i: (abs(depth - depths[i]), i))
            vec = tuple(1 if i == j else 0 for i in range(len(depths)))
            out["nearest"] = (abs((depth - depths[j]) / sd), vec)
        out["status"] = "work_limit_reached" if stopped[0] else "infeasible"
        return out
    scored = sorted(((-huber(z, gates["repeat_huber_delta"]), vec, z) for vec, z in found), key=lambda t: (-t[0], t[1]))
    best = scored[0][0]
    within = [t for t in scored if t[0] >= best - gates["repeat_margin"]]
    norm = sum(math.exp(t[0] - best) for t in within)
    sols = [{"vec": vec, "z": z, "rel": math.exp(s - best) / norm} for s, vec, z in within]
    rep = min(sols, key=lambda s: (sum(1 for n in s["vec"] if n), sum(s["vec"]), s["vec"]))
    for s in sols:
        s["representative"] = s is rep
    out["solutions"] = sorted(sols, key=lambda s: (-s["rel"], s["vec"]))
    out["status"] = "work_limit_reached" if stopped[0] else ("ok" if len(sols) == 1 else "underdetermined")
    return out


def subtraction(depth, molecules, nmax):
    """Cross-check: from the deepest molecule down, take as many copies as fit while at least half a molecule remains, then report the assignment."""
    remaining = depth
    vec = {m: 0 for m, _ in molecules}
    for name, d in sorted(molecules, key=lambda t: (-t[1], t[0])):
        n = min(nmax, int((remaining + 0.5 * d) // d)) if d > 0 else 0
        if n > 0 and remaining - n * d > -0.5 * d:
            vec[name] = n
            remaining -= n * d
    return vec


def describe(names, vec):
    return ";".join(f"{m}:{n}" for m, n in zip(names, vec) if n)


def score_assignment(depth, molecules, assignment, gates):
    """z and Huber score of an explicit assignment {molecule: copies}; None when it names a molecule the model does not know."""
    known = dict(molecules)
    if not assignment or any(m not in known for m in assignment):
        return None
    sd = max(gates["repeat_rel_sd"] * depth, 1e-9)
    z = (depth - sum(n * known[m] for m, n in assignment.items())) / sd
    return z, -huber(z, gates["repeat_huber_delta"])


def run_rows(repeats, molecules_by_key, gates):
    mult, alts = [], []
    for r in repeats:
        key = (r["sample"], r["tool"])
        listed = molecules_by_key.get(key, [])
        mols = [(m, d) for m, d in listed if d is not None and math.isfinite(d) and d > 0]
        row = {"sample": r["sample"], "tool": r["tool"], "repeat": r["repeat"], "depth": r["depth"], "molecules": len(mols)}
        depth = r["depth"]
        unusable = [m or "?" for m, d in listed if d is None or not math.isfinite(d) or d <= 0]
        names_seen = [m for m, _ in listed]
        if depth is None or not math.isfinite(depth) or depth <= 0 or not mols:
            row.update(status="withheld", reason="no depth for the repeat or no molecule with a depth")
            mult.append(row)
            continue
        if unusable:
            # dropping a molecule would let the depth be explained by the others alone: a confident answer that ignores a possible owner of the repeat
            row.update(status="withheld", reason=f"{len(unusable)} molecule(s) without a usable depth ({', '.join(sorted(unusable)[:3])}); an answer that ignored them could be wrong")
            mult.append(row)
            continue
        if len(set(names_seen)) != len(names_seen):
            row.update(status="withheld", reason="two molecules share a name; their copy numbers could not be told apart")
            mult.append(row)
            continue
        res = solve(r["depth"], mols, gates)
        row["work_nodes"] = res["nodes"]
        names = res["names"]
        sub = subtraction(r["depth"], mols, int(gates["repeat_nmax"]))
        row["subtraction"] = ";".join(f"{m}:{n}" for m, n in sorted(sub.items()) if n)
        row["status"] = res["status"]
        if not res["solutions"]:
            row["reason"] = ("search stopped at the work limit before any assignment was found" if res["stopped"]
                             else f"no assignment within {gates['repeat_hard_z']:g} standard deviations; the nearest is {res['nearest'][0]:.2f} away" if res["nearest"] else "no assignment")
            mult.append(row)
            continue
        sols = res["solutions"]
        ranges = []
        for j, name in enumerate(names):
            ns = [s["vec"][j] for s in sols]
            ranges.append(f"{name}:{min(ns)}" if min(ns) == max(ns) else f"{name}:{min(ns)}-{max(ns)}")
        rep = [s for s in sols if s["representative"]][0]
        row.update(feasible_ranges=";".join(ranges), representative=describe(names, rep["vec"]), representative_relative_likelihood=rep["rel"], alternatives=len(sols))
        best_vec = {m: n for m, n in zip(names, sols[0]["vec"]) if n}
        row["subtraction_agrees"] = "yes" if {m: n for m, n in sub.items() if n} == best_vec else "no"
        if len(sols) > 1:
            row["reason"] = "the representative is one of several assignments the depth supports"
        assigned = [m for m in (r.get("assigned") or "").split(";") if m]
        if assigned:
            row["tool_assignment"] = ";".join(f"{m}:1" for m in sorted(assigned))
            sc = score_assignment(r["depth"], mols, {m: 1 for m in assigned}, gates)
            if sc is None:
                row["tool_assignment_status"] = "not_evaluable"
            else:
                allowed = {s["vec"] for s in sols}
                vec = tuple(1 if m in assigned else 0 for m in names)
                row["tool_assignment_status"] = "consistent" if vec in allowed else "inconsistent"
        mult.append(row)
        for rank, s in enumerate(sols[:TOP_K], 1):
            alts.append({"sample": r["sample"], "tool": r["tool"], "repeat": r["repeat"], "rank": rank, "assignment": describe(names, s["vec"]), "misfit_z": s["z"],
                         "relative_likelihood": s["rel"], "representative": "yes" if s["representative"] else "no"})
    return mult, alts


def read_generic(repeats_path, molecules_path):
    ct.require_files(repeats=repeats_path, molecules=molecules_path)
    repeats = [{"sample": r.get("sample", ""), "tool": r.get("tool", ""), "repeat": r.get("repeat", ""), "depth": number(r.get("depth")), "assigned": r.get("assigned", "")}
               for r in read_tsv_rows(repeats_path, missing=list)]
    mols = defaultdict(list)
    for r in read_tsv_rows(molecules_path, missing=list):
        mols[(r.get("sample", ""), r.get("tool", ""))].append((r.get("molecule", ""), number(r.get("depth"))))
    return repeats, mols


def read_consensus(contigs_path, bins_path):
    """Repeats are contigs that a tool put in two or more of its bins; molecules are that tool's bins plus the chromosome (depth / depth ratio of any contig of the isolate)."""
    ct.require_files(contigs=contigs_path, bins=bins_path)
    chrom, depth_of = {}, {}
    for r in read_tsv_rows(contigs_path, missing=list):
        d, ratio = number(r.get("depth")), number(r.get("depth_ratio_to_chromosome"))
        depth_of[(r.get("sample"), r.get("contig"))] = (d, r.get("bins") or "")
        if d and ratio and ratio > 0:
            chrom.setdefault(r.get("sample"), d / ratio)
    mols = defaultdict(list)
    for r in read_tsv_rows(bins_path, missing=list):
        mols[(r.get("sample"), r.get("tool"))].append((f"bin{r.get('bin')}", number(r.get("mean_depth"))))
    for (sample, tool), lst in list(mols.items()):
        lst.append(("chromosome", chrom.get(sample)))          # no chromosome depth (None) withholds the repeat: the chromosome is the usual owner of most copies
    repeats = []
    for (sample, contig), (d, bins) in sorted(depth_of.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        per_tool = defaultdict(list)
        for item in [b for b in bins.split(";") if b]:
            tool, _, b = item.partition(":")
            per_tool[tool].append(f"bin{b}")
        for tool, held in sorted(per_tool.items()):
            if len(held) >= 2:
                repeats.append({"sample": sample, "tool": tool, "repeat": contig, "depth": d, "assigned": ";".join(held)})
    return repeats, mols


def _fmt(rows, fields):
    return [{k: (ct.fmt(v) if isinstance(v, float) else ("" if v is None else v)) for k, v in ((f, r.get(f)) for f in fields)} for r in rows]


def run(repeats, molecules_by_key, out_prefix, gates=None, inputs=None):
    gates = gates if gates is not None else ct.load_gates()
    mult, alts = run_rows(repeats, molecules_by_key, gates)
    write_tsv(out_prefix + ".repeat_multiplicity.tsv", MULT_FIELDS, _fmt(mult, MULT_FIELDS))
    write_tsv(out_prefix + ".repeat_alternatives.tsv", ALT_FIELDS, _fmt(alts, ALT_FIELDS))
    counts = {}
    for r in mult:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    ct.write_model_card(
        out_prefix + ".repeat_multiplicity.card.json", "repeat_depth_decomposition", VERSION,
        params={"loss": "Huber on (depth - sum n_j * depth_j) / (repeat_rel_sd * depth)", "search": "exact enumeration, counted nodes", "top_alternatives": TOP_K,
                "cross_check": "iterative subtraction"},
        seeds=[], iterations=None, converged=None, work={"nodes": sum(r.get("work_nodes") or 0 for r in mult), "repeats": len(mult)},
        strata={"status_counts": counts},
        gates={k: gates[k] for k in ("repeat_rel_sd", "repeat_nmax", "repeat_margin", "repeat_hard_z", "repeat_huber_delta", "repeat_work_limit")},
        inputs=inputs or {}, contract_version=VERSION, status="ok" if mult else "withheld",
        notes="Descriptive. Equal-depth molecules cannot be told apart by depth; the answer then says underdetermined. Reads no scorer.")
    return {"multiplicity": mult, "alternatives": alts, "status_counts": counts}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repeats")
    parser.add_argument("--molecules")
    parser.add_argument("--from-consensus", action="store_true", help="build the repeats and molecules from the consensus tables")
    parser.add_argument("--contigs", help="benchmark.consensus_contigs.tsv (with --from-consensus)")
    parser.add_argument("--bins", help="benchmark.consensus_bins.tsv (with --from-consensus)")
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    if args.from_consensus:
        if not (args.contigs and args.bins):
            parser.error("--from-consensus needs --contigs and --bins")
        repeats, mols = read_consensus(args.contigs, args.bins)
        inputs = {"contigs": args.contigs, "bins": args.bins}
    else:
        if not (args.repeats and args.molecules):
            parser.error("give --repeats and --molecules, or --from-consensus")
        repeats, mols = read_generic(args.repeats, args.molecules)
        inputs = {"repeats": args.repeats, "molecules": args.molecules}
    result = run(repeats, mols, args.out_prefix, inputs=inputs)
    print(f"[repeat_depth_decomposition] {len(result['multiplicity'])} repeat(s): "
          f"{', '.join(f'{k}={v}' for k, v in sorted(result['status_counts'].items())) or 'none'} -> {args.out_prefix}.repeat_multiplicity.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(ct.run_main(main, "repeat_depth_decomposition"))
