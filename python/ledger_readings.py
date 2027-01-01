#!/usr/bin/env python3
"""Score every tool against the truths the ledger says are plausible, through the unchanged scorer.

`truth_ledger.py` lists, for every replicon the reviewers could not settle, the readings a scorer
should try: plasmid, or not a plasmid (a chromosome, or not real). `truth_uncertainty.py` bounds the
effect from per-plasmid recovery. This does it the direct way: it writes a truth table for each
reading of the contested replicons, re-scores every (sample, tool) from the PAF already on disk with
the same alignment filters and the same scoring code `rank_sensitivity.py` uses, and writes the mean
base-level F1 of each tool under each reading. Its variants table has the columns `truth_region.py`
reads, so

    ledger_readings.py ... --variants-out benchmark.ledger_variants.tsv
    truth_region.py --variants benchmark.ledger_variants.tsv --include "^(baseline|ledger:.*)$" ...

gives the identification interval and the share of readings in which tool A beats tool B.

Readings: `baseline` (the truth as scored today, untouched), `ledger:primary` (each contested
replicon as the ledger's own answer says), `ledger:all_plasmid`, `ledger:none_plasmid`, and
`ledger:r<k>` for the others: all combinations when the contested replicons number at most
--max-enumerate, else --readings seeded random ones. A reading changes only the label of a
contested replicon in `truth.tsv` (PLASMID or CHROMOSOME; "not real" is scored as not a plasmid,
which base-level F1 cannot tell apart); every other row is left as it is. A sample with no contested
replicon scores the same under every reading, so it is scored once. The default alignment filters
are the registered ones (`MIN_ALIGNMENT_*`). Nothing is written into the data or results folders;
no registered score, rank or table changes. Standard library only.
"""
import argparse
import csv
import itertools
import os
import random
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rank_sensitivity as rs  # noqa: E402
import score_plasmids as sp  # noqa: E402

VARIANT_FIELDS = ("analysis_track", "variant", "tool", "mean_value", "samples")
READING_FIELDS = ("variant", "kind", "contested", "plasmid", "not_plasmid")


