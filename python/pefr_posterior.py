#!/usr/bin/env python3
"""
pefr_posterior.py -- the joint posterior of PEFR stage 2: five explanations of a prediction scored against each other, with weights that can be learned (docs/PEFR.md).

The audit (pefr_audit.py) says, family by family, what the evidence supports, contradicts or leaves open. This puts the families in one model. A prediction is one of five hypotheses H
(config/pefr_hypotheses.tsv): plasmid_single, chromosomal_segment, chimeric_join, repeat_collapsed_or_duplicated, unsupported_sequence. Each measured evidence family g (a claim and its
family) gives a signal s_g (contradicts, neutral, supports) and

  log P(H | D) = C + log pi_H + sum over measured g of  w_g * d_g * log P(s_g | H)

  pi_H, P(s | H)  the table's expert starting values, or values re-estimated from labelled data (Dirichlet smoothing toward the expert values, PRIOR_STRENGTH pseudo-observations)
  d_g             1 / sqrt(n_same_reads), n_same_reads = how many measured families come from the same reads (one family's worth of independence, shared among them), 1 for the rest
  w_g             1 unless learned: minimised on labelled data by gradient descent on log loss + RIDGE * sum (w_g - 1)^2, w_g kept between 0 and 3
  C               the constant that makes the five probabilities sum to 1

A family that was not measured adds nothing (it is never a neutral signal). The result is five probabilities, the entropy, the margin between the best two, and `resolved` only when the
best hypothesis has at least RESOLVED_P and leads by at least RESOLVED_MARGIN; otherwise the prediction is `unresolved` and the leading alternatives are named. That is the abstention.

Temperature step: after the model is fitted, one number T rescales the probabilities (p ** (1/T), renormalised); T is found on predictions the model made for clusters it was not fitted on (inner cross-fitting), so the held-out figures stay honest. Calibration (`calibrate`): predictions with a known hypothesis are split by independence cluster into folds; the weights and emissions are fitted on the other folds and the held-out
predictions scored (multiclass Brier score, log loss, accuracy, top-class expected calibration error over 10 bins, the calibration slope of p(plasmid_single), selective accuracy at 80 %
coverage and the risk-coverage area) against two baselines: the prior alone and the strongest single family. The fused model PASSES only if it beats the strongest single family on held-out
log loss and its calibration error is at most MAX_ECE; with fewer than MIN_CLUSTERS clusters the status is too_few_clusters and nothing is claimed. Fitted weights are written beside the
run (pefr_weights.tsv), never into config/. Until the gate passes on a hidden-reference cohort, every probability is labelled `uncalibrated`.
"""
import argparse
import hashlib
import json
import math
import os
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pefr_guard import guarded  # noqa: E402
import pefr_audit  # noqa: E402
from plasbench_common import number, read_tsv_rows  # noqa: E402

HYPOTHESES_FILE = Path(__file__).resolve().parent.parent / "config" / "pefr_hypotheses.tsv"
HYPOTHESES = ("plasmid_single", "chromosomal_segment", "chimeric_join", "repeat_collapsed_or_duplicated", "unsupported_sequence")
SIGNALS = (-1, 0, 1)
PRIOR_STRENGTH = 10.0
RIDGE = 0.10
LEARN_RATE = 0.10
ITERATIONS = 300
W_MAX = 3.0
RESOLVED_P = 0.80
RESOLVED_MARGIN = 0.40
MIN_CLUSTERS = 10
MAX_ECE = 0.10
MIN_LABELS_PER_CLASS = 5       # a hypothesis with fewer labels than this cannot be told from chance
MIN_CLASSES = 2                # a gate that passes on one class has learned nothing: everything is that class
FOLDS = 5
EPS = 1e-9
TEMPERATURES = [round(0.30 + 0.05 * i, 2) for i in range(0, 55)]      # 0.30 to 3.00
INNER_FOLDS = 4
TEMPERATURE_KEY = ("temperature", "-")

POSTERIOR_FIELDS = ["sample", "tool", "hypothesis", "probability", "calibration"]
SUMMARY_FIELDS = ["sample", "tool", "top_hypothesis", "top_probability", "second_hypothesis", "margin", "entropy", "p_plasmid_single", "log10_bayes_factor_plasmid", "resolved", "families_used", "calibration"]
DECOY_FIELDS = ["threshold", "targets", "decoys", "targets_passing", "decoys_passing", "false_positive_rate", "observed_fdr", "note"]
DECOY_THRESHOLDS = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95)
CALIBRATION_FIELDS = ["scope", "metric", "value", "n", "note"]
WEIGHT_FIELDS = ["claim", "family", "weight", "gate"]


class ModelError(Exception):
    pass


