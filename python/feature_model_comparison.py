#!/usr/bin/env python3
"""
feature_model_comparison.py -- does a non-linear model predict how hard a unit is better than the ridge logistic baseline? (descriptive and advisory; never a score)

For a table of units (plasmids, isolates) with numeric features that a tool never sees, an outcome (1 = recovered, 0 = not) and a group (the plasmid lineage or the independence
cluster), this compares three deterministic models by leave-one-group-out cross-validation: the ridge logistic regression of difficulty_model.py (the baseline), a Gaussian naive
Bayes, and gradient-boosted decision stumps. Out-of-fold predictions only: a unit is predicted by a model fitted without its group.

A challenger is adopted ONLY when its out-of-fold AUC beats the baseline's with a cluster-bootstrap interval of the difference that excludes zero, and there are at least
min_clusters groups; otherwise the ridge stays, and the table says so (not_adopted, withheld). The reason it is not adopted on little data is the reason for the rule: with a
few dozen units a flexible model can look better by chance. The out-of-fold probabilities are then calibrated by a Platt map fitted on the OTHER groups' predictions (cross-fitted),
and the ECE before and after is reported.

Not built: an order-k Markov composition likelihood-ratio feature. It is a plasmid-versus-chromosome classifier and needs a labelled sequence set to train, which would add a
tool that competes with the tools judged (the scope decision of 2026-12-29).

    feature_model_comparison.py --table units.tsv --out-prefix results/benchmark
      units.tsv   unit, group, outcome (0/1), then any number of numeric feature columns

Standard library only; fixed learning rates and thresholds; no random state beyond a seeded bootstrap.
"""
import argparse
import bisect
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibration_tools as ct  # noqa: E402
import difficulty_model as dm  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from plasbench_common import number, read_tsv_rows  # noqa: E402

VERSION = "1"
MODEL_FIELDS = ["model", "units", "groups", "oof_auc", "auc_diff_vs_ridge", "diff_low", "diff_high", "oof_ece_raw", "oof_ece_calibrated", "status", "reason"]
UNIT_FIELDS = ["unit", "group", "outcome", "ridge", "naive_bayes", "boosted_stumps"]
MODELS = ("ridge", "naive_bayes", "boosted_stumps")
LEARNING_RATE = 0.3
RIDGE_ITERATIONS = 150      # gradient steps on standardised features; the logistic loss is convex and 150 steps at rate 0.3 are converged for a handful of features
N_THRESHOLDS = 16


# --- models: each is fit(x, y, rounds) -> model, predict(model, row) -> probability ---------------------------------------------------------
def ridge_fit(x, y, rounds=None):
    mean, sd = dm.standardise(x)
    z = [[(v - m) / s for v, m, s in zip(row, mean, sd)] for row in x]
    return ("ridge", mean, sd, dm.fit(z, y, iterations=RIDGE_ITERATIONS))


def ridge_predict(model, row):
    _, mean, sd, fitted = model
    return dm.predict(fitted, [(v - m) / s for v, m, s in zip(row, mean, sd)])


def nb_fit(x, y, rounds=None):
    prior = (sum(y) + 1.0) / (len(y) + 2.0)
    stats = {}
    for cls in (0, 1):
        rows = [r for r, l in zip(x, y) if l == cls]
        cols = list(zip(*rows)) if rows else [[0.0]] * len(x[0])
        mean = [sum(c) / len(c) for c in cols]
        var = [max(sum((v - m) ** 2 for v in c) / len(c), 1e-6) for c, m in zip(cols, mean)]
        stats[cls] = (mean, var)
    return ("nb", prior, stats)


def nb_predict(model, row):
    _, prior, stats = model
    log = {}
    for cls in (0, 1):
        mean, var = stats[cls]
        log[cls] = math.log(prior if cls == 1 else 1.0 - prior) - sum(0.5 * math.log(2 * math.pi * v) + (x - m) ** 2 / (2 * v) for x, m, v in zip(row, mean, var))
    return ct.sigmoid(max(-30.0, min(30.0, log[1] - log[0])))


