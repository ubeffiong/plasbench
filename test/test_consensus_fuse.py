#!/usr/bin/env python3
"""consensus_fuse.py: the fused methods, on a constructed isolate with known answers. No tool is run: the parents' outputs are written by hand, so every contig kept or refused can be
checked against the rule that should have decided it."""
import csv
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import consensus_evidence as ce  # noqa: E402
import consensus_fuse as cf  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def seq(n, seed):
    import random
    rng = random.Random(seed)
    return "".join(rng.choice("ACGT") for _ in range(n))


def write(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(Path(path), "w", encoding="utf-8", newline="\n") as _fh:
        _fh.write(text)


# contigs: p1, p2 = one plasmid (MOB cluster AA1); p3 = a plasmid only one family calls (carries nothing); c1 = chromosome, called plasmid by one family at chromosomal depth
CONTIGS = {"p1": (30000, 20.0), "p2": (25000, 21.0), "p3": (8000, 22.0), "c1": (400000, 10.0), "c2": (300000, 10.0), "x1": (6000, 10.5)}


def build(root, tools_plasmid, mob_rows, bins, statuses):
    data, results = root / "data" / "S1", root / "results" / "S1"
    write(data / "contigs.fasta", "".join(f">{n}_length_{l}_cov_{d}\n{seq(l, i)}\n" for i, (n, (l, d)) in enumerate(CONTIGS.items())))
    names = {n: f"{n}_length_{l}_cov_{d}" for n, (l, d) in CONTIGS.items()}
    for tool, contigs in tools_plasmid.items():
        write(results / f"pred_{tool}.plasmid.fasta", "".join(f">{names[c]}\nACGT\n" for c in contigs))
        write(results / f"pred_{tool}.bins.tsv", "bin_id\tsequence_id\n" + "".join(f"{b}\t{names[c]}\n" for b, cs in bins.get(tool, {}).items() for c in cs))
    header = "sample_id\tmolecule_type\tprimary_cluster_id\tsecondary_cluster_id\tcontig_id\tsize\tgc\tmd5\tcirculatity\trep_type(s)\trep_type_accession(s)\trelaxase_type(s)\n"
    write(results / "mob_recon" / "contig_report.txt", header + "".join(
        f"S1\t{mol}\t{cl}\t-\t{names[c]}\t100\t0.5\tx\t-\t{rep}\t-\t{rel}\n" for c, mol, cl, rep, rel in mob_rows))
    shards = root / "shards"
    for tool in statuses:
        write(shards / f"S1.{tool}.tsv", f"S1\t{tool}\tcompleted\t\tok\t\t\n")
    return data.parent, results.parent, shards, names


MOB = [("p1", "plasmid", "AA1", "IncFII", "-"), ("p2", "plasmid", "AA1", "-", "MOBF"), ("p3", "chromosome", "-", "-", "-"), ("c1", "chromosome", "-", "-", "-"),
       ("c2", "chromosome", "-", "-", "-"), ("x1", "chromosome", "-", "-", "-")]
TOOLS = {"mob_recon": ["p1", "p2"], "platon": ["p1", "p2", "c1"], "rfplasmid": ["p1", "p2", "p3"], "genomad": ["p1", "p2"]}
BINS = {"mob_recon": {"AA1": ["p1", "p2"]}}


def decisions(prefix):
    with open(str(prefix) + ".consensus_decisions.tsv", newline="", encoding="utf-8") as handle:
        return {r["contig"].split("_")[0]: r for r in csv.DictReader(handle, delimiter="\t")}


def main():
    families, rules = ce.read_families(), ce.read_rules()
    print("consensus_k")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        data, results, shards, names = build(root, TOOLS, MOB, BINS, list(TOOLS))
        usable = cf.read_shards(shards, "S1")
        check("the parents are the tools whose status shard says completed", usable == set(TOOLS), usable)
        kept, refused, bins, info, _ = cf.fuse("S1", "consensus_k", usable, results, data, families, rules)
        got = {c.split("_")[0] for c in kept}
        check("a contig called by three independent families is kept; one only a single family called is not", got == {"p1", "p2"}, got)
        check("the contig a single family called at chromosomal depth is refused with its rule, not dropped silently",
              any(r["contig"].startswith("c1") and r["rule_id"] in ("R3_likely_chromosomal", "R0_no_family_majority", "R2_single_family") for r in refused), [r["contig"] for r in refused])
        check("the kept contigs of one MOB cluster share one bin", len(bins) == 1 and sorted(next(iter(bins.values()))) == sorted(names[c] for c in ("p1", "p2")), bins)
        check("the run says which tools it read and how many families", info["tools_read"] == sorted(TOOLS) and len(info["families_voting"]) >= 2, info)
        prefix = root / "out" / "pred_consensus_k"
        prefix.parent.mkdir()
        cf.write_outputs(str(prefix), "S1", "consensus_k", kept, refused, bins, info, str(data / "S1" / "contigs.fasta"))
        fasta = (prefix.parent / "pred_consensus_k.plasmid.fasta").read_text(encoding="utf-8")
        check("the prediction FASTA holds the real contig sequences, one record per kept contig", fasta.count(">") == 2 and len(fasta.split("\n")[1]) == 30000, fasta[:80])
        d = decisions(prefix)
        check("every contig any tool called plasmid has a decision with its rule", {"p1", "p2", "p3", "c1"} <= set(d) and d["p1"]["decision"] == "kept" and d["p3"]["decision"] == "refused" and d["c1"]["rule_id"], d.keys())
        check("the same input gives the same bytes on a second run", (lambda a, b: a == b)(
            (prefix.parent / "pred_consensus_k.bins.tsv").read_bytes(), (cf.write_outputs(str(prefix) + "2", "S1", "consensus_k", *cf.fuse("S1", "consensus_k", usable, results, data, families, rules)[:4], str(data / "S1" / "contigs.fasta")) or Path(str(prefix) + "2.bins.tsv")).read_bytes()))
        kept1, _, _, _, _ = cf.fuse("S1", "consensus_k", usable, results, data, families, rules, min_families=1)
        check("k = 1 keeps the contigs one family called too, but still not the likely-chromosomal one", {"p3"} <= {c.split("_")[0] for c in kept1} and "c1" not in {c.split("_")[0] for c in kept1}, sorted(kept1))
        kept4, _, _, _, _ = cf.fuse("S1", "consensus_k", usable, results, data, families, rules, min_families=4)
        check("a higher k keeps fewer contigs", len(kept4) <= len(kept), (len(kept4), len(kept)))

    print("a parent that did not complete is never read")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        data, results, shards, _ = build(root, TOOLS, MOB, BINS, ["mob_recon", "platon"])
        usable = cf.read_shards(shards, "S1")
        check("a leftover prediction of a tool with no completed status is not a parent", usable == {"mob_recon", "platon"}, usable)
        kept, _, _, info, _ = cf.fuse("S1", "consensus_k", usable, results, data, families, rules)
        check("it is not in the tools read", "rfplasmid" not in info["tools_read"] and "genomad" not in info["tools_read"], info["tools_read"])

    print("not applicable is stated, never a result")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        data, results, shards, _ = build(root, TOOLS, MOB, BINS, ["mob_recon"])
        try:
            cf.fuse("S1", "consensus_k", cf.read_shards(shards, "S1"), results, data, families, rules)
            refused = False
        except cf.NotApplicable as why:
            refused = "needs two" in str(why)
        check("one independent family is not enough: not applicable", refused)
        out = root / "o" / "pred_consensus_k"
        out.parent.mkdir()
        rc = subprocess.run([sys.executable, str(ROOT / "python" / "consensus_fuse.py"), "--tool", "consensus_k", "--sample", "S1", "--results-dir", str(results), "--data-dir", str(data),
                             "--status-shards", str(shards), "--out-prefix", str(out)], capture_output=True, text=True)
        check("the command exits 3 and writes no prediction, so stage 4 records 'skipped' and not a zero score", rc.returncode == 3 and not (out.parent / "pred_consensus_k.plasmid.fasta").exists(), rc.stdout + rc.stderr)
        rc = subprocess.run([sys.executable, str(ROOT / "python" / "consensus_fuse.py"), "--tool", "consensus_k", "--sample", "S1", "--results-dir", str(results), "--data-dir", str(data),
                             "--out-prefix", str(out)], capture_output=True, text=True)
        check("without the status shards the command refuses rather than reading files left on disk", rc.returncode != 0 and "status" in rc.stderr, rc.stderr[-300:])

    print("consensus_mob_gplas2")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        tools = dict(TOOLS, gplas2_mob=["p1", "p2", "c1"])
        data, results, shards, _ = build(root, tools, MOB, dict(BINS, gplas2_mob={"B1": ["p1", "p2", "c1"]}), list(tools))
        try:
            cf.fuse("S1", "consensus_mob_gplas2", cf.read_shards(shards, "S1"), results, data, families, rules)
            msg = ""
        except cf.NotApplicable as why:
            msg = str(why)
        check("gplas2_mob cannot stand in for gplas2_external: its seed is MOB-recon's own labels", "gplas2_external" in msg and "seeded by MOB-recon" in msg, msg)
        tools = dict(TOOLS, gplas2_external=["p1", "c1"])
        data, results, shards, _ = build(root / "b", tools, MOB, dict(BINS, gplas2_external={"G1": ["p1", "c1"]}), list(tools))
        try:
            cf.fuse("S1", "consensus_mob_gplas2", cf.read_shards(shards, "S1"), results, data, families, rules)
            msg = ""
        except cf.NotApplicable as why:
            msg = str(why)
        check("with no record of what seeded gplas2_external the pairing cannot be called independent", "not recorded" in msg, msg)
        write(results / "S1" / "gplas2_external" / "seed_provenance.json", '{"seed_tool": "mob_recon"}')
        try:
            cf.fuse("S1", "consensus_mob_gplas2", cf.read_shards(shards, "S1"), results, data, families, rules)
            msg = ""
        except cf.NotApplicable as why:
            msg = str(why)
        check("a gplas2_external seeded by MOB-recon is refused: MOB-recon would agree with itself", "MOB-recon agreeing with itself" in msg, msg)
        write(results / "S1" / "gplas2_external" / "seed_provenance.json", '{"seed_tool": "platon"}')
        kept, refused, bins, info, _ = cf.fuse("S1", "consensus_mob_gplas2", cf.read_shards(shards, "S1"), results, data, families, rules)
        check("a recorded seed that is not MOB-recon is accepted and named in the run", info["gplas2_external_seed"] == "platon", info.get("gplas2_external_seed"))
        got = {c.split("_")[0] for c in kept}
        check("only contigs MOB-recon and gplas2_external both call are kept", got == {"p1"}, got)
        check("they sit in MOB-recon's bin", list(bins) == ["mob_AA1"], bins)

    print("consensus_k_rules splits a bin that spans depth-distinct graph bins")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        tools = dict(TOOLS, gplas2_external=["p1", "p2"])
        bins = {"mob_recon": {"AA1": ["p1", "p2"]}, "gplas2_external": {"G1": ["p1"], "G2": ["p2"]}}
        # p1 at 20x, p2 at 21x: the same depth, so no split; then make p2 four times deeper
        data, results, shards, names = build(root, tools, MOB, bins, list(tools))
        kept, _, bins_out, info, _ = cf.fuse("S1", "consensus_k_rules", cf.read_shards(shards, "S1"), results, data, families, rules)
        check("graph bins of the same depth are not split", len(bins_out) == 1, bins_out)
        CONTIGS["p2"] = (25000, 90.0)
        try:
            data, results, shards, names = build(root / "b", tools, MOB, bins, list(tools))
            kept, _, bins_out, info, _ = cf.fuse("S1", "consensus_k_rules", cf.read_shards(shards, "S1"), results, data, families, rules)
            plain = cf.fuse("S1", "consensus_k", cf.read_shards(shards, "S1"), results, data, families, rules)[2]
        finally:
            CONTIGS["p2"] = (25000, 21.0)
        check("a bin spanning graph bins 4x apart in depth is split per graph bin by the rules variant", len(bins_out) == 2 and info["applied_rules"] == ["split_database_over_merge"], (bins_out, info))
        check("and the default variant leaves it as one bin (diagnosed, not applied)", len(plain) == 1, plain)

    print("the registry")
    caps = {r["tool"]: r for r in csv.DictReader(open(ROOT / "config" / "tool_capabilities.tsv", encoding="utf-8"), delimiter="\t")}
    check("the three fused methods are registered, binning-scored, and not applicable for real-binary validation",
          all(caps[t]["method_class"] == "consensus" and caps[t]["evaluation_task"] == "binning_reconstruction" and caps[t]["validation_status"] == "not_applicable" for t in cf.VARIANTS))
    check("they are a reference family, so they never vote on their own parents", all(families[t]["vote"] == "reference" and families[t]["family"] == cf.DERIVED_FAMILY for t in cf.VARIANTS))
    sh = (ROOT / "config" / "config.sh").read_text(encoding="utf-8")
    check("every fused method is off by default", all(f'export RUN_{t.upper()}="${{RUN_{t.upper()}:-0}}"' in sh for t in cf.VARIANTS))
    stage4 = (ROOT / "scripts" / "04_run_tools.sh").read_text(encoding="utf-8")
    check("stage 4 runs each one after the tools it reads", all(f"run_consensus_arm \"$SAMPLE\" \"$RDIR\" {t} RUN_{t.upper()}" in stage4 for t in cf.VARIANTS)
          and stage4.index("run_consensus_arm \"$SAMPLE\"") > stage4.index("record_missing_tool_status \"$SAMPLE\" \"$jtool\""))

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED")
        for f in FAILURES:
            print(" -", f)
        sys.exit(1)
    print("ALL CONSENSUS FUSE TESTS PASSED")


if __name__ == "__main__":
    main()
