#!/usr/bin/env python3
"""
model_ablation.py -- does each evaluation-side layer add anything over the simplest rule that applies? (shadow mode: descriptive; never a score, never replaces a number)

The evaluation-side models (tier calibration, latent-class error rates, ...) run beside the raw benchmark. This puts them in one matrix against simple arms on the SAME labelled
contigs (benchmark.consensus_contigs.tsv, with a truth label of PLASMID or CHROMOSOME) and asks, by independence cluster, whether the layer beats the simplest baseline that applies:

  all_plasmid        every contig in the table is called plasmid (the trivial baseline: the table holds only contigs somebody called plasmid)
  replicon_rule      a MOB-recon replicon type was found on the contig (the naive rule)
  best_single_family the one evidence family with the best F1, chosen on the OTHER clusters of a 5-fold split by cluster and applied to the held-out fold
  family_majority    a strict majority of the independent families that voted call it plasmid
  tier1, tier1_or_2  the consensus tiers
  latent_class       the latent-class posterior is at least 0.5 (latent_class_tools.py)
  calibrated_score   the out-of-fold calibrated probability is at least 0.5 (consensus_calibration.py); abstentions are counted and called not-plasmid

Per arm: precision, recall and F1 over the labelled contigs in the table (a contig someone flagged, so recall here is among flagged contigs, not among all plasmid contigs), the F1 in each
genus, and the WORST genus (among genera with at least stratum_min_points contigs), because a mean can hide a failing stratum. The simplest baseline is the better, by F1, of all_plasmid and
replicon_rule. An arm `adds_value` only when the cluster-bootstrap interval of its F1 difference from that baseline is above zero, the interval being Bonferroni-adjusted for the number of arms compared (each arm is a test; six of them at 95% each would flag a useless arm about one time in four); otherwise `does_not_add_value` and it is reported that way
and not tuned until it passes. Under min_clusters independence clusters every row is `too_few_clusters` with counts only. A layer that is itself withheld is `withheld`.

    model_ablation.py --contigs results/benchmark.consensus_contigs.tsv --sample-sheet samples.tsv --out-prefix results/benchmark

Standard library only.
"""
import argparse
import os
import random
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibration_tools as ct  # noqa: E402
import consensus_calibration as cc  # noqa: E402
import latent_class_tools as lc  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402

VERSION = "1"
ARM_FIELDS = ["arm", "kind", "contigs", "clusters", "abstained", "precision", "recall", "f1", "worst_genus", "worst_genus_f1", "f1_diff_vs_baseline", "low", "high", "baseline",
              "verdict", "status", "reason"]
STRATUM_FIELDS = ["arm", "genus", "contigs", "tp", "fp", "fn", "f1", "status"]
ARMS = ("all_plasmid", "replicon_rule", "best_single_family", "family_majority", "tier1", "tier1_or_2", "latent_class", "calibrated_score")
BASELINES = ("all_plasmid", "replicon_rule")
FOLDS = 5
BOOTSTRAP = 2000          # the interval below is Bonferroni-adjusted (its tails are 0.025 / comparisons), so its ends need enough draws to be more than the two extreme ones


def f1_of(tp, fp, fn):
    d = 2 * tp + fp + fn
    return 2 * tp / d if d else None


def prf(tp, fp, fn):
    return (tp / (tp + fp) if tp + fp else None, tp / (tp + fn) if tp + fn else None, f1_of(tp, fp, fn))


def build_units(contigs_path, sample_sheet):
    """One unit per labelled contig with everything the arms need."""
    items = cc.load_items(contigs_path, sample_sheet)
    votes = {(v["sample"], v["contig"]): v["votes"] for v in lc.load_votes(contigs_path, sample_sheet)}
    units = []
    for it in items:
        v = votes.get((it["sample"], it["contig"]), {})
        k = sum(v.values())
        units.append({"key": (it["sample"], it["contig"]), "y": it["y"], "genus": it["genus"], "cluster": it["cluster"], "tier": it["tier"], "has_rep": it["has_rep"], "votes": v,
                      "majority": 1 if v and 2 * k > len(v) else 0})
    return units


def best_family_arm(units):
    """Cross-fitted: each fold uses the family with the best F1 on the other folds. Returns {key: prediction}."""
    fold_of = {u["cluster"]: ct.group_fold(u["cluster"], FOLDS, "ablation") for u in units}
    families = sorted({f for u in units for f in u["votes"]})
    pred = {}
    for fold in range(FOLDS):
        train = [u for u in units if fold_of[u["cluster"]] != fold]
        best, best_f1 = None, -1.0
        for f in families:
            tp = sum(1 for u in train if u["y"] == 1 and u["votes"].get(f) == 1)
            fp = sum(1 for u in train if u["y"] == 0 and u["votes"].get(f) == 1)
            fn = sum(1 for u in train if u["y"] == 1 and u["votes"].get(f) != 1)
            score = f1_of(tp, fp, fn)
            if score is not None and score > best_f1 + 1e-12:
                best, best_f1 = f, score
        for u in units:
            if fold_of[u["cluster"]] == fold:
                pred[u["key"]] = 1 if best is not None and u["votes"].get(best) == 1 else 0
    return pred


