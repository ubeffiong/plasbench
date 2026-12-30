#!/usr/bin/env python3
"""Score tools under every plausible truth, and inside and outside the confident part of the truth.

The truth ledger (`truth_ledger.py`) says which replicons are confident and, for the rest, what they could be
(plasmid, chromosome, absent). This re-scores each tool's per-plasmid recovery under all of those readings:

  point        the ledger's primary reading of every replicon (plasmid status as agreed)
  core         only the confident replicons: the trusted truth
  inside / outside   the recovery share on confident replicons, and on the rest, with how many replicons each holds
  low / high   the lowest and highest score over every combination of the uncertain replicons being plasmid or not
               (all 2^n when n <= --max-enumerate, otherwise --samples seeded random combinations)
  stability    for each pair of tools, the share of those combinations in which A scores above B, below B, or ties

The score is the share of the truth's plasmids that the tool recovered (the `recovered` flag of its per_plasmid
table), pooled over samples. A replicon missing from the ledger is kept as a plasmid exactly as the registered truth
has it and is counted as `unreviewed`; nothing is dropped silently. A plasmid a tool has no row for is not counted
for that tool. The spread is a bound over the readings the ledger allows, not a probability: it says how much the
ranking depends on contested truth, not how likely each reading is.

Two more readings, each blank without its evidence:

  repeat_share          the point score if a repeat copy counts as recovered wherever it was placed: when any copy of a
                        repeat group is covered, the uncovered bases of its copies on a plasmid are credited
                        (benchmark.reference_repeat_groups.tsv); repeat_credited is how many plasmids that moves past
                        the recovery threshold
  extra_supported_share how much truth may be missing: of the tool's aligned bases outside the truth plasmids
                        (extra_bp), the share on reference sequences that independent evidence calls plasmid (an
                        orthogonal-evidence table with a sequence_id column, status confirmed or supportive)

Descriptive; no registered score or rank changes. Standard library only.
"""
import argparse
import itertools
import os
import random
import sys
from collections import Counter, defaultdict

FIELDS = ("tool", "replicons", "unreviewed", "confident", "uncertain", "point", "core", "inside", "outside", "low", "high", "spread", "readings", "status",
          "repeat_share", "repeat_credited", "extra_bp", "extra_supported_bp", "extra_supported_share")
PAIR_FIELDS = ("tool_a", "tool_b", "readings", "a_above", "b_above", "tied", "share_a_above", "status")


def read_tsv(path):
    from plasbench_common import read_tsv_rows
    return read_tsv_rows(path)


def read_recovery(results_dir):
    """{tool: {(sample, replicon): recovered 0/1}} from <sample>/<tool>.per_plasmid.tsv."""
    out = defaultdict(dict)
    for sample in sorted(os.listdir(results_dir)):
        sdir = os.path.join(results_dir, sample)
        if not os.path.isdir(sdir):
            continue
        for name in sorted(os.listdir(sdir)):
            if name.endswith(".per_plasmid.tsv"):
                for row in read_tsv(os.path.join(sdir, name)):
                    out[name[:-len(".per_plasmid.tsv")]][(sample, row.get("sequence_id"))] = 1 if row.get("recovered") == "1" else 0
    return out


def share(recovery, keys):
    got = [recovery[k] for k in keys if k in recovery]
    return None if not got else sum(got) / len(got)


def readings(uncertain, max_enumerate, samples, seed):
    """Each reading is the set of uncertain replicons taken as plasmid."""
    n = len(uncertain)
    if n <= max_enumerate:
        for bits in itertools.product((0, 1), repeat=n):
            yield {u for u, b in zip(uncertain, bits) if b}
        return
    rng = random.Random(seed)
    for _ in range(samples):
        yield {u for u in uncertain if rng.random() < 0.5}


