#!/usr/bin/env python3
"""
latent_class_tools.py -- how often is each evidence family wrong, estimated without trusting any one of them? (descriptive; never a score, never a vote, never a weight)

A Dawid-Skene latent-class model over the per-contig votes of the independent evidence families (config/tool_families.tsv; a tool that repeats another's evidence adds no
family). Each family has a sensitivity (it votes plasmid when the contig is plasmid) and a specificity (it votes not-plasmid when it is not); the contig's true class is
latent. EM estimates both for every family and the probability that each contig is plasmid, from the votes alone.

What the estimate means, and does not:
  * It is conditional on the table it reads: benchmark.consensus_contigs.tsv holds only contigs that AT LEAST ONE tool called plasmid. A family's sensitivity here is its
    sensitivity among contigs somebody flagged, which is higher than its sensitivity among all plasmid contigs, and its specificity is among contigs somebody flagged.
    It ranks families by how they err on contested contigs; it is not a population error rate. The table and the model card say so.
  * It assumes the families err independently given the true class. Families that share a reference database do not; the pairwise residual test flags such a pair (and a
    pair of identical families is flagged at once). With fewer than latent_min_families families the model is not identifiable and is not fitted.
  * With few independence clusters it is withheld. On the shipped data (10 isolates, 4 bioprojects) every row says too_few_clusters, by design.
  * EM is deterministic here: a fixed start (the majority of the votes present, a tie is 0.5), counted iterations, MAP estimates with Beta(2,2) pseudo-counts so nothing is
    exactly 0 or 1, class 1 is always the one the families agree is plasmid (the classes are swapped if they came out reversed), and the maximised objective never decreases.

Where truth labels exist the estimate is checked against them: the true sensitivity and specificity of each family on the same contigs, the rank correlation of estimated and
true balanced accuracy across families, and the accuracy of the posterior beside the accuracy of the family majority.

    latent_class_tools.py --contigs results/benchmark.consensus_contigs.tsv --sample-sheet samples.tsv --out-prefix results/benchmark

Standard library only.
"""
import argparse
import math
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import calibration_tools as ct  # noqa: E402
from aggregate_results import sample_clusters  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402
from hidden_reference_validation import spearman  # noqa: E402
from plasbench_common import read_tsv_rows  # noqa: E402

VERSION = "1"
TOOL_FIELDS = ["family", "stratum", "votes", "clusters", "sensitivity", "specificity", "balanced_accuracy", "ba_low", "ba_high", "true_sensitivity", "true_specificity",
               "dependent_with", "scope", "status", "reason"]
CONTIG_FIELDS = ["sample", "contig", "stratum", "families_voting", "plasmid_votes", "p_plasmid", "majority_call", "truth_label", "status"]
PAIR_FIELDS = ["family_a", "family_b", "contigs", "agree_observed", "agree_expected", "z", "status"]
BANDS = (("lt5kb", 0, 5000), ("5to50kb", 5000, 50000), ("ge50kb", 50000, float("inf")))
MAX_ITER = 200
BOOT_ITER = 100
TOL = 1e-9
BOOTSTRAP = 40
SCOPE = "contigs that at least one tool called plasmid (conditional, not a population rate)"


def sigmoid(z):
    return ct.sigmoid(z)


def _vote_log_ratios(sens, spec):
    return math.log(sens / (1.0 - spec)), math.log((1.0 - sens) / spec)


def _objective(pi, sens, spec, votes):
    """Log-likelihood of the votes plus the Beta(2,2) log prior of every parameter: the quantity EM maximises."""
    total = math.log(pi) + math.log(1.0 - pi)
    for f in sens:
        total += math.log(sens[f]) + math.log(1.0 - sens[f]) + math.log(spec[f]) + math.log(1.0 - spec[f])
    for v in votes:
        a, b = math.log(pi), math.log(1.0 - pi)
        for f, x in v.items():
            if x:
                a += math.log(sens[f])
                b += math.log(1.0 - spec[f])
            else:
                a += math.log(1.0 - sens[f])
                b += math.log(spec[f])
        hi = max(a, b)
        total += hi + math.log(math.exp(a - hi) + math.exp(b - hi))
    return total