def load_model(path=HYPOTHESES_FILE):
    """{"prior": {H: p}, "emission": {(claim, family): {H: {signal: p}}}} from the hypotheses table, every row checked."""
    prior, emission, seen = {}, {}, set()
    for row in read_tsv_rows(path):
        h, claim, family = row.get("hypothesis"), row.get("claim"), row.get("family")
        if h not in HYPOTHESES:
            raise ModelError(f"{path}: unknown hypothesis {h!r}")
        if (h, claim, family) in seen:
            raise ModelError(f"{path}: {h}/{claim}/{family} is given twice (the second would silently replace the first)")
        seen.add((h, claim, family))
        values = [number(row.get(k)) for k in ("contradicts", "neutral", "supports")]
        if any(v is None or v < 0 for v in values) or abs(sum(values) - 1) > 1e-6:
            raise ModelError(f"{path}: the probabilities of {h}/{claim}/{family} are not a distribution")
        if claim == "prior":
            prior[h] = values[2]
        else:
            emission.setdefault((claim, family), {})[h] = dict(zip(SIGNALS, values))
    if set(prior) != set(HYPOTHESES) or abs(sum(prior.values()) - 1) > 1e-6:
        raise ModelError(f"{path}: the priors must cover the five hypotheses and sum to 1")
    for key, by_h in emission.items():
        if set(by_h) != set(HYPOTHESES):
            raise ModelError(f"{path}: {key} is missing a hypothesis")
    return {"prior": prior, "emission": emission}


def signals_of(families):
    """{(claim, family): signal} and {(claim, family): origin} from pefr_audit.evaluate()'s families."""
    return ({k: e["signal"] for k, e in families.items()}, {k: (e["origin"], e["role"]) for k, e in families.items()})


def discounts(origins):
    """d_g: families from the same reads share one family's weight."""
    same = [k for k, (origin, _) in origins.items() if origin == "same_reads"]
    n = max(1, len(same))
    return {k: (1 / math.sqrt(n) if k in same else 1.0) for k in origins}


def posterior(model, signals, origins, weights=None):
    """{H: probability} for one prediction. Families the model has no row for are ignored and counted by the caller."""
    d = discounts(origins)
    logp = {}
    for h in HYPOTHESES:
        total = math.log(max(model["prior"][h], EPS))
        for key, s in signals.items():
            table = model["emission"].get(key)
            if table is None:
                continue
            w = (weights or {}).get(key, 1.0)
            total += w * d.get(key, 1.0) * math.log(max(table[h][s], EPS))
        logp[h] = total
    peak = max(logp.values())
    norm = sum(math.exp(v - peak) for v in logp.values())
    return {h: math.exp(logp[h] - peak) / norm for h in HYPOTHESES}


def entropy(p):
    return -sum(v * math.log(v) for v in p.values() if v > 0) / math.log(len(p))


def temper(p, t):
    """Temperature scaling: probabilities p_i ** (1 / t), renormalised. t < 1 sharpens (the model was under-confident), t > 1 flattens (over-confident); t = 1 changes nothing."""
    if not (t == t and 0 < t < float("inf")):
        raise ModelError(f"a temperature must be a positive finite number, not {t!r}")
    if abs(t - 1) < 1e-12:
        return dict(p)
    logs = {h: math.log(max(v, EPS)) / t for h, v in p.items()}
    peak = max(logs.values())
    norm = sum(math.exp(v - peak) for v in logs.values())
    return {h: math.exp(v - peak) / norm for h, v in logs.items()}


def fit_temperature(preds, labels):
    """The temperature in TEMPERATURES that minimises log loss on (preds, labels): a single number fitted after the model, the standard one-parameter recalibration."""
    return min(TEMPERATURES, key=lambda t: log_loss([temper(p, t) for p in preds], labels))


def summary(p):
    ranked = sorted(p.items(), key=lambda kv: -kv[1])
    (top, tp), (second, sp) = ranked[0], ranked[1]
    margin = tp - sp
    resolved = "resolved" if tp >= RESOLVED_P and margin >= RESOLVED_MARGIN else f"unresolved: {top} or {second}"
    return {"top": top, "top_p": tp, "second": second, "margin": margin, "entropy": entropy(p), "resolved": resolved}


# ---- learning --------------------------------------------------------------------------------------------------------------------------------------------

