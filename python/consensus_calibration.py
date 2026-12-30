#!/usr/bin/env python3
"""
consensus_calibration.py -- how often is a tier right, and is the probability behind it calibrated? (descriptive; never a score, never a vote)

Reads the per-contig tiers (benchmark.consensus_contigs.tsv, written by consensus_evidence.py) for isolates that HAVE a reference, so every contig with a truth label of
PLASMID or CHROMOSOME and a tier can be checked. It writes, beside the registered scores and changing none of them:

  <prefix>.tier_calibration.tsv          per tier (and per rule) and per genus: contigs, independence clusters, the share that really is plasmid with a cluster-bootstrap
                                         interval, and the same share for two simple comparators (the replicon rule: a MOB-recon replicon type was found; and every tiered contig).
  <prefix>.score_calibration.tsv         a calibrator from the evidence score (the smoothed share of independent families that call the contig plasmid) to a probability,
                                         validated by leaving one genus out at a time, with the clusters it shares with the held-out genus removed from training (purged); ECE
                                         and Brier per genus, and the worst genus.
  <prefix>.tier_calibration_contigs.tsv  each contig's out-of-fold probability and a status: in_domain, out_of_domain_uncalibrated (far from every calibration contig),
                                         ambiguous (probability within the band of 0.5, abstained on), or too_few_clusters.
  <prefix>.tier_calibration.card.json    the model card (see calibration_tools.write_model_card).

A model reports a number only when the isolates pass the gates of config/model_gates.tsv (at least min_clusters independence clusters and min_organisms genera). Below
them every row says too_few_clusters and carries counts only. The shipped data (10 isolates, 4 bioprojects) is below the gate, so on it this writes counts and no numbers,
by design. Isotonic calibration is used only above the size gate the simulation set (isotonic_min_points, isotonic_min_clusters); below it, Platt scaling.

    consensus_calibration.py --contigs results/benchmark.consensus_contigs.tsv --sample-sheet samples.tsv --out-prefix results/benchmark

Standard library only; no random state outside seeded generators; the same input gives the same bytes.
"""
import argparse
import hashlib
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibration_tools as ct  # noqa: E402
from aggregate_results import sample_clusters  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from plasbench_common import number, read_tsv_rows  # noqa: E402

VERSION = "1"
TIER_FIELDS = ["stratum", "tier", "rule_id", "contigs", "clusters", "plasmid", "precision", "low", "high", "replicon_rule_contigs", "replicon_rule_precision",
               "all_tiered_precision", "status", "reason"]
SCORE_FIELDS = ["genus", "contigs", "clusters", "calibrator", "train_clusters", "ece_raw", "ece_calibrated", "brier_raw", "brier_calibrated", "worst_genus", "status", "reason"]
CONTIG_FIELDS = ["sample", "contig", "tier", "genus", "score", "p_calibrated", "nn_distance", "status"]
NN_REFERENCE = 2000        # calibration contigs the domain distance is measured against (a counted, deterministic subsample)
NN_PROBES = 500            # calibration contigs whose own nearest-neighbour distance sets the domain threshold
BOOTSTRAP = 400


def genus_of(organism):
    """The lower-case first word of the organism name, or "unknown". An abbreviated genus ("E. coli", "K pneumoniae") is "unknown" too: it names the same genus as a spelled-out
    "Escherichia coli" but would be split from it, so a fold could hold out one spelling and train on the other."""
    word = (organism or "").strip().split()
    if not word:
        return "unknown"
    first = word[0].strip(".,").lower()
    if len(first) <= 2 or "." in word[0].strip(".,"):
        return "unknown"
    return first


def smoothed_share(plasmid, eligible):
    """(k + 0.5) / (m + 1): the share of eligible independent families that call the contig plasmid, kept away from 0 and 1; 0.5 when none could assess it."""
    k = number(plasmid)
    m = number(eligible)
    if k is None or m is None or k != k or m != m or m < 0 or math.isinf(k) or math.isinf(m):
        return 0.5
    k = min(max(k, 0.0), m)                      # a count of calling families cannot exceed the families that could call
    return (k + 0.5) / (m + 1.0)


