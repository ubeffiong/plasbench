#!/usr/bin/env python3
"""
pefr_panel.py -- the synthetic repeat panel and the calibration run of PEFR stage 2 (docs/PEFR.md).

It builds isolates whose truth is known by construction, simulates paired reads from them, writes the predictions a tool could make (some right, some wrong in a known way), runs the
real evidence chain on them (minimap2 mapping, k-mer support, corrected depth, junctions and masks, recurrence, the audit, the posterior) and measures how well the posterior's five
explanations hold up on isolates it was not fitted on. Everything is seeded: the same seed gives the same panel byte for byte.

One isolate (seeded, independent of every other):
  chromosome   three unique segments (c1..c3, 18 kb) separated by three copies of one insertion sequence IS (1.2 kb), a circle
  plasmid A    a backbone (6 kb, holding a mobile element common to every isolate) + IS      copies  3 to 6 x the chromosome
  plasmid B    a backbone (4 kb) + IS                                                          copies  8 to 12 x
  plasmid C    X R Y R Z (5 kb, R a 1 kb direct repeat); the assembler collapses R            copies  2 to 3 x
  The shared IS is the repeat that short reads cannot place: it is on the chromosome and on both plasmids, longer than the 300 base insert, so reads cannot say which molecule owns it.
  GC bias: the expected depth of each molecule is scaled by exp(b * (GC - 0.5)), b drawn per isolate.

Predictions (the label is the explanation that is true by construction; a prediction's records are the assembly's contigs, as a binning tool writes them):
  true_A, true_B        plasmid_single                 the plasmid's backbone and the IS
  chromosome_segment    chromosomal_segment            c1 alone
  chimeric_AB           chimeric_join                  A, B and the IS in one bin
  chimeric_chrom        chimeric_join                  A, a chromosome segment and the IS
  duplicated            repeat_collapsed_or_duplicated the backbone twice
  collapsed_C           repeat_collapsed_or_duplicated plasmid C as assembled, R once where the cell holds it twice
  fabricated            unsupported_sequence           random bases
  substituted           unsupported_sequence           A with 4 % of its bases changed
  truncated_A           (no label)                     A's backbone without the IS: a real plasmid, incomplete. A KNOWN BLIND SPOT, reported and kept out of the calibration.

Each isolate is its own independence cluster. A graph (assembly_graph.gfa) with the IS shared by the chromosome and both plasmids is written for every isolate, and
posterior_graph_run.py is run on it: the audit must call the structure not identifiable where the repeat is shared, and the panel counts the cases where it does not
(false certainty). The calibration is `pefr_posterior.py calibrate` on the labels above (held out by cluster). The panel is evidence that the machinery runs and what it finds on a
simulated world: the simulation is the maintainer's own, so a good result here says nothing about real isolates, and the claims ledger records it as software_only.

  pefr_panel.py --out panel_out --isolates 24 --seed 7
"""
import argparse
import math
import os
import random
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pefr_guard import guarded  # noqa: E402
import pefr_audit  # noqa: E402
import pefr_evidence  # noqa: E402
import pefr_posterior  # noqa: E402
import pefr_structure  # noqa: E402
import reference_free_checks as checks  # noqa: E402
import reference_free_evidence as rfe  # noqa: E402
from evidence_coverage import write_tsv  # noqa: E402

READ_LEN = 100
INSERT_MEAN, INSERT_SD = 300, 30
ERROR = 0.005
COMP = str.maketrans("ACGT", "TGCA")
LABEL_FIELDS = ["sample", "tool", "hypothesis"]
PANEL_FIELDS = ["sample", "tool", "label", "top_hypothesis", "p_label", "resolved", "sequence_supported", "plasmid_derived", "molecule_membership", "structure_order", "circular_closure",
                "note"]
GRAPH_FIELDS = ["sample", "identifiability", "sampler_state", "graph_model_state", "reason", "shared_repeat", "false_certainty"]
ORTH_FIELDS = ["sample", "identifiability_short_only", "identifiability_with_long_reads", "walks_locked", "walks_written", "truth_plasmids_recovered", "written_not_in_truth",
               "membership_chimeric_AB_short_only", "membership_chimeric_AB_with_orthogonal", "hic_enrichment_true_A", "hic_enrichment_chimeric_AB"]
