#!/usr/bin/env python3
"""MacSyFinder + CONJScan conjugation systems as ICE and IME rows of `truth_mobile_elements.tsv` (docs/INSERTION_SEQUENCE_PLAN.md, phase 5).

An integrative conjugative element (ICE) carries its own conjugation machinery; an integrative mobilizable element (IME) carries only a
relaxase. CONJScan (Cury et al.; MacSyFinder, GPL-3 and your own install) finds the machinery, not the element's attachment sites, so:

  * ICE   a type IV secretion system (T4SS_type*) and a relaxase (MOB) system on the same sequence, their spans within --max-gap bp (default 30 kb);
          the row spans both. It is a conjugation MODULE: the true element is longer (cargo and the att sites are not called).
  * IME   a relaxase (MOB) with no T4SS system within --max-gap bp.
  * a T4SS system with no relaxase, and the degenerate dCONJ_* systems, are left out and counted.

Use it on CHROMOSOME sequences (the CONJScan/Chromosome models): the same machinery on a plasmid makes it conjugative or mobilizable, not an
integrative element, and the table then holds only what you give it. Rows are a CALLER'S PREDICTIONS and say so; a result built on them measures
whether a tool keeps the conjugation module, not the whole element. Gene positions come from the Prodigal protein FASTA given to MacSyFinder
(`# start # end` in each header). Standard library only.

  python python/import_conjscan.py --solution out/best_solution.tsv --proteins prot.faa --out data/SAMPLE/truth_mobile_elements.tsv

With --reference (the sequences MacSyFinder's proteins came from), each module's span is extended to its attachment sites when they can be found:
the longest exact direct repeat (at least 18 bp, at most 100 bp) with one copy within 20 kb to the left of the module and the other within 20 kb to
the right. That is the signature of a site-specific integration (attL and attR), but it is a candidate, not proof: a repeat that is only chance has
roughly a 2% chance per element at 18 bp, so the source column says "att-site candidate" with the repeat length and the span stays the module's
when no repeat is found. Only the element's ends move; the rows say which they are.
"""

import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import is_census as census  # noqa: E402
from plasbench_common import read_tsv_rows  # noqa: E402

FIELDS = ("sequence_id", "start", "end", "element_type", "name", "parent", "source")
MAX_GAP_BP = 30000
ATT_FLANK_BP = 20000      # how far outside the module an att site is looked for
ATT_MIN_BP, ATT_MAX_BP = 18, 100
HEADER = re.compile(r"^>(\S+)\s+#\s*(\d+)\s+#\s*(\d+)\s+#")


def read_positions(proteins):
    """{protein id: (start, end)} from a Prodigal protein FASTA (1-based inclusive in the header)."""
    positions = {}
    for line in Path(proteins).read_text(encoding="utf-8").splitlines():
        match = HEADER.match(line)
        if match:
            positions[match.group(1)] = (int(match.group(2)), int(match.group(3)))
    return positions


def read_solution(path):
    """Rows of MacSyFinder's best_solution.tsv ('#' comment lines allowed)."""
    rows = read_tsv_rows(str(path))
    if rows and not {"replicon", "hit_id", "model_fqn", "sys_id"} <= set(rows[0]):
        raise SystemExit("ERROR: %s has no replicon, hit_id, model_fqn and sys_id columns: not MacSyFinder's best_solution.tsv" % path)
    return rows