def load_items(contigs_path, sample_sheet):
    """Contigs with a tier and a truth label of PLASMID or CHROMOSOME, joined to the isolate's genus and independence cluster."""
    sheet = {r.get("sample_id"): r for r in read_tsv_rows(sample_sheet, missing=list)}
    clusters, _ = sample_clusters(sample_sheet)
    items, seen = [], set()
    for row in read_tsv_rows(contigs_path, missing=list):
        truth = (row.get("truth_label") or "").strip().upper()
        tier = (row.get("tier") or "").strip()
        if truth not in ("PLASMID", "CHROMOSOME") or tier not in ("1", "2", "3"):
            continue
        sample = row.get("sample") or ""
        if (sample, row.get("contig") or "") in seen:
            raise ValueError(f"{contigs_path}: contig {row.get('contig')!r} of sample {sample!r} appears twice; a repeated row would count as two independent calibration points")
        seen.add((sample, row.get("contig") or ""))
        rep = (row.get("mob_rep_type") or "").strip()
        length = number(row.get("length"))
        depth = number(row.get("depth_ratio_to_chromosome"))
        items.append({
            "sample": sample, "contig": row.get("contig") or "", "tier": tier, "rule": row.get("rule_id") or "",
            "y": 1 if truth == "PLASMID" else 0,
            "has_rep": rep not in ("", "-", "none", "None"),
            "score": smoothed_share(row.get("n_families_plasmid"), row.get("n_families_eligible")),
            "genus": genus_of((sheet.get(sample) or {}).get("organism")),
            "cluster": clusters.get(sample, f"sample:{sample}"),
            "x1": math.log10(length) if length and length > 0 else 3.0,
            "x2": min(10.0, max(0.0, depth)) if depth is not None else 1.0,
        })
    items.sort(key=lambda it: (it["sample"], it["contig"]))
    return items


def choose_calibrator(train, gates):
    """Platt below the size gate, isotonic at or above it (and only with enough independent clusters); a one-class training set cannot be fitted and returns None."""
    ys = [it["y"] for it in train]
    if not ys or len(set(ys)) < 2:
        return None, "none"
    scores = [it["score"] for it in train]
    n_clusters = len({it["cluster"] for it in train})
    iso_points = gates.get("isotonic_min_points")
    use_iso = isinstance(iso_points, float) and len(train) >= iso_points and n_clusters >= gates["isotonic_min_clusters"]
    if use_iso:
        return ct.isotonic_fit(scores, ys), "isotonic"
    fit = ct.platt_fit(scores, ys)
    return (fit, "platt") if fit.get("converged") else (None, "none")


def tier_rows(items, gates, passes_gate):
    """The empirical precision of each tier and rule, overall and per genus, with a cluster-bootstrap interval; withheld below the gates."""
    rows = []
    strata = [("all", items)]
    for genus in sorted({it["genus"] for it in items}):
        strata.append((genus, [it for it in items if it["genus"] == genus]))
    for name, members in strata:
        keys = sorted({(it["tier"], "*") for it in members} | {(it["tier"], it["rule"]) for it in members})
        rep_hits = [it for it in members if it["has_rep"]]
        rep_precision = sum(it["y"] for it in rep_hits) / len(rep_hits) if rep_hits else None
        all_precision = sum(it["y"] for it in members) / len(members) if members else None
        for tier, rule in keys:
            sel = [it for it in members if it["tier"] == tier and (rule == "*" or it["rule"] == rule)]
            by_cluster = {}
            for it in sel:
                by_cluster.setdefault(it["cluster"], []).append(it["y"])
            row = {"stratum": name, "tier": tier, "rule_id": rule, "contigs": len(sel), "clusters": len(by_cluster), "plasmid": sum(it["y"] for it in sel),
                   "precision": None, "low": None, "high": None, "replicon_rule_contigs": len(rep_hits), "replicon_rule_precision": None, "all_tiered_precision": None}
            if not passes_gate:
                row.update(status="too_few_clusters", reason="the isolates are below the cluster or organism gate; counts only")
            elif len(sel) < gates["stratum_min_points"] and name != "all":
                row.update(status="withheld", reason=f"under {int(gates['stratum_min_points'])} contigs in this genus")
            else:
                boot = ct.cluster_bootstrap(by_cluster, lambda ys: sum(ys) / len(ys), resamples=BOOTSTRAP, seed=f"tier:{name}:{tier}:{rule}")
                row.update(precision=sum(it["y"] for it in sel) / len(sel), low=boot["low"], high=boot["high"], replicon_rule_precision=rep_precision,
                           all_tiered_precision=all_precision, status="ok", reason="" if boot["low"] is not None else "fewer than 2 clusters: no interval")
            rows.append(row)
    return rows


def _standardiser(train):
    stats = []
    for key in ("x1", "x2"):
        values = [it[key] for it in train]
        mean = sum(values) / len(values)
        sd = math.sqrt(sum((v - mean) ** 2 for v in values) / len(values)) or 1.0
        stats.append((mean, sd))
    return stats


def _point(it, stats):
    return ((it["x1"] - stats[0][0]) / stats[0][1], (it["x2"] - stats[1][0]) / stats[1][1])


