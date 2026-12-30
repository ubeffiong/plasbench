#!/usr/bin/env python3
"""
pefr_encoder.py -- a trained sequence encoder for "does this look like a plasmid", checked by leave-isolate-out (PEFR stage 3, docs/PEFR.md).

A sequence is cut into windows of WINDOW bases. Each window is encoded as its canonical 4-mer frequencies (136 numbers; reverse complements are one k-mer) plus its GC fraction, standardised by
the training windows' mean and spread. A logistic regression (L2 penalty RIDGE, gradient descent) maps the 137 numbers to p(plasmid-like). The model is a composition model: it learns that
plasmid and chromosome differ in how they use words, which is the weak signal that survives without a database or a reference. It is NOT a replicon or relaxase detector.

Training (`train`) needs labelled sequences: a TSV of isolate, class (plasmid or chromosome) and a FASTA path. The isolate is the independence unit: the model is fitted on all but one fold of
isolates and scored on the held-out isolates (FOLDS folds), the held-out AUROC and the window-level accuracy are written, and the model is marked `validated` only if the held-out AUROC is at least
MIN_AUROC and there are at least MIN_ISOLATES isolates with both classes. An unvalidated model is still written, flagged so, and the scorer refuses to use it. No model is shipped: the shipped
repository holds no real labelled sequences for it, so run `train` on a cohort you trust and name the model file in PEFR_ENCODER_MODEL.

Scoring (`score`) gives each prediction `plasmid_like_fraction` (share of windows with p >= 0.5) in the evidence table's format (category `encoder`); with no model, or one that did not validate,
the value is blank and the status says why. Role: prior (a composition signal, never proof; other mobile elements and horizontally acquired chromosome look plasmid-like).

  pefr_encoder.py train --labels labels.tsv --model encoder.json --out-prefix out/benchmark
  pefr_encoder.py score --results-dir results --model encoder.json --out-prefix results/benchmark
"""
import argparse
import hashlib
import itertools
import json
import math
import os
import sys
from operator import mul
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pefr_guard import guarded, safe_name  # noqa: E402
import reference_free_checks as checks  # noqa: E402
from plasbench_common import read_tsv_rows  # noqa: E402

WINDOW = 2000
K = 4
MAX_WINDOWS_PER_CLASS = 400          # per isolate and class, evenly spaced, so a 5 Mb chromosome does not swamp a 50 kb plasmid
RIDGE = 0.05
ITERATIONS = 300
RATE = 0.5
FOLDS = 5
MIN_AUROC = 0.85
MIN_ISOLATES = 10
MIN_GROUPS = 3
CV_FIELDS = ["scope", "metric", "value", "n", "note"]
_COMP = str.maketrans("ACGT", "TGCA")
KMERS = sorted({min("".join(p), "".join(p).translate(_COMP)[::-1]) for p in itertools.product("ACGT", repeat=K)})
INDEX = {k: i for i, k in enumerate(KMERS)}


def encode(window):
    """137 numbers for one window: canonical 4-mer frequencies and GC. None when the window has fewer than half its bases called."""
    window = window.upper()
    counts = [0] * len(KMERS)
    total = 0
    for i in range(len(window) - K + 1):
        kmer = window[i:i + K]
        if kmer in INDEX:
            counts[INDEX[kmer]] += 1
            total += 1
        else:
            rc = kmer.translate(_COMP)[::-1]
            j = INDEX.get(min(kmer, rc))
            if j is not None and set(kmer) <= set("ACGT"):
                counts[j] += 1
                total += 1
    if total == 0 or total < (len(window) - K + 1) / 2:
        return None                                       # nothing called, or a window shorter than K: no frequencies to give (this divided by zero on an empty record)
    gc = (window.count("G") + window.count("C")) / max(1, len(window))
    return [c / total for c in counts] + [gc]