MOBILE_SEED = 20261229


def random_sequence(rng, n, gc=0.5):
    return "".join(rng.choices("ACGT", weights=[(1 - gc) / 2, gc / 2, gc / 2, (1 - gc) / 2], k=n))


def revcomp(s):
    return s.translate(COMP)[::-1]


def gc_of(s):
    return (s.count("G") + s.count("C")) / max(1, len(s))


def mutate(rng, s, rate):
    out = list(s)
    for i in range(len(out)):
        if rng.random() < rate:
            out[i] = rng.choice([b for b in "ACGT" if b != out[i]])
    return "".join(out)


def build_isolate(seed):
    """The truth of one isolate: {"genomes": {name: (circular sequence, depth)}, "contigs": {name: (sequence, depth)}, "predictions": {tool: (records, label)}}."""
    rng = random.Random(seed)
    mobile = random_sequence(random.Random(MOBILE_SEED), 1500, 0.45)       # the same in every isolate: what recurrence can see
    base = rng.uniform(25, 45)
    bias = rng.uniform(-2.0, 2.0)
    factor = lambda seq: math.exp(bias * (gc_of(seq) - 0.5))
    chrom_gc = rng.uniform(0.40, 0.60)
    c = [random_sequence(rng, 18000, chrom_gc + off) for off in (-0.05, 0.0, 0.05)]       # segments of different GC, as a real chromosome has: what the bias fit needs
    IS = random_sequence(rng, 1200, 0.5)
    a_bb = random_sequence(rng, 4500, rng.uniform(0.40, 0.55)) + mobile
    b_bb = random_sequence(rng, 4000, rng.uniform(0.45, 0.60))
    x, r, y, z = (random_sequence(rng, n, 0.5) for n in (1000, 1000, 1000, 1000))
    c_truth, c_bb = x + r + y + r + z, x + r + y + z
    depth = {"chromosome": base, "A": base * rng.uniform(3, 6), "B": base * rng.uniform(8, 12), "C": base * rng.uniform(2, 3)}
    genomes = {"chromosome": (c[0] + IS + c[1] + IS + c[2] + IS, depth["chromosome"]), "A": (a_bb + IS, depth["A"]), "B": (b_bb + IS, depth["B"]), "C": (c_truth, depth["C"])}
    genomes = {k: (s, d * factor(s)) for k, (s, d) in genomes.items()}
    contigs = {"c1": (c[0], genomes["chromosome"][1]), "c2": (c[1], genomes["chromosome"][1]), "c3": (c[2], genomes["chromosome"][1]),
               "IS": (IS, 3 * genomes["chromosome"][1] + genomes["A"][1] + genomes["B"][1]), "A_bb": (a_bb, genomes["A"][1]), "B_bb": (b_bb, genomes["B"][1]), "C_bb": (c_bb, genomes["C"][1])}
    fab = [random_sequence(rng, 3500, 0.5), random_sequence(rng, 3500, 0.5)]
    preds = {"true_A": ([("A_bb", a_bb), ("IS", IS)], "plasmid_single"), "true_B": ([("B_bb", b_bb), ("IS", IS)], "plasmid_single"),
             "chromosome_segment": ([("c1", c[0])], "chromosomal_segment"),
             "chimeric_AB": ([("A_bb", a_bb), ("B_bb", b_bb), ("IS", IS)], "chimeric_join"), "chimeric_chrom": ([("A_bb", a_bb), ("c1", c[0]), ("IS", IS)], "chimeric_join"),
             "duplicated": ([("A_bb", a_bb), ("A_bb_copy", a_bb), ("IS", IS)], "repeat_collapsed_or_duplicated"), "collapsed_C": ([("C_bb", c_bb)], "repeat_collapsed_or_duplicated"),
             "fabricated": ([("fab1", fab[0]), ("fab2", fab[1])], "unsupported_sequence"),
             "substituted": ([("A_bb", mutate(rng, a_bb, 0.04)), ("IS", IS)], "unsupported_sequence"), "truncated_A": ([("A_bb", a_bb)], None)}
    return {"genomes": genomes, "contigs": contigs, "predictions": preds}


