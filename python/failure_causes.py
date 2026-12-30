#!/usr/bin/env python3
"""Why did a tool fail on a truth plasmid? Named causes, each labelled as inferred.

`plasmid_diagnosis.py` says HOW a plasmid failed (missed, fragmented, duplicated, chimeric).
This adds a likely WHY, from evidence the run already holds, in a fixed order:

  length_filter_dropout   missed, and the plasmid is shorter than the tool's own minimum contig
                          length (--min-length tool=bp, repeatable, or --default-min-length)
  depth_dropout           not whole, and at least a tenth of the plasmid has read depth below --depth-low
                          (<data>/<sample>/truth_depth_windows.tsv, written with RUN_TRUTH_DEPTH_ANOMALIES=1)
  graph_tip_truncation    not whole, and a contig that aligns to it is a dead end of the assembly graph
                          (<sample>/assembly_graph.gfa, contigs.fasta and contigs_vs_ref.paf; a contig is matched to a
                          graph segment only when their sequences are identical)
  chimeric_join           a candidate joins it to another replicon (n_chimeric_touching > 0)
  database_bias_merge     it is joined in one candidate with a replicon that is `known` to the reference database
                          while it is not (benchmark.plsdb_novelty.tsv and benchmark.candidates.tsv)
  fragmentation           covered by several candidates and none whole
  duplicate_calls         more than one candidate repeats the same part
  low_coverage_recovery   covered, but below --whole of the plasmid by any single candidate,
                          with no cause above
  no_cause_inferred       missed, and none of the above explains it

Every cause is `inferred`: it is what the run's own numbers are consistent with, not something
shown by experiment. A plasmid can carry several causes (comma list). A cause whose evidence file is
not there is not tagged, and an unexplained miss says so instead of guessing. Input: the merged
benchmark.candidate_multiplicity.tsv. Output: --out (one row per tool and plasmid with causes)
and --summary (counts per tool and cause). Descriptive; no score or rank changes.
Standard library only.
"""
import argparse
import csv
import os
import sys
from collections import Counter, defaultdict

OUT_FIELDS = ("sample", "tool", "plasmid", "plasmid_length", "outcome", "causes", "evidence")
SUMMARY_FIELDS = ("tool", "cause", "plasmids", "share_of_tool_failures")


def num(value):
    from plasbench_common import number as shared
    return shared(value)


def read_rows(path):
    if not path or not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def low_depth_shares(folder, depth_low):
    """{plasmid: share of its windowed bases below depth_low} for one sample, or {} without the depth table."""
    total, low = Counter(), Counter()
    for r in read_rows(os.path.join(folder, "truth_depth_windows.tsv")):
        start, end, depth = num(r.get("start")), num(r.get("end")), num(r.get("mean_depth"))
        if None in (start, end, depth) or end <= start:
            continue
        total[r.get("replicon")] += end - start
        if depth < depth_low:
            low[r.get("replicon")] += end - start
    return {name: low[name] / bp for name, bp in total.items()}


def fasta_sequences(path):
    name, parts, out = None, [], {}
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(">"):
                if name:
                    out[name] = "".join(parts).upper()
                name, parts = (line[1:].split() or [""])[0], []
            else:
                parts.append(line.strip())
    if name:
        out[name] = "".join(parts).upper()
    return out


COMPLEMENT = str.maketrans("ACGT", "TGCA")


def dead_end_plasmids(folders):
    """The truth plasmids of one sample that a dead-end contig of the assembly graph aligns to."""
    def find(name):
        return next((p for p in (os.path.join(f, name) for f in folders) if os.path.isfile(p)), "")
    gfa, contigs, paf = find("assembly_graph.gfa"), find("contigs.fasta"), find("contigs_vs_ref.paf")
    if not (gfa and contigs and paf):
        return set()
    segments, linked = {}, set()
    with open(gfa, encoding="utf-8") as handle:
        for line in handle:
            cells = line.rstrip("\r\n").split("\t")
            if cells[0] == "S" and len(cells) > 2 and cells[2] != "*":
                segments[cells[1]] = cells[2].upper()
            elif cells[0] == "L" and len(cells) > 4:
                linked.add((cells[1], "end" if cells[2] == "+" else "start"))
                linked.add((cells[3], "start" if cells[4] == "+" else "end"))
    tips = set()
    for name, seq in segments.items():
        if (name, "start") not in linked or (name, "end") not in linked:
            tips.add(seq)
            tips.add(seq.translate(COMPLEMENT)[::-1])
    dead = {name for name, seq in fasta_sequences(contigs).items() if seq in tips}
    out = set()
    with open(paf, encoding="utf-8") as handle:
        for line in handle:
            c = line.rstrip("\r\n").split("\t")
            if len(c) < 12 or c[0] not in dead or "tp:A:S" in c[12:]:
                continue
            start, end, length = num(c[2]), num(c[3]), num(c[1])
            if length and (end - start) / length >= 0.5:        # most of the contig belongs to this molecule
                out.add(c[5])
    return out


def merged_with_known(candidates, novelty):
    """{(sample, tool, plasmid)} joined in one candidate with a replicon the database knows, while the database does not know this one."""
    out = set()
    for r in candidates:
        names = [n for n in (r.get("chimeric_with") or "").split(",") if n]
        sample = r.get("sample", "")
        for name in names:
            own = novelty.get((sample, name))
            if own and own != "known" and any(novelty.get((sample, other)) == "known" for other in names if other != name):
                out.add((sample, r.get("tool", ""), name))
    return out