def find_att_sites(sequence, start, end, flank=ATT_FLANK_BP, min_len=ATT_MIN_BP, max_len=ATT_MAX_BP):
    """(attL_start, attR_end, length) for the nearest pair of identical direct repeats with one copy up to `flank` bp left of the module [start, end) and the other up to `flank` bp right of it (each window also reaches 200 bp into the module, where an att site can overlap the machinery's flank); None if there is none. A pair is ranked by how close both copies lie to the module."""
    left_from, left_to = max(0, start - flank), min(len(sequence), start + 200)
    right_from, right_to = max(0, end - 200), min(len(sequence), end + flank)
    if right_from <= left_to or left_to - left_from < min_len or right_to - right_from < min_len:
        return None
    seq = sequence.upper()
    index = defaultdict(list)
    for i in range(left_from, left_to - min_len + 1):
        index[seq[i:i + min_len]].append(i)
    best = None
    for j in range(right_from, right_to - min_len + 1):
        for i in index.get(seq[j:j + min_len], ()):
            if j <= i + min_len:
                continue
            if i > 0 and j > 0 and seq[i - 1] == seq[j - 1]:
                continue                                              # not the start of the repeat: its first base is further left
            length = min_len
            while length < max_len and i + length < len(seq) and j + length < len(seq) and seq[i + length] == seq[j + length]:
                length += 1
            cost = max(0, start - i) + max(0, j + length - end)        # how far the two copies lie outside the module
            if best is None or (cost, -length) < (best[0], -best[3]):
                best = (cost, i, j + length, length)
    return None if best is None else (best[1], best[2], best[3])


def refine_boundaries(rows, sequences):
    """The rows with each ICE or IME extended to its att-site direct repeat where one is found; rows with no sequence or no repeat are returned as they were, with the source saying which. Returns (rows, number extended)."""
    out, extended = [], 0
    for row in rows:
        sequence = sequences.get(row["sequence_id"])
        found = find_att_sites(sequence, row["start"], row["end"]) if sequence else None
        row = dict(row)
        if found:
            row["start"], row["end"] = found[0], found[1]
            row["source"] += "; boundaries are an att-site candidate (a %d bp direct repeat), not confirmed" % found[2]
            extended += 1
        else:
            row["source"] += "; module span only (no att-site direct repeat found)" if sequence else "; module span only (no sequence given)"
        out.append(row)
    return out, extended


def convert(solution, proteins, max_gap=MAX_GAP_BP, version="unreported"):
    """(rows, counts of what was left out)."""
    positions = read_positions(proteins)
    systems = {}                                           # sys_id -> {"replicon", "kind", "start", "end"}
    skipped = Counter()
    for hit in read_solution(solution):
        model = hit["model_fqn"].rsplit("/", 1)[-1]
        if model.startswith("dCONJ"):
            skipped["degenerate (dCONJ) system"] += 0      # counted per system below
            kind = "dCONJ"
        elif model == "MOB":
            kind = "MOB"
        elif model.startswith("T4SS"):
            kind = "T4SS"
        else:
            kind = model
        if hit["hit_id"] not in positions:
            raise SystemExit("ERROR: protein %s is in the solution but not in %s: the protein FASTA is not the one MacSyFinder searched" % (hit["hit_id"], proteins))
        start, end = positions[hit["hit_id"]]
        system = systems.setdefault(hit["sys_id"], {"replicon": hit["replicon"], "kind": kind, "model": model, "start": start, "end": end})
        system["start"], system["end"] = min(system["start"], start), max(system["end"], end)
    label = "macsyfinder CONJScan %s (a caller's prediction of the conjugation module, not curated)" % version
    byseq = defaultdict(lambda: {"MOB": [], "T4SS": []})
    for sys_id, system in sorted(systems.items()):
        if system["kind"] in ("MOB", "T4SS"):
            byseq[system["replicon"]][system["kind"]].append((sys_id, system))
        else:
            skipped["degenerate (dCONJ) system"] += 1
    rows, used = [], set()
    for replicon, groups in sorted(byseq.items()):
        for mob_id, mob in groups["MOB"]:
            near = [(t_id, t) for t_id, t in groups["T4SS"] if max(mob["start"], t["start"]) - min(mob["end"], t["end"]) <= max_gap]
            if near:
                t_id, t = min(near, key=lambda x: abs(x[1]["start"] - mob["start"]))
                used.add(t_id)
                rows.append({"sequence_id": replicon, "start": min(mob["start"], t["start"]) - 1, "end": max(mob["end"], t["end"]), "element_type": "ice",
                             "name": "%s+%s" % (t_id, mob_id), "parent": "", "source": "%s, %s with a relaxase" % (label, t["model"])})
            else:
                rows.append({"sequence_id": replicon, "start": mob["start"] - 1, "end": mob["end"], "element_type": "ime", "name": mob_id, "parent": "",
                             "source": "%s, a relaxase with no T4SS within %d bp" % (label, max_gap)})
        skipped["T4SS system without a relaxase"] += sum(1 for t_id, _ in groups["T4SS"] if t_id not in used)
    skipped = Counter({k: v for k, v in skipped.items() if v})
    return sorted(rows, key=lambda r: (r["sequence_id"], r["start"])), skipped