def _ref_key(it):
    return hashlib.sha256(f"{it['sample']}\t{it['contig']}".encode("utf-8")).hexdigest()


def domain_model(train, quantile):
    """A deterministic reference subsample of the calibration contigs and the nearest-neighbour distance beyond which a contig is out of domain.

    The threshold is the `quantile` of the leave-one-out nearest-neighbour distances among the reference contigs themselves, so it says how far apart calibration contigs
    are from each other, not an arbitrary number."""
    stats = _standardiser(train)
    ref = sorted(train, key=_ref_key)[:NN_REFERENCE]
    points = [_point(it, stats) for it in ref]
    dists = []
    for i in range(min(NN_PROBES, len(points))):
        px, py = points[i]
        best = min((math.hypot(px - qx, py - qy) for j, (qx, qy) in enumerate(points) if j != i), default=None)
        if best is not None:
            dists.append(best)
    threshold = ct.percentile(dists, quantile) if dists else None
    return {"stats": stats, "points": points, "threshold": threshold, "work": len(points) * min(NN_PROBES, len(points))}


def nn_distance(model, it):
    px, py = _point(it, model["stats"])
    return min((math.hypot(px - qx, py - qy) for qx, qy in model["points"]), default=None)


def leave_one_genus_out(items, gates):
    """Out-of-fold probability for every contig: the calibrator never sees the contig's own genus, nor any cluster that holds a contig of that genus (purged)."""
    folds = {}
    work = 0
    for genus in sorted({it["genus"] for it in items}):
        test = [it for it in items if it["genus"] == genus]
        test_clusters = {it["cluster"] for it in test}
        train = [it for it in items if it["genus"] != genus and it["cluster"] not in test_clusters]
        overlap = {it["cluster"] for it in train} & test_clusters
        if overlap or any(it["genus"] == genus for it in train):
            raise ValueError(f"leakage in the fold for genus {genus!r}: shared clusters {sorted(overlap)}")
        n_train_clusters = len({it["cluster"] for it in train})
        model, kind = (None, "none")
        if n_train_clusters >= gates["isotonic_min_clusters"]:
            model, kind = choose_calibrator(train, gates)
        folds[genus] = {"test": test, "train_clusters": n_train_clusters, "model": model, "kind": kind,
                        "domain": domain_model(train, gates["domain_quantile"]) if model is not None else None}
        work += len(train)
    return folds, work


def score_rows(folds, gates):
    rows = []
    pooled_p, pooled_raw, pooled_y, pooled_genus = [], [], [], []
    for genus in sorted(folds):
        fold = folds[genus]
        test = fold["test"]
        clusters = len({it["cluster"] for it in test})
        row = {"genus": genus, "contigs": len(test), "clusters": clusters, "calibrator": fold["kind"], "train_clusters": fold["train_clusters"], "worst_genus": "no"}
        if fold["model"] is None:
            row.update(status="too_few_clusters", reason="not enough independent clusters outside this genus to fit a calibrator")
        elif len(test) < gates["stratum_min_points"]:
            row.update(status="withheld", reason=f"under {int(gates['stratum_min_points'])} contigs in this genus")
        else:
            ys = [it["y"] for it in test]
            raw = [it["score"] for it in test]
            cal = [ct.apply_calibrator(fold["model"], s) for s in raw]
            row.update(ece_raw=ct.ece(raw, ys), ece_calibrated=ct.ece(cal, ys), brier_raw=ct.brier(raw, ys), brier_calibrated=ct.brier(cal, ys), status="ok", reason="")
            pooled_p += cal
            pooled_raw += raw
            pooled_y += ys
            pooled_genus += [genus] * len(ys)
        rows.append(row)
    ok = [r for r in rows if r["status"] == "ok"]
    if ok:
        worst = max(ok, key=lambda r: (r["ece_calibrated"], r["genus"]))
        worst["worst_genus"] = "yes"
        rows.append({"genus": "ALL", "contigs": len(pooled_y), "clusters": sum(r["clusters"] for r in ok), "calibrator": "pooled out-of-fold", "train_clusters": "",
                     "ece_raw": ct.ece(pooled_raw, pooled_y), "ece_calibrated": ct.ece(pooled_p, pooled_y), "brier_raw": ct.brier(pooled_raw, pooled_y),
                     "brier_calibrated": ct.brier(pooled_p, pooled_y), "worst_genus": "", "status": "ok", "reason": ""})
    return rows