def extra_evidence(rows, results_dir="", data_dir="", candidates=(), novelty=(), depth_low=5.0, whole=0.9):
    """{(sample, tool, plasmid): [(cause, why)]} for the causes that need more than the multiplicity table."""
    merged = merged_with_known(candidates, {(r.get("sample", ""), r.get("sequence_id", "")): r.get("novelty", "") for r in novelty})
    depth, ends, out = {}, {}, {}
    for row in rows:
        sample, plasmid, key = row.get("sample", ""), row.get("plasmid", ""), (row.get("sample", ""), row.get("tool", ""), row.get("plasmid", ""))
        combined = num(row.get("combined_coverage"))
        if combined is None:
            continue
        folders = [os.path.join(root, sample) for root in (data_dir, results_dir) if root]
        found = []
        if combined < whole and folders:
            if sample not in depth:
                depth[sample] = next((d for d in (low_depth_shares(f, depth_low) for f in folders) if d), {})
                ends[sample] = dead_end_plasmids(folders)
            share = depth[sample].get(plasmid)
            if share is not None and share >= 0.1:
                found.append(("depth_dropout", f"{share:.0%} of the plasmid below {depth_low:g}x read depth"))
            if plasmid in ends[sample]:
                found.append(("graph_tip_truncation", "an aligned contig is a dead end of the assembly graph"))
        if key in merged:
            found.append(("database_bias_merge", "joined with a replicon the database knows"))
        if found:
            out[key] = found
    return out


def causes_of(row, min_length, whole=0.9, missed=0.1, extra=()):
    combined, best = num(row.get("combined_coverage")), num(row.get("best_candidate_coverage"))
    chim, frags, redundant = num(row.get("n_chimeric_touching")), num(row.get("n_fragments")), num(row.get("n_redundant"))
    length = num(row.get("plasmid_length"))
    if combined is None:
        return [], "coverage not recorded"
    out, why = [], []
    is_missed = combined < missed
    if is_missed and length is not None and min_length and length < min_length:
        out.append("length_filter_dropout")
        why.append(f"length {length:.0f} < tool minimum {min_length:.0f}")
    for cause, reason in extra:
        if cause != "database_bias_merge":
            out.append(cause)
            why.append(reason)
    if chim and chim > 0:
        out.append("chimeric_join")
        why.append(f"{chim:.0f} chimeric candidate(s)")
    for cause, reason in extra:
        if cause == "database_bias_merge":
            out.append(cause)
            why.append(reason)
    if (frags or 0) > 0 and not (best is not None and best >= whole):
        out.append("fragmentation")
        why.append(f"{frags:.0f} fragment(s), best single {best if best is not None else 'n/a'}")
    if (redundant or 0) > 0:
        out.append("duplicate_calls")
        why.append(f"{redundant:.0f} redundant candidate(s)")
    if not out and not is_missed and best is not None and best < whole:
        out.append("low_coverage_recovery")
        why.append(f"best single candidate {best:.2f} of the plasmid")
    if not out and is_missed:
        out.append("no_cause_inferred")
        why.append(f"combined coverage {combined:.2f}")
    return out, "; ".join(why)


def analyse(rows, min_lengths, default_min, whole=0.9, missed=0.1, extra=None):
    detail, counts, failures = [], defaultdict(Counter), Counter()
    for row in rows:
        tool = row.get("tool", "")
        causes, evidence = causes_of(row, min_lengths.get(tool, default_min), whole, missed,
                                    (extra or {}).get((row.get("sample", ""), tool, row.get("plasmid", "")), ()))
        if not causes:
            continue
        detail.append({"sample": row.get("sample", ""), "tool": tool, "plasmid": row.get("plasmid", ""), "plasmid_length": row.get("plasmid_length", ""),
                       "outcome": row.get("outcome", ""), "causes": ",".join(causes), "evidence": evidence + " (inferred)"})
        failures[tool] += 1
        for c in causes:
            counts[tool][c] += 1
    summary = [{"tool": t, "cause": c, "plasmids": n, "share_of_tool_failures": f"{n / failures[t]:.4f}"}
               for t in sorted(counts) for c, n in sorted(counts[t].items())]
    return detail, summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--multiplicity", required=True, help="benchmark.candidate_multiplicity.tsv")
    ap.add_argument("--min-length", action="append", default=[], help="tool=bp, the tool's own minimum contig length; repeatable")
    ap.add_argument("--default-min-length", type=float, default=0, help="minimum length for tools not listed (0 = none known)")
    ap.add_argument("--results-dir", default="", help="folder of <sample>/ outputs (contig alignments, assembly graph)")
    ap.add_argument("--data-dir", default="", help="folder of <sample>/ inputs (truth_depth_windows.tsv)")
    ap.add_argument("--candidates", help="benchmark.candidates.tsv")
    ap.add_argument("--novelty", help="benchmark.plsdb_novelty.tsv")
    ap.add_argument("--depth-low", type=float, default=5.0, help="read depth below this counts as a dropout (default 5)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--summary", required=True)
    args = ap.parse_args(argv)
    min_lengths = {}
    for item in args.min_length:
        tool, _, bp = item.partition("=")
        if not tool or num(bp) is None:
            print(f"--min-length expects tool=bp, got {item!r}", file=sys.stderr)
            return 2
        min_lengths[tool] = float(bp)
    with open(args.multiplicity, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    extra = extra_evidence(rows, args.results_dir, args.data_dir, read_rows(args.candidates), read_rows(args.novelty), args.depth_low)
    detail, summary = analyse(rows, min_lengths, args.default_min_length, extra=extra)
    for path, fields, data in ((args.out, OUT_FIELDS, detail), (args.summary, SUMMARY_FIELDS, summary)):
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
    print(f"{len(detail)} failing plasmids tagged across {len({d['tool'] for d in detail})} tools")
    return 0


if __name__ == "__main__":
    from plasbench_common import run_cli

    sys.exit(run_cli(main))
