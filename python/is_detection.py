#!/usr/bin/env python3
"""Benchmark insertion sequence (IS) DETECTION against simulated truth (docs/INSERTION_SEQUENCE_PLAN.md, phase 4).

A separate track: it never mixes with reconstruction results and changes no score or rank. Real references cannot serve as truth
here, because their annotation comes from the callers being tested. So the truth is built: known elements are inserted into
plasmid backbones that no caller found an IS on.

  build    --backbones B.fna --elements E.fna --backbone-calls calls.tsv --out sim      sim/sequences.fna, sim/truth.tsv
  holdout  --elements E.fna --family IS6 --out reduced.fna                              a reference database without a family
  run      --sim sim --out calls [--isfinder-fasta DB]                                  runs ISEScan and ISFinder BLAST
  score    --sim sim --calls calls/features.tsv --out report                            report.metrics.tsv, report.md

Elements: FASTA, one element per record. The family is the header's `family=NAME`, else what follows `|`, else not known (family
assignment is then not measured). No sequence ships with PlasBench.

Variants inserted: full, diverged (1, 5 and 10 % substitutions), partial (first 60 %), nested (one element inside another),
tandem (two copies in a row), contig_end (the sequence is cut in the middle of the element, as an assembly break would). Backbones
left without an insertion measure false positives.

Matching: a call matches a truth copy on the same sequence when their reciprocal overlap is at least 0.5 (also reported at 0.8);
each call and each truth copy match once. Family-only holdout does not apply to ISEScan, whose profile models cannot be reduced.

LIMIT, repeated in every report: simulated insertions are easier than nature. Standard library only.
"""

import argparse
import os
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import is_census as census  # noqa: E402
from is_screen import read_fasta  # noqa: E402

LIMIT = "Simulated insertions are easier than nature: these figures are an upper bound on what to expect from real plasmids."
TRUTH_FIELDS = ("sequence_id", "start", "end", "element", "family", "orientation", "variant", "divergence", "complete")
METRIC_FIELDS = ("caller", "min_overlap", "variant", "truth", "calls", "matched", "precision", "recall", "f1", "family_accuracy",
                 "element_accuracy", "median_start_error", "median_end_error")
VARIANTS = ("full", "diverged_1", "diverged_5", "diverged_10", "partial", "nested", "tandem", "contig_end")
PARTIAL_FRACTION = 0.60
MIN_SPACING = 200
COMPLEMENT = str.maketrans("ACGTacgtNn", "TGCAtgcaNn")


def elements_of(path):
    """[(name, family, sequence)]. The family is never guessed from the name."""
    out = []
    with open(path, encoding="utf-8-sig") as handle:
        headers = {}
        for line in handle:
            if line.startswith(">"):
                words = line[1:].split()
                family = next((w[7:] for w in words if w.startswith("family=")), "")
                if words:
                    headers[words[0]] = family or (words[0].split("|")[1] if "|" in words[0] else "")
    for name, sequence in read_fasta(path):
        out.append((name, headers.get(name, ""), sequence.upper()))
    return out


def mutate(sequence, rate, rng):
    positions = rng.sample(range(len(sequence)), int(round(rate * len(sequence))))
    chars = list(sequence)
    for i in positions:
        chars[i] = rng.choice([b for b in "ACGT" if b != chars[i]])
    return "".join(chars)


def pieces_for(variant, element, others, rng):
    """(inserted DNA, [truth parts as (offset, length, element name, family, orientation, divergence, complete)])."""
    name, family, sequence = element
    divergence = {"diverged_1": 0.01, "diverged_5": 0.05, "diverged_10": 0.10}.get(variant, 0.0)
    body = mutate(sequence, divergence, rng) if divergence else sequence
    complete = "yes"
    if variant == "partial":
        body, complete = body[:int(len(body) * PARTIAL_FRACTION)], "no"
    strand = rng.choice("+-")
    oriented = body if strand == "+" else body.translate(COMPLEMENT)[::-1]
    mine = (0, len(oriented), name, family, strand, divergence, complete)
    if variant == "tandem":
        return oriented + oriented, [mine, (len(oriented),) + mine[1:]]
    if variant == "nested":
        inner_name, inner_family, inner = rng.choice(others or [element])
        at = len(oriented) // 2
        # The outer element is interrupted: its two halves and the inner element are each a truth locus.
        return (oriented[:at] + inner + oriented[at:],
                [(0, at, name, family, strand, divergence, "no"), (at, len(inner), inner_name, inner_family, "+", 0.0, "yes"),
                 (at + len(inner), len(oriented) - at, name, family, strand, divergence, "no")])
    return oriented, [mine]