def plasmid_features(solution, proteins, version="unreported"):
    """One feature row per CONJScan system that MacSyFinder found with the CONJScan/Plasmids models: a T4SS_* system is an mpf feature, a MOB system a mob feature and a decayed
    dCONJ_* system a dconj feature. The label is `CONJScan:<model>`; the row spans the proteins of the system. Unlike convert(), nothing is joined into an ICE or IME: this is
    evidence for one plasmid bin, where the chromosome models' pairing of a relaxase with a T4SS is not asked for."""
    positions = read_positions(proteins)
    systems = {}
    for hit in read_solution(solution):
        model = hit["model_fqn"].rsplit("/", 1)[-1]
        if hit["hit_id"] not in positions:
            raise SystemExit("ERROR: protein %s is in the solution but not in %s: the protein FASTA is not the one MacSyFinder searched" % (hit["hit_id"], proteins))
        start, end = positions[hit["hit_id"]]
        system = systems.setdefault(hit["sys_id"], {"replicon": hit["replicon"], "model": model, "start": start, "end": end})
        system["start"], system["end"] = min(system["start"], start), max(system["end"], end)
    rows = []
    for sys_id, s in sorted(systems.items()):
        kind = "dconj" if s["model"].startswith("dCONJ") else "mob" if s["model"] == "MOB" else "mpf" if s["model"].startswith("T4SS") else "conjscan"
        rows.append({"sequence_id": s["replicon"], "start": s["start"] - 1, "end": s["end"], "feature_type": kind, "label": "CONJScan:" + s["model"],
                     "source": "conjscan", "version": version})
    return sorted(rows, key=lambda r: (r["sequence_id"], r["start"]))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--solution", required=True, help="MacSyFinder's best_solution.tsv")
    parser.add_argument("--proteins", required=True, help="the Prodigal protein FASTA MacSyFinder searched")
    parser.add_argument("--out", required=True, help="data/<sample>/truth_mobile_elements.tsv")
    parser.add_argument("--max-gap", type=int, default=MAX_GAP_BP, help="largest gap (bp) between a T4SS and a relaxase of one ICE (default %d)" % MAX_GAP_BP)
    parser.add_argument("--version", default="unreported")
    parser.add_argument("--reference", default="", help="the nucleotide FASTA the proteins came from: extends each module to its att-site direct repeat when one is found")
    args = parser.parse_args(argv)
    for name in (args.solution, args.proteins):
        if not Path(name).is_file():
            raise SystemExit("ERROR: not a file: %s" % name)
    if Path(args.out).exists():
        raise SystemExit("ERROR: %s exists; it may hold curated rows. Move it or choose another --out." % args.out)
    rows, skipped = convert(args.solution, args.proteins, args.max_gap, args.version)
    if args.reference:
        from plasbench_common import iter_fasta
        rows, extended = refine_boundaries(rows, {n: q for n, _, q in iter_fasta(args.reference)})
        print("Att-site direct repeats found for %d of %d element(s)." % (extended, len(rows)))
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    census.write_tsv(args.out, FIELDS, rows)
    print("Wrote %d element(s) (%d ICE, %d IME) to %s; left out %s." % (
        len(rows), sum(1 for r in rows if r["element_type"] == "ice"), sum(1 for r in rows if r["element_type"] == "ime"), args.out,
        ", ".join("%d %s" % (n, k) for k, n in sorted(skipped.items())) or "nothing"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
