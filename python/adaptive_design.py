#!/usr/bin/env python3
"""Which candidate isolates would separate the tools that are still too close to call?

After a run, `irt_rank.py` says which pairs of tools are still uncertain (the probability that one
beats the other is between 0.1 and 0.9) and, per existing isolate, the mean score gap on exactly
those pairs (`gap_on_uncertain_pairs`). A candidate isolate has no scores yet, so its usefulness has
to be predicted from isolates that look like it. This ranks candidates for sequencing by that
prediction:

  predicted gap   the distance-weighted mean of `gap_on_uncertain_pairs` over the --neighbours
                  nearest existing isolates, nearness measured on the numeric features the two
                  tables share (each standardised over the existing isolates only, so an
                  outlying candidate cannot stretch the scale)
  cluster         a candidate from a cluster with no existing isolate (a new study) adds an
                  independent cluster, which is what a small cohort lacks most; every isolate
                  already chosen from a cluster, or present in it, halves the weight of the next
                  (--discount), so the design spreads over clusters instead of piling into one
  trust           `extrapolating` when the nearest existing isolate is further than
                  --extrapolation times the median nearest-neighbour distance among the existing
                  isolates: the prediction is then a guess, and it is said so

Candidates are picked greedily, --n of them, by predicted gap times the cluster weight. The output
says how many clusters the cohort would have after the picks and whether that reaches
--min-clusters. This is advice for choosing what to sequence next, not a result: the prediction is
a nearest-neighbour average, it assumes the features describe what makes an isolate informative, and
isolates picked because they separate today's tools may not separate tomorrow's. Descriptive; it
changes no score or rank. Standard library only.
"""
import argparse
import csv
import math
import statistics
import sys
from collections import Counter, defaultdict

FIELDS = ("order", "candidate", "cluster", "cluster_status", "predicted_gap", "weight", "priority", "nearest_isolates", "nearest_distance", "trust", "clusters_after", "reaches_min_clusters")


def read_tsv(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader((l for l in handle if l.strip() and not l.lstrip().startswith("#")), delimiter="\t"))


def number(text):
    try:
        v = float(text)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def existing_gaps(rows, track=None, metric=None):
    """{sample: (cluster, mean gap on uncertain pairs)} from benchmark.irt_isolates.tsv; a sample in several groups gets the mean of its gaps."""
    gaps, clusters = defaultdict(list), {}
    for r in rows:
        if (track and r.get("analysis_track") != track) or (metric and r.get("metric") != metric):
            continue
        g = number(r.get("gap_on_uncertain_pairs"))
        clusters[r["sample"]] = r.get("cluster") or f"sample:{r['sample']}"
        if g is not None:
            gaps[r["sample"]].append(g)
    return {s: (clusters[s], statistics.mean(v)) for s, v in gaps.items()}


def feature_matrix(existing_ids, existing_rows, candidate_rows, id_column="sample_id", exclude=("cluster",)):
    """Standardised numeric features shared by both tables: ({id: vector}, [names])."""
    shared = [c for c in (existing_rows[0].keys() if existing_rows else []) if c in (candidate_rows[0].keys() if candidate_rows else []) and c != id_column and c not in exclude]
    usable = []
    for c in shared:
        vals = [number(r.get(c)) for r in existing_rows + candidate_rows]
        if all(v is not None for v in vals) and len({number(r.get(c)) for r in existing_rows}) > 1:
            usable.append(c)
    stats = {}
    for c in usable:
        vals = [number(r[c]) for r in existing_rows]       # standardised on the EXISTING isolates only: an outlying candidate must not stretch the scale
        mean = statistics.mean(vals)
        sd = statistics.pstdev(vals) or 1.0
        stats[c] = (mean, sd)
    vectors = {r[id_column]: [(number(r[c]) - stats[c][0]) / stats[c][1] for c in usable] for r in existing_rows + candidate_rows}
    return vectors, usable


def dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def design(gaps, vectors, candidates, n, neighbours=3, discount=0.5, extrapolation=2.0, min_clusters=5):
    """gaps: {existing sample: (cluster, gap)}; candidates: [(id, cluster)]. Returns the rows of the table."""
    known = [s for s in gaps if s in vectors]
    nn_dist = []
    for s in known:
        others = [dist(vectors[s], vectors[o]) for o in known if o != s]
        if others:
            nn_dist.append(min(others))
    scale = statistics.median(nn_dist) if nn_dist else 0.0
    predicted = {}
    for cid, cluster in candidates:
        if cid not in vectors or not known or not vectors[cid]:
            predicted[cid] = (None, "", None, "no_features")
            continue
        near = sorted(((dist(vectors[cid], vectors[s]), s) for s in known))[:neighbours]
        weights = [1.0 / (d + 1e-9) for d, _ in near]
        value = sum(w * gaps[s][1] for w, (_, s) in zip(weights, near)) / sum(weights)
        far = scale > 0 and near[0][0] > extrapolation * scale
        predicted[cid] = (value, ";".join(s for _, s in near), near[0][0], "extrapolating" if far else "ok")
    seen = Counter(c for c, _ in gaps.values())
    rows, remaining = [], dict(candidates)
    for order in range(1, min(n, len(candidates)) + 1):
        best = None
        for cid, cluster in sorted(remaining.items()):
            value = predicted[cid][0]
            weight = discount ** seen[cluster]
            priority = -1.0 if value is None else value * weight
            if best is None or priority > best[0]:
                best = (priority, cid, cluster, value, weight)
        priority, cid, cluster, value, weight = best
        status = "new" if seen[cluster] == 0 else "existing"
        seen[cluster] += 1
        del remaining[cid]
        _, near_ids, near_d, trust = predicted[cid]
        rows.append({"order": order, "candidate": cid, "cluster": cluster, "cluster_status": status, "predicted_gap": "" if value is None else f"{value:.4f}",
                     "weight": f"{weight:.4f}", "priority": "" if value is None else f"{priority:.4f}", "nearest_isolates": near_ids,
                     "nearest_distance": "" if near_d is None else f"{near_d:.4f}", "trust": trust})
    clusters_after = len({c for c, _ in gaps.values()} | {r["cluster"] for r in rows})
    for r in rows:
        r["clusters_after"] = clusters_after
        r["reaches_min_clusters"] = "yes" if clusters_after >= min_clusters else "no"
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--irt-isolates", required=True, help="benchmark.irt_isolates.tsv from irt_rank.py")
    ap.add_argument("--features", required=True, help="TSV of the existing isolates: sample_id and numeric feature columns")
    ap.add_argument("--candidates", required=True, help="TSV of candidate isolates: sample_id, cluster (a study or BioProject) and the same feature columns")
    ap.add_argument("--analysis-track")
    ap.add_argument("--metric")
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--neighbours", type=int, default=3)
    ap.add_argument("--discount", type=float, default=0.5)
    ap.add_argument("--extrapolation", type=float, default=2.0)
    ap.add_argument("--min-clusters", type=int, default=5)
    ap.add_argument("--out", default="benchmark.adaptive_design.tsv")
    args = ap.parse_args(argv)
    try:
        gaps = existing_gaps(read_tsv(args.irt_isolates), args.analysis_track, args.metric)
        existing, cands = read_tsv(args.features), read_tsv(args.candidates)
    except OSError as exc:
        print(f"cannot read an input: {exc}", file=sys.stderr)
        return 2
    if not gaps:
        print("no existing isolate has a gap on uncertain pairs: every pair of tools is already decided, or the table is empty", file=sys.stderr)
        return 1
    if not cands:
        print("no candidates", file=sys.stderr)
        return 1
    vectors, names = feature_matrix(list(gaps), [r for r in existing if r.get("sample_id") in gaps], cands)
    rows = design(gaps, vectors, [(r["sample_id"], r.get("cluster") or f"candidate:{r['sample_id']}") for r in cands], args.n, args.neighbours,
                  args.discount, args.extrapolation, args.min_clusters)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {args.out}: {len(rows)} of {len(cands)} candidates chosen on {len(names)} feature(s); {rows[0]['clusters_after'] if rows else 0} clusters after (minimum {args.min_clusters})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
