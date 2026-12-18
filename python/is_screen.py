#!/usr/bin/env python3
"""Screen any set of plasmid FASTA files for insertion sequences (IS) (docs/INSERTION_SEQUENCE_PLAN.md, phase 6).

  plasbench analysis is-screen plasmids/*.fasta --out-dir screen [--isfinder-fasta IS.fna] [--no-amr]

No truth, no tool is scored, and no result of a benchmark run is changed. Every record of every file is treated as one plasmid
sequence. It runs ISEScan (and ISFinder BLAST when a FASTA is given, AMRFinderPlus unless --no-amr) through annotate_reference.py
and writes <out-dir>/screen.sequences.tsv, screen.loci.tsv, screen.families.tsv, screen.shared.tsv and screen.summary.json.

Flags, so fragmented input is not read as complete plasmids:
  several_records   the file holds more than one record (an assembly in pieces, or several plasmids: the screen cannot tell)
  is_at_end         an IS reaches within 50 bp of the end of the record (cut or truncated by the assembly, if the record is linear)
"Not searched" and "caller failed" are blank, never zero. Standard library only; the callers are external.
"""

import argparse
import csv
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import is_census as census  # noqa: E402
import is_content as content  # noqa: E402

END_BP = 50
SEQUENCE_FIELDS = ("sequence_id", "file", "length", "flags", "is_copies", "is_families", "amr_genes", "amr_genes_near_is")
LOCUS_FIELDS = ("sequence_id", "start", "end", "label", "family", "source", "genes_within_1kb")
FAMILY_FIELDS = ("family", "copies", "sequences")
SHARED_FIELDS = ("element", "sequences", "sequence_ids")


def read_fasta(path):
    name, chunks = None, []
    with open(path, encoding="utf-8-sig") as handle:
        for line in handle:
            if line.startswith(">"):
                if name:
                    yield name, "".join(chunks)
                words = line[1:].split()
                name, chunks = (words[0] if words else "unnamed"), []
            elif name:
                chunks.append(line.strip())
    if name:
        yield name, "".join(chunks)


def combine(files, out_path):
    """One FASTA of all inputs. {sequence_id: (file name, length, records in that file)}. An id used twice gets the file name in front."""
    records, seen = {}, set()
    with open(out_path, "w", encoding="utf-8", newline="\n") as out:
        for path in files:
            found = list(read_fasta(path))
            if not found:
                raise SystemExit("ERROR: no FASTA record in %s" % path)
            for name, sequence in found:
                key = name if name not in seen else "%s|%s" % (Path(path).stem, name)
                while key in seen:
                    key += "_"
                seen.add(key)
                records[key] = (Path(path).name, len(sequence), len(found))
                out.write(">%s\n%s\n" % (key, sequence))
    return records


def report(records, features, callers):
    """(sequence rows, locus rows, family rows, shared rows) from annotate_reference features and caller statuses."""
    ran = [n for n in ("isescan", "isfinder") if (callers.get(n) or {}).get("status") == "ok"]
    amr_ran = (callers.get("amrfinder") or {}).get("status") == "ok"
    sequences, loci = [], []
    families, family_sequences, elements = Counter(), {}, {}
    for name, (file_name, length, in_file) in records.items():
        mine = [f for f in features if f["sequence_id"] == name]
        found = [f for f in mine if f.get("feature_type") == "insertion_sequence"]
        genes = census.merge_intervals([f for f in mine if f.get("feature_type") == "amr"])
        flags = (["several_records"] if in_file > 1 else []) + \
                (["is_at_end"] if any(f["start"] <= END_BP or f["end"] >= length - END_BP for f in found) else [])
        row = {"sequence_id": name, "file": file_name, "length": length, "flags": ";".join(flags)}
        if ran:
            names = [f.get("family") or (f["label"] if f.get("source") == "isescan" else "") for f in found]
            row.update(is_copies=len(found), is_families=len(set(names) - {""}) if "isescan" in ran else "")
            for family in filter(None, names):
                families[family] += 1
                family_sequences.setdefault(family, set()).add(name)
            for f in found:
                elements.setdefault(f["label"], set()).add(name)
        if amr_ran:
            row["amr_genes"] = len(genes)
            if ran:
                row["amr_genes_near_is"] = sum(1 for s, e in genes if any(s - census.NEAR_IS_BP <= f["end"] and f["start"] - census.NEAR_IS_BP <= e for f in found))
        sequences.append(row)
        for f in found:
            near = sorted({g["label"] for g in mine if g.get("feature_type") == "amr" and g["start"] - census.NEAR_IS_BP <= f["end"]
                           and f["start"] - census.NEAR_IS_BP <= g["end"]})
            loci.append({"sequence_id": name, "start": f["start"], "end": f["end"], "label": f["label"], "family": f.get("family", ""),
                         "source": f.get("source", ""), "genes_within_1kb": ",".join(near) if amr_ran else ""})
    family_rows = [{"family": k, "copies": v, "sequences": len(family_sequences[k])} for k, v in sorted(families.items())]
    shared = [{"element": k, "sequences": len(v), "sequence_ids": ",".join(sorted(v))} for k, v in sorted(elements.items()) if len(v) > 1]
    return sequences, loci, family_rows, shared