def simulate_pairs(genomes, rng):
    """(mate 1 lines, mate 2 lines): paired reads from circular molecules, depth as the genome's expected depth, ERROR substitutions."""
    one, two, n = [], [], 0
    for name, (seq, depth) in genomes.items():
        length = len(seq)
        wrapped = seq + seq[:1000]
        for _ in range(int(length * depth / (2 * READ_LEN))):
            frag = max(READ_LEN + 20, int(rng.gauss(INSERT_MEAN, INSERT_SD)))
            start = rng.randrange(length)
            piece = wrapped[start:start + frag]
            r1, r2 = mutate(rng, piece[:READ_LEN], ERROR), mutate(rng, revcomp(piece)[:READ_LEN], ERROR)
            n += 1
            one.append(f"@r{n}/1\n{r1}\n+\n{'I' * len(r1)}\n")
            two.append(f"@r{n}/2\n{r2}\n+\n{'I' * len(r2)}\n")
    return one, two


LONG_LEN = (6000, 12000)
LONG_ERROR = 0.04
HIC_PAIRS = 6000


def simulate_long(genomes, rng):
    """FASTQ text of long reads (6 to 12 kb, 4 % errors) from the circular molecules, at a third of each molecule's short-read depth, on either strand."""
    out, n = [], 0
    for name, (seq, depth) in genomes.items():
        length = len(seq)
        wrapped = seq + seq
        for _ in range(max(2, int(length * depth / 3 / 9000))):
            size = min(rng.randint(*LONG_LEN), length)
            start = rng.randrange(length)
            read = mutate(rng, wrapped[start:start + size], LONG_ERROR)
            if rng.random() < 0.5:
                read = revcomp(read)
            n += 1
            out.append(f"@L{n}\n{read}\n+\n{'I' * len(read)}\n")
    return "".join(out)


def simulate_hic(genomes, rng):
    """(mate 1 text, mate 2 text): Hi-C pairs, 95 % between two places of one molecule (the molecule chosen in proportion to length times depth), 5 % between two molecules."""
    names = list(genomes)
    weights = [len(genomes[n][0]) * genomes[n][1] for n in names]
    one, two = [], []
    for i in range(HIC_PAIRS):
        a = rng.choices(names, weights)[0]
        b = a if rng.random() < 0.95 else rng.choices(names, weights)[0]
        reads = []
        for m in (a, b):
            seq = genomes[m][0]
            p = rng.randrange(len(seq) - READ_LEN)
            r = seq[p:p + READ_LEN]
            reads.append(revcomp(r) if rng.random() < 0.5 else r)
        one.append(f"@h{i}/1\n{reads[0]}\n+\n{'I' * READ_LEN}\n")
        two.append(f"@h{i}/2\n{reads[1]}\n+\n{'I' * READ_LEN}\n")
    return "".join(one), "".join(two)


def write_fasta(path, records):
    Path(path).write_text("".join(f">{n}\n{s}\n" for n, s in records), encoding="utf-8")