def reestimate(model, data):
    """A model whose priors and emissions are the expert values smoothed with the labelled data (PRIOR_STRENGTH pseudo-observations)."""
    counts = {h: 0 for h in HYPOTHESES}
    emit = {key: {h: {s: 0 for s in SIGNALS} for h in HYPOTHESES} for key in model["emission"]}
    for item in data:
        counts[item["label"]] += 1
        for key, s in item["signals"].items():
            if key in emit:
                emit[key][item["label"]][s] += 1
    n = sum(counts.values())
    prior = {h: (counts[h] + PRIOR_STRENGTH * model["prior"][h]) / (n + PRIOR_STRENGTH) for h in HYPOTHESES}
    emission = {}
    for key, by_h in model["emission"].items():
        emission[key] = {}
        for h in HYPOTHESES:
            total = sum(emit[key][h].values())
            emission[key][h] = {s: (emit[key][h][s] + PRIOR_STRENGTH * by_h[h][s]) / (total + PRIOR_STRENGTH) for s in SIGNALS}
    return {"prior": prior, "emission": emission}


def fit_weights(model, data, iterations=ITERATIONS, rate=LEARN_RATE, ridge=RIDGE):
    """{(claim, family): w} minimising mean log loss + ridge * sum (w - 1)^2 by gradient descent; w in [0, W_MAX]. Keys never measured keep w = 1."""
    keys = sorted({k for item in data for k in item["signals"] if k in model["emission"]})
    w = {k: 1.0 for k in keys}
    if not data or not keys:
        return w
    for _ in range(iterations):
        grad = {k: 2 * ridge * (w[k] - 1) for k in keys}
        for item in data:
            d = discounts(item["origins"])
            p = posterior(model, item["signals"], item["origins"], w)
            for k in keys:
                if k not in item["signals"]:
                    continue
                s = item["signals"][k]
                ll = {h: d[k] * math.log(max(model["emission"][k][h][s], EPS)) for h in HYPOTHESES}
                grad[k] += (-ll[item["label"]] + sum(p[h] * ll[h] for h in HYPOTHESES)) / len(data)
        for k in keys:
            w[k] = min(W_MAX, max(0.0, w[k] - rate * grad[k]))
    return w


# ---- calibration -----------------------------------------------------------------------------------------------------------------------------------------

def log_loss(preds, labels):
    return -sum(math.log(max(p[y], EPS)) for p, y in zip(preds, labels)) / len(labels)


def brier(preds, labels):
    return sum(sum((p[h] - (1.0 if h == y else 0.0)) ** 2 for h in HYPOTHESES) for p, y in zip(preds, labels)) / len(labels)


def ece(confidence, correct, bins=10):
    total, err = len(confidence), 0.0
    for b in range(bins):
        idx = [i for i, c in enumerate(confidence) if (c >= b / bins and (c < (b + 1) / bins or b == bins - 1))]
        if idx:
            err += len(idx) / total * abs(sum(correct[i] for i in idx) / len(idx) - sum(confidence[i] for i in idx) / len(idx))
    return err


def risk_coverage(confidence, correct):
    """(accuracy at 80 % coverage, area under the risk-coverage curve) with predictions kept in order of confidence."""
    order = sorted(range(len(confidence)), key=lambda i: -confidence[i])
    risks, wrong = [], 0
    for n, i in enumerate(order, 1):
        wrong += 1 - correct[i]
        risks.append(wrong / n)
    keep = max(1, int(math.ceil(0.8 * len(order))))
    return 1 - risks[keep - 1], sum(risks) / len(risks)


def slope_of(p_plasmid, is_plasmid):
    """Slope of the logistic regression of the outcome on logit(p): 1 is calibrated, under 1 over-confident. None when one class is missing."""
    if len(set(is_plasmid)) < 2:
        return None
    xs = [math.log(max(p, EPS) / max(1 - p, EPS)) for p in p_plasmid]
    a, b = 0.0, 1.0
    for _ in range(400):
        ga = gb = 0.0
        for x, y in zip(xs, is_plasmid):
            q = 1 / (1 + math.exp(-max(-30, min(30, a + b * x))))
            ga += q - y
            gb += (q - y) * x
        a -= 0.5 * ga / len(xs)
        b -= 0.5 * gb / len(xs)
    return b


def folds_by_cluster(data, k):
    clusters = sorted({item["cluster"] for item in data})
    assign = {c: i % k for i, c in enumerate(sorted(clusters, key=lambda c: hashlib.sha256(c.encode()).hexdigest()))}
    return [[item for item in data if assign[item["cluster"]] == f] for f in range(k)]


def inner_temperature(model, train):
    """The temperature for a model fitted on `train`, found on predictions that model made for clusters it was NOT fitted on (inner cross-fitting by cluster), so the temperature is not tuned on data the weights saw."""
    clusters = {i["cluster"] for i in train}
    k = min(INNER_FOLDS, len(clusters))
    if k < 2:
        return 1.0
    preds, labels = [], []
    folds = folds_by_cluster(train, k)
    for f, held in enumerate(folds):
        rest = [i for g, fold in enumerate(folds) if g != f for i in fold]
        if not held or not rest:
            continue
        learned = reestimate(model, rest)
        weights = fit_weights(learned, rest, iterations=120)
        for item in held:
            preds.append(posterior(learned, item["signals"], item["origins"], weights))
            labels.append(item["label"])
    return fit_temperature(preds, labels) if preds else 1.0


