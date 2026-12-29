#!/usr/bin/env python3
"""Predict how hard a plasmid is from features a tool never sees, and say when the prediction is not good enough to use.

For each truth plasmid: length (log), GC offset (its GC minus the chromosome's, or the pooled plasmid mean when no chromosome GC
is given), repeat density (the share of its k-mers, k = 12, that occur more than once on either strand) and share with other
plasmids (the share of its k-mers found in any other truth plasmid). Per tool, a ridge logistic regression of "recovered" on those
features, checked by leave-one-sample-out: each sample's plasmids are predicted by a model fitted without that sample, and the
cross-validated AUC is reported. The model is advisory only when there are at least --min-plasmids plasmids with both outcomes
and a cross-validated AUC of at least --min-auc (default 0.65); otherwise `withheld`, and no coefficient should be read as
advice ("tool X for small plasmids"). Even when advisory it describes this cohort, not a law. Outputs:

  --out            per tool: plasmids, recovered, cv_auc, status and the standardised coefficients
  --plasmids-out   per tool and plasmid: the features, the observed outcome and the cross-validated predicted recovery

Input: a FASTA of truth plasmids named <sample>/<replicon>, <results>/<sample>/<tool>.per_plasmid.tsv, optionally --chromosome-gc
(TSV: sample_id, gc). Descriptive; no registered score or rank changes. Standard library only.
"""
import argparse
import csv
import math
import os
import sys
from collections import defaultdict

from plasmid_lineage import kmers, read_fasta, split_name

FEATURES = ("log_length", "gc_offset", "repeat_density", "shared_with_others")
OUT_FIELDS = ("tool", "plasmids", "recovered", "cv_auc", "status") + tuple(f"coef_{f}" for f in FEATURES)
PLASMID_FIELDS = ("tool", "sample_id", "replicon_id") + FEATURES + ("observed", "predicted")


def gc(seq):
    acgt = sum(seq.count(c) for c in "ACGT")
    return (seq.count("G") + seq.count("C")) / acgt if acgt else 0.0


def repeat_density(seq, k=12):
    seen, repeated = {}, 0
    n = 0
    from plasmid_lineage import COMP
    for i in range(len(seq) - k + 1):
        w = seq[i:i + k]
        if set(w) <= set("ACGT"):
            c = min(w, w.translate(COMP)[::-1])
            seen[c] = seen.get(c, 0) + 1
            n += 1
    repeated = sum(v for v in seen.values() if v > 1)
    return repeated / n if n else 0.0


def features(records, chromosome_gc=None, k=15):
    sets = {n: kmers(s, k) for n, s in records.items()}
    pooled = sum(gc(s) for s in records.values()) / max(1, len(records))
    out = {}
    for name, seq in records.items():
        sample, _ = split_name(name)
        others = set().union(*(sets[o] for o in records if o != name)) if len(records) > 1 else set()
        shared = len(sets[name] & others) / len(sets[name]) if sets[name] else 0.0
        ref = (chromosome_gc or {}).get(sample, pooled)
        out[name] = [math.log(max(1, len(seq))), gc(seq) - ref, repeat_density(seq), shared]
    return out


def standardise(rows):
    cols = list(zip(*rows))
    mean = [sum(c) / len(c) for c in cols]
    sd = [math.sqrt(sum((x - m) ** 2 for x in c) / len(c)) or 1.0 for c, m in zip(cols, mean)]
    return mean, sd


def fit(x, y, ridge=1.0, iterations=400, rate=0.3):
    n, d = len(x), len(x[0])
    w, b = [0.0] * d, 0.0
    for _ in range(iterations):
        gw, gb = [ridge * wi / n for wi in w], 0.0
        for xi, yi in zip(x, y):
            z = max(-30, min(30, b + sum(wi * v for wi, v in zip(w, xi))))
            p = 1 / (1 + math.exp(-z))
            err = p - yi
            for j in range(d):
                gw[j] += err * xi[j] / n
            gb += err / n
        w = [wi - rate * g for wi, g in zip(w, gw)]
        b -= rate * gb
    return w, b


def predict(model, x):
    w, b = model
    return 1 / (1 + math.exp(-max(-30, min(30, b + sum(wi * v for wi, v in zip(w, x))))))


