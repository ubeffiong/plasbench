#!/usr/bin/env python3
"""calibration_tools.py -- the shared, deterministic toolkit under PlasBench's model layers (descriptive; read by no scorer).

What the model layers (tier calibration, latent-class tool errors, conformal reliability) need in common, written once and without a third-party package:

  isotonic_fit / platt_fit / temperature_fit   map a raw score to an empirical probability; apply_calibrator applies any of them
  brier, reliability_bins, ece                 how well a probability matches what happened (Wilson intervals on the bins)
  ece_by_stratum, worst_stratum                the same per stratum, with a size gate, and the worst stratum (never only the mean)
  group_fold, assert_no_group_split, held_out  deterministic splits by cluster (sha256 of the label), so a cluster is never on both sides
  cluster_bootstrap                            an interval that resamples whole clusters
  load_gates, gate                             the numbers fixed in config/model_gates.tsv before any real result was looked at
  write_model_card                             one JSON card per analysis: algorithm, parameters, seeds, iterations, convergence, strata, gates, input hashes
  simulate, derive_isotonic_gate               a simulation of calibration error against the number of labelled points, which sets the size at which
                                               isotonic regression may replace Platt scaling

Determinism rules used here and by the model layers: no random numbers except from random.Random(<text>) (a text seed is hashed with SHA-512, so it does not depend on
PYTHONHASHSEED); sorted iteration; ties written down (isotonic pools tied scores first; a tie in a fit goes to the lower value); iteration caps counted and reported, never wall-clock
limits; fixed number formatting (`fmt`). Standard library only.

Status words shared by every model table: see STATUSES.

    python python/calibration_tools.py --out docs/calibration_gate_simulation.tsv        # rerun the simulation that sets the isotonic size gate
    python python/calibration_tools.py --check-gates                                      # does config/model_gates.tsv agree with the committed simulation?
"""
import argparse
import bisect
import csv
import hashlib
import json
import math
import os
import platform
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from plasbench_common import percentile, read_tsv_rows, wilson_interval  # noqa: E402
from hidden_reference_validation import held_out  # noqa: E402  (re-exported: the registered discovery / held-out split)

__all__ = ["held_out"]   # the re-export above; also tells the lint gate it is meant to be imported from here

#: The words every model table uses in its `status` column. A number is only ever shown beside `ok`, `in_domain` or `low_support_backoff`; every other word says why there is none.
STATUSES = (
    "ok",                          # computed, every gate passed
    "withheld",                    # a gate was not met (the row says which, in its reason)
    "too_few_clusters",            # fewer independent clusters than the gate needs
    "in_domain",                   # the stratum and the isolate sit inside the calibration set
    "low_support_backoff",         # the stratum was too small; a parent stratum that passes the gate was used
    "out_of_domain_uncalibrated",  # no stratum supports a claim; no coverage is stated
    "ambiguous",                   # the evidence conflicts (score near 0.5, a vote split, a replicon beside a chromosomal marker); counted, never dropped silently
    "infeasible",                  # no solution satisfies the constraints
    "underdetermined",             # several solutions fit equally well
    "work_limit_reached",          # a counted work limit stopped the search; only ranges are reported
)

EPS = 1e-6
DEFAULT_GATES = os.path.join(ROOT, "config", "model_gates.tsv")
SIMULATION_TABLE = os.path.join(ROOT, "docs", "calibration_gate_simulation.tsv")
SIMULATION_FIELDS = ("family", "n_train", "method", "seeds", "mean_ece", "se_ece")
METHODS = ("uncalibrated", "platt", "temperature", "isotonic")
FAMILIES = ("identity", "sigmoid", "step")


def fmt(value, digits=6):
    """A number as text, the same on every machine: `digits` significant digits, nothing for None."""
    if value is None:
        return ""
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return ""
    text = format(float(value), f".{digits}g")
    return "0" if text in ("-0", "0", "-0.0") else text


def clip(p):
    return min(1.0 - EPS, max(EPS, p))


def logit(p):
    p = clip(p)
    return math.log(p / (1.0 - p))


