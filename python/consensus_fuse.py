#!/usr/bin/env python3
"""
consensus_fuse.py -- the fused (consensus) methods: one prediction per isolate built from the recorded outputs of the tools that already ran. Opt-in; never a default.

  consensus_k            contigs that at least k independent evidence families call plasmid (default k = 2; CONSENSUS_MIN_FAMILIES), unless the families conflict, the contig looks
                         chromosomal (one family, chromosomal depth, no replicon) or its agreed group holds no replicon or relaxase hit. Bins follow MOB-recon's clusters, and where a
                         contig has none, the groups the tools' own bins form.
  consensus_k_rules      the same contigs, with the one rule the default only diagnoses applied: a MOB-recon bin that spans graph bins of different depth (database_over_merge) is split
                         per graph bin. Merging is never applied here: a fragmented bin is already one MOB-recon bin. Run beside consensus_k to learn whether the rule helps.
  consensus_mob_gplas2   the profile of the workflow this implements: contigs that MOB-recon and gplas2 seeded by a classifier table (gplas2_external) both call plasmid, in MOB-recon's
                         bins. It refuses to run on gplas2_mob, whose seed is MOB-recon's own labels: agreement with it would be MOB-recon agreeing with itself.

Every contig kept, and every contig the rules refused, is written to pred_<tool>.consensus_decisions.tsv with the rule and the reason. The output is an ordinary prediction
(pred_<tool>.plasmid.fasta and pred_<tool>.bins.tsv), scored by stage 5 like any tool and shown as a derived arm: it is built from tools already ranked, so it is left out of the
headline ranking and of the comparisons among independent tools, and it never changes another tool's score or rank. A parent that failed is never silently dropped: the run says which
tools it read, and one with fewer than two independent evidence families is not applicable (exit 3), not a result.

Standard library only.
"""
import argparse
import csv
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import consensus_evidence as ce  # noqa: E402
import consensus_tiers as tiers  # noqa: E402

VARIANTS = {"consensus_k": "k", "consensus_k_rules": "k_rules", "consensus_mob_gplas2": "mob_gplas2"}
DERIVED_FAMILY = "consensus_derived"
# a contig with one of these rules is not kept: the families conflict, it looks chromosomal, or its agreed group has no replicon evidence
REFUSED_RULES = ("R3_conflict", "R3_likely_chromosomal", "R1_no_rep_in_core")
DECISION_FIELDS = ["sample", "tool", "contig", "length", "decision", "tier", "rule_id", "n_families_plasmid", "families_plasmid", "bin", "reason"]
NOT_APPLICABLE = 3


class NotApplicable(Exception):
    pass


def read_shards(shard_dir, sample):
    """Tools whose last run for the sample completed or was reused, from the per-tool status shards stage 4 writes (<sample>.<tool>.tsv)."""
    usable = set()
    for path in sorted(Path(shard_dir).glob(f"{sample}.*.tsv")):
        with open(path, newline="", encoding="utf-8-sig") as handle:
            for row in csv.reader(handle, delimiter="\t"):
                if len(row) >= 3 and row[0] == sample and row[2] in ce.USABLE_STATUS:
                    usable.add(row[1])
    return usable


def _components(contigs_in, bins_by_tool):
    return tiers._components(contigs_in, bins_by_tool)


def _group(kept, context, rows, overlap, families, rules, tiers_of, sizes, apply_rules):
    """{bin id: [contigs]} for the kept contigs. MOB-recon's cluster when the contig has one, else the group the tools' own bins form around it, else the contig alone."""
    mob, bins_by_tool = context["mob"] or {}, context["bins_by_tool"]
    by_bin = defaultdict(list)
    loose = []
    for c in kept:
        info = mob.get(c) or {}
        if info.get("cluster") and info.get("molecule") == "plasmid":
            by_bin[f"mob_{info['cluster']}"].append(c)
        else:
            loose.append(c)
    for group in _components(loose, {t: b for t, b in bins_by_tool.items() if t != "mob_recon"}) if loose else []:
        by_bin[f"bin_{sorted(group)[0]}"] = sorted(group)
    if apply_rules:
        flagged = {r["bin"]: r for r in tiers.bin_rows(rows[0]["sample"] if rows else "", context["contigs"], bins_by_tool, families, rules, mob, tiers_of, overlap, sizes)
                   if r["tool"] == "mob_recon" and r["diagnostic"] == "database_over_merge"}
        for name in list(by_bin):
            source = name[len("mob_"):] if name.startswith("mob_") else ""
            if source not in flagged:
                continue
            partners = [p.split(":", 1) for p in flagged[source]["diagnostic_with"].split(";") if ":" in p]
            owner = {}
            for tool, bin_id in partners:
                for c in bins_by_tool.get(tool, {}).get(bin_id, []):
                    owner.setdefault(c, f"{name}_{tool}_{bin_id}")
            split = defaultdict(list)
            for c in by_bin[name]:
                split[owner.get(c, f"{name}_unassigned")].append(c)
            if len(split) > 1:
                del by_bin[name]
                by_bin.update(split)
    return {b: sorted(cs) for b, cs in by_bin.items()}