def fit(votes, families, shrink=None, shrink_m=20.0, max_iter=MAX_ITER, tol=TOL, trace_objective=False, min_voters=3):
    """Dawid-Skene EM for two classes. votes: list of {family: 0 or 1} (a missing family did not vote). Returns pi, sens, spec, q (P(plasmid) per contig), iterations, converged, objective trace.

    shrink = (pi0, sens0, spec0) pulls the estimates toward those values with `shrink_m` pseudo-observations (the length bands borrow from the pooled fit).

    Only contigs voted on by at least `min_voters` families (3: the least that can tell a wrong family from a right one) enter the M step. A contig with one or two voters
    cannot identify anyone's error, and counting it would confirm a family against its own vote and push every sensitivity and specificity up; such a contig still gets a
    posterior from the fitted parameters."""
    fit_votes = [v for v in votes if len(v) >= min_voters]
    n = len(fit_votes)
    q = []
    for v in votes:
        k = sum(v.values())
        q.append(0.5 if 2 * k == len(v) else (1.0 if 2 * k > len(v) else 0.0))
    pi, sens, spec, trace = 0.5, {}, {}, []
    iterations, converged = 0, False
    for iterations in range(1, max_iter + 1):
        pi_prev, sens_prev, spec_prev = pi, dict(sens), dict(spec)
        s1 = sum(qi for v, qi in zip(votes, q) if len(v) >= min_voters)
        pi = ((s1 + 1.0 + (shrink_m * shrink[0] if shrink else 0.0)) / (n + 2.0 + (shrink_m if shrink else 0.0)))
        num_s, den_s, num_p, den_p = ({f: 0.0 for f in families} for _ in range(4))
        for v, qi in zip(votes, q):
            if len(v) < min_voters:
                continue
            for f, x in v.items():
                den_s[f] += qi
                num_s[f] += qi * x
                den_p[f] += 1.0 - qi
                num_p[f] += (1.0 - qi) * (1 - x)
        for f in families:
            a0, b0 = ((shrink_m * shrink[1][f], shrink_m * shrink[2][f]) if shrink else (0.0, 0.0))
            sens[f] = (num_s[f] + 1.0 + a0) / (den_s[f] + 2.0 + (shrink_m if shrink else 0.0))
            spec[f] = (num_p[f] + 1.0 + b0) / (den_p[f] + 2.0 + (shrink_m if shrink else 0.0))
        if trace_objective:
            trace.append(_objective(pi, sens, spec, fit_votes))
        base = math.log(pi / (1.0 - pi))
        ratios = {f: _vote_log_ratios(sens[f], spec[f]) for f in families}
        q = []
        for v in votes:
            z = base + sum(ratios[f][0] if x else ratios[f][1] for f, x in v.items())
            q.append(sigmoid(z))
        change = max([abs(pi - pi_prev)] + [abs(sens[f] - sens_prev.get(f, 0.0)) for f in families] + [abs(spec[f] - spec_prev.get(f, 0.0)) for f in families])
        if change < tol:
            converged = True
            break
    swapped = False
    if sum(sens[f] + spec[f] - 1.0 for f in families) < 0:     # the classes came out reversed: class 1 must be the one the families call plasmid
        pi, sens, spec, q = 1.0 - pi, {f: 1.0 - spec[f] for f in families}, {f: 1.0 - sens[f] for f in families}, [1.0 - x for x in q]
        swapped = True
    return {"pi": pi, "sens": sens, "spec": spec, "q": q, "iterations": iterations, "converged": converged, "trace": trace, "swapped": swapped, "identifying": n}


def residual_dependence(votes, model, families, z_limit):
    """For every pair of families: how many contigs they agree on beside what independence given the class predicts, as a z score. A large positive z means they repeat each other."""
    rows = []
    for i, a in enumerate(families):
        for b in families[i + 1:]:
            obs = exp = var = 0.0
            m = 0
            sa, sb, pa, pb = model["sens"][a], model["sens"][b], model["spec"][a], model["spec"][b]
            same1 = sa * sb + (1 - sa) * (1 - sb)
            same0 = (1 - pa) * (1 - pb) + pa * pb
            for v, qi in zip(votes, model["q"]):
                if a in v and b in v:
                    m += 1
                    obs += 1.0 if v[a] == v[b] else 0.0
                    p = qi * same1 + (1.0 - qi) * same0
                    exp += p
                    var += p * (1.0 - p)
            z = (obs - exp) / math.sqrt(var) if var > 0 else 0.0
            status = "ok" if m else "withheld"
            if m and z > z_limit:
                status = "dependent"
            rows.append({"family_a": a, "family_b": b, "contigs": m, "agree_observed": obs, "agree_expected": exp, "z": z, "status": status})
    return rows