def sigmoid(z):
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def require_files(**paths):
    """Raise FileNotFoundError naming each input that is not a file. A missing input must stop a run: read as an empty table it would come out as 'withheld: too few clusters',
    and a typo in a path would look like a data-size problem. Empty values (an optional input not given) are skipped."""
    missing = [f"{name}: {path}" for name, path in paths.items() if path and not os.path.isfile(path)]
    if missing:
        raise FileNotFoundError("input file(s) not found - " + "; ".join(missing))


def run_main(main, tag):
    """Run a command-line main(); a missing input or a refused value prints one clear line on stderr and exits 2 instead of a traceback."""
    try:
        return main()
    except (FileNotFoundError, ValueError) as error:
        print(f"[{tag}] error: {error}", file=sys.stderr)
        return 2


def check_inputs(scores, labels, weights=None, probabilities=True, what="scores"):
    """Refuse bad input loudly instead of fitting through it: the lists must be the same length (zip would silently drop the tail), every number finite,
    probabilities and labels inside [0, 1], weights non-negative. Returns the weights as a list (all 1.0 when none were given)."""
    if len(scores) != len(labels):
        raise ValueError(f"{what} and labels differ in length ({len(scores)} against {len(labels)})")
    if weights is not None and len(weights) != len(scores):
        raise ValueError(f"weights and {what} differ in length ({len(weights)} against {len(scores)})")
    for x in scores:
        if not isinstance(x, (int, float)) or math.isnan(x) or math.isinf(x):
            raise ValueError(f"{what} must be finite numbers, got {x!r}")
        if probabilities and not 0.0 <= x <= 1.0:
            raise ValueError(f"{what} must lie in [0, 1], got {x!r}")
    for y in labels:
        if math.isnan(y) or not 0.0 <= y <= 1.0:
            raise ValueError(f"labels must lie in [0, 1], got {y!r}")
    if weights is None:
        return [1.0] * len(scores)
    for w in weights:
        if math.isnan(w) or math.isinf(w) or w < 0:
            raise ValueError(f"weights must be finite and not negative, got {w!r}")
    return list(weights)


# --- isotonic regression (pool adjacent violators) ---------------------------------------------------------------------------------------
def isotonic_fit(scores, labels, weights=None):
    """A non-decreasing step function from score to the mean label.

    Tied scores are pooled first; blocks are then merged while a block's mean exceeds the next one's. Returns {"kind": "isotonic", "x_lo": [...], "value": [...]}
    (the first score of each block and its fitted value), which is monotone and unchanged when fitted again to its own output."""
    weights = check_inputs(scores, labels, weights, probabilities=False)
    by_score = {}
    for s, y, w in zip(scores, labels, weights):
        if w <= 0:
            continue
        cell = by_score.setdefault(s, [0.0, 0.0])
        cell[0] += w
        cell[1] += w * y
    blocks = []                                  # [x_lo, weight, weighted sum]
    for s in sorted(by_score):
        blocks.append([s, by_score[s][0], by_score[s][1]])
        while len(blocks) > 1 and blocks[-2][2] / blocks[-2][1] > blocks[-1][2] / blocks[-1][1]:
            last = blocks.pop()
            blocks[-1][1] += last[1]
            blocks[-1][2] += last[2]
    return {"kind": "isotonic", "x_lo": [b[0] for b in blocks], "value": [b[2] / b[1] for b in blocks]}


def isotonic_predict(model, score):
    xs = model["x_lo"]
    if not xs or score != score:                  # an empty model, or a NaN score, has no answer (bisect would call NaN "above everything")
        return None
    i = bisect.bisect_right(xs, score) - 1
    return model["value"][max(0, i)]


# --- Platt scaling and temperature scaling -----------------------------------------------------------------------------------------------
def _weighted(scores, labels, weights):
    weights = weights or [1.0] * len(scores)
    return [(logit(s), y, w) for s, y, w in zip(scores, labels, weights) if w > 0]