def fuse(sample, tool, usable, results_dir, data_dir, families=None, rules=None, loci=None, min_families=2, sizes=None):
    """(kept {contig: row}, refused [row], bins {bin id: [contigs]}, info). NotApplicable when the isolate cannot support the method."""
    variant = VARIANTS[tool]
    families = families or ce.read_families()
    rules = rules or ce.read_rules()
    parents = sorted(t for t in usable if families.get(t, {}).get("family") != DERIVED_FAMILY)
    _, summary, overlap, calls, labels, left_out, _, context = ce.one_isolate(sample, parents, families, rules, results_dir, data_dir)
    families = context["families"]            # this isolate's: gplas2_external repeats the tool that seeded it, when that was recorded
    eligible = {fam for fam in (tiers.vote_family(t, families, set(calls)) for t in calls) if fam}
    if len(eligible) < 2:
        raise NotApplicable(f"{len(eligible)} independent evidence family could assess {sample}; a consensus needs two")
    if variant == "mob_gplas2":
        missing = [t for t in ("mob_recon", "gplas2_external") if t not in calls]
        if missing:
            seed = " (gplas2_mob is seeded by MOB-recon's own labels, so it cannot stand in)" if "gplas2_mob" in calls else ""
            raise NotApplicable(f"consensus_mob_gplas2 needs {' and '.join(missing)} to have run on the shared assembly{seed}")
        seeded_by = context["gplas2_external_seed"]
        if seeded_by is None:
            raise NotApplicable("the tool that seeded gplas2_external is not recorded for this isolate (python/classifier_table_for_gplas.py writes the record), so its agreement with MOB-recon cannot be called independent")
        if seeded_by == "mob_recon" or "mob_recon" in families.get(seeded_by, {}).get("depends_on", []):
            raise NotApplicable(f"gplas2_external was seeded by {seeded_by}, which is MOB-recon's own evidence: their agreement would be MOB-recon agreeing with itself")
    contigs = context["contigs"]
    rows, tiers_of, info = tiers.contig_rows(sample, contigs, calls, context["bins_by_tool"], families, rules, context["mob"], loci, labels, overlap)
    by_contig = {r["contig"]: r for r in rows}
    kept, refused = {}, []
    for contig, row in by_contig.items():
        if variant == "mob_gplas2":
            both = calls["mob_recon"].get(contig) == "plasmid" and calls["gplas2_external"].get(contig) == "plasmid"
            ok, why = both, ("MOB-recon and gplas2_external both call it plasmid" if both else "not called plasmid by both MOB-recon and gplas2_external")
        else:
            n = int(row["n_families_plasmid"] or 0)
            ok = n >= min_families and row["rule_id"] not in REFUSED_RULES
            why = row["reason"] if ok else (f"{n} independent families call it plasmid, fewer than {min_families}" if n < min_families else f"refused by {row['rule_id']}: {row['reason']}")
        (kept.__setitem__(contig, dict(row, _why=why)) if ok else refused.append(dict(row, _why=why)))
    bins = _group(sorted(kept), context, rows, overlap, families, rules, tiers_of, sizes, variant == "k_rules")
    if variant == "mob_gplas2":
        # MOB-recon's own bins, restricted to the contigs both tools called
        mob_bins = context["bins_by_tool"].get("mob_recon", {})
        regrouped = {f"mob_{b}": sorted(c for c in cs if c in kept) for b, cs in mob_bins.items()}
        bins = {b: cs for b, cs in regrouped.items() if cs}
        for c in sorted(kept):
            if not any(c in cs for cs in bins.values()):
                bins[f"bin_{c}"] = [c]
    info.update({"variant": variant, "min_families": min_families, "tools_read": sorted(calls), "tools_left_out": left_out, "families_voting": sorted(eligible), "gplas2_external_seed": context["gplas2_external_seed"],
                 "contigs_kept": len(kept), "contigs_refused": len(refused), "bins": len(bins), "assembly_identity": summary["assembly_identity"],
                 "applied_rules": ["split_database_over_merge"] if variant == "k_rules" else []})
    return kept, refused, bins, info, contigs