def read_tsv(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def contested_set(ledger, variants):
    """{(sample, replicon): ledger's own answer is plasmid} for the replicons whose truth can be read either way."""
    status = {(r["sample_id"], r["replicon_id"]): r for r in ledger}
    out = {}
    for v in variants:
        key = (v["sample_id"], v["replicon_id"])
        options = [a for a in (v.get("alternatives") or "").split(",") if a]
        row = status.get(key)
        if row and "plasmid" in options and any(o in ("chromosome", "absent") for o in options):
            out[key] = row["plasmid_status"] == "plasmid"
    return out


def readings(contested, max_enumerate, count, seed):
    """[(name, kind, set of plasmid replicons)]: the named extremes first, then every combination or a seeded sample."""
    keys = sorted(contested)
    primary = {k for k in keys if contested[k]}
    out = [("ledger:primary", "primary", primary), ("ledger:all_plasmid", "extreme", set(keys)), ("ledger:none_plasmid", "extreme", set())]
    seen = {frozenset(r) for _, _, r in out}
    pool = []
    if len(keys) <= max_enumerate:
        for bits in itertools.product((0, 1), repeat=len(keys)):
            pool.append({k for k, b in zip(keys, bits) if b})
    else:
        rng = random.Random(seed)
        wanted, tries = [], 0
        while len(wanted) < count and tries < 50 * count:           # distinct combinations, so `count` of them are really scored
            tries += 1
            combo = frozenset(k for k in keys if rng.random() < 0.5)
            if combo not in seen and combo not in wanted:
                wanted.append(combo)
        pool = [set(c) for c in wanted]
    for combo in pool:
        if frozenset(combo) in seen:
            continue
        seen.add(frozenset(combo))
        out.append((f"ledger:r{len(out) - 2}", "combination", combo))
        if len(out) - 3 >= count:
            break
    return out


def write_truth(src, dst, sample, plasmids, contested_keys):
    """Copy the sample's truth.tsv with the contested replicons relabelled for this reading."""
    with open(src, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields, rows = reader.fieldnames, list(reader)
    for row in rows:
        key = (sample, row["sequence_id"])
        if key in contested_keys:
            row["molecule_type"] = "PLASMID" if key in plasmids else "CHROMOSOME"
    with open(dst, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def score(rows, results_dir, data_dir, settings, contested, reading_list, workdir):
    """{variant: {track: {tool: [f1 per sample]}}} for the baseline and every reading."""
    out = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    cache = {}
    contested_samples = {s for s, _ in contested}
    for row in rows:
        sample, tool = row.get("sample"), row.get("tool")
        track = row.get("analysis_track") or "short_read"
        if not sample or not tool:
            continue
        base = rs.counts_from_paf(cache, results_dir, data_dir, sample, tool, settings)
        if base is None:
            continue
        out["baseline"][track][tool].append(rs.f1_of(base))
        for name, _kind, plasmids in reading_list:
            if sample not in contested_samples:
                out[name][track][tool].append(rs.f1_of(base))
                continue
            key = (sample, f"{name}")
            if key not in cache:
                src = next((p for p in (data_dir / sample / "truth.tsv" if data_dir else None, results_dir / sample / "truth.tsv") if p and p.is_file()), None)
                dst = Path(workdir) / f"{sample}.{name.replace(':', '_')}.tsv"
                write_truth(src, dst, sample, plasmids, {k for k in contested if k[0] == sample})
                cache[key] = sp.read_truth(str(dst))
            counts = rs.counts_from_paf(cache, results_dir, data_dir, sample, tool, settings, name)
            if counts is not None:
                out[name][track][tool].append(rs.f1_of(counts))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scores", required=True, help="scores.tsv from stage 5 (the (sample, tool) pairs to re-score)")
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--data-dir", help="per-sample data dir holding <sample>/truth.tsv (else results/<sample>/truth.tsv)")
    ap.add_argument("--ledger-table", required=True, help="benchmark.truth_ledger.tsv")
    ap.add_argument("--variants", required=True, help="benchmark.truth_ledger_variants.tsv")
    ap.add_argument("--readings", type=int, default=24, help="how many combinations to score when there are too many to enumerate")
    ap.add_argument("--max-enumerate", type=int, default=4, help="enumerate every combination up to this many contested replicons (default 4: 16 readings)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--min-alignment-length", type=int, default=int(os.environ.get("MIN_ALIGNMENT_LENGTH", 200)))
    ap.add_argument("--min-alignment-identity", type=float, default=float(os.environ.get("MIN_ALIGNMENT_IDENTITY", 0.90)))
    ap.add_argument("--min-alignment-mapq", type=int, default=int(os.environ.get("MIN_ALIGNMENT_MAPQ", 20)))
    ap.add_argument("--min-alignment-query-coverage", type=float, default=float(os.environ.get("MIN_ALIGNMENT_QUERY_COVERAGE", 0.20)))
    ap.add_argument("--variants-out", default="benchmark.ledger_variants.tsv")
    ap.add_argument("--readings-out", default="benchmark.ledger_readings.tsv")
    args = ap.parse_args(argv)
    try:
        contested = contested_set(read_tsv(args.ledger_table), read_tsv(args.variants))
        rows = rs.read_score_rows(args.scores)
    except OSError as exc:
        print(f"cannot read an input: {exc}", file=sys.stderr)
        return 2
    if not contested:
        print("the ledger has no contested replicon: every truth is settled, so there is nothing to re-score", file=sys.stderr)
        return 1
    settings = {"min_length": args.min_alignment_length, "min_identity": args.min_alignment_identity, "min_mapq": args.min_alignment_mapq,
                "min_query_coverage": args.min_alignment_query_coverage}
    reading_list = readings(contested, args.max_enumerate, args.readings, args.seed)
    with tempfile.TemporaryDirectory(prefix="ledger_readings_") as workdir:
        scored = score(rows, Path(args.results_dir), Path(args.data_dir) if args.data_dir else None, settings, contested, reading_list, workdir)
    if not scored.get("baseline"):
        print("no (sample, tool) pair had a PAF and a truth table with a plasmid; nothing to re-score", file=sys.stderr)
        return 1
    out_rows = [{"analysis_track": track, "variant": variant, "tool": tool, "mean_value": f"{sum(v) / len(v):.6f}", "samples": len(v)}
                for variant in ["baseline"] + [n for n, _, _ in reading_list] for track in sorted(scored.get(variant, {})) for tool, v in sorted(scored[variant][track].items()) if v]
    with open(args.variants_out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=VARIANT_FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(out_rows)
    keys = sorted(contested)
    with open(args.readings_out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=READING_FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for name, kind, plasmids in reading_list:
            writer.writerow({"variant": name, "kind": kind, "contested": len(keys), "plasmid": ";".join(f"{s}/{r}" for s, r in keys if (s, r) in plasmids),
                             "not_plasmid": ";".join(f"{s}/{r}" for s, r in keys if (s, r) not in plasmids)})
    print(f"{len(contested)} contested replicon(s), {len(reading_list)} reading(s) + baseline, {len(out_rows)} variant rows -> {args.variants_out}")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