def calibrate(model, data):
    """(rows of CALIBRATION_FIELDS, weights, status). data: [{"signals", "origins", "label", "cluster"}]."""
    rows = []
    clusters = {item["cluster"] for item in data}
    if len(clusters) < MIN_CLUSTERS:
        rows.append({"scope": "run", "metric": "status", "value": "too_few_clusters", "n": len(data), "note": f"{len(clusters)} independence cluster(s); at least {MIN_CLUSTERS} are needed, so nothing is claimed"})
        return rows, fit_weights(reestimate(model, data), data) if data else {}, "too_few_clusters"
    counts = {h: sum(1 for i in data if i["label"] == h) for h in HYPOTHESES}
    thin = [h for h, n in counts.items() if n < 5]
    k = min(FOLDS, len(clusters))
    preds, raw_preds, temperatures, labels, base_prior, single = [], [], [], [], [], {}
    for f, held in enumerate(folds_by_cluster(data, k)):
        train = [i for g, fold in enumerate(folds_by_cluster(data, k)) if g != f for i in fold]
        if not held or not train:
            continue
        learned = reestimate(model, train)
        weights = fit_weights(learned, train)
        temperature = inner_temperature(model, train)
        for item in held:
            raw_p = posterior(learned, item["signals"], item["origins"], weights)
            raw_preds.append(raw_p)
            temperatures.append(temperature)
            preds.append(temper(raw_p, temperature))
            base_prior.append({h: learned["prior"][h] for h in HYPOTHESES})
            labels.append(item["label"])
            for key in learned["emission"]:
                only = {key: item["signals"][key]} if key in item["signals"] else {}
                single.setdefault(key, []).append(posterior(learned, only, {key: item["origins"][key]} if only else {}))
    n = len(labels)
    conf = [max(p.values()) for p in preds]
    correct = [1 if max(p, key=p.get) == y else 0 for p, y in zip(preds, labels)]
    best_single = min(((log_loss(v, labels), key) for key, v in single.items() if len(v) == n), default=None)
    fused, prior_only = log_loss(preds, labels), log_loss(base_prior, labels)
    cov80, auc = risk_coverage(conf, correct)
    slope = slope_of([p["plasmid_single"] for p in preds], [1 if y == "plasmid_single" else 0 for y in labels])
    error = ece(conf, correct)
    rich = [h for h in HYPOTHESES if counts[h] >= MIN_LABELS_PER_CLASS]
    passed = best_single is not None and fused < best_single[0] and error <= MAX_ECE and len(rich) >= MIN_CLASSES
    conf_raw = [max(p.values()) for p in raw_preds]
    correct_raw = [1 if max(p, key=p.get) == y else 0 for p, y in zip(raw_preds, labels)]
    for metric, value, note in (("temperature_median", statistics.median(temperatures), "fitted on inner cross-fitted predictions; under 1 sharpens, over 1 flattens"),
                                ("ece_top_class_before_temperature", ece(conf_raw, correct_raw), "the same model without the temperature step"),
                                ("log_loss_before_temperature", log_loss(raw_preds, labels), "the same model without the temperature step"),
                                ("brier", brier(preds, labels), "multiclass, lower is better"), ("log_loss", fused, "held-out, after the temperature step"), ("accuracy", sum(correct) / n, "top hypothesis"),
                                ("ece_top_class", error, f"10 bins; the gate needs at most {MAX_ECE}"), ("calibration_slope_plasmid_single", slope, "1 is calibrated; under 1 over-confident"),
                                ("accuracy_at_80_coverage", cov80, "the 80 % most confident predictions"), ("risk_coverage_area", auc, "lower is better"),
                                ("baseline_log_loss_prior_only", prior_only, "no evidence"),
                                ("baseline_log_loss_strongest_single_family", best_single[0] if best_single else None, "/".join(best_single[1]) if best_single else "no single family measured for every prediction")):
        rows.append({"scope": "heldout", "metric": metric, "value": "" if value is None else f"{value:.4f}", "n": n, "note": note})
    rows.append({"scope": "heldout", "metric": "gate", "value": "passed" if passed else "not_passed", "n": n,
                 "note": "fused log loss below the strongest single family, calibration error within the limit and at least %d hypotheses with %d labels" % (MIN_CLASSES, MIN_LABELS_PER_CLASS)
                 + (f"; hypotheses with under {MIN_LABELS_PER_CLASS} labels: {', '.join(thin)}" if thin else "") + ("" if len(rich) >= MIN_CLASSES else "; too few classes to have learned anything")})
    learned = reestimate(model, data)
    final = fit_weights(learned, data)
    final[TEMPERATURE_KEY] = inner_temperature(model, data)
    return rows, final, "passed" if passed else "not_passed"


