#!/usr/bin/env python3
"""Benchmark insertion sequence (IS) DETECTION against simulated truth (docs/INSERTION_SEQUENCE_PLAN.md, phase 4).

A separate track: it never mixes with reconstruction results and changes no score or rank. Real references cannot serve as truth
here, because their annotation comes from the callers being tested. So the truth is built: known elements are inserted into
plasmid backbones that no caller found an IS on.

  build    --backbones B.fna --elements E.fna --backbone-calls calls.tsv --out sim      sim/sequences.fna, sim/truth.tsv
  holdout  --elements E.fna --family IS6 --out reduced.fna                              a reference database without a family
  holdout-isescan --family IS6 --out isescan_reduced                                    ISEScan's own models without a family
  run      --sim sim --out calls [--isfinder-fasta DB]                                  runs ISEScan and ISFinder BLAST
  run-mefinder --sim sim --out calls_mef                                                MobileElementFinder (GPL-3, your own install)
  assemble --sim sim --out sim_asm                                                      reads are simulated per sequence, assembled,
                                                                                        and the truth moved onto the contigs
  lift     --sim sim --contigs contigs.fasta --paf hits.paf --out sim_asm               the same for an assembly of your own
  score    --sim sim --calls calls/features.tsv --out report                            report.metrics.tsv, report.md

Elements: FASTA, one element per record. The family is the header's `family=NAME`, else what follows `|`, else not known (family
assignment is then not measured). No sequence ships with PlasBench.

Variants inserted: full, diverged (1, 5 and 10 % substitutions), partial (first 60 %), nested (one element inside another),
tandem (two copies in a row), contig_end (the sequence is cut in the middle of the element, as an assembly break would). Backbones
left without an insertion measure false positives.

Matching: a call matches a truth copy on the same sequence when their reciprocal overlap is at least 0.5 (also reported at 0.8);
each call and each truth copy match once. `holdout-isescan` removes a family's profile HMMs and single-member clusters from a copy of ISEScan's model folder, so ISEScan can be hold-out tested too: run `run --isescan-models` on the sequences
that carry the held-out family.

LIMIT, repeated in every report: simulated insertions are easier than nature. Standard library only.
"""

import argparse
import csv
import json
import os
import random
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import is_census as census  # noqa: E402
from is_screen import read_fasta  # noqa: E402
from plasbench_common import subprocess_timeout, tsv_data_lines  # noqa: E402

CURATED_LIMIT = ("Curated real sequence: the truth is the loci that passed the curation checks, and the plasmids carry other real insertion sequences that were not curated. "
                 "Precision and F1 are therefore not reported (an uncurated locus is not a false call), and recall is a ceiling on sensitivity because the candidates came from the callers.")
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


def _family_of(name):
    """ISEScan's cluster names are FAMILY_NUMBER (IS6_292, IS200_IS605_14, new_82); a single-member cluster header is FAMILY|..."""
    name = name.split("|")[0].strip()
    if name.endswith(".faa"):
        name = name[:-4]
    head, _, tail = name.rpartition("_")
    return head if tail.isdigit() and head else name