def layer_predictions(contigs_path, sample_sheet, gates):
    """The two fitted layers' calls, run into a scratch folder so nothing is left behind; each is None when the layer is withheld."""
    out = {"latent_class": None, "calibrated_score": None, "abstained": {"calibrated_score": 0, "latent_class": 0}}
    with tempfile.TemporaryDirectory() as tmp:
        latent = lc.run(contigs_path, sample_sheet, os.path.join(tmp, "l"), gates=gates, boot=0)
        if latent["status"] == "ok":
            out["latent_class"] = {(r["sample"], r["contig"]): (1 if r["p_plasmid"] >= 0.5 else 0) for r in latent["contigs"]}
            out["abstained"]["latent_class"] = sum(1 for r in latent["contigs"] if r["status"] == "ambiguous")
        cal = cc.run(contigs_path, sample_sheet, os.path.join(tmp, "c"), gates=gates)
        if cal["passes_gate"]:
            calls, abstain = {}, 0
            for r in cal["contigs"]:
                if r["status"] in ("in_domain",) and r["p_calibrated"] is not None:
                    calls[(r["sample"], r["contig"])] = 1 if r["p_calibrated"] >= 0.5 else 0
                else:
                    calls[(r["sample"], r["contig"])] = 0
                    abstain += 1
            out["calibrated_score"], out["abstained"]["calibrated_score"] = calls, abstain
    return out


def arm_predictions(units, layers):
    best = best_family_arm(units)
    return {
        "all_plasmid": {u["key"]: 1 for u in units},
        "replicon_rule": {u["key"]: 1 if u["has_rep"] else 0 for u in units},
        "best_single_family": best,
        "family_majority": {u["key"]: u["majority"] for u in units},
        "tier1": {u["key"]: 1 if u["tier"] == "1" else 0 for u in units},
        "tier1_or_2": {u["key"]: 1 if u["tier"] in ("1", "2") else 0 for u in units},
        "latent_class": layers["latent_class"],
        "calibrated_score": layers["calibrated_score"],
    }


def counts(units, pred):
    """Per-cluster and per-genus (tp, fp, fn)."""
    by_cluster, by_genus = {}, {}
    for u in units:
        p = pred.get(u["key"], 0)
        tp, fp, fn = (1 if (p and u["y"]) else 0), (1 if (p and not u["y"]) else 0), (1 if (not p and u["y"]) else 0)
        for table, k in ((by_cluster, u["cluster"]), (by_genus, u["genus"])):
            c = table.setdefault(k, [0, 0, 0])
            c[0] += tp
            c[1] += fp
            c[2] += fn
    return by_cluster, by_genus


def total(by):
    return [sum(c[i] for c in by.values()) for i in range(3)]