def write_isolate(root, sample, iso, rng):
    data = Path(root) / "data" / sample
    res = Path(root) / "results" / sample
    data.mkdir(parents=True, exist_ok=True)
    res.mkdir(parents=True, exist_ok=True)
    order = ["c1", "c2", "c3", "IS", "A_bb", "B_bb", "C_bb"]
    write_fasta(data / "contigs.fasta", [(f"NODE_{i}_length_{len(iso['contigs'][n][0])}_cov_{iso['contigs'][n][1]:.2f}_{n}", iso["contigs"][n][0]) for i, n in enumerate(order, 1)])
    ids = {n: f"NODE_{i}_length_{len(iso['contigs'][n][0])}_cov_{iso['contigs'][n][1]:.2f}_{n}" for i, n in enumerate(order, 1)}
    one, two = simulate_pairs(iso["genomes"], rng)
    for mate, lines in (("1", one), ("2", two)):
        (data / f"{sample}_{mate}.fastq").write_text("".join(lines), encoding="utf-8")
    (data / "long_reads.fastq").write_text(simulate_long(iso["genomes"], rng), encoding="utf-8")
    h1, h2 = simulate_hic(iso["genomes"], rng)
    (data / "hic_R1.fastq").write_text(h1, encoding="utf-8")
    (data / "hic_R2.fastq").write_text(h2, encoding="utf-8")
    for tool, (records, _) in iso["predictions"].items():
        write_fasta(res / f"pred_{tool}.plasmid.fasta", [(ids.get(n, n), s) for n, s in records])
        members = [ids[n] for n, _ in records if n in ids]
        (res / f"pred_{tool}.bins.tsv").write_text("bin_id\tsequence_id\n" + "".join(f"bin1\t{m}\n" for m in members), encoding="utf-8")
    gfa = ["H\tVN:Z:1.0"] + [f"S\t{ids[n]}\t{iso['contigs'][n][0]}\tDP:f:{iso['contigs'][n][1]:.2f}" for n in order[:6]]
    link = lambda a, b: f"L\t{ids[a]}\t+\t{ids[b]}\t+\t0M"
    gfa += [link(a, b) for a, b in (("c1", "IS"), ("IS", "c2"), ("c2", "IS"), ("IS", "c3"), ("c3", "IS"), ("IS", "c1"), ("A_bb", "IS"), ("IS", "A_bb"), ("B_bb", "IS"), ("IS", "B_bb"))]
    (data / "assembly_graph.gfa").write_text("\n".join(gfa) + "\n", encoding="utf-8")


PERTURB_FIELDS = ["read_fraction", "isolates", "mean_p_plasmid_targets", "mean_p_plasmid_decoys", "unresolved_share", "note"]
PERTURB_FRACTIONS = (0.5, 0.2, 0.1)