def reduce_isescan(families, out_dir, source=None):
    """A copy of ISEScan's model folder without some families, for a real hold-out of ISEScan: `<out>/isescan.py` (a link to the installed
    script) beside `<out>/pHMMs/` holding clusters.faa.hmm (profile HMMs) and clusters.single.faa (single-member clusters) without any model whose
    cluster belongs to one of `families`. ISEScan reads its models from the folder of the script it was started as, so putting <out> first on PATH
    makes it search with the reduced set. Returns (profiles kept, profiles removed, singles kept, singles removed)."""
    script = Path(source) if source else Path(shutil.which("isescan.py") or "")
    if not script.is_file():
        raise SystemExit("ERROR: isescan.py not found (pass --isescan-script)")
    models = script.resolve().parent / "pHMMs"
    hmm_in, single_in = models / "clusters.faa.hmm", models / "clusters.single.faa"
    if not hmm_in.is_file() or not single_in.is_file():
        raise SystemExit("ERROR: ISEScan's model files are not in %s" % models)
    out_dir = Path(out_dir)
    (out_dir / "pHMMs").mkdir(parents=True, exist_ok=True)
    link = out_dir / "isescan.py"
    if link.exists() or link.is_symlink():
        link.unlink()
    os.symlink(script.resolve(), link)
    families = {f.lower() for f in families}
    kept = removed = 0
    block, drop = [], False
    with open(hmm_in, encoding="utf-8") as src, open(out_dir / "pHMMs" / "clusters.faa.hmm", "w", encoding="utf-8", newline="\n") as dst:
        for line in src:
            block.append(line)
            if line.startswith("NAME"):
                drop = _family_of(line.split(None, 1)[1]).lower() in families
            if line.startswith("//"):
                if drop:
                    removed += 1
                else:
                    kept += 1
                    dst.writelines(block)
                block, drop = [], False
    if block and any(l.strip() for l in block):
        raise SystemExit("ERROR: %s ends inside a profile (no closing //)" % hmm_in)
    single_kept = single_removed = 0
    with open(single_in, encoding="utf-8") as src, open(out_dir / "pHMMs" / "clusters.single.faa", "w", encoding="utf-8", newline="\n") as dst:
        write = False
        for line in src:
            if line.startswith(">"):
                write = _family_of(line[1:]).lower() not in families
                single_kept += write
                single_removed += not write
            if write:
                dst.write(line)
    if not removed and not single_removed:
        raise SystemExit("ERROR: no ISEScan model belongs to %s" % ", ".join(sorted(families)))
    return kept, removed, single_kept, single_removed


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


def score(truth, calls, overlaps=(0.5, 0.8), callers=(), precision_meaningful=True):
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
                precision = ratio(len(hit), len(mine)) if variant == "all" and precision_meaningful else ""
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
        for name in ("isescan", "isfinder", "mefinder"):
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
    try:
        curated = json.loads((Path(sim) / "truth.meta.json").read_text(encoding="utf-8")).get("kind") == "curated_real"
    except (OSError, ValueError):
        curated = False
    rows = score(truth, calls, callers=finished, precision_meaningful=not curated)
    census.write_tsv("%s.metrics.tsv" % out_prefix, METRIC_FIELDS, rows)
    names = [n for n, _ in read_fasta(Path(sim) / "sequences.fna")]
    negatives = {n for n in names if n.endswith("__neg")}
    false_positive = sum(1 for c in calls if c["sequence_id"] in negatives)
    lines = ["# Insertion sequence detection on %s" % ("curated real sequence" if curated else "simulated truth"), "", "**%s**" % (CURATED_LIMIT if curated else LIMIT), "",
             "Truth copies: %d. Calls: %d. Calls on %d sequence(s) with nothing inserted: %d." % (len(truth), len(calls), len(negatives), false_positive),
             "Mean copy-number error per sequence and family: %s. Run time: %s." % ("not measured on a partly curated set" if curated else (copy_number_error(truth, calls) or "not measured"), seconds or "not recorded"),
             "", "| " + " | ".join(METRIC_FIELDS) + " |", "|" + "---|" * len(METRIC_FIELDS)]
    lines += ["| " + " | ".join(str(r.get(f, "")) for f in METRIC_FIELDS) + " |" for r in rows]
    Path("%s.md" % out_prefix).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rows


CIGAR = re.compile(r"(\d+)([MIDNSHP=X])")
MIN_LIFTED_BP = 100


def parse_paf(lines):
    """Alignments of contigs (query) on the simulated sequences (target); only those with a cg CIGAR."""
    out = []
    for line in lines:
        f = line.rstrip("\n").split("\t")
        cigar = next((x[5:] for x in f[12:] if x.startswith("cg:Z:")), "")
        if len(f) >= 12 and cigar:
            out.append({"query": f[0], "qstart": int(f[2]), "qend": int(f[3]), "strand": f[4], "target": f[5],
                        "tstart": int(f[7]), "tend": int(f[8]), "cigar": cigar})
    return out


def project(hit, start, end):
    """The part of target [start, end) this alignment covers, as (contig start, contig end, covered target bases), or None."""
    t, q, covered, positions = hit["tstart"], 0, 0, []
    for length, op in CIGAR.findall(hit["cigar"]):
        length = int(length)
        if op in "M=X":
            a, b = max(t, start), min(t + length, end)
            if b > a:
                covered += b - a
                positions += [q + (a - t), q + (b - t)]
            t += length
            q += length
        elif op in "DN":
            t += length
        elif op == "I":
            q += length
    if not positions:
        return None
    lo, hi = min(positions), max(positions)
    if hit["strand"] == "-":
        return hit["qend"] - hi, hit["qend"] - lo, covered
    return hit["qstart"] + lo, hit["qstart"] + hi, covered