def analyse(recovery, ledger, variants, max_enumerate=12, samples=4096, seed=1, min_readings=2, readings_of=None):
    status = {(r["sample_id"], r["replicon_id"]): r for r in ledger}
    alt = {(v["sample_id"], v["replicon_id"]): [a for a in (v.get("alternatives") or "").split(",") if a] for v in variants}
    all_keys = {k for rec in recovery.values() for k in rec}
    confident, uncertain, unreviewed, primary = set(), [], set(), set()
    for key in sorted(all_keys):
        row = status.get(key)
        if row is None:
            unreviewed.add(key)
            primary.add(key)
            continue
        options = alt.get(key, [])
        if row["tier"] == "confident" and row["plasmid_status"] == "plasmid":
            confident.add(key)
            primary.add(key)
        elif row["tier"] == "confident":
            continue                            # confidently not a plasmid: not part of the plasmid truth for anyone
        elif "plasmid" in options and any(o in ("chromosome", "absent") for o in options):
            uncertain.append(key)
            if row["plasmid_status"] == "plasmid":
                primary.add(key)
        elif row["plasmid_status"] == "plasmid" or options == ["plasmid"]:
            confident.add(key)                   # single technology: the one reading the ledger allows
            primary.add(key)
    fixed = confident | unreviewed
    rows, per_reading = [], {}
    all_readings = list(readings(uncertain, max_enumerate, samples, seed))
    for tool in sorted(recovery):
        rec = recovery[tool]
        scores = []
        for r in all_readings:
            s = share(rec, fixed | r)
            if s is not None:
                scores.append(s)
        per_reading[tool] = [share(rec, fixed | r) for r in all_readings]
        core, point = share(rec, confident), share(rec, primary)
        inside, outside = share(rec, confident), share(rec, set(uncertain))

        def f(v):
            return "" if v is None else f"{v:.4f}"
        rows.append({"tool": tool, "replicons": len(all_keys), "unreviewed": len(unreviewed), "confident": len(confident), "uncertain": len(uncertain),
                     "point": f(point), "core": f(core), "inside": f(inside), "outside": f(outside),
                     "low": f(min(scores)) if scores else "", "high": f(max(scores)) if scores else "",
                     "spread": f(max(scores) - min(scores)) if scores else "", "readings": len(scores),
                     "status": "exploratory" if scores and len(all_readings) >= min_readings else "no_uncertain_replicons"})
    for row in rows:
        row.update({k: "" for k in FIELDS if k not in row})
    if readings_of:
        for row in rows:
            row.update(readings_of(primary).get(row["tool"], {}))
    pairs = []
    for a, b in itertools.combinations(sorted(recovery), 2):
        pa, pb = per_reading[a], per_reading[b]
        ok = [(x, y) for x, y in zip(pa, pb) if x is not None and y is not None]
        if not ok:
            continue
        above = sum(x > y + 1e-12 for x, y in ok)
        below = sum(y > x + 1e-12 for x, y in ok)
        pairs.append({"tool_a": a, "tool_b": b, "readings": len(ok), "a_above": above, "b_above": below, "tied": len(ok) - above - below,
                      "share_a_above": f"{above / len(ok):.4f}", "status": "exploratory" if len(all_readings) >= min_readings else "no_uncertain_replicons"})
    return rows, pairs


def target_intervals(paf):
    """{reference sequence: merged [start, end)} of one tool's primary alignments."""
    from plasbench_common import merge_intervals
    found = defaultdict(list)
    with open(paf, encoding="utf-8") as handle:
        for line in handle:
            c = line.rstrip("\r\n").split("\t")
            if len(c) >= 12 and "tp:A:S" not in c[12:]:
                found[c[5]].append((int(c[7]), int(c[8])))
    return {name: merge_intervals(spans) for name, spans in found.items()}


def covered_bp(spans, start, end):
    return sum(max(0, min(end, b) - max(start, a)) for a, b in spans)


def repeat_credit(spans, copies):
    """{plasmid: bases credited} from the repeat copies of one sample: a copy is seen when 90 % of it is covered."""
    from plasbench_common import merge_intervals
    seen = {group for group, replicon, start, end in copies if covered_bp(spans.get(replicon, ()), start, end) >= 0.9 * (end - start)}
    own = defaultdict(list)
    for group, replicon, start, end in copies:
        if group in seen:
            own[replicon].append((start, end))
    return {name: sum(b - a - covered_bp(spans.get(name, ()), a, b) for a, b in merge_intervals(found)) for name, found in own.items()}