def auc(scores, labels):
    pos = [s for s, l in zip(scores, labels) if l == 1]
    neg = [s for s, l in zip(scores, labels) if l == 0]
    if not pos or not neg:
        return None
    wins = sum((p > q) + 0.5 * (p == q) for p in pos for q in neg)
    return wins / (len(pos) * len(neg))


def analyse(feats, outcomes, min_plasmids=20, min_auc=0.65):
    """outcomes: {tool: {plasmid_name: 0/1}}"""
    out_rows, plasmid_rows = [], []
    for tool in sorted(outcomes):
        names = sorted(n for n in outcomes[tool] if n in feats)
        if not names:
            continue
        x = [feats[n] for n in names]
        y = [outcomes[tool][n] for n in names]
        mean, sd = standardise(x)
        z = [[(v - m) / s for v, m, s in zip(row, mean, sd)] for row in x]
        samples = sorted({split_name(n)[0] for n in names})
        pred = {}
        for held in samples:
            train = [i for i, n in enumerate(names) if split_name(n)[0] != held]
            test = [i for i, n in enumerate(names) if split_name(n)[0] == held]
            if len({y[i] for i in train}) < 2:
                for i in test:
                    pred[i] = sum(y[j] for j in train) / len(train) if train else 0.5
                continue
            model = fit([z[i] for i in train], [y[i] for i in train])
            for i in test:
                pred[i] = predict(model, z[i])
        score = auc([pred[i] for i in range(len(names))], y)
        full = fit(z, y) if len(set(y)) == 2 else ([0.0] * len(FEATURES), 0.0)
        ok = len(names) >= min_plasmids and score is not None and score >= min_auc
        out_rows.append({"tool": tool, "plasmids": len(names), "recovered": sum(y), "cv_auc": "" if score is None else f"{score:.4f}",
                         "status": "advisory" if ok else "withheld", **{f"coef_{f}": f"{c:.4f}" for f, c in zip(FEATURES, full[0])}})
        for i, n in enumerate(names):
            sample, replicon = split_name(n)
            plasmid_rows.append({"tool": tool, "sample_id": sample, "replicon_id": replicon, **{f: f"{v:.4f}" for f, v in zip(FEATURES, x[i])},
                                 "observed": y[i], "predicted": f"{pred[i]:.4f}"})
    return out_rows, plasmid_rows


def read_outcomes(results_dir):
    out = defaultdict(dict)
    for sample in sorted(os.listdir(results_dir)):
        sdir = os.path.join(results_dir, sample)
        if os.path.isdir(sdir):
            for name in sorted(os.listdir(sdir)):
                if name.endswith(".per_plasmid.tsv"):
                    with open(os.path.join(sdir, name), newline="", encoding="utf-8") as handle:
                        for row in csv.DictReader(handle, delimiter="\t"):
                            out[name[:-len(".per_plasmid.tsv")]][f"{sample}/{row['sequence_id']}"] = 1 if row.get("recovered") == "1" else 0
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plasmids", required=True)
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--chromosome-gc")
    ap.add_argument("--min-plasmids", type=int, default=20)
    ap.add_argument("--min-auc", type=float, default=0.65)
    ap.add_argument("--out", required=True)
    ap.add_argument("--plasmids-out", required=True)
    args = ap.parse_args(argv)
    try:
        records = read_fasta(args.plasmids)
        cg = None
        if args.chromosome_gc:
            with open(args.chromosome_gc, newline="", encoding="utf-8") as handle:
                cg = {r["sample_id"]: float(r["gc"]) for r in csv.DictReader(handle, delimiter="\t")}
        outcomes = read_outcomes(args.results_dir)
    except (OSError, ValueError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    rows, prow = analyse(features(records, cg), outcomes, args.min_plasmids, args.min_auc)
    for path, fields, data in ((args.out, OUT_FIELDS, rows), (args.plasmids_out, PLASMID_FIELDS, prow)):
        with open(path, "w", newline="", encoding="utf-8") as handle:
            w = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
            w.writeheader()
            w.writerows(data)
    print(f"{len(rows)} tools; advisory: {sum(r['status'] == 'advisory' for r in rows)}")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