def contig_rows(folds, gates):
    rows = []
    band = gates["ambiguous_band"]
    for genus in sorted(folds):
        fold = folds[genus]
        for it in fold["test"]:
            row = {"sample": it["sample"], "contig": it["contig"], "tier": it["tier"], "genus": genus, "score": it["score"], "p_calibrated": None, "nn_distance": None}
            if fold["model"] is None:
                row["status"] = "too_few_clusters"
            else:
                p = ct.apply_calibrator(fold["model"], it["score"])
                dist = nn_distance(fold["domain"], it)
                limit = fold["domain"]["threshold"]
                row.update(p_calibrated=p, nn_distance=dist)
                if dist is not None and limit is not None and dist > limit:
                    row["status"] = "out_of_domain_uncalibrated"
                    row["p_calibrated"] = None
                elif abs(p - 0.5) < band:
                    row["status"] = "ambiguous"
                else:
                    row["status"] = "in_domain"
            rows.append(row)
    rows.sort(key=lambda r: (r["sample"], r["contig"]))
    return rows


def _fmt_rows(rows, fields):
    out = []
    for r in rows:
        out.append({k: (ct.fmt(v) if isinstance(v, float) else ("" if v is None else v)) for k, v in ((f, r.get(f)) for f in fields)})
    return out


def run(contigs_path, sample_sheet, out_prefix, gates=None):
    ct.require_files(contigs=contigs_path, sample_sheet=sample_sheet)
    gates = gates if gates is not None else ct.load_gates()
    items = load_items(contigs_path, sample_sheet)
    clusters = {it["cluster"] for it in items}
    genera = {it["genus"] for it in items}
    named_genera = genera - {"unknown"}               # contigs of "unknown" genus are not an organism: they cannot satisfy the organism gate
    passes = len(clusters) >= gates["min_clusters"] and len(named_genera) >= gates["min_organisms"]
    tiers = tier_rows(items, gates, passes)
    scores, contigs, work = [], [], 0
    if passes:
        folds, work = leave_one_genus_out(items, gates)
        scores = score_rows(folds, gates)
        contigs = contig_rows(folds, gates)
    else:
        scores = [{"genus": "ALL", "contigs": len(items), "clusters": len(clusters), "calibrator": "none", "train_clusters": "", "worst_genus": "", "status": "too_few_clusters",
                   "reason": f"{len(clusters)} independence cluster(s) in {len(named_genera)} named genus/genera; the gate is {int(gates['min_clusters'])} clusters and {int(gates['min_organisms'])} genera"}]
    write_tsv(out_prefix + ".tier_calibration.tsv", TIER_FIELDS, _fmt_rows(tiers, TIER_FIELDS))
    write_tsv(out_prefix + ".score_calibration.tsv", SCORE_FIELDS, _fmt_rows(scores, SCORE_FIELDS))
    write_tsv(out_prefix + ".tier_calibration_contigs.tsv", CONTIG_FIELDS, _fmt_rows(contigs, CONTIG_FIELDS))
    counts = {}
    for r in contigs:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    ct.write_model_card(
        out_prefix + ".tier_calibration.card.json", "consensus_calibration", VERSION,
        params={"score": "(families_plasmid + 0.5) / (families_eligible + 1)", "folds": "leave one genus out, clusters shared with the held-out genus purged",
                "bootstrap_resamples": BOOTSTRAP, "nn_reference": NN_REFERENCE, "nn_probes": NN_PROBES},
        seeds=["tier:<stratum>:<tier>:<rule>"], iterations=None, converged=None, work={"training_contig_visits": work, "contigs": len(items)},
        strata={"contigs": len(items), "clusters": len(clusters), "genera": len(genera), "named_genera": len(named_genera), "contig_status_counts": counts},
        gates={k: gates[k] for k in ("min_clusters", "min_organisms", "isotonic_min_points", "isotonic_min_clusters", "stratum_min_points", "ambiguous_band", "domain_quantile")},
        inputs={"contigs": contigs_path, "sample_sheet": sample_sheet}, contract_version=VERSION,
        status="ok" if passes else "too_few_clusters",
        notes="Descriptive. Reads no scorer and changes no score. Out-of-fold probabilities; a contig far from the calibration set gets no probability.")
    return {"items": len(items), "clusters": len(clusters), "genera": len(genera), "passes_gate": passes, "tiers": tiers, "scores": scores, "contigs": contigs}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--contigs", required=True, help="benchmark.consensus_contigs.tsv")
    parser.add_argument("--sample-sheet", required=True)
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    result = run(args.contigs, args.sample_sheet, args.out_prefix)
    state = "calibrated" if result["passes_gate"] else "withheld (too_few_clusters)"
    print(f"[consensus_calibration] {result['items']} labelled contig(s) in {result['clusters']} cluster(s), {result['genera']} genus/genera: {state} -> {args.out_prefix}.tier_calibration.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(ct.run_main(main, "consensus_calibration"))