def band_of(length):
    for name, lo, hi in BANDS:
        if lo <= length < hi:
            return name
    return BANDS[-1][0]


def load_votes(contigs_path, sample_sheet):
    clusters, _ = sample_clusters(sample_sheet)
    items = []
    for row in read_tsv_rows(contigs_path, missing=list):
        plasmid = {f for f in (row.get("families_plasmid") or "").split(";") if f}
        other = {f for f in (row.get("families_not_plasmid") or "").split(";") if f}
        votes = {f: 1 for f in plasmid}
        votes.update({f: 0 for f in other if f not in plasmid})
        if not votes:
            continue
        try:
            length = float(row.get("length") or 0)
        except ValueError:
            length = 0.0
        truth = (row.get("truth_label") or "").strip().upper()
        sample = row.get("sample") or ""
        items.append({"sample": sample, "contig": row.get("contig") or "", "votes": votes, "stratum": band_of(length), "cluster": clusters.get(sample, f"sample:{sample}"),
                      "truth": 1 if truth == "PLASMID" else (0 if truth == "CHROMOSOME" else None)})
    items.sort(key=lambda it: (it["sample"], it["contig"]))
    return items


def true_rates(items, families):
    """The family's real sensitivity and specificity on the same contigs, where a truth label exists; the check the estimate has to pass before it sits beside a tool."""
    out = {}
    for f in families:
        tp = fn = tn = fp = 0
        for it in items:
            if it["truth"] is None or f not in it["votes"]:
                continue
            if it["truth"] == 1:
                tp += it["votes"][f]
                fn += 1 - it["votes"][f]
            else:
                tn += 1 - it["votes"][f]
                fp += it["votes"][f]
        out[f] = (tp / (tp + fn) if tp + fn else None, tn / (tn + fp) if tn + fp else None)
    return out


def cluster_interval(items, families, gates, seed, boot):
    """Percentile interval of each family's balanced accuracy over cluster-bootstrap refits."""
    by_cluster = {}
    for it in items:
        by_cluster.setdefault(it["cluster"], []).append(it)
    names = sorted(by_cluster)
    rng = random.Random(seed)
    draws = {f: [] for f in families}
    for _ in range(boot):
        resample = [it for name in (names[rng.randrange(len(names))] for _ in names) for it in by_cluster[name]]
        model = fit([it["votes"] for it in resample], families, max_iter=BOOT_ITER)
        for f in families:
            draws[f].append((model["sens"][f] + model["spec"][f]) / 2.0)
    return {f: (ct.percentile(v, 0.025), ct.percentile(v, 0.975)) if v else (None, None) for f, v in draws.items()}