def downsample_fastq(src, dst, fraction):
    """The first `fraction` of the reads of a FASTQ (reads of both mates in the same order, so the pairs stay paired)."""
    with open(src) as f:
        lines = f.read().splitlines()
    keep = max(1, int(len(lines) // 4 * fraction)) * 4
    Path(dst).write_text("\n".join(lines[:keep]) + "\n", encoding="utf-8")


def _p_by_label(prefix, labels):
    label_of = {(r["sample"], r["tool"]): r["hypothesis"] for r in labels}
    rows = pefr_audit.read_tsv_rows(prefix + ".pefr_posterior_summary.tsv")
    targets = [float(r["p_plasmid_single"]) for r in rows if label_of.get((r["sample"], r["tool"])) == "plasmid_single" and r["p_plasmid_single"]]
    decoys = [float(r["p_plasmid_single"]) for r in rows if label_of.get((r["sample"], r["tool"])) not in (None, "plasmid_single") and r["p_plasmid_single"]]
    unresolved = [r for r in rows if label_of.get((r["sample"], r["tool"]))]
    share = sum(1 for r in unresolved if str(r["resolved"]).startswith("unresolved")) / len(unresolved) if unresolved else ""
    mean = lambda v: f"{sum(v) / len(v):.4f}" if v else ""
    return mean(targets), mean(decoys), (f"{share:.4f}" if share != "" else "")


def perturbation_arm(out, prefix, samples, labels, fractions=PERTURB_FRACTIONS, threads=4):
    """The same predictions judged on less and less of the reads. A sound audit loses confidence as the data thins (the mean p(plasmid_single) of the true plasmids falls toward the prior) and
    does not gain it for the decoys. One row per read fraction, the full data first. Written to benchmark.pefr_panel_perturbation.tsv."""
    rows = [dict(zip(PERTURB_FIELDS, ["1.00", len(samples), *_p_by_label(prefix, [r for r in labels if r["sample"] in samples]), "all the reads"]))]
    for frac in fractions:
        folder = out / f"perturb_{int(frac * 100):03d}"
        shutil.rmtree(folder, ignore_errors=True)
        base = []
        for sample in samples:
            shutil.copytree(out / "results" / sample, folder / "results" / sample)
            shutil.copytree(out / "data" / sample, folder / "data" / sample)
            for mate in (1, 2):
                path = folder / "data" / sample / f"{sample}_{mate}.fastq"
                downsample_fastq(path, path, frac)
            fastas = {f.name[len("pred_"):-len(".plasmid.fasta")]: f for f in (folder / "results" / sample).glob("pred_*.plasmid.fasta")}
            observed = checks.observe(fastas, folder / "data" / sample, "", "short_read", threads=threads)
            for tool in fastas:
                base += [rfe.row(sample, tool, "short_read", cat, metric, value, source, status) for cat, metric, value, source, status in observed.get(tool, [])]
        fprefix = str(folder / "benchmark")
        write_tsv(fprefix + ".reference_free_evidence.tsv", rfe.FIELDS, base)
        extra = pefr_evidence.collect(base, folder / "results", folder / "data", [], checks.DEFAULT_MAP_PAIRS)
        pefr_evidence.write_all(fprefix, *extra)
        pefr_audit.main(["--results-dir", str(folder), "--in-prefix", fprefix, "--out-prefix", fprefix])
        pefr_posterior.main(["score", "--in-prefix", fprefix, "--out-prefix", fprefix])
        rows.append(dict(zip(PERTURB_FIELDS, [f"{frac:.2f}", len(samples), *_p_by_label(fprefix, [r for r in labels if r["sample"] in samples]), f"first {int(frac * 100)} % of the read pairs"])))
    full, lowest = rows[0], rows[-1]
    try:
        falls = float(lowest["mean_p_plasmid_targets"]) <= float(full["mean_p_plasmid_targets"])
        rows[-1]["note"] += "; confidence in the true plasmids " + ("fell" if falls else "did NOT fall") + " with less data"
    except ValueError:
        pass
    write_tsv(prefix + ".pefr_panel_perturbation.tsv", PERTURB_FIELDS, rows)
    return rows


TRUTH_SETS = (frozenset({"A_bb", "IS"}), frozenset({"B_bb", "IS"}))
_SEGMENT = re.compile(r"_(c1|c2|c3|IS|A_bb|B_bb|C_bb)$")


def short_name(name):
    m = _SEGMENT.search(name)
    return m.group(1) if m else name


def orthogonal_arm(out, prefix, base_rows, samples):
    """The same isolates with long reads and Hi-C: identifiability, the locked walks, what the conditional reconstruction wrote against the truth, and what the orthogonal evidence does to the chimeric bin."""
    folder = out / "orthogonal"
    folder.mkdir(exist_ok=True)
    oprefix = str(folder / "benchmark")
    for suffix in (".reference_free_evidence.tsv", ".pefr_extra_evidence.tsv", ".posterior_graph_status.tsv", ".posterior_switches.tsv"):
        if Path(prefix + suffix).is_file():
            shutil.copy(prefix + suffix, oprefix + suffix)
    results = out / "orthogonal" / "results"
    # the orthogonal arm reads the same predictions
    for sample in samples:
        link = results / sample
        if not link.exists():
            shutil.copytree(out / "results" / sample, link)
    full = pefr_structure.collect(base_rows, results, out / "data", [], use_long=True, use_hic=True)
    pefr_structure.write_all(oprefix, full)
    pefr_audit.main(["--results-dir", str(folder), "--in-prefix", oprefix, "--out-prefix", oprefix])
    short_ident = {r["sample"]: r["state"] for r in pefr_audit.read_tsv_rows(prefix + ".pefr_graph_identifiability.tsv")}
    full_ident = {r["sample"]: r["state"] for r in full["ident"]}
    walks, written = {}, {}
    for w in full["walks"]:
        if w["state"] == "locked":
            walks.setdefault(w["sample"], []).append(w)
    for r in full["recon"]:
        if r["status"] == "written":
            written.setdefault(r["sample"], []).append(frozenset(short_name(n) for n in r["segments"].split(";")))
    claims = {(r["sample"], r["tool"], r["claim"]): r["state"] for r in pefr_audit.read_tsv_rows(prefix + ".pefr_claims.tsv")}
    claims_o = {(r["sample"], r["tool"], r["claim"]): r["state"] for r in pefr_audit.read_tsv_rows(oprefix + ".pefr_claims.tsv")}
    hic = {(r["sample"], r["tool"]): r["value"] for r in full["evidence"] if r["metric"] == "hic_cohesion_enrichment"}
    rows = []
    for sample in samples:
        sets = written.get(sample, [])
        rows.append({"sample": sample, "identifiability_short_only": short_ident.get(sample, ""), "identifiability_with_long_reads": full_ident.get(sample, ""),
                     "walks_locked": len(walks.get(sample, [])), "walks_written": len(sets), "truth_plasmids_recovered": sum(1 for t in TRUTH_SETS if t in sets),
                     "written_not_in_truth": sum(1 for x in sets if x not in TRUTH_SETS),
                     "membership_chimeric_AB_short_only": claims.get((sample, "chimeric_AB", "molecule_membership"), ""),
                     "membership_chimeric_AB_with_orthogonal": claims_o.get((sample, "chimeric_AB", "molecule_membership"), ""),
                     "hic_enrichment_true_A": hic.get((sample, "true_A"), ""), "hic_enrichment_chimeric_AB": hic.get((sample, "chimeric_AB"), "")})
    write_tsv(prefix + ".pefr_panel_orthogonal.tsv", ORTH_FIELDS, rows)
    return rows


def run_panel(out, isolates, seed, threads=4, graph=True, perturb=0):
    """Build, run and measure the panel. Returns {"claims", "labels", "calibration", "graph", "panel"} row lists (also written under out)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    samples, labels, base_rows = [], [], []
    for i in range(isolates):
        sample = f"syn{seed}_{i:03d}"
        iso = build_isolate(seed * 100003 + i)
        write_isolate(out, sample, iso, random.Random(seed * 7919 + i))
        samples.append(sample)
        fastas = {t: out / "results" / sample / f"pred_{t}.plasmid.fasta" for t in iso["predictions"]}
        observed = checks.observe(fastas, out / "data" / sample, "", "short_read", threads=threads)
        for tool, (_, label) in iso["predictions"].items():
            base_rows += [rfe.row(sample, tool, "short_read", cat, metric, value, source, status) for cat, metric, value, source, status in observed.get(tool, [])]
            if label:
                labels.append({"sample": sample, "tool": tool, "hypothesis": label})
    prefix = str(out / "benchmark")
    write_tsv(prefix + ".reference_free_evidence.tsv", rfe.FIELDS, base_rows)
    extra = pefr_evidence.collect(base_rows, out / "results", out / "data", [], checks.DEFAULT_MAP_PAIRS)
    pefr_evidence.write_all(prefix, *extra)
    short = pefr_structure.collect(base_rows, out / "results", out / "data", [], use_long=False, use_hic=False)      # the world without long reads or Hi-C
    pefr_structure.write_all(prefix, short)
    sheet = out / "samples.tsv"
    sheet.write_text("sample_id\tsra_run\n" + "".join(f"{s}\t\n" for s in samples), encoding="utf-8")
    graph_rows = []
    if graph:
        import posterior_graph_run
        posterior_graph_run.main(["--sample-sheet", str(sheet), "--data-dir", str(out / "data"), "--results-dir", str(out / "results"), "--out-prefix", prefix])
    pefr_audit.main(["--results-dir", str(out), "--in-prefix", prefix, "--out-prefix", prefix])
    write_tsv(prefix + ".pefr_labels.tsv", LABEL_FIELDS, labels)
    pefr_posterior.main(["calibrate", "--in-prefix", prefix, "--out-prefix", prefix, "--labels", prefix + ".pefr_labels.tsv"])
    claims = pefr_audit.read_tsv_rows(prefix + ".pefr_claims.tsv")
    summary = {(r["sample"], r["tool"]): r for r in pefr_audit.read_tsv_rows(prefix + ".pefr_posterior_summary.tsv")}
    posterior = {}
    for r in pefr_audit.read_tsv_rows(prefix + ".pefr_posterior.tsv"):
        posterior[(r["sample"], r["tool"], r["hypothesis"])] = float(r["probability"])
    label_of = {(r["sample"], r["tool"]): r["hypothesis"] for r in labels}
    state = {(r["sample"], r["tool"], r["claim"]): r["state"] for r in claims}
    panel = []
    for (sample, tool), s in sorted(summary.items()):
        label = label_of.get((sample, tool), "")
        panel.append({"sample": sample, "tool": tool, "label": label, "top_hypothesis": s["top_hypothesis"],
                      "p_label": f"{posterior.get((sample, tool, label), 0):.4f}" if label else "", "resolved": s["resolved"],
                      **{c: state.get((sample, tool, c), "not_measured") for c in pefr_audit.CLAIMS[:5]},
                      "note": "known blind spot: a real plasmid without its repeat; not in the calibration" if tool == "truncated_A" else ""})
    write_tsv(prefix + ".pefr_panel.tsv", PANEL_FIELDS, panel)
    by_sample = {}
    for r in pefr_audit.read_tsv_rows(prefix + ".pefr_identifiability.tsv"):
        by_sample.setdefault(r["sample"], []).append(r)
    order = ("not_identifiable", "supported_not_unique", "resolved")
    for sample, rows in sorted(by_sample.items()):
        shown = sorted((r for r in rows if r["state"] in order), key=lambda r: order.index(r["state"])) or rows      # the audit's reading: the most cautious
        sampler = next((r["state"] for r in rows if r["producer"] == pefr_audit.REFERENCE_PRODUCER), "")
        graph_state = next((r["state"] for r in rows if r["producer"] == pefr_audit.GRAPH_PRODUCER), "")
        graph_rows.append({"sample": sample, "identifiability": shown[0]["state"], "sampler_state": sampler, "graph_model_state": graph_state, "reason": shown[0]["reason"],
                           "shared_repeat": "yes", "false_certainty": "yes" if shown[0]["state"] == "resolved" else "no"})      # every isolate in the panel shares the IS between the chromosome and both plasmids
    write_tsv(prefix + ".pefr_panel_graph.tsv", GRAPH_FIELDS, graph_rows)
    orth = orthogonal_arm(out, prefix, base_rows, samples)
    pefr_posterior.main(["decoy-fdr", "--in-prefix", prefix, "--out-prefix", prefix, "--labels", prefix + ".pefr_labels.tsv"])
    perturbation = perturbation_arm(out, prefix, samples[:perturb], labels, threads=threads) if perturb else []
    cal = pefr_audit.read_tsv_rows(prefix + ".pefr_calibration.tsv")
    return {"panel": panel, "calibration": cal, "graph": graph_rows, "labels": labels, "orthogonal": orth, "perturbation": perturbation}


@guarded
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", default="pefr_panel_out", help="folder to build the panel in (data/, results/, benchmark.pefr_*.tsv)")
    parser.add_argument("--isolates", type=int, default=24, help="independent synthetic isolates (default 24; the calibration needs at least %d)" % pefr_posterior.MIN_CLUSTERS)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--perturb", type=int, default=0, metavar="N", help="also judge the first N isolates on %s of their reads (default 0: off; each fraction repeats the whole chain)" % ", ".join(f"{int(f * 100)} %%" for f in PERTURB_FRACTIONS))
    parser.add_argument("--no-graph", action="store_true", help="skip the posterior-graph identifiability part")
    args = parser.parse_args(argv)
    if args.isolates < 1:
        print("pefr_panel: --isolates must be at least 1", file=sys.stderr)
        return 2
    result = run_panel(args.out, args.isolates, args.seed, args.threads, not args.no_graph, args.perturb)
    gate = next((r for r in result["calibration"] if r["metric"] in ("gate", "status")), {})
    correct = sum(1 for r in result["panel"] if r["label"] and r["top_hypothesis"] == r["label"])
    labelled = sum(1 for r in result["panel"] if r["label"])
    print(f"pefr_panel: {args.isolates} isolate(s), {labelled} labelled prediction(s), top hypothesis right for {correct}; calibration {gate.get('value', 'not run')}; "
          f"{sum(1 for r in result['graph'] if r['false_certainty'] == 'yes')} isolate(s) called resolved with the repeat shared (false certainty)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