def auroc(p_list, y_list):
    """Area under the ROC curve of p against a yes/no outcome (the chance that a random success has a higher p than a random failure; ties count half). None when one class is missing."""
    pos = [p for p, y in zip(p_list, y_list) if y]
    neg = [p for p, y in zip(p_list, y_list) if not y]
    if not pos or not neg:
        return None
    return sum((1.0 if a > b else 0.5 if a == b else 0.0) for a in pos for b in neg) / (len(pos) * len(neg))


def calibrate_real(units, score_rows, sheet, min_precision, model, rules):
    """Rows of CALIBRATION_FIELDS: p(plasmid_single) of real predictions against whether the scored precision was at least min_precision. The hypothesis of a real prediction is not known, so only this
    binary outcome is tested. too_few_clusters when the scored isolates fall in fewer than MIN_CLUSTERS independence clusters, or no_scored_predictions when none has both evidence and a score."""
    cluster = {r.get("sample_id"): (r.get("bioproject") or r.get("source_study") or "").strip() for r in sheet}
    outcome = {}
    for r in score_rows:
        precision = number(r.get("precision"))
        if precision is not None and 0 <= precision <= 1:
            outcome[(r.get("sample"), r.get("tool"))] = 1 if precision >= min_precision else 0
    ps, ys, groups = [], [], set()
    for key, u in sorted(units.items()):
        if key not in outcome:
            continue
        known = {k: v for k, v in u["signals"].items() if k in model["emission"]}
        if not known:
            continue
        ps.append(posterior(model, known, {k: u["origins"][k] for k in known})["plasmid_single"])
        ys.append(outcome[key])
        groups.add(cluster.get(key[0]) or key[0])
    if not ps:
        return [{"scope": "real", "metric": "status", "value": "no_scored_predictions", "n": 0, "note": "no prediction has both reference-free evidence and a score"}]
    rows = []
    if len(groups) < MIN_CLUSTERS:
        rows.append({"scope": "real", "metric": "status", "value": "too_few_clusters", "n": len(ps),
                     "note": f"{len(groups)} independence cluster(s) among the scored isolates; at least {MIN_CLUSTERS} are needed, so the figures below are descriptive only"})
    else:
        rows.append({"scope": "real", "metric": "status", "value": "evaluated", "n": len(ps), "note": f"{len(groups)} independence clusters; probabilities are still uncalibrated until a gate passes"})
    for metric, value in binary_calibration(ps, ys) + [("auroc", auroc(ps, ys))]:
        rows.append({"scope": "real", "metric": metric, "value": "" if value is None else f"{value:.4f}", "n": len(ps), "note": f"outcome: precision >= {min_precision}"})
    return rows


def binary_calibration(p_list, y_list):
    """Calibration of p(plasmid_single) against a yes/no outcome (the hypothesis labels of real cohorts are not known): [(metric, value)]."""
    n = len(p_list)
    if n == 0:
        return []
    err = ece(p_list, y_list)
    out = [("brier_binary", sum((p - y) ** 2 for p, y in zip(p_list, y_list)) / n), ("ece_binary", err), ("positive_share", sum(y_list) / n)]
    s = slope_of(p_list, y_list)
    if s is not None:
        out.append(("calibration_slope", s))
    return out


# ---- reading and writing ----------------------------------------------------------------------------------------------------------------------------------

def collect(evidence_rows, consensus_rows, rules):
    """{(sample, tool): {"signals", "origins", "used"}} from the evidence rows through pefr_audit's own evaluation."""
    index, cargo = pefr_audit.index_evidence(evidence_rows), pefr_audit.cargo_rows(consensus_rows)
    out = {}
    for (sample, tool), evidence in sorted(index.items()):
        if not tool:
            continue
        families, _ = pefr_audit.evaluate(rules, evidence, cargo.get((sample, tool)))
        signals, origins = signals_of(families)
        out[(sample, tool)] = {"signals": signals, "origins": origins}
    return out


def log10_bayes_factor(p, prior):
    """log10 of the posterior odds of plasmid_single over its prior odds: how many tenfold steps the evidence moved plasmid against everything else. Positive favours it."""
    p, prior = min(max(p, EPS), 1 - EPS), min(max(prior, EPS), 1 - EPS)
    return math.log10((p / (1 - p)) / (prior / (1 - prior)))


