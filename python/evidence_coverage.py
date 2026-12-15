#!/usr/bin/env python3
"""
evidence_coverage.py -- does the benchmark's evidence cover a sample like this one?

For an isolate with no reference nothing can be scored. What can be said is whether the isolates the benchmark did score resemble it. This says `within`,
`partial` or `outside` evidence coverage and gives the reason for each dimension. It is NOT a statement about whether any reconstruction is correct, and
nothing here is read by a scorer, a ranking or a recommendation.

Dimensions, all knowable without a reference and measured the same way on both sides:
  platform              scored isolates on the same analysis track (the others below are counted among these only)
  organism, gram_group  how many of them are the same
  input_assembly_size_bp, input_contig_count, input_n50, input_gc_percent   of the isolate's OWN assembly (data/<sample>/contigs.fasta)
  read_depth_x          short paired read bases / own assembly length (not the reference length)

State of a dimension: a count is `within` at --min-samples or more, `partial` from 1, `outside` at 0; a measurement is `within` or `outside` the range seen
in at least --min-samples scored isolates. Anything that cannot be judged is `not_assessed`.
State of the isolate: `outside` when no scored isolate shares its platform or its Gram group (or its organism, when the Gram group is not given);
`within` when every dimension is within; otherwise `partial`.

Depth-ladder and other derived isolates (parent_sample_id in the sheet) count once, as their parent.

  evidence_coverage.py cohort  --scores scores.tsv --sample-sheet samples.tsv --data-dir data --track short_read --min-samples 5 --out-prefix results/benchmark
  evidence_coverage.py isolate --domain results/benchmark.evidence_domain.tsv --data-dir data --sample ID --run SRA --report selection_report.json
"""
import argparse
import csv
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import recommendation_model as rm  # noqa: E402
from plasbench_common import number, read_tsv_rows, reference_free_samples  # noqa: E402

COUNTED = ("organism", "gram_group")
MEASURED = tuple(rm.ASSEMBLY_STAT_FIELDS) + ("read_depth_x",)
DOMAIN_FIELDS = ["sample", "parent_sample", "analysis_track", *COUNTED, *MEASURED]
COVERAGE_FIELDS = ["sample", "analysis_track", "overall", "dimension", "value", "state", "scored_isolates", "range_min", "range_max", "reason"]
NOTE = "Coverage says whether the benchmark scored isolates like this one. It does not say a reconstruction is correct."


def _unknown(value):
    return (value or "").strip().lower() in ("", "not_recorded", "na", "unknown")


def assembly_of(sample_dir):
    for name in ("contigs.fasta", "contigs.fasta.gz"):
        if (sample_dir / name).is_file():
            return rm.assembly_stats_of_fasta(sample_dir / name)
    return {}


def stored_read_bases(sample_dir):
    """The read_bases column stage 2 measured (observed_depth.tsv), or None. Only the reads are in it; the reference length beside it is not used."""
    rows = read_tsv_rows(sample_dir / "observed_depth.tsv", comments=False, missing=list)
    return number(rows[0].get("read_bases")) if rows else None


def counted_read_bases(sample_dir, run):
    """Bases of the isolate's paired reads, for a sample stage 2 never measured. None when the reads are not on disk (not downloaded, or cleaned up)."""
    mates = [sample_dir / f"{run}_{n}.fastq.gz" for n in (1, 2)]
    if not run or not all(m.is_file() and m.stat().st_size for m in mates):
        return None
    import measure_depth
    return sum(measure_depth.fastq_bp(m) for m in mates)


def features_of(sample_dir, organism, gram_group, read_bases):
    """The coverage features of one isolate; what was not measured stays blank."""
    row = {"organism": (organism or "").strip(), "gram_group": (gram_group or "").strip()}
    stats = assembly_of(Path(sample_dir))
    for field in rm.ASSEMBLY_STAT_FIELDS:
        row[field] = stats.get(field, "")
    size = number(row.get("input_assembly_size_bp"))
    row["read_depth_x"] = f"{read_bases / size:.4f}" if read_bases and size else ""
    return row


def _dimension(name, value, state, n, reason, low="", high=""):
    return {"dimension": name, "value": value, "state": state, "scored_isolates": n, "range_min": low, "range_max": high, "reason": reason}