def _thresholds(values):
    ordered = sorted(set(values))
    if len(ordered) <= 1:
        return []
    step = max(1, len(ordered) // N_THRESHOLDS)
    return [(ordered[i] + ordered[i + 1]) / 2.0 for i in range(0, len(ordered) - 1, step)]


def stump_fit(x, y, rounds):
    """Gradient boosting of decision stumps on the logistic loss: each round fits the stump that best explains the residual y - p by least squares.

    Each feature is sorted once; a round then needs one prefix-sum pass per feature, and a threshold's two sides are read off the prefix sums."""
    base = (sum(y) + 0.5) / (len(y) + 1.0)
    f0 = math.log(base / (1.0 - base))
    scores = [f0] * len(y)
    n, width = len(y), len(x[0])
    order, sorted_vals, cuts = [], [], []
    for j in range(width):
        idx = sorted(range(n), key=lambda i: (x[i][j], i))
        vals = [x[i][j] for i in idx]
        order.append(idx)
        sorted_vals.append(vals)
        cuts.append([(t, bisect.bisect_right(vals, t)) for t in _thresholds(vals)])
    stumps = []
    for _ in range(int(rounds)):
        resid = [yi - ct.sigmoid(sc) for yi, sc in zip(y, scores)]
        best = None
        for j in range(width):
            prefix = [0.0]
            for i in order[j]:
                prefix.append(prefix[-1] + resid[i])
            total = prefix[-1]
            for t, n_lo in cuts[j]:
                n_hi = n - n_lo
                if n_lo == 0 or n_hi == 0:
                    continue
                s_lo = prefix[n_lo]
                s_hi = total - s_lo
                gain = s_lo * s_lo / n_lo + s_hi * s_hi / n_hi
                if best is None or gain > best[0] + 1e-12:
                    best = (gain, j, t, s_lo / n_lo, s_hi / n_hi)
        if best is None:
            break
        _, j, t, mlo, mhi = best
        stumps.append((j, t, 4.0 * mlo, 4.0 * mhi))      # a Newton-style leaf value for the logistic loss, p(1 - p) <= 1/4
        scores = [sc + LEARNING_RATE * (4.0 * mlo if row[j] <= t else 4.0 * mhi) for sc, row in zip(scores, x)]
    return ("stumps", f0, stumps)


def stump_predict(model, row):
    _, f0, stumps = model
    s = f0 + LEARNING_RATE * sum((lo if row[j] <= t else hi) for j, t, lo, hi in stumps)
    return ct.sigmoid(max(-30.0, min(30.0, s)))


FITTERS = {"ridge": (ridge_fit, ridge_predict), "naive_bayes": (nb_fit, nb_predict), "boosted_stumps": (stump_fit, stump_predict)}


def rank_auc(scores, labels):
    """AUC by ranks with tied scores sharing the average rank; None unless both classes are present."""
    pos = sum(labels)
    neg = len(labels) - pos
    if pos == 0 or neg == 0:
        return None
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    ranks = [0.0] * len(scores)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2.0 + 1.0
        i = j + 1
    return (sum(r for r, l in zip(ranks, labels) if l == 1) - pos * (pos + 1) / 2.0) / (pos * neg)


def leave_group_out(rows, rounds):
    """Out-of-fold probabilities per model: a unit is predicted by a model fitted on the other groups only."""
    groups = sorted({r["group"] for r in rows})
    oof = {m: [None] * len(rows) for m in MODELS}
    for g in groups:
        train = [r for r in rows if r["group"] != g]
        if len({r["y"] for r in train}) < 2:
            continue
        x, y = [r["x"] for r in train], [r["y"] for r in train]
        for m in MODELS:
            fit, predict = FITTERS[m]
            model = fit(x, y, rounds)
            for idx, r in enumerate(rows):
                if r["group"] == g:
                    oof[m][idx] = predict(model, r["x"])
    return oof


def cross_fitted_calibration(rows, preds):
    """Platt-calibrated probabilities where each group's map is fitted on the other groups' out-of-fold predictions."""
    out = [None] * len(rows)
    for g in sorted({r["group"] for r in rows}):
        other = [i for i, r in enumerate(rows) if r["group"] != g and preds[i] is not None]
        if len({rows[i]["y"] for i in other}) < 2:
            continue
        fit = ct.platt_fit([min(max(preds[i], 1e-6), 1 - 1e-6) for i in other], [rows[i]["y"] for i in other])
        if not fit.get("converged"):
            continue
        for i, r in enumerate(rows):
            if r["group"] == g and preds[i] is not None:
                out[i] = ct.apply_calibrator(fit, min(max(preds[i], 1e-6), 1 - 1e-6))
    return out


def load_counted(table):
    """(rows, report): `report` counts every row that was set aside and why, so nothing is dropped without a trace. A row needs outcome 0 or 1 and only finite numeric features;
    a duplicate unit id raises ValueError (it would be fitted and scored twice)."""
    rows, seen = [], set()
    report = {"read": 0, "bad_outcome": 0, "bad_feature": 0, "ragged": 0, "ungrouped": 0}
    for r in read_tsv_rows(table, missing=list):
        report["read"] += 1
        y = number(r.get("outcome"))
        feats = [number(v) for k, v in r.items() if k not in ("unit", "group", "outcome") and v != ""]
        if y not in (0.0, 1.0):
            report["bad_outcome"] += 1
            continue
        if not feats or any(f is None or f != f or f in (float("inf"), float("-inf")) for f in feats):
            report["bad_feature"] += 1
            continue
        unit = (r.get("unit") or "").strip()
        if unit in seen:
            raise ValueError(f"{table}: unit {unit!r} appears twice; a repeated unit would be fitted and scored twice")
        seen.add(unit)
        group = (r.get("group") or "").strip()
        if not group:
            report["ungrouped"] += 1
        rows.append({"unit": unit, "group": group or f"unit:{unit}", "y": int(y), "x": feats, "grouped": bool(group)})
    width = max((len(r["x"]) for r in rows), default=0)
    kept = [r for r in rows if len(r["x"]) == width]
    report["ragged"] = len(rows) - len(kept)
    kept.sort(key=lambda r: (r["group"], r["unit"]))
    return kept, report


def load(table):
    return load_counted(table)[0]


def _fmt(rows, fields):
    return [{k: (ct.fmt(v) if isinstance(v, float) else ("" if v is None else v)) for k, v in ((f, r.get(f)) for f in fields)} for r in rows]


def run(table, out_prefix, gates=None, resamples=None):
    ct.require_files(table=table)
    gates = gates if gates is not None else ct.load_gates()
    resamples = int(resamples if resamples is not None else gates["feature_adopt_resamples"])
    rows, report = load_counted(table)
    groups = sorted({r["group"] for r in rows})
    out_models, state = [], "ok"
    unit_rows = []
    if any(not r["grouped"] for r in rows):
        # without a group column every unit is its own group, so leave-one-group-out would be leave-one-unit-out and units of one lineage would train on each other
        state = "withheld"
        reason = f"{sum(1 for r in rows if not r['grouped'])} unit(s) without a group: units of one lineage must be held out together"
        out_models = [{"model": m, "units": len(rows), "groups": len(groups), "status": state, "reason": reason} for m in MODELS]
    elif len(groups) < gates["min_clusters"] or len({r["y"] for r in rows}) < 2:
        state = "too_few_clusters"
        reason = f"{len(groups)} group(s); the gate is {int(gates['min_clusters'])} (and both outcomes are needed)"
        out_models = [{"model": m, "units": len(rows), "groups": len(groups), "status": state, "reason": reason} for m in MODELS]
    else:
        oof = leave_group_out(rows, gates["feature_boost_rounds"])
        valid = [i for i in range(len(rows)) if all(oof[m][i] is not None for m in MODELS)]
        ys = [rows[i]["y"] for i in valid]
        auc = {m: rank_auc([oof[m][i] for i in valid], ys) for m in MODELS}
        by_group = {}
        for k, i in enumerate(valid):
            by_group.setdefault(rows[i]["group"], []).append(k)
        names = sorted(by_group)
        rng = random.Random("feature-model")
        draws = {m: [] for m in MODELS if m != "ridge"}
        for _ in range(resamples):
            idx = [k for n in (names[rng.randrange(len(names))] for _ in names) for k in by_group[n]]
            lab = [ys[k] for k in idx]
            base = rank_auc([oof["ridge"][valid[k]] for k in idx], lab)
            for m in draws:
                a = rank_auc([oof[m][valid[k]] for k in idx], lab)
                if a is not None and base is not None:
                    draws[m].append(a - base)
        for m in MODELS:
            preds = [oof[m][i] for i in range(len(rows))]
            cal = cross_fitted_calibration(rows, preds)
            pairs = [(preds[i], cal[i], rows[i]["y"]) for i in valid if cal[i] is not None]
            raw_ece = ct.ece([p for p, _, _ in pairs], [y for _, _, y in pairs]) if pairs else None
            cal_ece = ct.ece([c for _, c, _ in pairs], [y for _, _, y in pairs]) if pairs else None
            row = {"model": m, "units": len(valid), "groups": len(names), "oof_auc": auc[m], "oof_ece_raw": raw_ece, "oof_ece_calibrated": cal_ece}
            if m == "ridge":
                row.update(status="baseline", reason="the model the others must beat")
            else:
                d = draws[m]
                low, high = ct.percentile(d, 0.025), ct.percentile(d, 0.975)
                diff = auc[m] - auc["ridge"] if auc[m] is not None and auc["ridge"] is not None else None
                row.update(auc_diff_vs_ridge=diff, diff_low=low, diff_high=high)
                if low is not None and low > 0:
                    row.update(status="adopted", reason="out-of-fold AUC beats the ridge baseline and the interval of the difference excludes zero")
                else:
                    row.update(status="not_adopted", reason="the interval of the AUC difference against the ridge baseline includes zero or is negative; the ridge stays")
            out_models.append(row)
        for i, r in enumerate(rows):
            unit_rows.append({"unit": r["unit"], "group": r["group"], "outcome": r["y"], **{m: oof[m][i] for m in MODELS}})
    write_tsv(out_prefix + ".feature_model_comparison.tsv", MODEL_FIELDS, _fmt(out_models, MODEL_FIELDS))
    write_tsv(out_prefix + ".feature_model_units.tsv", UNIT_FIELDS, _fmt(unit_rows, UNIT_FIELDS))
    ct.write_model_card(
        out_prefix + ".feature_model.card.json", "feature_model_comparison", VERSION,
        params={"models": list(MODELS), "cv": "leave one group out", "boost_rounds": int(gates["feature_boost_rounds"]), "learning_rate": LEARNING_RATE, "ridge_iterations": RIDGE_ITERATIONS, "thresholds_per_feature": N_THRESHOLDS,
                "adopt_rule": "the 95% interval of the out-of-fold AUC difference against the ridge baseline excludes zero", "calibration": "Platt, cross-fitted over groups",
                "not_built": "order-k Markov composition feature"},
        seeds=["feature-model"], work={"units": len(rows), "groups": len(groups), "resamples": resamples, "rows_set_aside": report},
        strata={"groups": len(groups)}, gates={k: gates[k] for k in ("min_clusters", "feature_boost_rounds", "feature_adopt_resamples")},
        inputs={"table": table}, contract_version=VERSION, status=state, notes="Advisory. Describes this table; reads no scorer.")
    return {"models": out_models, "units": unit_rows, "status": state}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--table", required=True)
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    result = run(args.table, args.out_prefix)
    print(f"[feature_model_comparison] {len(result['units'])} unit(s): {result['status']} -> {args.out_prefix}.feature_model_comparison.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(ct.run_main(main, "feature_model_comparison"))