def decoy_fdr(summary_rows, labels):
    """Target-decoy reading of the posterior (rows for DECOY_FIELDS). Targets are predictions labelled plasmid_single, decoys those labelled with any other explanation (a chromosome
    segment, a chimeric join, a collapsed or doubled repeat, unsupported sequence). At each threshold t on p(plasmid_single): false_positive_rate = decoys at or over t / decoys, and
    observed_fdr = decoys at or over t / everything at or over t. Decoys are known to be wrong, so this is an observed rate on the labelled set, not an estimate for real isolates."""
    scored = []
    for r in summary_rows:
        label = labels.get((r.get("sample"), r.get("tool")))
        p = number(r.get("p_plasmid_single"))
        if label and p is not None and 0 <= p <= 1:
            scored.append((p, label == "plasmid_single"))
    unmatched = len(labels) - len(scored)
    targets = sum(1 for _, t in scored if t)
    decoys = len(scored) - targets
    rows = []
    for t in DECOY_THRESHOLDS:
        tp = sum(1 for p, is_t in scored if is_t and p >= t)
        dp = sum(1 for p, is_t in scored if not is_t and p >= t)
        rows.append({"threshold": t, "targets": targets, "decoys": decoys, "targets_passing": tp, "decoys_passing": dp,
                     "false_positive_rate": f"{dp / decoys:.4f}" if decoys else "", "observed_fdr": f"{dp / (tp + dp):.4f}" if tp + dp else "",
                     "note": ("" if targets and decoys else "needs labelled targets and decoys") + (f"; {unmatched} label(s) match no scored prediction" if unmatched else "")})
    return rows


def run(units, model, weights=None, calibration="uncalibrated"):
    """(posterior rows, summary rows)."""
    post, summ = [], []
    for (sample, tool), u in sorted(units.items()):
        known = {k: v for k, v in u["signals"].items() if k in model["emission"]}
        if not known:
            summ.append({"sample": sample, "tool": tool, "top_hypothesis": "", "top_probability": "", "second_hypothesis": "", "margin": "", "entropy": "", "p_plasmid_single": "", "log10_bayes_factor_plasmid": "",
                         "resolved": "not_assessed: no evidence family measured", "families_used": 0, "calibration": calibration})
            continue
        p = temper(posterior(model, known, {k: u["origins"][k] for k in known}, weights), (weights or {}).get(TEMPERATURE_KEY, 1.0))
        s = summary(p)
        post += [{"sample": sample, "tool": tool, "hypothesis": h, "probability": f"{p[h]:.4f}", "calibration": calibration} for h in HYPOTHESES]
        summ.append({"sample": sample, "tool": tool, "top_hypothesis": s["top"], "top_probability": f"{s['top_p']:.4f}", "second_hypothesis": s["second"], "margin": f"{s['margin']:.4f}",
                     "entropy": f"{s['entropy']:.4f}", "p_plasmid_single": f"{p['plasmid_single']:.4f}", "log10_bayes_factor_plasmid": f"{log10_bayes_factor(p['plasmid_single'], model['prior']['plasmid_single']):.4f}", "resolved": s["resolved"], "families_used": len(known), "calibration": calibration})
    return post, summ


def p_plasmid_values(evidence_rows, rules=None, model=None):
    """{tool: p(plasmid_single)} for the rows of one isolate: a metric for hidden_reference_validation (a probability is a value to rank within an isolate, nothing more)."""
    rules = rules if rules is not None else pefr_audit.load_rules()
    model = model if model is not None else load_model()
    out = {}
    for (sample, tool), u in collect(evidence_rows, [], rules).items():
        known = {k: v for k, v in u["signals"].items() if k in model["emission"]}
        if known:
            out[tool] = posterior(model, known, {k: u["origins"][k] for k in known})["plasmid_single"]
    return out


def read_labels(path, evidence_rows=None):
    """[{sample, tool, hypothesis}] -> {(sample, tool): hypothesis}. Every hypothesis must be one of the five, the three columns must exist, and a prediction may not be labelled two ways
    (the last label would otherwise win without a word)."""
    labels = {}
    for number_, r in enumerate(read_tsv_rows(path), 2):
        missing = [c for c in ("sample", "tool", "hypothesis") if not (r.get(c) or "").strip()]
        if missing:
            raise ModelError(f"{path}: row {number_} has no {', '.join(missing)}")
        key, hypothesis = (r["sample"].strip(), r["tool"].strip()), r["hypothesis"].strip()
        if hypothesis not in HYPOTHESES:
            raise ModelError(f"{path}: {key[0]}/{key[1]}: unknown hypothesis {hypothesis!r}")
        if labels.get(key, hypothesis) != hypothesis:
            raise ModelError(f"{path}: {key[0]}/{key[1]} is labelled both {labels[key]} and {hypothesis}")
        labels[key] = hypothesis
    if not labels:
        raise ModelError(f"{path}: no labels")
    return labels