def platt_fit(scores, labels, weights=None, max_iter=100, tol=1e-9):
    """p = sigmoid(a * logit(score) + b), by Newton's method from (a, b) = (1, 0) with step halving and Platt's smoothed targets.

    Returns {"kind": "platt", "a", "b", "iterations", "converged"}. The iteration cap is counted, never a clock."""
    check_inputs(scores, labels, weights)
    data = _weighted(scores, labels, weights)
    pos = sum(w for _, y, w in data if y >= 0.5)
    neg = sum(w for _, y, w in data if y < 0.5)
    hi, lo = (pos + 1.0) / (pos + 2.0), 1.0 / (neg + 2.0)       # Platt's targets: the labels pulled in so a separable sample has a finite fit
    targets = [(z, hi if y >= 0.5 else lo, w) for z, y, w in data]

    def loglik(a, b):
        total = 0.0
        for z, t, w in targets:
            p = clip(sigmoid(a * z + b))
            total += w * (t * math.log(p) + (1.0 - t) * math.log(1.0 - p))
        return total

    a, b = 1.0, 0.0
    current = loglik(a, b)
    iterations, converged = 0, False
    for iterations in range(1, max_iter + 1):
        g_a = g_b = h_aa = h_ab = h_bb = 0.0
        for z, t, w in targets:
            p = sigmoid(a * z + b)
            r = w * (t - p)
            g_a += r * z
            g_b += r
            v = w * p * (1.0 - p)
            h_aa += v * z * z
            h_ab += v * z
            h_bb += v
        h_aa += 1e-9
        h_bb += 1e-9
        det = h_aa * h_bb - h_ab * h_ab
        if det <= 0:
            break
        d_a = (h_bb * g_a - h_ab * g_b) / det
        d_b = (h_aa * g_b - h_ab * g_a) / det
        step, improved = 1.0, False
        for _ in range(30):
            candidate = loglik(a + step * d_a, b + step * d_b)
            if candidate >= current - 1e-15:
                improved = True
                break
            step *= 0.5
        if not improved:
            break
        a, b = a + step * d_a, b + step * d_b
        gain, current = candidate - current, candidate
        if abs(gain) < tol and abs(step * d_a) < 1e-7 and abs(step * d_b) < 1e-7:
            converged = True
            break
    if not data or pos <= 0 or neg <= 0:
        converged = False                        # nothing, or one class only, was fitted: the identity map or a constant, not an estimate
    return {"kind": "platt", "a": a, "b": b, "iterations": iterations, "converged": converged, "n": len(data)}


def temperature_fit(scores, labels, weights=None, steps=60):
    """p = sigmoid(logit(score) / T), T > 0, by golden-section search on log T in [-3, 3] for a fixed number of steps."""
    check_inputs(scores, labels, weights)
    data = _weighted(scores, labels, weights)

    def nll(log_t):
        t = math.exp(log_t)
        total = 0.0
        for z, y, w in data:
            p = clip(sigmoid(z / t))
            total -= w * (y * math.log(p) + (1.0 - y) * math.log(1.0 - p))
        return total

    lo, hi = -3.0, 3.0
    phi = (math.sqrt(5.0) - 1.0) / 2.0
    c, d = hi - phi * (hi - lo), lo + phi * (hi - lo)
    fc, fd = nll(c), nll(d)
    for _ in range(steps):
        if fc <= fd:
            hi, d, fd = d, c, fc
            c = hi - phi * (hi - lo)
            fc = nll(c)
        else:
            lo, c, fc = c, d, fd
            d = lo + phi * (hi - lo)
            fd = nll(d)
    log_t = (lo + hi) / 2.0
    on_boundary = not data or log_t < -3.0 + 0.05 or log_t > 3.0 - 0.05          # the search ran into the end of its range: a separable or empty sample has no finite T
    return {"kind": "temperature", "T": math.exp(log_t), "iterations": steps, "converged": not on_boundary, "n": len(data)}


def apply_calibrator(model, score):
    """The calibrated probability of one raw score under any model this module fits; `None` or an unknown kind returns the score unchanged."""
    kind = (model or {}).get("kind")
    if kind == "isotonic":
        return isotonic_predict(model, score)
    if kind == "platt":
        return sigmoid(model["a"] * logit(score) + model["b"])
    if kind == "temperature":
        return sigmoid(logit(score) / model["T"])
    return score