def run(contigs_path, sample_sheet, out_prefix, gates=None, boot=BOOTSTRAP):
    ct.require_files(contigs=contigs_path, sample_sheet=sample_sheet)
    gates = gates if gates is not None else ct.load_gates()
    items = load_votes(contigs_path, sample_sheet)
    counts = {}
    for it in items:
        for f in it["votes"]:
            counts[f] = counts.get(f, 0) + 1
    families = sorted(f for f, c in counts.items() if c >= gates["latent_min_votes"])
    clusters = {it["cluster"] for it in items}
    tools, contigs, pairs = [], [], []
    state, reason = "ok", ""
    if len(clusters) < gates["min_clusters"]:
        state, reason = "too_few_clusters", f"{len(clusters)} independence cluster(s); the gate is {int(gates['min_clusters'])}"
    elif len(families) < gates["latent_min_families"]:
        state, reason = "underdetermined", f"{len(families)} family/families with at least {int(gates['latent_min_votes'])} votes; the model needs {int(gates['latent_min_families'])}"
    else:
        identifying = [it for it in items if sum(1 for f in it["votes"] if f in families) >= 3]
        split = sum(1 for it in identifying if len({x for f, x in it["votes"].items() if f in families}) > 1)
        if len(identifying) < gates["latent_min_votes"]:
            state, reason = "underdetermined", f"only {len(identifying)} contig(s) voted on by 3 or more families; at least {int(gates['latent_min_votes'])} are needed to tell a wrong family from a right one"
        elif split == 0:
            state, reason = "underdetermined", "the families never disagree, so their errors cannot be told apart from the truth; agreement is not accuracy"
    info = {"iterations": None, "converged": None, "swapped": None, "trace_monotone": None}
    validation = {}
    if state != "ok":
        for f in sorted(counts):
            tools.append({"family": f, "stratum": "all", "votes": counts[f], "clusters": len({it["cluster"] for it in items if f in it["votes"]}), "scope": SCOPE,
                          "status": state, "reason": reason})
    else:
        usable = [{**it, "votes": {f: x for f, x in it["votes"].items() if f in families}} for it in items]
        usable = [it for it in usable if it["votes"]]
        pooled = fit([it["votes"] for it in usable], families, trace_objective=len(usable) <= 20000)
        info.update(iterations=pooled["iterations"], converged=pooled["converged"], swapped=pooled["swapped"])
        trace = pooled["trace"]
        info["trace_monotone"] = all(b >= a - 1e-7 for a, b in zip(trace, trace[1:])) if trace else None
        dep = residual_dependence([it["votes"] for it in usable], pooled, families, gates["latent_dependence_z"])
        pairs = [dict(r) for r in dep]
        flagged = {f: sorted({(r["family_b"] if r["family_a"] == f else r["family_a"]) for r in dep if r["status"] == "dependent" and f in (r["family_a"], r["family_b"])}) for f in families}
        truth = true_rates(usable, families)
        intervals = cluster_interval(usable, families, gates, "latent:all", boot)
        for f in families:
            ts, tp_ = truth[f]
            ba = (pooled["sens"][f] + pooled["spec"][f]) / 2.0
            tools.append({"family": f, "stratum": "all", "votes": counts[f], "clusters": len({it["cluster"] for it in usable if f in it["votes"]}),
                          "sensitivity": pooled["sens"][f], "specificity": pooled["spec"][f], "balanced_accuracy": ba, "ba_low": intervals[f][0], "ba_high": intervals[f][1],
                          "true_sensitivity": ts, "true_specificity": tp_, "dependent_with": ";".join(flagged[f]), "scope": SCOPE,
                          "status": "dependent" if flagged[f] else "ok", "reason": "agrees with " + ", ".join(flagged[f]) + " beyond independence" if flagged[f] else ""})
        shrink = (pooled["pi"], pooled["sens"], pooled["spec"])
        posterior = {}
        for band, _, _ in BANDS:
            members = [it for it in usable if it["stratum"] == band]
            if len(members) < gates["latent_min_votes"]:
                tools.append({"family": "*", "stratum": band, "votes": len(members), "scope": SCOPE, "status": "withheld",
                              "reason": f"under {int(gates['latent_min_votes'])} contigs in this length band"})
                continue
            m = fit([it["votes"] for it in members], families, shrink=shrink, shrink_m=gates["latent_shrink_m"])
            for it, qi in zip(members, m["q"]):
                posterior[(it["sample"], it["contig"])] = qi
            for f in families:
                n_f = sum(1 for it in members if f in it["votes"])
                tools.append({"family": f, "stratum": band, "votes": n_f, "sensitivity": m["sens"][f], "specificity": m["spec"][f],
                              "balanced_accuracy": (m["sens"][f] + m["spec"][f]) / 2.0, "scope": SCOPE, "status": "ok" if n_f >= gates["latent_min_votes"] else "withheld",
                              "reason": "" if n_f >= gates["latent_min_votes"] else f"under {int(gates['latent_min_votes'])} votes in this band"})
        correct_post = correct_major = n_truth = 0
        for it, qi in zip(usable, pooled["q"]):
            p = posterior.get((it["sample"], it["contig"]), qi)
            k = sum(it["votes"].values())
            major = 1 if 2 * k > len(it["votes"]) else 0
            contigs.append({"sample": it["sample"], "contig": it["contig"], "stratum": it["stratum"], "families_voting": len(it["votes"]), "plasmid_votes": k, "p_plasmid": p,
                            "majority_call": "plasmid" if major else "not_plasmid", "truth_label": "" if it["truth"] is None else ("PLASMID" if it["truth"] else "CHROMOSOME"),
                            "status": "ambiguous" if abs(p - 0.5) < gates["ambiguous_band"] else "ok"})
            if it["truth"] is not None:
                n_truth += 1
                correct_post += int((p >= 0.5) == bool(it["truth"]))
                correct_major += int(bool(major) == bool(it["truth"]))
        est = [(pooled["sens"][f] + pooled["spec"][f]) / 2.0 for f in families]
        real = [(truth[f][0] + truth[f][1]) / 2.0 if None not in truth[f] else None for f in families]
        pairs_ok = [(a, b) for a, b in zip(est, real) if b is not None]
        validation = {"contigs_with_truth": n_truth,
                      "posterior_accuracy": correct_post / n_truth if n_truth else None, "family_majority_accuracy": correct_major / n_truth if n_truth else None,
                      "spearman_estimated_vs_true_balanced_accuracy": spearman([a for a, _ in pairs_ok], [b for _, b in pairs_ok]) if len(pairs_ok) >= 3 else None,
                      "mean_abs_error_sensitivity": (sum(abs(pooled["sens"][f] - truth[f][0]) for f in families if truth[f][0] is not None) /
                                                      max(1, sum(1 for f in families if truth[f][0] is not None))) if n_truth else None}
    write_tsv(out_prefix + ".latent_class_tools.tsv", TOOL_FIELDS, _fmt(tools, TOOL_FIELDS))
    write_tsv(out_prefix + ".latent_class_contigs.tsv", CONTIG_FIELDS, _fmt(contigs, CONTIG_FIELDS))
    write_tsv(out_prefix + ".latent_class_pairs.tsv", PAIR_FIELDS, _fmt(pairs, PAIR_FIELDS))
    ct.write_model_card(
        out_prefix + ".latent_class.card.json", "latent_class_tools", VERSION,
        params={"model": "Dawid-Skene, two classes, Beta(2,2) pseudo-counts", "start": "majority of the votes present (tie = 0.5)", "bands": [b[0] for b in BANDS],
                "bootstrap_resamples": boot, "scope": SCOPE},
        seeds=["latent:all"], iterations=info["iterations"], converged=info["converged"],
        work={"max_iter": MAX_ITER, "bootstrap_max_iter": BOOT_ITER, "class_swapped": info["swapped"], "objective_non_decreasing": info["trace_monotone"], "validation": validation},
        strata={"contigs_with_votes": len(items), "clusters": len(clusters), "families": families},
        gates={k: gates[k] for k in ("min_clusters", "latent_min_families", "latent_min_votes", "latent_dependence_z", "latent_shrink_m", "ambiguous_band")},
        inputs={"contigs": contigs_path, "sample_sheet": sample_sheet}, contract_version=VERSION, status=state, notes=reason or SCOPE)
    return {"status": state, "reason": reason, "families": families, "tools": tools, "contigs": contigs, "pairs": pairs, "info": info, "validation": validation, "items": len(items)}


def _fmt(rows, fields):
    return [{k: (ct.fmt(v) if isinstance(v, float) else ("" if v is None else v)) for k, v in ((f, r.get(f)) for f in fields)} for r in rows]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--contigs", required=True, help="benchmark.consensus_contigs.tsv")
    parser.add_argument("--sample-sheet", required=True)
    parser.add_argument("--out-prefix", required=True)
    parser.add_argument("--bootstrap", type=int, default=BOOTSTRAP, help="cluster-bootstrap refits for the balanced-accuracy intervals")
    args = parser.parse_args(argv)
    result = run(args.contigs, args.sample_sheet, args.out_prefix, boot=args.bootstrap)
    print(f"[latent_class_tools] {result['items']} contig(s) with votes, {len(result['families'])} family/families: {result['status']}"
          f"{' (' + result['reason'] + ')' if result['reason'] else ''} -> {args.out_prefix}.latent_class_tools.tsv")
    return 0


if __name__ == "__main__":
    sys.exit(ct.run_main(main, "latent_class_tools"))