def run(contigs_path, sample_sheet, out_prefix, gates=None, resamples=BOOTSTRAP):
    ct.require_files(contigs=contigs_path, sample_sheet=sample_sheet)
    gates = gates if gates is not None else ct.load_gates()
    units = build_units(contigs_path, sample_sheet)
    clusters = sorted({u["cluster"] for u in units})
    passes = len(clusters) >= gates["min_clusters"]
    rows, strata = [], []
    kinds = {a: ("baseline" if a in BASELINES else "evidence" if a in ("best_single_family", "family_majority", "tier1", "tier1_or_2") else "fitted_layer") for a in ARMS}
    if not passes:
        for a in ARMS:
            rows.append({"arm": a, "kind": kinds[a], "contigs": len(units), "clusters": len(clusters), "status": "too_few_clusters",
                         "reason": f"{len(clusters)} independence cluster(s); the gate is {int(gates['min_clusters'])}; counts only"})
    else:
        layers = layer_predictions(contigs_path, sample_sheet, gates)
        preds = arm_predictions(units, layers)
        per = {a: counts(units, p) for a, p in preds.items() if p is not None}
        base_name = max(BASELINES, key=lambda a: (f1_of(*total(per[a][0])) or 0.0, a))
        rng = random.Random("ablation")
        draws = [[clusters[rng.randrange(len(clusters))] for _ in clusters] for _ in range(int(resamples))]
        n_compared = max(1, sum(1 for a in ARMS if a not in BASELINES and preds[a] is not None))      # arms compared with the baseline; each is one test
        tail = 0.025 / n_compared                                                                    # Bonferroni: the family of comparisons keeps a 5% false-"adds_value" rate, not each arm

        def f1_resampled(arm, picks):
            t = [0, 0, 0]
            for c in picks:
                cell = per[arm][0].get(c)
                if cell:
                    t[0] += cell[0]
                    t[1] += cell[1]
                    t[2] += cell[2]
            return f1_of(*t)

        for a in ARMS:
            row = {"arm": a, "kind": kinds[a], "contigs": len(units), "clusters": len(clusters), "baseline": base_name}
            if preds[a] is None:
                row.update(status="withheld", verdict="withheld", reason="the layer is itself withheld (cluster, family or domain gate)")
                rows.append(row)
                continue
            by_cluster, by_genus = per[a]
            tp, fp, fn = total(by_cluster)
            precision, recall, f1 = prf(tp, fp, fn)
            ok_genera = {}
            for g in sorted(by_genus):
                c = by_genus[g]
                n = sum(1 for u in units if u["genus"] == g)
                st = "ok" if n >= gates["stratum_min_points"] else "withheld"
                strata.append({"arm": a, "genus": g, "contigs": n, "tp": c[0], "fp": c[1], "fn": c[2], "f1": f1_of(*c) if st == "ok" else None, "status": st})
                if st == "ok" and f1_of(*c) is not None:
                    ok_genera[g] = f1_of(*c)
            worst = min(ok_genera.items(), key=lambda kv: (kv[1], kv[0])) if ok_genera else (None, None)
            row.update(precision=precision, recall=recall, f1=f1, worst_genus=worst[0], worst_genus_f1=worst[1], status="ok",
                       abstained=layers["abstained"].get(a, 0) if a in layers["abstained"] else 0)
            if a == base_name:
                row.update(verdict="baseline", reason="the simplest baseline that applies")
            elif a in BASELINES:
                row.update(verdict="baseline", reason="a baseline; the other one scored higher")
            else:
                diffs = []
                for picks in draws:
                    x, b = f1_resampled(a, picks), f1_resampled(base_name, picks)
                    if x is not None and b is not None:
                        diffs.append(x - b)
                low, high = ct.percentile(diffs, tail), ct.percentile(diffs, 1.0 - tail)
                row.update(f1_diff_vs_baseline=(f1 - f1_of(*total(per[base_name][0]))) if f1 is not None else None, low=low, high=high)
                if low is not None and low > 0:
                    row.update(verdict="adds_value", reason=f"the Bonferroni-adjusted interval ({n_compared} comparisons) of the F1 difference from {base_name} is above zero")
                else:
                    row.update(verdict="does_not_add_value", reason=f"the Bonferroni-adjusted interval ({n_compared} comparisons) of the F1 difference from {base_name} includes zero or is negative; reported, not tuned")
            rows.append(row)
    fmt = lambda rs, fs: [{k: (ct.fmt(v) if isinstance(v, float) else ("" if v is None else v)) for k, v in ((f, r.get(f)) for f in fs)} for r in rs]  # noqa: E731
    write_tsv(out_prefix + ".model_ablation.tsv", ARM_FIELDS, fmt(rows, ARM_FIELDS))
    write_tsv(out_prefix + ".model_ablation_strata.tsv", STRATUM_FIELDS, fmt(strata, STRATUM_FIELDS))
    ct.write_model_card(
        out_prefix + ".model_ablation.card.json", "model_ablation", VERSION,
        params={"arms": list(ARMS), "baselines": list(BASELINES), "folds": FOLDS, "bootstrap_resamples": int(resamples), "scope": "labelled contigs somebody called plasmid"},
        seeds=["ablation"], work={"contigs": len(units)}, strata={"clusters": len(clusters), "verdicts": {v: sum(1 for r in rows if r.get("verdict", r["status"]) == v) for v in sorted({r.get("verdict", r["status"]) for r in rows})}},
        gates={k: gates[k] for k in ("min_clusters", "stratum_min_points")}, inputs={"contigs": contigs_path, "sample_sheet": sample_sheet}, contract_version=VERSION,
        status="ok" if passes else "too_few_clusters", notes="Shadow mode: reads no scorer and changes no score. An arm that does not add value is reported, not tuned.")
    return {"rows": rows, "strata": strata, "passes_gate": passes}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--contigs", required=True)
    parser.add_argument("--sample-sheet", required=True)
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    result = run(args.contigs, args.sample_sheet, args.out_prefix)
    print(f"[model_ablation] {len(result['rows'])} arm(s): {'compared' if result['passes_gate'] else 'withheld (too_few_clusters)'} -> {args.out_prefix}.model_ablation.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(ct.run_main(main, "model_ablation"))