# --- how well a probability matches what happened ----------------------------------------------------------------------------------------
def brier(probs, labels, weights=None):
    weights = check_inputs(probs, labels, weights, what="probabilities")
    total = sum(weights)
    if total <= 0:
        return None
    return sum(w * (p - y) ** 2 for p, y, w in zip(probs, labels, weights)) / total


def reliability_bins(probs, labels, n_bins=10, weights=None):
    """Equal-width bins of the predicted probability: n, mean prediction, observed rate and, for unweighted data, the Wilson interval of the rate. Empty bins are left out."""
    if n_bins < 1:
        raise ValueError("n_bins must be at least 1")
    weights = check_inputs(probs, labels, weights, what="probabilities")
    cells = {}
    for p, y, w in zip(probs, labels, weights):
        if w <= 0:
            continue                                   # a zero-weight point carries no evidence (and would divide by zero below)
        k = min(n_bins - 1, max(0, int(p * n_bins)))
        cell = cells.setdefault(k, [0.0, 0.0, 0.0, 0])
        cell[0] += w
        cell[1] += w * p
        cell[2] += w * y
        cell[3] += 1
    out = []
    for k in sorted(cells):
        w, wp, wy, n = cells[k]
        row = {"bin": k, "n": n, "weight": w, "mean_pred": wp / w, "rate": wy / w, "wilson": None}
        if all(x == 1.0 for x in weights):
            row["wilson"] = wilson_interval(round(wy), n)
        out.append(row)
    return out


def ece(probs, labels, n_bins=10, weights=None):
    """Expected calibration error: the weight-averaged gap between the mean prediction and the observed rate over the bins; None when there is nothing to score."""
    bins = reliability_bins(probs, labels, n_bins, weights)
    total = sum(b["weight"] for b in bins)
    if total <= 0:
        return None
    return sum(b["weight"] * abs(b["mean_pred"] - b["rate"]) for b in bins) / total


def ece_by_stratum(probs, labels, strata, min_points, n_bins=10):
    """One row per stratum: n, ECE, Brier and a status (`ok`, or `withheld` when the stratum has fewer than `min_points`); sorted by stratum."""
    if not (len(probs) == len(labels) == len(strata)):
        raise ValueError("probabilities, labels and strata differ in length")
    groups = {}
    for p, y, s in zip(probs, labels, strata):
        groups.setdefault(s, ([], []))
        groups[s][0].append(p)
        groups[s][1].append(y)
    rows = []
    for s in sorted(groups):
        ps, ys = groups[s]
        if len(ps) < min_points:
            rows.append({"stratum": s, "n": len(ps), "ece": None, "brier": None, "status": "withheld", "reason": f"under {min_points} points"})
        else:
            rows.append({"stratum": s, "n": len(ps), "ece": ece(ps, ys, n_bins), "brier": brier(ps, ys), "status": "ok", "reason": ""})
    return rows


def worst_stratum(rows):
    """The stratum with the largest ECE among those that passed the size gate, or None; the number that matters is this one, not the mean."""
    ok = [r for r in rows if r["status"] == "ok" and r["ece"] is not None]
    return max(ok, key=lambda r: (r["ece"], r["stratum"])) if ok else None


# --- splits by cluster -------------------------------------------------------------------------------------------------------------------
def group_fold(label, k, salt=""):
    """The fold (0 .. k-1) a group belongs to: the first eight bytes of sha256(salt + label), as a number, modulo k. The same on every machine, no random state."""
    if not isinstance(k, int) or k < 1:
        raise ValueError(f"k must be a positive integer, got {k!r}")
    digest = hashlib.sha256((str(salt) + str(label)).encode("utf-8", "surrogatepass")).digest()
    return int.from_bytes(digest[:8], "big") % k


def assert_no_group_split(groups, folds):
    """Raise ValueError when one group appears in more than one fold; the leakage test every model layer runs on its own splits."""
    if len(groups) != len(folds):
        raise ValueError(f"groups and folds differ in length ({len(groups)} against {len(folds)}): a shorter list would hide a leak")
    seen = {}
    for g, f in zip(groups, folds):
        if seen.setdefault(g, f) != f:
            raise ValueError(f"group {g!r} is in folds {seen[g]} and {f}")
    return True