def lift(truth, hits):
    """(truth on contigs, lost truth copies, collapsed copies). A copy no contig holds is lost by the assembly, not by a caller.
    Copies that land on the same contig interval are a collapsed repeat: one locus for a caller to find."""
    rows, lost, collapsed = [], 0, 0
    for t in truth:
        start, end = int(t["start"]), int(t["end"])
        best = {}
        for hit in hits:
            if hit["target"] != t["sequence_id"]:
                continue
            found = project(hit, start, end)
            if found and found[2] >= MIN_LIFTED_BP and found[2] > best.get(hit["query"], (0, 0, 0, ""))[2]:
                best[hit["query"]] = found + (hit["strand"],)
        if not best:
            lost += 1
            continue
        for query, (a, b, covered, strand) in sorted(best.items()):
            twin = any(r["sequence_id"] == query and min(b, r["end"]) - max(a, r["start"]) >= 0.5 * max(b - a, r["end"] - r["start"]) for r in rows)
            if twin:
                collapsed += 1
                continue
            flipped = {"+": "-", "-": "+"}.get(t.get("orientation", "+"), "+")
            rows.append(dict(t, sequence_id=query, start=a, end=b, orientation=t.get("orientation", "+") if strand == "+" else flipped,
                             complete="yes" if t.get("complete") == "yes" and covered >= 0.95 * (end - start) else "no"))
    return rows, lost, collapsed