def assess(domain, features, track, min_samples):
    """(overall state, [one entry per dimension]) for an isolate with `features` on `track`, against the scored isolates in `domain`."""
    def parent(row):
        return row.get("parent_sample") or row.get("sample")

    same = {}
    for row in domain:
        if (row.get("analysis_track") or "short_read") == track:
            same.setdefault(parent(row), row)
    rows = list(same.values())
    n = len(rows)

    def count_state(k):
        return "within" if k >= min_samples else "partial" if k else "outside"

    out = [_dimension("platform", track, count_state(n), n, f"{n} scored isolate(s) on the {track} track; {min_samples} are needed")]
    for name in COUNTED:
        value = features.get(name, "")
        if _unknown(value):
            out.append(_dimension(name, "", "not_assessed", 0, f"the {name.replace('_', ' ')} of this isolate was not given"))
            continue
        k = sum(1 for r in rows if (r.get(name) or "").strip().lower() == value.strip().lower())
        out.append(_dimension(name, value, count_state(k), k, f"{k} of {n} scored isolate(s) on this track are {value}"))
    for name in MEASURED:
        value = number(features.get(name))
        seen = [v for v in (number(r.get(name)) for r in rows) if v is not None]
        if value is None:
            out.append(_dimension(name, "", "not_assessed", len(seen), "not measured for this isolate"))
        elif len(seen) < min_samples:
            out.append(_dimension(name, features[name], "not_assessed", len(seen), f"measured on {len(seen)} scored isolate(s); {min_samples} are needed for a range"))
        else:
            low, high = min(seen), max(seen)
            inside = low <= value <= high
            out.append(_dimension(name, features[name], "within" if inside else "outside", len(seen),
                                  f"{'inside' if inside else 'outside'} the range {low:g} to {high:g} of {len(seen)} scored isolate(s)", f"{low:g}", f"{high:g}"))

    states = {d["dimension"]: d["state"] for d in out}
    group = "gram_group" if states["gram_group"] != "not_assessed" else "organism"
    if states["platform"] == "outside" or states[group] == "outside":
        overall = "outside"
    elif all(s == "within" for s in states.values()):
        overall = "within"
    else:
        overall = "partial"
    return overall, out


def domain_rows(scores_path, sample_sheet, data_dir):
    """One feature row per scored isolate and track."""
    sheet = {r.get("sample_id"): r for r in read_tsv_rows(sample_sheet, missing=list)}
    scored = sorted({(r.get("sample"), r.get("analysis_track") or "short_read") for r in read_tsv_rows(scores_path, comments=False, missing=list) if r.get("sample")})
    rows = []
    for sample, track in scored:
        meta, sample_dir = sheet.get(sample, {}), Path(data_dir) / sample
        row = features_of(sample_dir, meta.get("organism"), meta.get("gram_group"), stored_read_bases(sample_dir))
        row.update({"sample": sample, "parent_sample": (meta.get("parent_sample_id") or "").strip(), "analysis_track": track})
        rows.append(row)
    return rows


def write_tsv(path, fields, rows):
    path = str(path)
    with open(path + ".tmp", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    os.replace(path + ".tmp", path)


def cohort(args):
    domain = domain_rows(args.scores, args.sample_sheet, args.data_dir)
    write_tsv(args.out_prefix + ".evidence_domain.tsv", DOMAIN_FIELDS, domain)
    sheet_rows = read_tsv_rows(args.sample_sheet, missing=list)
    reads_only = reference_free_samples(sheet_rows, {r["sample"] for r in domain})
    coverage = []
    for meta in sheet_rows:
        sample = meta.get("sample_id")
        if sample not in reads_only:
            continue
        sample_dir = Path(args.data_dir) / sample
        bases = counted_read_bases(sample_dir, (meta.get("sra_run") or "").strip()) if args.track == "short_read" else None
        overall, dimensions = assess(domain, features_of(sample_dir, meta.get("organism"), meta.get("gram_group"), bases), args.track, args.min_samples)
        coverage += [{"sample": sample, "analysis_track": args.track, "overall": overall, **d} for d in dimensions]
    write_tsv(args.out_prefix + ".evidence_coverage.tsv", COVERAGE_FIELDS, coverage)
    if reads_only:
        states = {r["sample"]: r["overall"] for r in coverage}
        print("[evidence_coverage] reads-only isolates: " + ", ".join(f"{sum(1 for v in states.values() if v == s)} {s}" for s in ("within", "partial", "outside")))


def isolate(args):
    report_path = Path(args.report)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if not Path(args.domain).is_file():
        result = {"state": "not_assessed", "reason": f"{Path(args.domain).name} was not found: run stage 6 of the benchmark to write it", "note": NOTE}
    else:
        sample_dir = Path(args.data_dir) / args.sample
        track = report.get("analysis_track") or "short_read"
        bases = counted_read_bases(sample_dir, args.run) if track == "short_read" else None
        features = features_of(sample_dir, report.get("organism"), report.get("gram_group"), bases)
        overall, dimensions = assess(read_tsv_rows(args.domain, comments=False), features, track, args.min_samples)
        result = {"state": overall, "note": NOTE, "dimensions": dimensions}
    report["evidence_coverage"] = result
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"[evidence_coverage] {args.sample}: {result['state']}. {NOTE}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, function, options in (("cohort", cohort, ("scores", "sample-sheet", "data-dir", "out-prefix")),
                                    ("isolate", isolate, ("domain", "data-dir", "sample", "run", "report"))):
        command = commands.add_parser(name)
        command.set_defaults(function=function)
        for option in options:
            command.add_argument("--" + option, required=True)
        command.add_argument("--min-samples", type=int, default=5)
        if name == "cohort":
            command.add_argument("--track", default="short_read")
    args = parser.parse_args(argv)
    args.function(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