def extra_readings(results_dir, repeat_rows, evidence_rows, primary, threshold):
    """{tool: the repeat-placement and truth-incompleteness columns}. primary: the replicons the ledger reads as plasmids."""
    copies = defaultdict(list)
    for r in repeat_rows:
        try:
            copies[r["isolate_id"]].append((r["group_id"], r["reference_replicon_id"], int(r["start"]), int(r["end"])))
        except (KeyError, ValueError):
            continue
    supported = defaultdict(set)
    for r in evidence_rows:
        if r.get("sequence_id") and (r.get("evidence_status") or "").strip() in ("confirmed", "supportive"):
            supported[r.get("sample_id")].add(r["sequence_id"])
    recovered, credited, extra, backed = defaultdict(dict), Counter(), Counter(), Counter()
    for sample in sorted(os.listdir(results_dir)):
        folder = os.path.join(results_dir, sample)
        truth_path = os.path.join(folder, "truth.tsv")
        if not os.path.isfile(truth_path):
            continue
        molecules = {r.get("sequence_id"): r.get("molecule_type") for r in read_tsv(truth_path)}
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".pred_vs_ref.paf"):
                continue
            tool = name[:-len(".pred_vs_ref.paf")]
            spans = target_intervals(os.path.join(folder, name))
            extra[tool] += 0                    # a tool with no base outside the truth plasmids has 0, not a blank
            for target, found in spans.items():
                if molecules.get(target) != "PLASMID":
                    bp = sum(b - a for a, b in found)
                    extra[tool] += bp
                    backed[tool] += bp if target in supported[sample] else 0
            table = os.path.join(folder, f"{tool}.per_plasmid.tsv")
            if not copies.get(sample) or not os.path.isfile(table):
                continue
            credit = repeat_credit(spans, copies[sample])
            for row in read_tsv(table):
                key, length = (sample, row.get("sequence_id")), int(row.get("length") or 0)
                was = row.get("recovered") == "1"
                now = was or bool(length) and (int(row.get("covered_bp") or 0) + credit.get(key[1], 0)) / length >= threshold
                recovered[tool][key] = 1 if now else 0
                credited[tool] += 1 if now and not was else 0
    out = {}
    for tool in set(extra) | set(recovered):
        cells = {"repeat_share": "", "repeat_credited": "", "extra_bp": extra[tool], "extra_supported_bp": "", "extra_supported_share": ""}
        if tool in recovered:
            value = share(recovered[tool], primary)
            cells["repeat_share"], cells["repeat_credited"] = "" if value is None else f"{value:.4f}", credited[tool]
        if any(supported.values()):
            cells["extra_supported_bp"] = backed[tool]
            cells["extra_supported_share"] = f"{backed[tool] / extra[tool]:.4f}" if extra[tool] else ""
        out[tool] = cells
    return out


def write(path, fields, rows):
    from plasbench_common import write_table
    write_table(path, fields, rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results-dir", required=True, help="folder of <sample>/<tool>.per_plasmid.tsv")
    ap.add_argument("--ledger-table", required=True, help="benchmark.truth_ledger.tsv")
    ap.add_argument("--variants", required=True, help="benchmark.truth_ledger_variants.tsv")
    ap.add_argument("--max-enumerate", type=int, default=12)
    ap.add_argument("--samples", type=int, default=4096)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--repeat-groups", help="benchmark.reference_repeat_groups.tsv")
    ap.add_argument("--orthogonal", help="orthogonal-evidence table; a sequence_id column names the reference sequence each row is about")
    ap.add_argument("--recovery-threshold", type=float, default=float(os.environ.get("PLASMID_RECOVERY_THRESHOLD") or 0.9))
    ap.add_argument("--out", required=True)
    ap.add_argument("--pairs-out", required=True)
    args = ap.parse_args(argv)
    try:
        recovery = read_recovery(args.results_dir)
        ledger, variants = read_tsv(args.ledger_table), read_tsv(args.variants)
    except OSError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if not recovery:
        print("no <sample>/<tool>.per_plasmid.tsv found", file=sys.stderr)
        return 1
    repeats = read_tsv(args.repeat_groups) if args.repeat_groups and os.path.isfile(args.repeat_groups) else []
    evidence = read_tsv(args.orthogonal) if args.orthogonal and os.path.isfile(args.orthogonal) else []
    cache = {}

    def readings_of(primary):
        if not cache:
            cache.update(extra_readings(args.results_dir, repeats, evidence, primary, args.recovery_threshold))
        return cache
    rows, pairs = analyse(recovery, ledger, variants, args.max_enumerate, args.samples, args.seed, readings_of=readings_of)
    write(args.out, FIELDS, rows)
    write(args.pairs_out, PAIR_FIELDS, pairs)
    print(f"wrote {args.out}: {len(rows)} tools, {len(pairs)} pairs")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