def write_lifted(sim, contigs, hits, out_dir):
    """A new simulation folder whose sequences are the contigs; `run` and `score` work on it unchanged."""
    truth, lost, collapsed = lift(census.read_tsv(Path(sim) / "truth.tsv"), hits)
    negative = {h["query"] for h in hits if h["target"].endswith("__neg")} - {h["query"] for h in hits if not h["target"].endswith("__neg")}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "sequences.fna", "w", encoding="utf-8", newline="\n") as handle:
        for name, sequence in contigs:
            handle.write(">%s\n%s\n" % (name + ("__neg" if name in negative and not name.endswith("__neg") else ""), sequence))
    for row in truth:
        if row["sequence_id"] in negative:
            row["sequence_id"] += "__neg"
    census.write_tsv(out_dir / "truth.tsv", TRUTH_FIELDS, truth)
    summary = {"truth_copies_on_contigs": len(truth), "truth_copies_lost_by_assembly": lost, "copies_collapsed": collapsed, "contigs": len(contigs)}
    (out_dir / "assembly_summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def assemble(sim, out_dir, depth=60, threads=2, memory=4, seed=1):
    """Simulate paired reads for EACH sequence, assemble it alone with SPAdes, align its contigs back and move the truth onto them.
    One sequence at a time, so an element shared by two simulated plasmids is not collapsed across them."""
    tools = {name: shutil.which(name) for name in ("iss", "spades.py", "minimap2")}
    missing = [n for n, p in tools.items() if not p]
    if missing:
        raise SystemExit("ERROR: not installed: %s" % ", ".join(missing))
    out_dir = Path(out_dir).resolve()
    contigs, hits, failed = [], [], []
    for number, (name, sequence) in enumerate(read_fasta(Path(sim) / "sequences.fna")):
        work = out_dir / "work" / ("s%d" % number)
        work.mkdir(parents=True, exist_ok=True)
        (work / "ref.fna").write_text(">%s\n%s\n" % (name, sequence), encoding="utf-8")
        (work / "coverage.tsv").write_text("%s\t%s\n" % (name, depth), encoding="utf-8")
        try:
            with open(work / "log.txt", "w", encoding="utf-8") as log:
                def call(command, **kwargs):
                    subprocess.run(command, check=True, cwd=str(work), stderr=log, stdin=subprocess.DEVNULL, timeout=subprocess_timeout(), **kwargs)
                call([tools["iss"], "generate", "--genomes", "ref.fna", "--coverage_file", "coverage.tsv", "--model", "novaseq",
                      "--seed", str(seed), "--cpus", "1", "--output", "reads"], stdout=log)
                call([tools["spades.py"], "--isolate", "-1", "reads_R1.fastq", "-2", "reads_R2.fastq", "-t", str(threads), "-m", str(memory),
                      "-o", "spades"], stdout=log)
                found = [("%s__c%d" % (name[:-5] if name.endswith("__neg") else name, i), s) for i, (_, s) in
                         enumerate(read_fasta(work / "spades" / "contigs.fasta")) if len(s) >= 200]
                (work / "contigs.fna").write_text("".join(">%s\n%s\n" % c for c in found), encoding="utf-8")
                with open(work / "hits.paf", "w", encoding="utf-8") as paf:
                    call([tools["minimap2"], "-c", "-x", "asm5", "-N", "50", "ref.fna", "contigs.fna"], stdout=paf)
        except (subprocess.SubprocessError, OSError) as exc:
            failed.append("%s: %s" % (name, exc))
            continue
        contigs += found
        hits += parse_paf((work / "hits.paf").read_text(encoding="utf-8").splitlines())
    if failed:
        raise SystemExit("ERROR: %d sequence(s) could not be simulated or assembled (see work/*/log.txt); first: %s" % (len(failed), failed[0]))
    return write_lifted(sim, contigs, hits, out_dir)


def run_callers(sim, out_dir, isfinder, threads, isescan_models=""):
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, ANNOTATE_WITH_ISESCAN="1", ANNOTATE_WITH_AMRFINDER="0", ANNOTATE_WITH_MOB_TYPER="0",
               ANNOTATE_WITH_ABRICATE="0", ANNOTATE_WITH_BARRNAP="0")
    command = [sys.executable, str(HERE / "annotate_reference.py"), "--reference", str((Path(sim) / "sequences.fna").resolve()),
               "--out", str(out_dir / "features.tsv"), "--provenance", str(out_dir / "annotation_provenance.json"), "--isescan-scope", "all",
               "--threads", str(threads), "--workdir", str(out_dir / "annotation_work")]
    if isfinder:
        command += ["--isfinder-fasta", str(Path(isfinder).resolve())]
    if isescan_models:
        if not (Path(isescan_models) / "isescan.py").exists():
            raise SystemExit("ERROR: %s has no isescan.py (make it with: holdout-isescan)" % isescan_models)
        env["PATH"] = str(Path(isescan_models).resolve()) + os.pathsep + env.get("PATH", "")      # ISEScan then reads the reduced models
    subprocess.run(command, check=True, env=env, cwd=str(out_dir))      # ISEScan writes a working file into the current folder


def parse_mefinder(path):
    """MobileElementFinder's CSV (leading comment lines, then a header) -> (feature rows, version). Only insertion sequences are kept:
    composite transposons and unit transposons are other kinds of element and would count as false positives. The contig column
    holds the whole FASTA header; the sequence id is its first word. MobileElementFinder names elements, it does not give an ISEScan
    family, so `family` stays blank and family accuracy is not measured for it."""
    text = Path(path).read_text(encoding="utf-8").splitlines()
    version = next((line.split(":", 1)[1].strip() for line in text if line.lower().startswith("#mge_finder version")), "")
    rows = []
    for r in csv.DictReader(tsv_data_lines(text)):
        if (r.get("type") or "").strip().lower() != "insertion sequence":
            continue
        start, end = sorted((int(r["start"]), int(r["end"])))
        rows.append({"sequence_id": (r["contig"].split() or [""])[0], "start": start - 1, "end": end,
                     "feature_type": "insertion_sequence", "label": r["name"], "source": "mefinder",
                     "version": "mefinder %s" % version if version else "mefinder", "family": "", "n_calls": 1})
    return rows, version