def cluster_bootstrap(items_by_cluster, statistic, resamples=400, seed="cluster-bootstrap", level=0.95):
    """A percentile interval of `statistic(list_of_items)` that resamples whole clusters with replacement.

    Returns {"estimate", "low", "high", "clusters", "resamples"}; low and high are None with fewer than 2 clusters."""
    names = sorted(items_by_cluster)
    pooled = [x for name in names for x in items_by_cluster[name]]
    estimate = statistic(pooled) if pooled else None
    if len(names) < 2:
        return {"estimate": estimate, "low": None, "high": None, "clusters": len(names), "resamples": 0}
    rng = random.Random(seed)
    values = []
    for _ in range(resamples):
        draw = [x for name in (names[rng.randrange(len(names))] for _ in names) for x in items_by_cluster[name]]
        value = statistic(draw) if draw else None
        if value is not None:
            values.append(value)
    tail = (1.0 - level) / 2.0
    return {"estimate": estimate, "low": percentile(values, tail), "high": percentile(values, 1.0 - tail), "clusters": len(names), "resamples": len(values)}


# --- the gates and the card --------------------------------------------------------------------------------------------------------------
def load_gates(path=DEFAULT_GATES):
    """{gate: value} from config/model_gates.tsv (columns gate, value, set_on, basis); numbers become float, everything else stays text. Duplicate names raise ValueError."""
    gates = {}
    for row in read_tsv_rows(path):
        name = row["gate"].strip()
        if name in gates:
            raise ValueError(f"gate {name!r} appears twice")
        raw = row["value"].strip()
        try:
            gates[name] = float(raw)
        except ValueError:
            gates[name] = raw
    return gates


def gate(name, gates=None):
    gates = gates if gates is not None else load_gates()
    if name not in gates:
        raise KeyError(f"no gate named {name!r} in config/model_gates.tsv")
    return gates[name]


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_model_card(path, algorithm, version, params=None, seeds=None, iterations=None, converged=None, work=None, strata=None,
                     gates=None, inputs=None, contract_version=None, status=None, notes=None):
    """One JSON card for an analysis: what ran, with which settings, whether it converged, how much work, which strata and gates, and the SHA-256 of every input file.

    Keys are sorted and nothing is time-stamped, so the same run writes the same bytes. Returns the card as a dict."""
    card = {
        "algorithm": algorithm,
        "version": version,
        "contract_version": contract_version,
        "params": params or {},
        "seeds": seeds or [],
        "iterations": iterations,
        "converged": converged,
        "work": work or {},
        "strata": strata or {},
        "gates": gates or {},
        "inputs": {name: sha256_file(p) for name, p in sorted((inputs or {}).items()) if os.path.isfile(p)},
        "status": status,
        "notes": notes or "",
        "python": platform.python_version(),
        "platform": sys.platform,
    }
    if path:
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(card, handle, indent=2, sort_keys=True)
            handle.write("\n")
    return card


# --- the simulation that sets the isotonic size gate ---------------------------------------------------------------------------------------
def true_probability(family, s):
    """The real chance of a plasmid label given a raw score, for the three simulated kinds of miscalibration.

    identity: the score is already calibrated. sigmoid: overconfident in a way Platt scaling can undo. step: a jump at 0.8 that only a step function can follow."""
    if family == "identity":
        return s
    if family == "sigmoid":
        return sigmoid(0.6 * logit(s) - 0.3)
    if family == "step":
        return 0.05 + 0.4 * s + (0.45 if s > 0.8 else 0.0)
    raise ValueError(family)


def _draw(rng, family, n):
    scores = [clip(sigmoid(rng.gauss(0.0, 2.0))) for _ in range(n)]
    probs = [true_probability(family, s) for s in scores]
    labels = [1.0 if rng.random() < p else 0.0 for p in probs]
    return scores, probs, labels


