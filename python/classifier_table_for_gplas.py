#!/usr/bin/env python3
"""
classifier_table_for_gplas.py -- turn a contig classifier's calls (PlasmidEC, Platon, geNomad ...) into the table gplas2_external is seeded with.

gplas2_external reads $GPLAS2_EXTERNAL_PREDICTIONS_DIR/<sample>.tsv: one row per eligible graph segment, with a plasmid or chromosome label. The only seed PlasBench could make itself was
MOB-recon's (gplas2_mob), so MOB-recon and gplas2_mob always agreed partly with themselves. Seeding gplas2 from a different tool gives the pairing the consensus module wants: MOB-recon
(a database) against gplas2 (a graph walk) started from another tool's evidence. This writes that table, and a provenance record naming the seed tool, so the consensus module knows which
tool gplas2_external repeats (and counts it as independent of MOB-recon when the seed is not MOB-recon).

The classifier labelled CONTIGS and gplas2 wants GRAPH SEGMENTS, and on a real SPAdes assembly their names share nothing (contigs NODE_1_length_..., segments 5, 7, 19). Segments are therefore
placed inside contigs by sequence (consensus_evidence.load_assembly, either strand), and a segment is labelled plasmid when most of its placements lie in contigs the classifier called
plasmid. A repeat segment sits in several contigs, so it takes the majority; a tie is chromosome; a segment found in no contig is labelled chromosome and counted in the provenance record
(`unplaced_labelled_chromosome`), because a table must name every eligible segment and an unplaced one has no evidence either way. The values are hard labels (1.0 or 0.0), not calibrated
probabilities, as in the MOB-seeded table.

  python python/classifier_table_for_gplas.py --sample S --seed-tool plasmidec --data-dir data --results-dir results --out-dir gplas_seeds

writes <out-dir>/S.tsv and <out-dir>/S.provenance.json. Standard library only.
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import consensus_evidence as ce  # noqa: E402
import copy_number  # noqa: E402
from plasbench_common import sha256  # noqa: E402

REQUIRED = ("Prob_Chromosome", "Prob_Plasmid", "Prediction", "Contig_name", "Contig_length")


class Refused(Exception):
    pass


def segment_labels(sample, seed_tool, data_dir, results_dir, minimum, rules=None):
    """({segment: 'Plasmid' | 'Chromosome'}, {segment: length}, info). Refuses an assembly whose graph is not usable, or a seed that is not a contig call on it."""
    rules = rules or ce.read_rules()
    sample_dir = Path(data_dir) / sample
    _, summary, assembly = ce.load_assembly(sample, sample_dir, rules)
    if assembly is None or assembly.get("segments") is None:
        raise Refused(f"{sample} has no assembly graph with sequences ({summary['assembly_identity']}); gplas2 cannot be seeded")
    identity = summary["assembly_identity"]
    if identity in ("graph_not_this_assembly", "graph_partly_mapped", "identity_mismatch", "no_assembly"):
        raise Refused(f"the graph is not this assembly's graph ({identity}); a seed placed through it would be a guess")
    contigs = copy_number.read_contigs(str(sample_dir / "contigs.fasta"))
    index = copy_number.build_lookup_index(contigs)
    families = ce.read_families()
    assembly["identity"] = identity
    calls, bins, reason, detail = ce.tool_calls(results_dir, sample, seed_tool, contigs, index, rules, assembly)
    if calls is None:
        raise Refused(f"{seed_tool} gave no usable contig calls for {sample} ({reason})")
    if detail["namespace"] != "contig":
        raise Refused(f"{seed_tool} names graph segments, not contigs; seed gplas2 from a tool that classifies the assembly's contigs")
    placed = assembly["placed"]
    plasmid_contigs = {c for c, v in calls.items() if v == "plasmid"}
    labels, lengths, unplaced, tied = {}, {}, 0, 0
    for name, sequence in assembly["segments"].items():
        if len(sequence) < minimum:
            continue
        lengths[name] = len(sequence)
        places = placed.get(name) or []
        if not places:
            labels[name] = "Chromosome"
            unplaced += 1
            continue
        inside = [contig in plasmid_contigs for contig, _, _ in places]
        yes = sum(inside)
        if yes * 2 == len(inside):
            tied += 1
        labels[name] = "Plasmid" if yes * 2 > len(inside) else "Chromosome"
    if not labels:
        raise Refused(f"no graph segment is at least {minimum} bp")
    info = {"seed_tool": seed_tool, "seed_family": families.get(seed_tool, {}).get("family"), "contigs_called_plasmid": len(plasmid_contigs), "segments": len(labels),
            "segments_labelled_plasmid": sum(v == "Plasmid" for v in labels.values()), "unplaced_labelled_chromosome": unplaced, "tied_labelled_chromosome": tied,
            "assembly_identity": identity, "minimum_contig_length": minimum}
    if plasmid_contigs and not info["segments_labelled_plasmid"]:
        raise Refused(f"{seed_tool} called {len(plasmid_contigs)} contig(s) plasmid but none of them holds a graph segment: refusing an all-chromosome table")
    return labels, lengths, info


def write(out_dir, sample, labels, lengths, info, paths):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    table = out / f"{sample}.tsv"
    with open(table, "w", encoding="utf-8", newline="") as handle:
        handle.write("\t".join(REQUIRED) + "\n")
        for name in sorted(labels):
            plasmid = labels[name] == "Plasmid"
            handle.write(f"{0.0 if plasmid else 1.0:.1f}\t{1.0 if plasmid else 0.0:.1f}\t{labels[name]}\t{name}\t{lengths[name]}\n")
    record = dict(info, schema_version="1.0", method="contig_classifier_hard_label_transfer",
                  interpretation="A contig classifier's plasmid calls transferred to graph segments by sequence placement; hard labels, not calibrated probabilities.",
                  inputs={k: {"path": str(p), "sha256": sha256(p)} for k, p in paths.items() if Path(p).is_file()})
    (out / f"{sample}.provenance.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return table


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sample", required=True)
    parser.add_argument("--seed-tool", required=True, help="the contig classifier whose calls seed gplas2 (a tool of config/tool_families.tsv)")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--out-dir", required=True, help="the folder GPLAS2_EXTERNAL_PREDICTIONS_DIR points at")
    parser.add_argument("--min-contig-length", type=int, default=1000, help="gplas extraction threshold (default 1000, as GPLAS2_MIN_CONTIG_LENGTH)")
    args = parser.parse_args(argv)
    if args.min_contig_length < 1:
        parser.error("--min-contig-length must be positive")
    families = ce.read_families()
    if args.seed_tool not in families:
        parser.error(f"{args.seed_tool} is not in config/tool_families.tsv: its family would be unknown")
    if families[args.seed_tool]["vote"] == "reference" or families[args.seed_tool]["level"] not in ("contig_class", "contig_bins"):
        parser.error(f"{args.seed_tool} does not classify the shared contigs, so it cannot seed a graph walk")
    try:
        labels, lengths, info = segment_labels(args.sample, args.seed_tool, args.data_dir, args.results_dir, args.min_contig_length)
    except Refused as why:
        print(f"[classifier_table_for_gplas] refused for {args.sample}: {why}", file=sys.stderr)
        return 3
    sample_dir = Path(args.data_dir) / args.sample
    table = write(args.out_dir, args.sample, labels, lengths, info, {"contigs": sample_dir / "contigs.fasta", "graph": sample_dir / "assembly_graph.gfa",
                                                                     "seed_prediction": Path(args.results_dir) / args.sample / f"pred_{args.seed_tool}.plasmid.fasta"})
    print(f"[classifier_table_for_gplas] {table}: {info['segments_labelled_plasmid']} of {info['segments']} segment(s) labelled plasmid from {args.seed_tool}'s {info['contigs_called_plasmid']} "
          f"plasmid contig(s); {info['unplaced_labelled_chromosome']} unplaced segment(s) labelled chromosome")
    return 0


if __name__ == "__main__":
    sys.exit(main())