def run_mefinder(sim, out_dir, threads):
    """Run MobileElementFinder on sim/sequences.fna and write features.tsv + annotation_provenance.json like `run` does."""
    import time
    exe = shutil.which("mefinder")
    if not exe:
        raise SystemExit("ERROR: mefinder is not installed (install the MobileElementFinder package from PyPI; it needs BLAST+). GPL-3: install it yourself, PlasBench ships none of it")
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()
    # It fails (KeyError) on some sequence names, found with names like bb8__c0__neg; it gets plain ids and the names are put back.
    names = {}
    with open(out_dir / "mef_input.fna", "w", encoding="utf-8") as handle:
        for i, (name, sequence) in enumerate(read_fasta(Path(sim) / "sequences.fna")):
            names["s%d" % i] = name
            handle.write(">s%d\n%s\n" % (i, sequence))
    subprocess.run([exe, "find", "--contig", str(out_dir / "mef_input.fna"), "-t", str(threads), str(out_dir / "mef")],
                   check=True, cwd=str(out_dir), stdin=subprocess.DEVNULL, timeout=subprocess_timeout())
    rows, version = parse_mefinder(out_dir / "mef.csv")
    for row in rows:
        row["sequence_id"] = names.get(row["sequence_id"], row["sequence_id"])
    census.write_tsv(str(out_dir / "features.tsv"), FEATURE_FIELDS, rows)
    (out_dir / "annotation_provenance.json").write_text(json.dumps(
        {"callers": {"mefinder": {"status": "ok", "version": version, "seconds": round(time.time() - started)}}}, indent=2), encoding="utf-8")
    return len(rows)


FEATURE_FIELDS = ["sequence_id", "start", "end", "feature_type", "label", "source", "version", "family", "n_calls"]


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
    r.add_argument("--isescan-models", default="", help="a folder made by holdout-isescan: ISEScan then searches without the held-out families")
    ho = sub.add_parser("holdout-isescan", help="make a copy of ISEScan's models without some families (a real hold-out of ISEScan)")
    ho.add_argument("--family", action="append", required=True)
    ho.add_argument("--out", required=True)
    ho.add_argument("--isescan-script", default="")
    m = sub.add_parser("run-mefinder", help="run MobileElementFinder (a separate install) on the simulated sequences")
    m.add_argument("--sim", required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--threads", type=int, default=2)
    a = sub.add_parser("assemble", help="simulate reads, assemble each sequence and move the truth onto the contigs")
    a.add_argument("--sim", required=True)
    a.add_argument("--out", required=True)
    a.add_argument("--depth", type=int, default=60)
    a.add_argument("--threads", type=int, default=2)
    a.add_argument("--memory-gb", type=int, default=4)
    a.add_argument("--seed", type=int, default=1)
    li = sub.add_parser("lift", help="move the truth onto the contigs of your own assembly (minimap2 -c -x asm5 sim/sequences.fna contigs.fasta)")
    li.add_argument("--sim", required=True)
    li.add_argument("--contigs", required=True)
    li.add_argument("--paf", required=True)
    li.add_argument("--out", required=True)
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
        print("Database without %s: %d element(s) kept, %d held out. This reduced FASTA is for ISFinder BLAST; for ISEScan use holdout-isescan."
              % (", ".join(args.family), kept, held))
    elif args.command in ("assemble", "lift"):
        if args.command == "assemble":
            summary = assemble(args.sim, args.out, args.depth, args.threads, args.memory_gb, args.seed)
        else:
            hits = parse_paf(Path(args.paf).read_text(encoding="utf-8").splitlines())
            summary = write_lifted(args.sim, list(read_fasta(args.contigs)), hits, args.out)
        print("%(truth_copies_on_contigs)d truth copies on %(contigs)d contig(s); %(truth_copies_lost_by_assembly)d lost by the assembly, "
              "%(copies_collapsed)d collapsed" % summary)
    elif args.command == "run-mefinder":
        print("MobileElementFinder: %d insertion sequence call(s) in %s/features.tsv" % (run_mefinder(args.sim, args.out, args.threads), args.out))
    elif args.command == "holdout-isescan":
        kept, removed, single_kept, single_removed = reduce_isescan(args.family, args.out, args.isescan_script or None)
        print("ISEScan models without %s: %d profiles kept, %d removed; %d single-member clusters kept, %d removed. Run with: run --isescan-models %s"
              % (", ".join(args.family), kept, removed, single_kept, single_removed, args.out))
    elif args.command == "run":
        run_callers(args.sim, args.out, args.isfinder_fasta, args.threads, args.isescan_models)
    else:
        rows = write_report(args.sim, args.calls, args.out, args.run_time)
        print("Scored %d row(s) into %s.metrics.tsv and %s.md. %s" % (len(rows), args.out, args.out, LIMIT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