def write_outputs(prefix, sample, tool, kept, refused, bins, info, contigs_path):
    sequences = {}
    name = None
    with open(contigs_path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith(">"):
                name = line[1:].strip().split()[0] if line[1:].strip() else ""
                if not name or name in sequences:
                    raise ValueError(f"{contigs_path}: contig name {name!r} is {'empty' if not name else 'used twice'}; the assembly cannot be read by name")
                sequences[name] = []
            elif name is not None:
                sequences[name].append(line.strip())
    with open(prefix + ".plasmid.fasta", "w", encoding="utf-8", newline="\n") as handle:
        for contig in sorted(kept):
            handle.write(f">{contig}\n{''.join(sequences[contig])}\n")
    with open(prefix + ".bins.tsv", "w", encoding="utf-8", newline="\n") as handle:
        handle.write("bin_id\tsequence_id\n")
        for bin_id in sorted(bins):
            for contig in bins[bin_id]:
                handle.write(f"{bin_id}\t{contig}\n")
    where = {c: b for b, cs in bins.items() for c in cs}
    with open(prefix + ".consensus_decisions.tsv", "w", encoding="utf-8", newline="\n") as handle:
        writer = csv.DictWriter(handle, fieldnames=DECISION_FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        for decision, group in (("kept", kept.values()), ("refused", refused)):
            for r in sorted(group, key=lambda x: x["contig"]):
                writer.writerow({"sample": sample, "tool": tool, "contig": r["contig"], "length": r["length"], "decision": decision, "tier": r["tier"], "rule_id": r["rule_id"],
                                 "n_families_plasmid": r["n_families_plasmid"], "families_plasmid": r["families_plasmid"], "bin": where.get(r["contig"], ""), "reason": r["_why"]})
    with open(prefix + ".consensus_info.json", "w", encoding="utf-8", newline="\n") as handle:
        json.dump(info, handle, indent=2, sort_keys=True, default=str)
        handle.write("\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tool", required=True, choices=sorted(VARIANTS))
    parser.add_argument("--sample", required=True)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--status-shards", help="directory of <sample>.<tool>.tsv status files written by stage 4")
    parser.add_argument("--tool-status", help="a tool_status.tsv instead of shards")
    parser.add_argument("--out-prefix", required=True, help="results/<sample>/pred_<tool>")
    parser.add_argument("--min-families", type=int, default=2)
    args = parser.parse_args(argv)
    if args.min_families < 1:
        parser.error("--min-families must be at least 1")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.sample):
        parser.error(f"--sample {args.sample!r} is not a sample name (letters, digits, '.', '_' and '-' only): it names folders and files")
    if args.tool_status and not os.path.isfile(args.tool_status):
        parser.error(f"--tool-status {args.tool_status} does not exist")
    if args.status_shards and not os.path.isdir(args.status_shards):
        parser.error(f"--status-shards {args.status_shards} is not a folder")
    if args.status_shards:
        usable = read_shards(args.status_shards, args.sample)
    elif args.tool_status:
        usable = ce.read_status(args.tool_status).get(args.sample, set())
    else:
        parser.error("give --status-shards or --tool-status: the parents are the tools that completed, never the files left on disk")
    loci = {c: v for (smp, c), v in ce.read_loci(os.path.join(args.results_dir, "benchmark.reference_free_consensus.tsv")).items() if smp == args.sample} or None
    try:
        kept, refused, bins, info, _ = fuse(args.sample, args.tool, usable, args.results_dir, args.data_dir, loci=loci, min_families=args.min_families, sizes=tiers.read_sizes())
    except NotApplicable as why:
        print(f"[consensus_fuse] {args.tool} not applicable for {args.sample}: {why}")
        return NOT_APPLICABLE
    if not kept:
        print(f"[consensus_fuse] {args.tool} kept no contig of {args.sample} ({len(refused)} refused); an empty prediction is written")
    try:
        write_outputs(args.out_prefix, args.sample, args.tool, kept, refused, bins, info, os.path.join(args.data_dir, args.sample, "contigs.fasta"))
    except (ValueError, OSError) as error:
        print(f"[consensus_fuse] {args.tool} {args.sample}: {error}", file=sys.stderr)
        return 1
    print(f"[consensus_fuse] {args.tool} {args.sample}: kept {len(kept)} contig(s) in {len(bins)} bin(s), refused {len(refused)}; read {', '.join(info['tools_read'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