def build(backbones, elements, out_dir, excluded=(), seed=1, negatives=0.25):
    """Write sequences.fna and truth.tsv. Backbones named in `excluded` (a caller found an IS there) are not used."""
    rng = random.Random(seed)
    pool = [(n, s.upper()) for path in backbones for n, s in read_fasta(path) if n not in set(excluded)]
    library = elements_of(elements)
    if not pool or not library:
        raise SystemExit("ERROR: no usable backbone (%d) or element (%d)" % (len(pool), len(library)))
    rng.shuffle(pool)
    blank = int(round(len(pool) * negatives))
    sequences, truth, index = [], [], 0
    for number, (name, backbone) in enumerate(pool):
        if number < blank:
            sequences.append(("%s__neg" % name, backbone))
            continue
        variant = VARIANTS[index % len(VARIANTS)]
        element = library[index % len(library)]
        index += 1
        if len(backbone) < 3 * MIN_SPACING:
            sequences.append(("%s__neg" % name, backbone))
            continue
        at = rng.randrange(MIN_SPACING, len(backbone) - MIN_SPACING)
        inserted, parts = pieces_for(variant, element, [e for e in library if e != element], rng)
        sequence = backbone[:at] + inserted + backbone[at:]
        new_name = "%s__%s_%d" % (name, variant, number)
        cut = None
        if variant == "contig_end":
            cut = at + len(inserted) // 2
            sequences += [(new_name + "_a", sequence[:cut]), (new_name + "_b", sequence[cut:])]
        else:
            sequences.append((new_name, sequence))
        for offset, length, element_name, family, strand, divergence, complete in parts:
            start, end = at + offset, at + offset + length
            targets = [(new_name, start, end, complete)] if cut is None else \
                [(new_name + "_a", start, cut, "no"), (new_name + "_b", 0, end - cut, "no")]
            for target, s, e, done in targets:
                truth.append({"sequence_id": target, "start": s, "end": e, "element": element_name, "family": family,
                              "orientation": strand, "variant": variant, "divergence": divergence, "complete": done})
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "sequences.fna", "w", encoding="utf-8", newline="\n") as handle:
        for name, sequence in sequences:
            handle.write(">%s\n%s\n" % (name, sequence))
    census.write_tsv(out_dir / "truth.tsv", TRUTH_FIELDS, truth)
    return len(sequences), len(truth)


def holdout(elements, families, out_path):
    """The elements WITHOUT the given families, to see whether a caller still finds them. Returns (kept, held out)."""
    library = elements_of(elements)
    held = [e for e in library if e[1] in families]
    if not held:
        raise SystemExit("ERROR: no element of family %s (the header needs family=NAME or name|NAME)" % ", ".join(sorted(families)))
    kept = [e for e in library if e[1] not in families]
    with open(out_path, "w", encoding="utf-8", newline="\n") as handle:
        for name, family, sequence in kept:
            handle.write(">%s family=%s\n%s\n" % (name, family, sequence))
    return len(kept), len(held)


def match(truth, calls, min_overlap):
    """[(truth index, call index)] one to one, best reciprocal overlap first."""
    pairs = []
    for i, t in enumerate(truth):
        for j, c in enumerate(calls):
            if t["sequence_id"] == c["sequence_id"]:
                overlap = min(int(t["end"]), c["end"]) - max(int(t["start"]), c["start"])
                longer = max(int(t["end"]) - int(t["start"]), c["end"] - c["start"])
                if overlap > 0 and overlap / longer >= min_overlap:
                    pairs.append((-overlap / longer, i, j))
    used_t, used_c, out = set(), set(), []
    for _, i, j in sorted(pairs):
        if i not in used_t and j not in used_c:
            used_t.add(i)
            used_c.add(j)
            out.append((i, j))
    return out