def read_weights(path):
    """({(claim, family): weight}, gate) from a weights table written by calibrate. A weight must be finite and between 0 and W_MAX, the temperature positive and at most the largest tried:
    a negative or infinite weight would turn evidence upside down or poison every probability. gate is the calibration gate the file was written under ('' for a file from before it was recorded)."""
    out, gates = {}, set()
    for number_, r in enumerate(read_tsv_rows(path), 2):
        claim, family, w = (r.get("claim") or "").strip(), (r.get("family") or "").strip(), number(r.get("weight"))
        if not claim or not family or w is None or w != w or w in (float("inf"), float("-inf")):
            raise ModelError(f"{path}: row {number_} has no claim, family or finite weight")
        key = (claim, family)
        limits = (min(TEMPERATURES), max(TEMPERATURES)) if key == TEMPERATURE_KEY else (0.0, W_MAX)
        if not limits[0] <= w <= limits[1]:
            raise ModelError(f"{path}: the weight of {claim}/{family} is {w}, outside {limits[0]} to {limits[1]}")
        out[key] = w
        gates.add((r.get("gate") or "").strip())
    if not out:
        raise ModelError(f"{path}: no weights")
    return out, (gates.pop() if len(gates) == 1 else "mixed")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def write_tsv(path, fields, rows):
    from evidence_coverage import write_tsv as write
    write(path, fields, rows)