def _ece_against_truth(pred, true_p, n_bins=10):
    """ECE with the noise-free truth: the gap between the mean prediction and the mean TRUE probability in each bin of the prediction."""
    cells = {}
    for q, t in zip(pred, true_p):
        k = min(n_bins - 1, max(0, int(q * n_bins)))
        c = cells.setdefault(k, [0, 0.0, 0.0])
        c[0] += 1
        c[1] += q
        c[2] += t
    n = len(pred)
    return sum(c[0] * abs(c[1] / c[0] - c[2] / c[0]) for c in cells.values()) / n


def simulate(n_grid=(50, 100, 200, 500, 1000, 2000), seeds=60, n_test=5000):
    """Mean held-out ECE (and its standard error over seeds) of each method for each kind of miscalibration and each number of labelled points.

    Rows follow SIMULATION_FIELDS, sorted; the same arguments give the same rows on every machine (to the 6 digits `fmt` keeps)."""
    rows = []
    for family in FAMILIES:
        for n in n_grid:
            per_method = {m: [] for m in METHODS}
            for seed in range(1, seeds + 1):
                rng = random.Random(f"calibration-gate:{family}:{n}:{seed}")
                train_s, _, train_y = _draw(rng, family, n)
                test_s, test_p, _ = _draw(random.Random(f"calibration-gate-test:{family}:{seed}"), family, n_test)
                models = {"uncalibrated": None, "platt": platt_fit(train_s, train_y), "temperature": temperature_fit(train_s, train_y),
                          "isotonic": isotonic_fit(train_s, train_y)}
                for method, model in models.items():
                    pred = [apply_calibrator(model, s) for s in test_s]
                    per_method[method].append(_ece_against_truth(pred, test_p))
            for method in METHODS:
                vals = per_method[method]
                mean = sum(vals) / len(vals)
                se = math.sqrt(sum((v - mean) ** 2 for v in vals) / (len(vals) - 1) / len(vals)) if len(vals) > 1 else None
                rows.append({"family": family, "n_train": n, "method": method, "seeds": seeds, "mean_ece": mean, "se_ece": se})
    return rows


def derive_isotonic_gate(rows, tolerance=0.005):
    """The smallest number of labelled points from which isotonic regression is allowed: the first n in the grid from which, at that n and every larger one,
    isotonic's mean ECE minus Platt's, averaged over the kinds of miscalibration, is at most `tolerance`. None when no n in the grid qualifies (then isotonic stays off)."""
    table = {}
    for r in rows:
        table[(r["family"], int(r["n_train"]), r["method"])] = float(r["mean_ece"])
    grid = sorted({int(r["n_train"]) for r in rows})
    families = sorted({r["family"] for r in rows})
    gap = {n: sum(table[(f, n, "isotonic")] - table[(f, n, "platt")] for f in families) / len(families) for n in grid}
    for i, n in enumerate(grid):
        if all(gap[m] <= tolerance for m in grid[i:]):
            return n
    return None


def write_simulation(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(SIMULATION_FIELDS)
        for r in rows:
            writer.writerow([r["family"], r["n_train"], r["method"], r["seeds"], fmt(r["mean_ece"]), fmt(r["se_ece"])])


def read_simulation(path=SIMULATION_TABLE):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Rerun the calibration-size simulation, or check that config/model_gates.tsv agrees with the committed one.")
    parser.add_argument("--out", help="write the simulation table here (default: print the derived gate only)")
    parser.add_argument("--seeds", type=int, default=60)
    parser.add_argument("--n-test", type=int, default=5000)
    parser.add_argument("--check-gates", action="store_true", help="compare isotonic_min_points in config/model_gates.tsv with the committed simulation table")
    args = parser.parse_args(argv)
    if args.check_gates:
        derived = derive_isotonic_gate(read_simulation())
        recorded = load_gates().get("isotonic_min_points")
        print(f"derived from {os.path.relpath(SIMULATION_TABLE, ROOT)}: {derived}; recorded: {recorded}")
        return 0 if (derived is None and recorded in (None, "off")) or (derived is not None and recorded == float(derived)) else 1
    rows = simulate(seeds=args.seeds, n_test=args.n_test)
    if args.out:
        write_simulation(rows, args.out)
        print(f"wrote {args.out}")
    print(f"isotonic_min_points derived: {derive_isotonic_gate(rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
