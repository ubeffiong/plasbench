#!/usr/bin/env python3
"""irt_rank.py: rank posteriors recover a known order, stay uncertain when tools are equal, tolerate missing cells and are calibrated."""
import csv
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "irt_rank.py")
sys.path.insert(0, os.path.join(ROOT, "python"))
import irt_rank  # noqa: E402


def simulate(rng, abilities, n_samples, noise=0.03, easiness_sd=0.1, missing=None):
    cells = {}
    for s in range(n_samples):
        e = rng.gauss(0, easiness_sd)
        for tool, a in abilities.items():
            if missing and (tool, s) in missing:
                continue
            cells[(tool, f"s{s:02d}")] = 0.6 + a + e + rng.gauss(0, noise)
    return cells


def write_inputs(tmp, cells, cluster_of=None):
    scores = os.path.join(tmp, "scores.tsv")
    with open(scores, "w") as fh:
        fh.write("sample\ttool\tanalysis_track\tf1\n")
        for (tool, sample), v in sorted(cells.items()):
            fh.write(f"{sample}\t{tool}\tshort_read\t{v}\n")
    sheet = None
    if cluster_of:
        sheet = os.path.join(tmp, "sheet.tsv")
        with open(sheet, "w") as fh:
            fh.write("sample_id\tbioproject\n" + "".join(f"{s}\t{c}\n" for s, c in cluster_of.items()))
    return scores, sheet


def run(tmp, cells, cluster_of=None, *extra):
    scores, sheet = write_inputs(tmp, cells, cluster_of)
    outs = [os.path.join(tmp, n) for n in ("rank.tsv", "pairs.tsv", "iso.tsv")]
    args = [sys.executable, SCRIPT, "--scores", scores, "--rank-out", outs[0], "--pairs-out", outs[1], "--isolates-out", outs[2],
            "--distribution-out", os.path.join(tmp, "dist.tsv"),
            "--draws", "600", "--burn", "300", *extra]
    if sheet:
        args += ["--sample-sheet", sheet]
    done = subprocess.run(args, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    read = lambda p: list(csv.DictReader(open(p, newline=""), delimiter="\t"))  # noqa: E731
    return [read(p) for p in outs]


def main():
    ok = True

    def check(label, good):
        nonlocal ok
        print(f"  {label}: {'PASS' if good else 'FAIL'}")
        ok &= bool(good)

    rng = random.Random(11)
    with tempfile.TemporaryDirectory() as tmp:
        # --- well separated tools, 8 isolates each in its own cluster
        abilities = {"A": 0.20, "B": 0.05, "C": -0.08, "D": -0.20}
        cells = simulate(rng, abilities, 8)
        rank, pairs, iso = run(tmp, cells)
        by = {r["tool"]: r for r in rank}
        check("the best tool is best with probability near 1", float(by["A"]["p_best"]) > 0.95)
        check("expected ranks follow the true order", [float(by[t]["expected_rank"]) for t in "ABCD"] == sorted(float(by[t]["expected_rank"]) for t in "ABCD"))
        check("the top tool's rank interval is 1 to 1", (by["A"]["rank_lo"], by["A"]["rank_hi"]) == ("1", "1"))
        check("ability means are centred on zero", abs(sum(float(r["ability_mean"]) for r in rank)) < 1e-6)
        check("eight clusters is enough: status exploratory", all(r["status"] == "exploratory" for r in rank))
        p = {(r["tool_a"], r["tool_b"]): float(r["p_a_above_b"]) for r in pairs}
        check("A above D with probability near 1", p[("A", "D")] > 0.99)
        check("every pair is listed once", len(pairs) == 6)
        dist = list(csv.DictReader(open(os.path.join(tmp, "dist.tsv"), newline=""), delimiter="\t"))
        check("the rank distribution has every tool at every rank", len(dist) == 16)
        check("each tool's rank probabilities add to 1", all(abs(sum(float(d["probability"]) for d in dist if d["tool"] == t) - 1) < 0.001 for t in "ABCD"))
        check("its rank-1 share is the probability of being best", all(d["probability"] == by[d["tool"]]["p_best"] for d in dist if d["rank"] == "1"))

        # --- tools with the same ability: nobody should look clearly best
        same = simulate(random.Random(5), {"A": 0.0, "B": 0.0, "C": 0.0}, 8)
        rank, pairs, _ = run(tmp, same)
        probs = [float(r["p_best"]) for r in rank]
        check("equal tools: no tool is clearly best", max(probs) < 0.8)
        check("equal tools: the probabilities of being best add to 1", abs(sum(probs) - 1) < 0.01)

        # --- missing cells: tool D was only run on half of the isolates
        missing = {("D", s) for s in range(0, 8, 2)}
        rank, _, _ = run(tmp, simulate(random.Random(3), abilities, 8, missing=missing))
        by = {r["tool"]: r for r in rank}
        check("a tool run on half the isolates is still last", float(by["D"]["expected_rank"]) > float(by["C"]["expected_rank"]) > float(by["A"]["expected_rank"]))
        check("the isolate count per tool is reported", by["D"]["isolates"] == "4" and by["A"]["isolates"] == "8")

        # --- few clusters are labelled as such
        cluster = {f"s{s:02d}": "PRJ1" if s < 4 else "PRJ2" for s in range(8)}
        rank, _, _ = run(tmp, simulate(random.Random(3), abilities, 8), cluster)
        check("two clusters give too_few_clusters", all(r["status"] == "too_few_clusters" for r in rank) and all(r["clusters"] == "2" for r in rank))

        # --- difficulty and informativeness
        rows = {}
        for s in range(8):
            for tool, a in abilities.items():
                rows[(tool, f"s{s:02d}")] = (0.30 if s == 0 else 0.9) + a + rng.gauss(0, 0.01)
        for tool in abilities:
            rows[(tool, "s07")] = 0.7  # every tool scores the same here
        _, _, iso = run(tmp, rows)
        diff = {r["sample"]: float(r["difficulty_mean"]) for r in iso}
        info = {r["sample"]: float(r["informativeness"]) for r in iso}
        check("the isolate every tool scored low on is the hardest", max(diff, key=diff.get) == "s00")
        check("an isolate every tool scores the same on has no informativeness", info["s07"] < 1e-9 and info["s00"] > 0.1)

        # --- same seed, same output; another seed differs only a little
        a = run(tmp, cells, None, "--seed", "4")[0]
        b = run(tmp, cells, None, "--seed", "4")[0]
        check("the same seed gives the same table", a == b)

    # --- calibration: 90% intervals for the (centred) abilities cover about 90% of the time
    cover = total = 0
    for k in range(30):
        r = random.Random(1000 + k)
        truth = {t: r.gauss(0, 0.1) for t in "ABCD"}
        centre = sum(truth.values()) / 4
        cells = simulate(r, truth, 10, noise=0.05, easiness_sd=0.1)
        tools, samples = sorted(truth), sorted({s for _t, s in cells})
        ability, _ = irt_rank.fit(cells, tools, samples, {s: s for s in samples}, draws=400, burn=200, seed=k)
        for t in tools:
            d = sorted(ability[t])
            lo, hi = irt_rank.quantile(d, 0.05), irt_rank.quantile(d, 0.95)
            cover += lo <= truth[t] - centre <= hi
            total += 1
    check(f"the 90% credible intervals cover the true abilities {cover}/{total} of the time (at least 80%)", cover / total >= 0.80)

    print("ALL IRT RANK CHECKS PASSED" if ok else "IRT RANK CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