def windows(records, per_class=MAX_WINDOWS_PER_CLASS):
    """Encoded windows of the records, evenly spaced when there are more than per_class."""
    pieces = []
    for seq in records.values():
        for i in range(0, max(1, len(seq) - WINDOW + 1), WINDOW):
            pieces.append(seq[i:i + WINDOW] if len(seq) >= WINDOW else seq)
    step = max(1, len(pieces) // per_class)
    out = [encode(p) for p in pieces[::step][:per_class]]
    return [v for v in out if v is not None]


def standardiser(rows):
    n = len(rows)
    mean = [sum(r[j] for r in rows) / n for j in range(len(rows[0]))]
    sd = [max(1e-9, math.sqrt(sum((r[j] - mean[j]) ** 2 for r in rows) / n)) for j in range(len(rows[0]))]
    return mean, sd


def fit(rows, labels, ridge=RIDGE, iterations=ITERATIONS, rate=RATE):
    """{"mean", "sd", "weights", "bias"}: logistic regression on standardised windows; class balance is kept by weighting each class equally."""
    mean, sd = standardiser(rows)
    x = [[(v - m) / s for v, m, s in zip(r, mean, sd)] for r in rows]
    n1 = sum(labels)
    n0 = len(labels) - n1
    w1, w0 = 0.5 / max(1, n1), 0.5 / max(1, n0)
    weights, bias = [0.0] * len(mean), 0.0
    columns = list(zip(*x))                       # one tuple per feature: the gradient of a feature is a C-speed dot product of the errors with its column
    for _ in range(iterations):
        errors = []
        for xi, y in zip(x, labels):
            z = bias + sum(map(mul, weights, xi))
            p = 1 / (1 + math.exp(-max(-30, min(30, z))))
            errors.append((p - y) * (w1 if y else w0))
        grad = [ridge * w + sum(map(mul, errors, col)) for w, col in zip(weights, columns)]
        weights = [w - rate * g for w, g in zip(weights, grad)]
        bias -= rate * sum(errors)
    return {"mean": mean, "sd": sd, "weights": weights, "bias": bias}


class ModelError(Exception):
    pass


def load_model(path):
    """The model stored at path, checked: a JSON object whose mean, sd and weights each hold one finite number per feature (the canonical 4-mers and GC), sd above 0, a finite bias. A truncated or hand-edited
    file ends with a message, not a crash or a column of NaN scores."""
    try:
        model = json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError as error:
        raise ModelError(f"{path} is not valid JSON: {error}")
    if not isinstance(model, dict):
        raise ModelError(f"{path} is not a model object")
    width = len(KMERS) + 1
    for key in ("mean", "sd", "weights"):
        values = model.get(key)
        if not isinstance(values, list) or len(values) != width or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
            raise ModelError(f"{path}: '{key}' must hold {width} finite numbers")
    if not all(s > 0 for s in model["sd"]) or not isinstance(model.get("bias"), (int, float)) or not math.isfinite(model["bias"]):
        raise ModelError(f"{path}: every sd must be above 0 and the bias a finite number")
    return model


def predict(model, vector):
    z = model["bias"] + sum(w * (v - m) / s for w, v, m, s in zip(model["weights"], vector, model["mean"], model["sd"]))
    return 1 / (1 + math.exp(-max(-30, min(30, z))))


def auroc(scores, labels):
    pos = [s for s, y in zip(scores, labels) if y]
    neg = [s for s, y in zip(scores, labels) if not y]
    if not pos or not neg:
        return None
    return sum((1.0 if a > b else 0.5 if a == b else 0.0) for a in pos for b in neg) / (len(pos) * len(neg))


def cross_validate(by_isolate, folds=FOLDS, group_of=None):
    """by_isolate: {isolate: [(vector, label)]}. Returns (held-out AUROC, held-out accuracy, windows scored, units held out). With group_of ({isolate: group}, a genus) whole groups are
    held out together, so a relative of a training isolate is never in the held-out fold; without it, whole isolates are."""
    unit_of = (lambda i: group_of.get(i, i)) if group_of else (lambda i: i)
    units = sorted({unit_of(i) for i in by_isolate}, key=lambda u: hashlib.sha256(str(u).encode()).hexdigest())
    k = min(folds, len(units))
    scores, labels = [], []
    for f in range(k):
        held = {u for j, u in enumerate(units) if j % k == f}
        train = [(v, y) for i in by_isolate if unit_of(i) not in held for v, y in by_isolate[i]]
        if not train or len({y for _, y in train}) < 2:
            continue
        model = fit([v for v, _ in train], [y for _, y in train])
        for i in by_isolate:
            if unit_of(i) in held:
                for v, y in by_isolate[i]:
                    scores.append(predict(model, v))
                    labels.append(y)
    if not scores:
        return None, None, 0, len(units)
    return auroc(scores, labels), sum(1 for s, y in zip(scores, labels) if (s >= 0.5) == bool(y)) / len(scores), len(scores), len(units)


def train(label_rows, per_class=MAX_WINDOWS_PER_CLASS):
    """(model dict, cv rows). label_rows: dicts with isolate, class, fasta."""
    by_isolate, windows_by, group_of = {}, 0, {}
    for r in label_rows:
        cls = (r.get("class") or "").strip().lower()
        isolate, fasta = (r.get("isolate") or "").strip(), (r.get("fasta") or "").strip()
        if cls not in ("plasmid", "chromosome") or not isolate or not fasta or not Path(fasta).is_file():
            continue
        vecs = windows(checks.read_fasta(fasta), per_class)
        by_isolate.setdefault(isolate, []).extend((v, 1 if cls == "plasmid" else 0) for v in vecs)
        if (r.get("group") or "").strip():
            group_of.setdefault(isolate, r["group"].strip().lower())
        windows_by += len(vecs)
    both = {i: v for i, v in by_isolate.items() if len({y for _, y in v}) == 2}
    rows = []
    if len(both) < 2:
        rows.append({"scope": "run", "metric": "status", "value": "too_few_isolates", "n": len(both), "note": "fewer than two isolates have both plasmid and chromosome sequence; no model was fitted"})
        return None, rows
    auc, acc, n, isolates = cross_validate(both)
    groups = {group_of[i] for i in both if i in group_of}
    grouped = len(groups) >= MIN_GROUPS and all(i in group_of for i in both)
    g_auc = g_acc = g_n = None
    if grouped:                                    # the stricter check: whole genera held out, so near-relatives never sit on both sides
        g_auc, g_acc, g_n, _ = cross_validate(both, group_of=group_of)
    validated = auc is not None and auc >= MIN_AUROC and len(both) >= MIN_ISOLATES and (not grouped or (g_auc is not None and g_auc >= MIN_AUROC))
    flat = [(v, y) for vs in both.values() for v, y in vs]
    model = fit([v for v, _ in flat], [y for _, y in flat])
    model.update({"k": K, "window": WINDOW, "validated": bool(validated), "isolates": len(both), "trained_on": sorted(both), "heldout_auroc": auc, "min_auroc": MIN_AUROC, "min_isolates": MIN_ISOLATES,
                  "windows_per_class": per_class, "groups": sorted(groups) if grouped else [], "heldout_group_auroc": g_auc, "min_groups": MIN_GROUPS})
    rows += [{"scope": "heldout", "metric": "auroc", "value": "" if auc is None else f"{auc:.4f}", "n": n, "note": "isolates held out together"},
             {"scope": "heldout", "metric": "window_accuracy", "value": "" if acc is None else f"{acc:.4f}", "n": n, "note": "p >= 0.5 against the label"},
             {"scope": "heldout_group", "metric": "group_auroc", "value": "" if g_auc is None else f"{g_auc:.4f}", "n": 0 if g_n is None else g_n,
              "note": "whole genera held out together" if grouped else f"not run: needs a group column naming at least {MIN_GROUPS} genera for every isolate"},
             {"scope": "heldout_group", "metric": "group_window_accuracy", "value": "" if g_acc is None else f"{g_acc:.4f}", "n": 0 if g_n is None else g_n, "note": "p >= 0.5 against the label"},
             {"scope": "run", "metric": "isolates", "value": str(len(both)), "n": windows_by, "note": f"isolates with both classes; {MIN_ISOLATES} are needed to validate"},
             {"scope": "run", "metric": "status", "value": "validated" if validated else "not_validated", "n": n,
              "note": f"held-out AUROC must reach {MIN_AUROC} on at least {MIN_ISOLATES} isolates; an unvalidated model is not used for scoring"}]
    return model, rows


def score_records(model, records):
    """(share of windows with p >= 0.5, mean p, windows) for one prediction; None when it has no scorable window."""
    vecs = windows(records, per_class=10 ** 6)
    if not vecs:
        return None
    ps = [predict(model, v) for v in vecs]
    return sum(1 for p in ps if p >= 0.5) / len(ps), sum(ps) / len(ps), len(ps)


def evidence_rows(evidence_rows_in, results_dir, model):
    import reference_free_evidence as rfe
    rows, seen = [], set()
    for r in evidence_rows_in:
        sample, tool = r.get("sample", ""), r.get("tool", "")
        if not tool or (sample, tool) in seen:
            continue
        seen.add((sample, tool))
        track = r.get("analysis_track") or "short_read"
        fasta = Path(results_dir) / sample / f"pred_{tool}.plasmid.fasta" if safe_name(sample) and safe_name(tool) else None
        if model is None:
            status, value = "no_model", ""
        elif not model.get("validated"):
            status, value = "model_not_validated", ""
        elif sample in (model.get("trained_on") or ()):
            status, value = "trained_on_this_isolate", ""        # a model scoring the sequences it was fitted on would hand the audit its own training labels back
        elif fasta is None:
            status, value = "unsafe_name", ""
        elif not (fasta.is_file() and fasta.stat().st_size):
            status, value = "no_prediction", ""
        else:
            got = score_records(model, checks.read_fasta(str(fasta)))
            status, value = ("ok", got[0]) if got else ("too_short", "")
        rows.append(rfe.row(sample, tool, track, "encoder", "plasmid_like_fraction", value, "trained 4-mer composition model", status, "unknown"))
    return rows


@guarded
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("train", "score"))
    parser.add_argument("--labels", help="train: TSV of isolate, class (plasmid or chromosome), fasta, and optionally group (a genus: whole groups are then held out too)")
    parser.add_argument("--model", help="train: where to write the model; score: the model to read (default: PEFR_ENCODER_MODEL)")
    parser.add_argument("--results-dir", default="results")
    parser.add_argument("--evidence", help="score: benchmark.reference_free_evidence.tsv (default: <results-dir>/...)")
    parser.add_argument("--out-prefix")
    parser.add_argument("--max-windows", type=int, default=MAX_WINDOWS_PER_CLASS, help="train: windows kept per isolate and class (default %(default)s); fewer is faster, and is recorded in the model")
    args = parser.parse_args(argv)
    if args.max_windows < 1:
        print("pefr_encoder: --max-windows must be at least 1", file=sys.stderr)
        return 2
    prefix = args.out_prefix or str(Path(args.results_dir) / "benchmark")
    from evidence_coverage import write_tsv
    if args.command == "train":
        if not args.labels or not args.model:
            print("pefr_encoder: train needs --labels and --model", file=sys.stderr)
            return 2
        model, rows = train(read_tsv_rows(args.labels), args.max_windows)
        write_tsv(prefix + ".pefr_encoder_cv.tsv", CV_FIELDS, rows)
        if model is None:
            print(f"pefr_encoder: {rows[0]['value']}: no model written", file=sys.stderr)
            return 1
        Path(args.model).write_text(json.dumps(model), encoding="utf-8")
        print(f"pefr_encoder: model {'validated' if model['validated'] else 'NOT validated'} (held-out AUROC {model['heldout_auroc']}) -> {args.model}", file=sys.stderr)
        return 0
    path = args.model or os.environ.get("PEFR_ENCODER_MODEL", "")
    try:
        model = load_model(path) if path and Path(path).is_file() else None
    except ModelError as error:
        print(f"pefr_encoder: {error}", file=sys.stderr)
        return 2
    ev = args.evidence or str(Path(args.results_dir) / "benchmark.reference_free_evidence.tsv")
    if not Path(ev).is_file():
        print(f"pefr_encoder: {ev} does not exist; run stage 6 first", file=sys.stderr)
        return 2
    rows = evidence_rows(read_tsv_rows(ev, missing=list, empty_is_missing=True), args.results_dir, model)
    import reference_free_evidence as rfe
    write_tsv(prefix + ".pefr_encoder_evidence.tsv", rfe.FIELDS, rows)
    print(f"pefr_encoder: {len(rows)} prediction(s); model {'absent' if model is None else ('validated' if model.get('validated') else 'not validated')}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