def screen(files, out_dir, isfinder="", amr=True, threads=2, annotate=None):
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    fasta = out_dir / "input.fna"
    records = combine([Path(f).resolve() for f in files], fasta)
    features_path, provenance_path = out_dir / "features.tsv", out_dir / "annotation_provenance.json"
    (annotate or run_annotation)(fasta, features_path, provenance_path, isfinder, amr, threads, out_dir)
    provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    callers = provenance.get("callers") or {}
    features = census.read_feature_rows(str(features_path))
    sequences, loci, families, shared = report(records, features, callers)
    census.write_tsv(out_dir / "screen.sequences.tsv", SEQUENCE_FIELDS, sequences)
    census.write_tsv(out_dir / "screen.loci.tsv", LOCUS_FIELDS, loci)
    census.write_tsv(out_dir / "screen.families.tsv", FAMILY_FIELDS, families)
    census.write_tsv(out_dir / "screen.shared.tsv", SHARED_FIELDS, shared)
    ran = [n for n in ("isescan", "isfinder") if (callers.get(n) or {}).get("status") == "ok"]
    richness, shannon, simpson = content.diversity(Counter({r["family"]: r["copies"] for r in families}))
    summary = {"files": len(files), "sequences": len(records), "callers": callers, "is_callers_finished": ran,
               "is_copies": len(loci) if ran else None, "family_richness": richness if "isescan" in ran else None,
               "shannon_families": shannon, "simpson_families": simpson,
               "meaning": "Annotated IS loci on the given sequences. No truth, no tool scored. Loci depend on the callers and versions listed."}
    (out_dir / "screen.summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def run_annotation(fasta, features_path, provenance_path, isfinder, amr, threads, work):
    env = dict(os.environ, ANNOTATE_WITH_ISESCAN="1", ANNOTATE_WITH_AMRFINDER="1" if amr else "0", ANNOTATE_WITH_MOB_TYPER="0",
               ANNOTATE_WITH_ABRICATE="0", ANNOTATE_WITH_BARRNAP="0")
    command = [sys.executable, str(HERE / "annotate_reference.py"), "--reference", str(fasta), "--out", str(features_path), "--provenance",
               str(provenance_path), "--threads", str(threads), "--isescan-scope", "all", "--workdir", str(Path(work) / "annotation_work")]
    if isfinder:
        command += ["--isfinder-fasta", str(Path(isfinder).resolve())]
    subprocess.run(command, check=True, env=env, cwd=str(work))      # ISEScan writes a working file into the current folder


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("fasta", nargs="+", help="plasmid FASTA files")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--isfinder-fasta", default=os.environ.get("ISFINDER_FASTA", ""), help="your own ISFinder FASTA (never shipped)")
    parser.add_argument("--no-amr", action="store_true", help="do not run AMRFinderPlus")
    parser.add_argument("--threads", type=int, default=int(os.environ.get("THREADS") or 2))
    args = parser.parse_args(argv)
    summary = screen(args.fasta, args.out_dir, args.isfinder_fasta, not args.no_amr, args.threads)
    if not summary["is_callers_finished"]:
        print("ERROR: no insertion sequence caller finished; see %s" % (Path(args.out_dir) / "annotation_provenance.json"), file=sys.stderr)
        return 1
    print("Screened %d sequence(s): %d IS locus(es). Results in %s" % (summary["sequences"], summary["is_copies"], args.out_dir))
    return 0


if __name__ == "__main__":
    sys.exit(main())
