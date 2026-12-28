#!/usr/bin/env python3
"""truth_ledger.py: tiers, consensus, disagreement, variants for the scorer and reviewer agreement, by hand-computed cases."""
import csv
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "truth_ledger.py")
HEAD = "sample_id\treplicon_id\treviewer\tdecided_utc\tsequence_present\tplasmid_status\ttopology\tambiguity_flags\ttechnologies\tindependent_technologies\tnotes\n"


def row(sample, rep, reviewer, seq="confirmed", status="plasmid", topo="closed_circular", flags="none", tech="illumina,nanopore", ind=2, when="2026-12-28T10:00:00Z"):
    return f"{sample}\t{rep}\t{reviewer}\t{when}\t{seq}\t{status}\t{topo}\t{flags}\t{tech}\t{ind}\t\n"


def run(tmp, rows, *extra):
    ledger = os.path.join(tmp, "ledger.tsv")
    outs = [os.path.join(tmp, n) for n in ("t.tsv", "v.tsv", "a.tsv")]
    for stale in outs:
        if os.path.isfile(stale):
            os.remove(stale)
    with open(ledger, "w") as fh:
        fh.write(HEAD + "".join(rows))
    done = subprocess.run([sys.executable, SCRIPT, "--ledger", ledger, "--out", outs[0], "--variants-out", outs[1], "--agreement-out", outs[2], *extra],
                          capture_output=True, text=True)
    read = lambda p: list(csv.DictReader(open(p, newline=""), delimiter="\t")) if os.path.isfile(p) else None  # noqa: E731
    return done, read(outs[0]), read(outs[1]), read(outs[2])


def main():
    ok = True

    def check(label, good):
        nonlocal ok
        print(f"  {label}: {'PASS' if good else 'FAIL'}")
        ok &= bool(good)

    with tempfile.TemporaryDirectory() as tmp:
        rows = [
            row("s1", "p1", "ann"), row("s1", "p1", "bob"),                                            # confident
            row("s1", "p2", "ann", ind=1, tech="illumina"),                                            # one technology
            row("s1", "p3", "ann", status="ambiguous", flags="review"), row("s1", "p3", "bob", status="plasmid"),  # disagreement
            row("s2", "p4", "ann", seq="likely"),                                                      # review: not confirmed
            row("s2", "c1", "ann", status="chromosome", topo="closed_circular"),                       # confident chromosome
            row("s2", "p5", "ann", flags="multimer"),                                                  # review: flag
        ]
        done, table, variants, _ = run(tmp, rows)
        tier = {(r["sample_id"], r["replicon_id"]): r["tier"] for r in table}
        check("the run succeeds", done.returncode == 0)
        check("two reviewers agreeing on everything with two technologies is confident", tier[("s1", "p1")] == "confident")
        check("one independent technology is single_technology", tier[("s1", "p2")] == "single_technology")
        check("reviewers who differ give disagreement", tier[("s1", "p3")] == "disagreement")
        check("a sequence only 'likely' is review", tier[("s2", "p4")] == "review")
        check("a flagged replicon is review", tier[("s2", "p5")] == "review")
        check("a confirmed chromosome is confident", tier[("s2", "c1")] == "confident")
        check("the summary line gives the confident share", "confident share 33.33%" in done.stdout)
        v = {(r["sample_id"], r["replicon_id"]): r for r in variants}
        check("confident replicons need no variants", ("s1", "p1") not in v and ("s2", "c1") not in v)
        check("a single-technology plasmid keeps its one answer", v[("s1", "p2")]["alternatives"] == "plasmid")
        check("a disagreement offers both plasmid and chromosome", set(v[("s1", "p3")]["alternatives"].split(",")) == {"plasmid", "chromosome"})
        check("an uncertain sequence adds the alternative that it is absent", "absent" in v[("s2", "p4")]["alternatives"].split(","))
        check("a flagged replicon offers both labels", set(v[("s2", "p5")]["alternatives"].split(",")) >= {"plasmid", "chromosome"})

        # latest decision per reviewer wins
        later = [row("s1", "p3", "ann", status="ambiguous", when="2026-12-01T00:00:00Z"), row("s1", "p3", "ann", status="plasmid", when="2026-12-20T00:00:00Z"), row("s1", "p3", "bob", status="plasmid")]
        _, table, _, _ = run(tmp, later)
        check("a reviewer's later decision replaces their earlier one", table[0]["tier"] == "confident" and table[0]["reviewers"] == "2")

        # validation
        done, table, _, _ = run(tmp, [row("s1", "p1", "ann", status="maybe")])
        check("an unknown value is refused with the row named", done.returncode == 1 and "plasmid_status 'maybe'" in done.stderr and table is None)
        done, _, _, _ = run(tmp, [row("s1", "p1", "ann", flags="weird")])
        check("an unknown flag is refused", done.returncode == 1 and "unknown ambiguity flag" in done.stderr)
        done, _, _, _ = run(tmp, [row("s1", "p1", "ann", ind="two")])
        check("a non-numeric technology count is refused", done.returncode == 1)
        check("a missing column is reported", subprocess.run([sys.executable, SCRIPT, "--ledger", os.path.join(tmp, "nope.tsv")], capture_output=True, text=True).returncode == 2)

        # agreement: 6 replicons, ann and bob agree on 5 of 6 plasmid_status (one split), perfectly on sequence_present
        agree = []
        for i in range(6):
            agree.append(row("s", f"r{i}", "ann", status="plasmid" if i < 3 else "chromosome"))
            agree.append(row("s", f"r{i}", "bob", status=("plasmid" if i < 3 else "chromosome") if i != 5 else "plasmid"))
        _, _, _, ag = run(tmp, agree)
        a = {r["question"]: r for r in ag}
        check("agreement is 5 of 6 on plasmid_status", a["plasmid_status"]["agreement"] == "0.8333")
        # observed 5/6; ann: 3 plasmid 3 chromosome; bob: 4 plasmid 2 chromosome; expected = .5*.667+.5*.333 = .5; kappa = (.8333-.5)/.5 = .6667
        check("kappa is (observed - expected) / (1 - expected) = 0.6667", a["plasmid_status"]["kappa"] == "0.6667")
        check("kappa is blank when both reviewers always give one label", a["sequence_present"]["kappa"] == "" and a["sequence_present"]["agreement"] == "1.0000")
        _, _, _, few = run(tmp, agree, "--min-shared", "7")
        check("pairs that share too few replicons are not scored", few == [])

    print("ALL TRUTH LEDGER CHECKS PASSED" if ok else "TRUTH LEDGER CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