@guarded
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("score", "calibrate", "calibrate-real", "decoy-fdr"), help="score: the posterior of every prediction; calibrate: held-out calibration on labelled predictions; calibrate-real: p(plasmid_single) against the scored outcome of real isolates")
    parser.add_argument("--results-dir", default="results")
    parser.add_argument("--in-prefix")
    parser.add_argument("--out-prefix")
    parser.add_argument("--evidence", help="default: <prefix>.reference_free_evidence.tsv")
    parser.add_argument("--extra-evidence", help="one more evidence table (default: the pefr_extra, pefr_orthogonal and pefr_encoder evidence tables of the prefix, when they exist)")
    parser.add_argument("--consensus", help="default: <prefix>.reference_free_consensus.tsv (optional)")
    parser.add_argument("--rules", default=str(pefr_audit.RULES_FILE))
    parser.add_argument("--hypotheses", default=str(HYPOTHESES_FILE))
    parser.add_argument("--labels", help="calibrate: a TSV of sample, tool, hypothesis for predictions whose explanation is known")
    parser.add_argument("--clusters", help="calibrate: a TSV of sample, cluster (default: each sample its own cluster)")
    parser.add_argument("--scores", help="calibrate-real: scores.tsv of the run (a prediction counts as a plasmid_single success when its base precision is at least --min-precision)")
    parser.add_argument("--sample-sheet", help="calibrate-real: for the independence clusters (bioproject, else source_study)")
    parser.add_argument("--min-precision", type=float, default=0.90)
    parser.add_argument("--weights", help="score: weights written by calibrate (pefr_weights.tsv); default 1 for every family")
    args = parser.parse_args(argv)
    if not 0 < args.min_precision <= 1:
        print(f"pefr_posterior: --min-precision must be above 0 and at most 1, not {args.min_precision}", file=sys.stderr)
        return 2
    prefix = args.in_prefix or str(Path(args.results_dir) / "benchmark")
    out_prefix = args.out_prefix or prefix
    evidence_path = args.evidence or prefix + ".reference_free_evidence.tsv"
    extra_paths = [args.extra_evidence] if args.extra_evidence else [prefix + suffix for suffix in pefr_audit.EXTRA_SUFFIXES]
    consensus_path = args.consensus or prefix + ".reference_free_consensus.tsv"
    try:
        rules, model = pefr_audit.load_rules(args.rules), load_model(args.hypotheses)
    except (pefr_audit.RuleError, ModelError, OSError, KeyError) as error:
        print(f"pefr_posterior: the rules or the hypotheses cannot be read: {error}", file=sys.stderr)
        return 2
    if not Path(evidence_path).is_file():
        print(f"pefr_posterior: {evidence_path} does not exist; run stage 6 first", file=sys.stderr)
        return 2
    load = lambda p: read_tsv_rows(p, missing=list, empty_is_missing=True)
    units = collect(load(evidence_path) + [row for p in extra_paths for row in load(p)], load(consensus_path), rules)
    Path(out_prefix).parent.mkdir(parents=True, exist_ok=True)
    weights, status = None, "uncalibrated"
    if args.command == "calibrate-real":
        if not args.scores:
            print("pefr_posterior: calibrate-real needs --scores", file=sys.stderr)
            return 2
        rows = calibrate_real(units, load(args.scores), load(args.sample_sheet) if args.sample_sheet else [], args.min_precision, load_model(args.hypotheses), pefr_audit.load_rules(args.rules))
        write_tsv(out_prefix + ".pefr_calibration_real.tsv", CALIBRATION_FIELDS, rows)
        print(f"pefr_posterior: real-isolate calibration {rows[0]['value'] if rows[0]['metric'] == 'status' else 'written'} -> {out_prefix}.pefr_calibration_real.tsv", file=sys.stderr)
        return 0
    if args.command == "calibrate":
        if not args.labels:
            print("pefr_posterior: calibrate needs --labels (sample, tool, hypothesis)", file=sys.stderr)
            return 2
        try:
            labels = read_labels(args.labels)
        except ModelError as error:
            print(f"pefr_posterior: {error}", file=sys.stderr)
            return 2
        clusters = {r.get("sample"): r.get("cluster") for r in load(args.clusters)} if args.clusters else {}
        dropped = sorted(k for k in labels if k not in units)
        if dropped:
            print(f"pefr_posterior: {len(dropped)} label(s) match no prediction with evidence and are left out: " + ", ".join("/".join(k) for k in dropped[:5]) + (" ..." if len(dropped) > 5 else ""), file=sys.stderr)
        data = [{"signals": units[k]["signals"], "origins": units[k]["origins"], "label": labels[k], "cluster": clusters.get(k[0]) or k[0]} for k in sorted(labels) if k in units]
        if not data:
            print("pefr_posterior: none of the labelled predictions has evidence", file=sys.stderr)
            return 2
        rows, weights, status = calibrate(model, data)
        write_tsv(out_prefix + ".pefr_calibration.tsv", CALIBRATION_FIELDS, rows)
        write_tsv(out_prefix + ".pefr_weights.tsv", WEIGHT_FIELDS, [{"claim": c, "family": f, "weight": f"{w:.4f}", "gate": status} for (c, f), w in sorted(weights.items())])
        print(f"pefr_posterior: calibration {status} on {len(data)} labelled prediction(s) -> {out_prefix}.pefr_calibration.tsv, {out_prefix}.pefr_weights.tsv", file=sys.stderr)
        weights = None                                       # the scoring below stays on the expert values unless the user passes the fitted file
        status = "uncalibrated"
    elif args.weights:
        try:
            weights, weights_gate = read_weights(args.weights)
        except ModelError as error:
            print(f"pefr_posterior: {error}", file=sys.stderr)
            return 2
        if weights_gate != "passed":
            print(f"pefr_posterior: the weights in {args.weights} were fitted under a calibration gate that is '{weights_gate or 'not recorded'}', not 'passed'; the probabilities stay uncalibrated", file=sys.stderr)
    post, summ = run(units, model, weights, status)
    if args.command == "decoy-fdr":
        if not args.labels:
            print("pefr_posterior: decoy-fdr needs --labels (sample, tool, hypothesis)", file=sys.stderr)
            return 2
        try:
            labels = read_labels(args.labels)
        except ModelError as error:
            print(f"pefr_posterior: {error}", file=sys.stderr)
            return 2
        rows = decoy_fdr(summ, labels)
        write_tsv(out_prefix + ".pefr_decoy_fdr.tsv", DECOY_FIELDS, rows)
        print(f"pefr_posterior: target-decoy table -> {out_prefix}.pefr_decoy_fdr.tsv", file=sys.stderr)
        return 0
    write_tsv(out_prefix + ".pefr_posterior.tsv", POSTERIOR_FIELDS, post)
    write_tsv(out_prefix + ".pefr_posterior_summary.tsv", SUMMARY_FIELDS, summ)
    record = {"generated_at": datetime.now(timezone.utc).isoformat(), "predictions": len(summ), "hypotheses_file": str(args.hypotheses), "hypotheses_sha256": sha256(args.hypotheses),
              "rules_sha256": sha256(args.rules), "weights": "learned (pefr_weights.tsv)" if weights else "1 for every family", "calibration": status,
              "meaning": "Five explanations of each prediction scored against each other from the audit's evidence families. Expert starting values, not fitted; not a score, not accuracy, "
                         "and read by no scorer, ranking or recommender."}
    Path(out_prefix + ".pefr_posterior.provenance.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    unresolved = sum(1 for r in summ if str(r["resolved"]).startswith("unresolved"))
    print(f"pefr_posterior: {len(summ)} prediction(s) scored, {unresolved} unresolved (descriptive; {status})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