def median(values):
    ordered = sorted(values)
    return ordered[len(ordered) // 2] if ordered else ""


def ratio(a, b):
    return "%.4f" % (a / b) if b else ""


def score(truth, calls, overlaps=(0.5, 0.8), callers=()):
    """Metric rows per caller (and all callers merged, when both ran), per overlap threshold, overall and by variant."""
    # A caller that ran and found nothing still gets its rows (recall 0); only the caller list knows that it ran.
    sources = sorted({s for c in calls for s in c.get("source", "").split("+") if s} | set(callers))
    groups = [(s, [c for c in calls if s in c.get("source", "").split("+")]) for s in sources]
    if len(sources) > 1:
        groups.append(("merged", calls))
    rows = []
    for caller, mine in groups:
        for threshold in overlaps:
            pairs = match(truth, mine, threshold)
            for variant in ("all",) + VARIANTS:
                wanted = [i for i, t in enumerate(truth) if variant in ("all", t["variant"])]
                if not wanted:
                    continue
                hit = [(i, j) for i, j in pairs if i in set(wanted)]
                # Precision is a statement about all calls; a call belongs to a variant only when it matched one of its copies.
                precision = ratio(len(hit), len(mine)) if variant == "all" else ""
                recall = ratio(len(hit), len(wanted))
                f1 = ""
                if variant == "all" and precision and recall:
                    p, r = float(precision), float(recall)
                    f1 = "%.4f" % (2 * p * r / (p + r)) if p + r else "0.0000"
                family = [(truth[i], mine[j]) for i, j in hit if truth[i]["family"] and mine[j].get("family")]
                named = [(truth[i], mine[j]) for i, j in hit if "isfinder" in mine[j].get("source", "")]
                rows.append({"caller": caller, "min_overlap": threshold, "variant": variant, "truth": len(wanted),
                             "calls": len(mine) if variant == "all" else "", "matched": len(hit), "precision": precision,
                             "recall": recall, "f1": f1,
                             "family_accuracy": ratio(sum(1 for t, c in family if t["family"].upper() == c["family"].upper()), len(family)),
                             "element_accuracy": ratio(sum(1 for t, c in named if t["element"] == c["label"]), len(named)),
                             "median_start_error": median([abs(int(truth[i]["start"]) - mine[j]["start"]) for i, j in hit]),
                             "median_end_error": median([abs(int(truth[i]["end"]) - mine[j]["end"]) for i, j in hit])})
    return rows


def copy_number_error(truth, calls):
    """Mean absolute error of the copies of a family per sequence, over sequences and families either side names."""
    want = Counter((t["sequence_id"], t["family"].upper()) for t in truth if t["family"])
    got = Counter((c["sequence_id"], c.get("family", "").upper()) for c in calls if c.get("family"))
    keys = set(want) | set(got)
    return "%.4f" % (sum(abs(want[k] - got[k]) for k in keys) / len(keys)) if keys and got else ""


def write_report(sim, calls_path, out_prefix, seconds=""):
    truth = census.read_tsv(Path(sim) / "truth.tsv")
    calls = [c for c in census.read_feature_rows(str(calls_path)) if c.get("feature_type") == "insertion_sequence"]
    record = census.provenance(Path(calls_path).parent)
    finished, spent = [], []
    if record:
        for name in ("isescan", "isfinder"):
            status = (record.get("callers") or {}).get(name) or {}
            if status.get("status") == "ok":
                finished.append(name)
                if status.get("seconds") is not None:
                    spent.append("%s %s s" % (name, status["seconds"]))
        if not finished:
            raise SystemExit("ERROR: no insertion sequence caller finished, so there is nothing to score (never zero)")
    elif not calls:
        raise SystemExit("ERROR: no call and no annotation_provenance.json next to the calls: it is not known that any caller ran")
    seconds = seconds or ", ".join(spent)
    rows = score(truth, calls, callers=finished)
    census.write_tsv("%s.metrics.tsv" % out_prefix, METRIC_FIELDS, rows)
    names = [n for n, _ in read_fasta(Path(sim) / "sequences.fna")]
    negatives = {n for n in names if n.endswith("__neg")}
    false_positive = sum(1 for c in calls if c["sequence_id"] in negatives)
    lines = ["# Insertion sequence detection on simulated truth", "", "**%s**" % LIMIT, "",
             "Truth copies: %d. Calls: %d. Calls on %d sequence(s) with nothing inserted: %d." % (len(truth), len(calls), len(negatives), false_positive),
             "Mean copy-number error per sequence and family: %s. Run time: %s." % (copy_number_error(truth, calls) or "not measured", seconds or "not recorded"),
             "", "| " + " | ".join(METRIC_FIELDS) + " |", "|" + "---|" * len(METRIC_FIELDS)]
    lines += ["| " + " | ".join(str(r.get(f, "")) for f in METRIC_FIELDS) + " |" for r in rows]
    Path("%s.md" % out_prefix).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rows


def run_callers(sim, out_dir, isfinder, threads):
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, ANNOTATE_WITH_ISESCAN="1", ANNOTATE_WITH_AMRFINDER="0", ANNOTATE_WITH_MOB_TYPER="0",
               ANNOTATE_WITH_ABRICATE="0", ANNOTATE_WITH_BARRNAP="0")
    command = [sys.executable, str(HERE / "annotate_reference.py"), "--reference", str((Path(sim) / "sequences.fna").resolve()),
               "--out", str(out_dir / "features.tsv"), "--provenance", str(out_dir / "annotation_provenance.json"), "--isescan-scope", "all",
               "--threads", str(threads), "--workdir", str(out_dir / "annotation_work")]
    if isfinder:
        command += ["--isfinder-fasta", str(Path(isfinder).resolve())]
    subprocess.run(command, check=True, env=env, cwd=str(out_dir))      # ISEScan writes a working file into the current folder


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="insert known elements into backbones and record where")
    b.add_argument("--backbones", nargs="+", required=True)
    b.add_argument("--elements", required=True)
    b.add_argument("--backbone-calls", help="caller features of the backbones (truth_features format); a backbone with an IS call is not used")
    b.add_argument("--backbones-unchecked", action="store_true", help="use backbones no caller has screened (their real IS count as false positives)")
    b.add_argument("--out", required=True)
    b.add_argument("--seed", type=int, default=1)
    b.add_argument("--negatives", type=float, default=0.25, help="share of backbones left without an insertion")
    h = sub.add_parser("holdout", help="write the elements without some families")
    h.add_argument("--elements", required=True)
    h.add_argument("--family", action="append", required=True)
    h.add_argument("--out", required=True)
    r = sub.add_parser("run", help="run ISEScan (and ISFinder BLAST) on the simulated sequences")
    r.add_argument("--sim", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--isfinder-fasta", default=os.environ.get("ISFINDER_FASTA", ""))
    r.add_argument("--threads", type=int, default=2)
    s = sub.add_parser("score", help="score caller features against the simulated truth")
    s.add_argument("--sim", required=True)
    s.add_argument("--calls", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--run-time", default="")
    args = parser.parse_args(argv)
    if args.command == "build":
        if not args.backbone_calls and not args.backbones_unchecked:
            raise SystemExit("ERROR: give --backbone-calls (screen the backbones first, for example with 'plasbench analysis is-screen'), "
                             "or --backbones-unchecked")
        excluded = {c["sequence_id"] for c in census.read_feature_rows(args.backbone_calls) if c.get("feature_type") == "insertion_sequence"} \
            if args.backbone_calls else set()
        count, copies = build(args.backbones, args.elements, args.out, excluded, args.seed, args.negatives)
        print("Built %d sequence(s) with %d truth copies in %s (%d backbone(s) excluded for carrying an IS)" % (count, copies, args.out, len(excluded)))
    elif args.command == "holdout":
        kept, held = holdout(args.elements, set(args.family), args.out)
        print("Database without %s: %d element(s) kept, %d held out. ISEScan's models cannot be reduced, so this tests ISFinder BLAST only."
              % (", ".join(args.family), kept, held))
    elif args.command == "run":
        run_callers(args.sim, args.out, args.isfinder_fasta, args.threads)
    else:
        rows = write_report(args.sim, args.calls, args.out, args.run_time)
        print("Scored %d row(s) into %s.metrics.tsv and %s.md. %s" % (len(rows), args.out, args.out, LIMIT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
