#!/usr/bin/env python3
"""
conformal_confidence.py -- a reference-free reliability bound for a reconstruction, calibrated on isolates that DO have a reference (descriptive; never a score, never a vote)

Split conformal prediction of a loss. For a unit (a bin, a tier-1 set, a plasmid) a reference-free predictor gives `predicted`, the loss it expects (0 = perfect, 1 = worst);
on the calibration isolates the loss was also measured against the reference (`observed`). The signed residual `observed - predicted` of the calibration units has an
empirical quantile q, and for a new unit of the same kind, drawn like the calibration units,

    P( loss <= predicted + q ) >= 1 - alpha                      (marginal coverage; alpha = conformal_alpha)

so `reliability_lower_bound = 1 - min(1, predicted + q)`. The quantile is exact: the k-th smallest residual with k = ceil((n + 1)(1 - alpha)). When k > n there is no finite
quantile, the stratum cannot make the claim, and nothing is reported for it (it is NOT capped at the largest residual, which would claim coverage the data cannot give).

Mondrian strata (taxon_group, sequencing_mode, size_class) give a separate quantile to each kind of unit. A stratum supplies a quantile only with at least
conformal_stratum_min_units units AND conformal_stratum_min_clusters independence clusters (units of one cluster are not independent) AND a finite quantile. A unit whose
stratum fails falls back, in order, to (taxon_group, sequencing_mode), then taxon_group, then all units, and takes the FIRST that itself passes: status low_support_backoff. A taxon group with no calibration unit at all gets no fallback to the pooled strata (out_of_domain_uncalibrated): the pooled bound would describe other taxa.
When none passes the status is out_of_domain_uncalibrated and there is no number. In domain means the unit's own stratum passed.

What the statement is and is not: marginal over units drawn like the calibration set, not conditional on this unit, and only as exchangeable as the calibration units are
(clusters and strata are the protection, not a proof). The wording is "of held-out units with a reported reliability of at least X, at least X were correct under the stated
conditions". A held-out table, if given, audits that: per stratum the observed coverage against 1 - alpha with a binomial standard error, `stale` when it is off by more than
conformal_coverage_se standard errors, and a claim only with at least conformal_min_units held-out units. Not built: cross-conformal for few clusters (the predictor is
supplied here, not fitted here, so there is nothing to refit per fold); with few clusters the answer is withheld instead.

    conformal_confidence.py --calibration cal.tsv --targets units.tsv [--heldout heldout.tsv] --out-prefix results/benchmark
      cal.tsv, heldout.tsv   unit, cluster, taxon_group, sequencing_mode, size_class, predicted, observed
      units.tsv              unit, taxon_group, sequencing_mode, size_class, predicted

Standard library only.
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibration_tools as ct  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from plasbench_common import number, read_tsv_rows  # noqa: E402

VERSION = "1"
RISK_FIELDS = ["unit", "stratum", "used_stratum", "status", "calibration_units", "calibration_clusters", "q_hat", "predicted_loss", "upper_bound_loss", "reliability_lower_bound",
               "statement"]
COVERAGE_FIELDS = ["stratum", "heldout_units", "heldout_clusters", "nominal", "observed_coverage", "se", "z", "claim_allowed", "status", "reason"]
ALL = "all"


def exact_quantile(residuals, alpha):
    """The k-th smallest of n residuals, k = ceil((n + 1)(1 - alpha)); None (infinite) when k > n or there are no residuals."""
    n = len(residuals)
    if n == 0:
        return None
    k = math.ceil(round((n + 1) * (1.0 - alpha), 9))
    if k > n:
        return None
    return sorted(residuals)[max(k, 1) - 1]


def chain(taxon, mode, size):
    """The stratum and its ancestors, most specific first."""
    return [(taxon, mode, size), (taxon, mode, ALL), (taxon, ALL, ALL), (ALL, ALL, ALL)]


def name(stratum):
    return "/".join(stratum)


def build_strata(cal_rows):
    """{stratum: [(residual, cluster)]} for every stratum and every ancestor of every calibration unit."""
    out = {}
    for r in cal_rows:
        res = r["observed"] - r["predicted"]
        for s in chain(r["taxon"], r["mode"], r["size"]):
            out.setdefault(s, []).append((res, r["cluster"]))
    return out


def stratum_quantile(items, gates, alpha):
    """(q_hat or None, n_units, n_clusters, passes) for one stratum under the gates."""
    n = len(items)
    clusters = len({c for _, c in items})
    q = exact_quantile([r for r, _ in items], alpha)
    passes = n >= gates["conformal_stratum_min_units"] and clusters >= gates["conformal_stratum_min_clusters"] and q is not None
    return q, n, clusters, passes


def taxon_known(strata, taxon):
    """True when the calibration set holds at least one unit of this taxon group. A taxon the calibration set never saw gets no bound from the pooled strata: a statement
    about 'units like these' would be about a population nobody calibrated on."""
    return bool(strata.get((taxon, ALL, ALL)))


def reliability(unit, strata, gates, alpha):
    """The reliability row of one unit: its own stratum if it passes, else the first ancestor that does, else nothing."""
    own = chain(unit["taxon"], unit["mode"], unit["size"])
    if not taxon_known(strata, unit["taxon"]):
        return {"unit": unit["unit"], "stratum": name(own[0]), "predicted_loss": unit["predicted"], "used_stratum": "", "status": "out_of_domain_uncalibrated",
                "calibration_units": 0, "calibration_clusters": 0,
                "statement": f"taxon group {unit['taxon']!r} has no calibration units; no reliability is claimed from other taxa"}
    row = {"unit": unit["unit"], "stratum": name(own[0]), "predicted_loss": unit["predicted"]}
    for level, s in enumerate(own):
        q, n, k, ok = stratum_quantile(strata.get(s, []), gates, alpha)
        if not ok:
            continue
        upper = min(1.0, max(0.0, unit["predicted"] + q))
        status = "in_domain" if level == 0 else "low_support_backoff"
        row.update(used_stratum=name(s), status=status, calibration_units=n, calibration_clusters=k, q_hat=q, upper_bound_loss=upper, reliability_lower_bound=1.0 - upper,
                   statement=(f"empirically calibrated: of units like these with a reported reliability of at least {1.0 - upper:.2f}, at least {100 * (1.0 - alpha):g}% "
                              f"were that reliable (marginal; {n} calibration units in {k} clusters; stratum {name(s)})"))
        return row
    row.update(used_stratum="", status="out_of_domain_uncalibrated", calibration_units=0, calibration_clusters=0,
               statement="no stratum has enough calibration units and clusters for a finite quantile; no reliability is claimed")
    return row


def coverage_rows(heldout, strata, gates, alpha):
    """Held-out coverage per stratum against 1 - alpha. A stratum is audited with the quantile it would be served with (its own, else the first passing ancestor)."""
    groups = {}
    for r in heldout:
        groups.setdefault((r["taxon"], r["mode"], r["size"]), []).append(r)
        groups.setdefault((r["taxon"], r["mode"], ALL), []).append(r)
        groups.setdefault((r["taxon"], ALL, ALL), []).append(r)
        groups.setdefault((ALL, ALL, ALL), []).append(r)
    rows = []
    for s in sorted(groups):
        members = groups[s]
        served = None
        for t in (chain(*s) if taxon_known(strata, s[0]) else []):
            q, _, _, ok = stratum_quantile(strata.get(t, []), gates, alpha)
            if ok:
                served = q
                break
        n = len(members)
        row = {"stratum": name(s), "heldout_units": n, "heldout_clusters": len({r["cluster"] for r in members}), "nominal": 1.0 - alpha}
        if served is None:
            row.update(status="out_of_domain_uncalibrated", claim_allowed="no", reason="no calibrated quantile serves this stratum")
        else:
            cov = sum(1 for r in members if r["observed"] <= r["predicted"] + served) / n
            se = math.sqrt(max(cov * (1.0 - cov), (1.0 - alpha) * alpha / 4.0) / n)   # never zero: a perfect observed rate still has sampling error
            z = (cov - (1.0 - alpha)) / se
            clusters = row["heldout_clusters"]
            allowed = n >= gates["conformal_min_units"] and clusters >= gates["conformal_stratum_min_clusters"]
            under = z < -gates["conformal_coverage_se"]
            row.update(observed_coverage=cov, se=se, z=z, claim_allowed="yes" if allowed else "no",
                       status="stale" if under else ("ok" if allowed else "too_few_units"),
                       reason=("coverage is below nominal by more than the allowed standard errors" if under else
                               ("" if allowed else f"under {int(gates['conformal_min_units'])} held-out units or {int(gates['conformal_stratum_min_clusters'])} clusters: no coverage claim")))
        rows.append(row)
    return rows


def read_units_counted(path, with_observed):
    """(rows, skipped): a row with a missing or non-numeric `predicted` (or `observed`) is counted in `skipped`, never silently dropped; a number outside [0, 1] (a loss is a
    fraction) or a duplicate unit id raises ValueError, because either would bend the quantile without a trace."""
    rows, skipped, seen = [], 0, set()
    for r in read_tsv_rows(path, missing=list):
        pred = number(r.get("predicted"))
        obs = number(r.get("observed")) if with_observed else None
        if pred is None or (with_observed and obs is None) or pred != pred or (obs is not None and obs != obs):
            skipped += 1
            continue
        for label, v in (("predicted", pred), ("observed", obs)):
            if v is not None and not 0.0 <= v <= 1.0:
                raise ValueError(f"{path}: unit {r.get('unit', '')!r} has {label} = {v} outside [0, 1]")
        unit = (r.get("unit") or "").strip()
        if unit in seen:
            raise ValueError(f"{path}: unit {unit!r} appears twice; a repeated unit would count as two independent calibration points")
        seen.add(unit)
        rows.append({"unit": unit, "cluster": (r.get("cluster") or "").strip() or f"unit:{unit}", "taxon": (r.get("taxon_group") or "unknown").strip().lower() or "unknown",
                     "mode": (r.get("sequencing_mode") or "unknown").strip().lower() or "unknown", "size": (r.get("size_class") or "unknown").strip().lower() or "unknown",
                     "predicted": pred, "observed": obs})
    rows.sort(key=lambda r: r["unit"])
    return rows, skipped


def read_units(path, with_observed):
    return read_units_counted(path, with_observed)[0]


def check_disjoint(cal, heldout):
    """The held-out audit is only an audit when the held-out units share no unit and no cluster with the calibration set; otherwise coverage is inflated by leakage."""
    shared_units = {r["unit"] for r in cal} & {r["unit"] for r in heldout}
    shared_clusters = {r["cluster"] for r in cal} & {r["cluster"] for r in heldout}
    if shared_units or shared_clusters:
        raise ValueError(f"held-out set overlaps the calibration set (units {sorted(shared_units)[:3]}, clusters {sorted(shared_clusters)[:3]}): the coverage audit would be inflated")


def _fmt(rows, fields):
    return [{k: (ct.fmt(v) if isinstance(v, float) else ("" if v is None else v)) for k, v in ((f, r.get(f)) for f in fields)} for r in rows]


def run(cal_path, targets_path, out_prefix, heldout_path=None, gates=None):
    ct.require_files(calibration=cal_path, targets=targets_path, heldout=heldout_path)
    gates = gates if gates is not None else ct.load_gates()
    alpha = gates["conformal_alpha"]
    cal, skipped_cal = read_units_counted(cal_path, True)
    targets, skipped_targets = read_units_counted(targets_path, False)
    heldout, skipped_heldout = read_units_counted(heldout_path, True) if heldout_path else ([], 0)
    check_disjoint(cal, heldout)
    strata = build_strata(cal)
    risk = [reliability(u, strata, gates, alpha) for u in targets]
    cover = coverage_rows(heldout, strata, gates, alpha) if heldout_path else []
    write_tsv(out_prefix + ".conformal_risk.tsv", RISK_FIELDS, _fmt(risk, RISK_FIELDS))
    write_tsv(out_prefix + ".conformal_coverage.tsv", COVERAGE_FIELDS, _fmt(cover, COVERAGE_FIELDS))
    counts = {}
    for r in risk:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    ct.write_model_card(
        out_prefix + ".conformal.card.json", "conformal_confidence", VERSION,
        params={"method": "split conformal, signed residual observed - predicted, exact k-th order statistic, Mondrian strata with ancestor backoff", "alpha": alpha,
                "strata": "taxon_group/sequencing_mode/size_class", "not_built": "cross-conformal"},
        seeds=[], work={"calibration_units": len(cal), "targets": len(targets), "strata": len(strata), "rows_skipped_unreadable": skipped_cal + skipped_targets + skipped_heldout},
        strata={"status_counts": counts, "calibration_clusters": len({r["cluster"] for r in cal})},
        gates={k: gates[k] for k in ("conformal_alpha", "conformal_min_units", "conformal_stratum_min_units", "conformal_stratum_min_clusters", "conformal_coverage_se")},
        inputs={"calibration": cal_path, "targets": targets_path, **({"heldout": heldout_path} if heldout_path else {})}, contract_version=VERSION,
        status="ok" if any(r["status"] in ("in_domain", "low_support_backoff") for r in risk) else "withheld",
        notes="Marginal coverage over units drawn like the calibration set; never described as guaranteed precision.")
    return {"risk": risk, "coverage": cover, "counts": counts, "strata": strata}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--calibration", required=True)
    parser.add_argument("--targets", required=True)
    parser.add_argument("--heldout")
    parser.add_argument("--out-prefix", required=True)
    args = parser.parse_args(argv)
    result = run(args.calibration, args.targets, args.out_prefix, args.heldout)
    print(f"[conformal_confidence] {len(result['risk'])} unit(s): {', '.join(f'{k}={v}' for k, v in sorted(result['counts'].items())) or 'none'} -> {args.out_prefix}.conformal_risk.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(ct.run_main(main, "conformal_confidence"))
