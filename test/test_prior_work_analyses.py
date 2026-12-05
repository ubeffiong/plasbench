#!/usr/bin/env python3
"""Tests for the post-hoc analyses: safeguard_ablation.py, evidence_status.py and contig_clustering.py.

Every expected value is worked out by hand or by an independent direct computation in this file.
"""

import csv
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
PYTHON_DIR = os.path.join(HERE, "..", "python")
sys.path.insert(0, PYTHON_DIR)

import contig_clustering as cc  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def close(a, b, tolerance=1e-4):
    return a is not None and b is not None and abs(float(a) - float(b)) <= tolerance


def table(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def run(script, *args):
    done = subprocess.run([sys.executable, os.path.join(PYTHON_DIR, script), *map(str, args)], capture_output=True, text=True)
    if done.returncode:
        print(done.stdout + done.stderr)
        raise SystemExit(f"{script} exited {done.returncode}")
    return done.stdout


def direct(pairs):
    """Homogeneity, completeness, NMI of [(truth, predicted)] unit items, written independently of the module."""
    n = len(pairs)

    def entropy(labels):
        counts = {}
        for label in labels:
            counts[label] = counts.get(label, 0) + 1
        return -sum(c / n * math.log(c / n) for c in counts.values())

    h_t, h_p, h_j = entropy([t for t, _ in pairs]), entropy([p for _, p in pairs]), entropy(pairs)
    mi = h_t + h_p - h_j
    return (mi / h_t if h_t else 1.0, mi / h_p if h_p else 1.0, 2 * mi / (h_t + h_p) if h_t + h_p else 1.0)


def labels_of(spec):
    """{contig: (length, label, plasmids)} -> the structure bin_agreement.read_labels returns."""
    return {c: {"length": n, "label": label, "plasmids": list(p)} for c, (n, label, p) in spec.items()}


LABELS = labels_of({"a": (3000, "PLASMID", ["p1"]), "b": (1000, "PLASMID", ["p1"]), "c": (2000, "PLASMID", ["p2"]),
                    "d": (4000, "CHROMOSOME", []), "e": (500, "SHORT", []), "f": (900, "UNPLACED", [])})


def metric(bins, weighting="count", scope="all_contigs", labels=LABELS):
    items, scored, excluded = cc.contig_items(labels, bins, scope)
    return cc.metrics_of(cc.statistics_of(items, weighting)), scored, excluded


def test_clustering_definitions():
    print("contig clustering definitions")
    values, scored, excluded = metric({"x": ["a", "b"], "y": ["c"]})
    check("exact bins score 1 on all three", all(close(values[m], 1) for m in cc.METRICS), values)
    check("short and unplaced contigs are excluded and counted", scored == 4 and excluded == 2)
    values, _, _ = metric({"x": ["a", "b", "c", "d"]})
    check("one bin for everything: complete, not homogeneous", close(values["completeness"], 1) and close(values["homogeneity"], 0), values)
    bins = {"x": ["a", "c"], "y": ["b"]}
    values, _, _ = metric(bins)
    expected = direct([("p1", "x"), ("p1", "y"), ("p2", "x"), (cc.CHROMOSOME, cc.CHROMOSOME)])
    check("a mixed split matches the direct computation", all(close(values[m], e) for m, e in zip(cc.METRICS, expected)), (values, expected))
    weighted, _, _ = metric(bins, "length")
    check("length weighting changes the value", not close(weighted["nmi"], values["nmi"]))
    scoped, scored, _ = metric(bins, scope="plasmid_involved")
    expected = direct([("p1", "x"), ("p1", "y"), ("p2", "x")])
    check("plasmid_involved drops unbinned chromosome", scored == 3 and close(scoped["nmi"], expected[2]), scoped)
    shared = labels_of({"a": (1000, "PLASMID", ["p1", "p2"])})
    items, _, _ = cc.contig_items(shared, {"x": ["a"]}, "all_contigs")
    check("a shared contig keeps its total weight", close(sum(i[2] for i in items), 1) and close(sum(i[3] for i in items), 1000))


def test_pooling():
    print("pooled statistics")
    first = cc.contig_items(LABELS, {"x": ["a", "c"], "y": ["b"]}, "all_contigs")[0]
    second = cc.contig_items(LABELS, {"x": ["a", "b"], "y": ["c", "d"]}, "all_contigs")[0]
    pooled = cc.metrics_of(cc.add([cc.statistics_of(first, "count"), cc.statistics_of(second, "count")]))
    unique = [((i, t), (i, p)) for i, items in enumerate((first, second)) for t, p, _, _ in items]
    expected = direct(unique)
    check("summed statistics equal pooling with per-isolate labels",
          all(close(pooled[m], e) for m, e in zip(cc.METRICS, expected)), (pooled, expected))


def test_perfect():
    print("perfect plasmids")
    check("exact contig sets are perfect", cc.perfect_plasmids(LABELS, {"x": ["a", "b"], "y": ["c"]}) == (2, 2))
    check("a missing or foreign contig is not", cc.perfect_plasmids(LABELS, {"x": ["a"], "y": ["c", "d"]}) == (0, 2))
    check("a short contig in a bin does not spoil it", cc.perfect_plasmids(LABELS, {"x": ["a", "b", "e"]}) == (1, 2))


SCORE_FIELDS = ["sample", "tool", "analysis_track", "precision", "recall", "f1", "strict_precision", "lw_bin_f1",
                "lw_bin_f1_strict", "lw_bin_f1_resolved_strict", "bin_f1", "bin_dissimilarity", "true_plasmid_count"]
SHEET_FIELDS = ["sample_id", "organism", "bioproject", "sample_origin"]
PROV_FIELDS = ["sample", "reference_tier", "evaluation_independence", "base_level_metrics_valid"]


def make_run(root, n_independent=24, n_dependent=24, synthetic=False):
    """mob_recon and plasbin_flow on independent isolates (A better) and dependent ones (B far better); plasbin_flow fails on four
    independent isolates, which only matters when failures score zero."""
    results, data = root / "results", root / "data"
    scores, sheet, provenance, status = [], [], [], []
    for index in range(n_independent + n_dependent):
        sample, independent = f"s{index:03d}", index < n_independent
        sheet.append({"sample_id": sample, "organism": "Escherichia coli", "bioproject": f"PRJ{index}",
                      "sample_origin": "synthetic" if synthetic else "clinical"})
        provenance.append({"sample": sample, "reference_tier": "1" if independent else "3",
                           "evaluation_independence": "independent" if independent else "dependent",
                           "base_level_metrics_valid": "yes" if independent else "no"})
        labels = [{"contig": "a", "length": 3000, "label": "PLASMID", "best_plasmid": "p1", "plasmids": "p1"},
                  {"contig": "b", "length": 1500, "label": "PLASMID", "best_plasmid": "p2", "plasmids": "p2"}]
        table(data / sample / "contig_labels.tsv", ["contig", "length", "label", "best_plasmid", "plasmids"], labels)
        for tool in ("mob_recon", "plasbin_flow"):
            failed = tool == "plasbin_flow" and index < 4
            status.append({"sample": sample, "tool": tool, "status": "failed" if failed else "completed",
                           "prediction_fasta": "", "reason": "exit_code=1" if failed else ""})
            if failed:
                continue
            if independent:
                value = 0.70 if tool == "mob_recon" else 0.80
            else:
                value = 0.20 if tool == "mob_recon" else 0.95
            scores.append({"sample": sample, "tool": tool, "analysis_track": "short_read", "precision": value, "recall": value,
                           "f1": value, "strict_precision": value, "lw_bin_f1": value, "lw_bin_f1_strict": value,
                           "bin_f1": value, "bin_dissimilarity": round(1 - value, 3), "true_plasmid_count": 2})
            bins = [{"bin_id": "x", "sequence_id": "a"}, {"bin_id": "y" if tool == "plasbin_flow" else "x", "sequence_id": "b"}]
            table(results / sample / f"pred_{tool}.bins.tsv", ["bin_id", "sequence_id"], bins)
    table(results / "scores.tsv", SCORE_FIELDS, scores)
    table(results / "tool_status.tsv", ["sample", "tool", "status", "prediction_fasta", "reason"], status)
    table(results / "samples.tsv", SHEET_FIELDS, sheet)
    table(results / "benchmark.truth_provenance.tsv", PROV_FIELDS, provenance)
    return results, data


def test_ablation():
    print("safeguard ablation")
    with tempfile.TemporaryDirectory() as tmp:
        results, _ = make_run(Path(tmp))
        run("safeguard_ablation.py", "--results-dir", results)
        rows = {r["variant"]: r for r in read(results / "benchmark.safeguard_ablation.tsv")
                if r["task"] == "binning_reconstruction"}
        full = rows["full_protocol"]
        # Independent isolates only, failures zero: B = 20 * 0.8 / 24 = 0.667 < A = 0.7.
        check("the full protocol uses the primary population", full["population"] == "primary" and full["n_isolates"] == "24", full)
        check("with failures scored zero the reliable tool leads", full["leader"] == "mob_recon", full["leader"])
        dropped = rows["without_failure_accounting"]
        check("dropping failures changes the leader",
              dropped["leader"] == "plasbin_flow" and dropped["leader_changed"] == "yes" and dropped["n_isolates"] == "20", dropped)
        unfiltered = rows["without_reference_filter"]
        check("using every reference changes the leader", unfiltered["leader"] == "plasbin_flow" and unfiltered["leader_changed"] == "yes", unfiltered)
        check("strict scoring is evaluated", rows["with_strict_scoring"]["status"] == "evaluated")
        judged = {(r["hypothesis"], r["task"]): r for r in read(results / "benchmark.hypothesis_outcomes.tsv")}
        check("H1 and H2 are supported on this fixture",
              judged[("H1", "binning_reconstruction")]["outcome"] == "supported"
              and judged[("H2", "binning_reconstruction")]["outcome"] == "supported", judged)
        check("outcomes carry the registration status", judged[("H1", "binning_reconstruction")]["registration_status"] == "confirmed")
    with tempfile.TemporaryDirectory() as tmp:
        results, _ = make_run(Path(tmp), n_independent=10, n_dependent=0)
        run("safeguard_ablation.py", "--results-dir", results)
        judged = read(results / "benchmark.hypothesis_outcomes.tsv")
        check("too few clusters: nothing is judged", judged and all(r["outcome"] == "not_assessable" for r in judged), judged[:2])
    with tempfile.TemporaryDirectory() as tmp:
        results, _ = make_run(Path(tmp), n_independent=24, n_dependent=0)
        run("safeguard_ablation.py", "--results-dir", results)
        judged = {(r["hypothesis"], r["task"]): r for r in read(results / "benchmark.hypothesis_outcomes.tsv")}
        h2 = judged[("H2", "binning_reconstruction")]
        check("every reference qualifies: H2 is not assessable, never not supported",
              h2["outcome"] == "not_assessable" and "already_qualifies" in h2["observed"], h2)


def test_evidence_status():
    print("evidence status")
    with tempfile.TemporaryDirectory() as tmp:
        results, data = make_run(Path(tmp), synthetic=True)
        run("evidence_status.py", "--results-dir", results, "--data-dir", data)
        claims = read(results / "benchmark.evidence_status.tsv")
        check("synthetic data supports no claim", claims and not any(c["supported"] == "yes" for c in claims), claims)
    with tempfile.TemporaryDirectory() as tmp:
        results, data = make_run(Path(tmp))
        board = [{"rank": "1", "analysis_track": "short_read", "task": "binning_reconstruction", "tool": "mob_recon",
                  "primary_status": "available", "n_ranking_clusters": "24", "ranking_ci_low": "0.7", "ranking_ci_high": "0.7",
                  "significant_vs_runner_up": "no", "ranking_warning": "", "leader_confirmed_strict": "yes"},
                 {"rank": "2", "analysis_track": "short_read", "task": "binning_reconstruction", "tool": "plasbin_flow",
                  "primary_status": "available", "n_ranking_clusters": "24", "ranking_ci_low": "0.5", "ranking_ci_high": "0.8",
                  "significant_vs_runner_up": "", "ranking_warning": "", "leader_confirmed_strict": ""}]
        table(results / "benchmark.leaderboard.tsv", list(board[0]), board)
        run("evidence_status.py", "--results-dir", results, "--data-dir", data)
        claims = {(c["claim"], c["scope"]): c for c in read(results / "benchmark.evidence_status.tsv")}
        scope = "short_read/binning_reconstruction"
        check("a ranking with 24 clusters is supported", claims[("ranking_with_uncertainty", scope)]["supported"] == "yes", claims)
        check("an unseparated leader is not claimed", claims[("leader_separated", scope)]["supported"] == "no")
        check("24 clusters support a species statement", claims[("species_statement", "Escherichia coli")]["supported"] == "yes")
        check("24 independent clusters support a statement for the independent reference group, 24 dependent ones for the other", claims[("reference_group_statement", "tier1_independent")]["supported"] == "yes"
              and ("reference_group_statement", "tier3") in claims, [k for k in claims if k[0] == "reference_group_statement"])
        check("no negative control, no false-positive claim", claims[("false_positive_behaviour", "run")]["supported"] == "no")
        check("missing manifest is not assessable", claims[("protocol_frozen", "run")]["supported"] == "not_assessable")
        check("missing predictions block rebuilding", claims[("independently_rebuildable", "run")]["supported"] == "no")
        check("a readable summary is written", "What this run's evidence supports" in
              (results / "benchmark.evidence_status.md").read_text(encoding="utf-8"))
        # A separated leader that strict scoring does not confirm is not claimed; a confirmed one is.
        # first under strict scoring is not enough: the strict paired test must separate the leader too (docs/decisions/2026-12-04-repeat-scoring.md)
        for confirmed, strict, expected in (("no", "True", "no"), ("yes", "True", "yes"), ("yes", "False", "no"), ("yes", "not_assessed", "not_assessable"), ("yes", "", "not_assessable")):
            board[0].update(significant_vs_runner_up="True", leader_confirmed_strict=confirmed, strict_significant_vs_runner_up=strict)
            table(results / "benchmark.leaderboard.tsv", list(board[0]), board)
            run("evidence_status.py", "--results-dir", results, "--data-dir", data)
            claims = {(c["claim"], c["scope"]): c for c in read(results / "benchmark.evidence_status.tsv")}
            check(f"leader separated, strict confirmation {confirmed}, strict test {strict or 'blank'}: claim {expected}", claims[("leader_separated", scope)]["supported"] == expected,
                  claims[("leader_separated", scope)])


def test_strict_agreement():
    print("strict agreement on the leaderboard")
    with tempfile.TemporaryDirectory() as tmp:
        results, _ = make_run(Path(tmp))
        rows = read(results / "scores.tsv")
        for row in rows:       # the registered endpoint favours plasbin_flow on independent isolates; strict scoring reverses it
            row["lw_bin_f1_strict"] = row["lw_bin_f1_resolved_strict"] = "0.9" if row["tool"] == "mob_recon" else "0.1"
        table(results / "scores.tsv", SCORE_FIELDS, rows)
        run("aggregate_results.py", "--scores", results / "scores.tsv", "--tool-status", results / "tool_status.tsv", "--sample-sheet",
            results / "samples.tsv", "--truth-provenance", results / "benchmark.truth_provenance.tsv", "--out-prefix", results / "benchmark")
        board = {r["tool"]: r for r in read(results / "benchmark.leaderboard.tsv")}
        leader = min(board.values(), key=lambda r: int(r["rank"]))
        other = next(r for r in board.values() if r is not leader)
        check("the strict metric is named and both tools have a strict rank",
              leader["strict_metric"] == "lw_bin_f1_resolved_strict" and {leader["strict_rank"], other["strict_rank"]} == {"1", "2"}, board)
        expected = "yes" if leader["tool"] == "mob_recon" else "no"
        check("the leader is confirmed only when it also leads strictly", leader["leader_confirmed_strict"] == expected and other["leader_confirmed_strict"] == "", board)
        note = "Do not name a best tool" in (results / "benchmark.leaderboard.md").read_text(encoding="utf-8")
        check("an unconfirmed leader is written into the leaderboard notes", note == (expected == "no"), expected)


def test_contig_run():
    print("contig clustering on a run")
    with tempfile.TemporaryDirectory() as tmp:
        results, data = make_run(Path(tmp))
        run("contig_clustering.py", "--results-dir", results, "--data-dir", data, "--bootstrap", "200")
        rows = read(results / "benchmark.contig_clustering.tsv")
        pick = {(r["tool"], r["taxon_group"], r["scope"], r["weighting"]): r for r in rows}
        good = pick[("plasbin_flow", "all", "all_contigs", "count")]
        merged = pick[("mob_recon", "all", "all_contigs", "count")]
        check("both tools are compared on the same isolates", good["n_isolates"] == merged["n_isolates"] == "48", (good, merged))
        check("failures are counted as unbinned", good["n_failed_as_unbinned"] == "4" and good["perfect_plasmids"] == "88", good)
        check("separate bins beat a merged bin within isolates",
              close(good["per_isolate_nmi"], 44 / 48) and close(merged["per_isolate_nmi"], 0), (good["per_isolate_nmi"], merged["per_isolate_nmi"]))
        check("pooled values exceed within-isolate values for the merging tool (between-isolate information)",
              float(merged["pooled_nmi"]) > 0.5, merged["pooled_nmi"])
        check("intervals bracket the estimate",
              float(good["pooled_nmi_ci_low"]) <= float(good["pooled_nmi"]) <= float(good["pooled_nmi_ci_high"]), good)
        check("species and published taxon groups are written",
              {"all", "Enterobacterales", "Escherichia coli"} <= {r["taxon_group"] for r in rows})
        agreement = {r["metric_family"]: r for r in read(results / "benchmark.metric_family_agreement.tsv")}
        check("the headline family compares with itself", agreement["headline_lw_bin_f1"]["kendall_tau_vs_headline"] == "1.0000", agreement)
        check("a disagreeing metric family is flagged",
              agreement["contig_nmi_count"]["leader"] == "plasbin_flow" and "plaseval_dissimilarity" in agreement, agreement)


if __name__ == "__main__":
    test_clustering_definitions()
    test_pooling()
    test_perfect()
    test_ablation()
    test_evidence_status()
    test_strict_agreement()
    test_contig_run()
    if FAILURES:
        print(f"PRIOR WORK ANALYSIS TESTS FAILED: {len(FAILURES)}")
        sys.exit(1)
    print("ALL PRIOR WORK ANALYSIS TESTS PASSED")
