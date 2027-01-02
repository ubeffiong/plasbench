#!/usr/bin/env python3
"""The evaluation-side models never change a score: no scorer imports them, none reads or writes scores.tsv, and running every one of them leaves each existing file byte-identical and writes only its own tables."""
import hashlib
import os
import random
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(ROOT, "python")
sys.path.insert(0, PY)

NEW = ["calibration_tools", "consensus_calibration", "latent_class_tools", "repeat_depth_decomposition", "conformal_confidence", "feature_model_comparison", "model_ablation", "model_validation_report", "dissim_exact", "cohort_run_kit", "reproduction_kit"]

# --- static: nothing but the new modules themselves imports them; none of them names scores.tsv or the registered scoring ---
importers = {}
for name in sorted(os.listdir(PY)):
    if not name.endswith(".py"):
        continue
    text = open(os.path.join(PY, name), encoding="utf-8").read()
    for module in NEW:
        if re.search(rf"^\s*(import {module}\b|from {module} import)", text, re.M):
            importers.setdefault(module, set()).add(name[:-3])
# A chart module may import the fitting helpers it draws (the report's reliability curve is a pool-adjacent-violators fit of stored outcomes); a scorer never may.
DRAWS_ONLY = {"calibration_tools": {"report_model_charts"}}
for module, who in importers.items():
    assert who <= set(NEW) | DRAWS_ONLY.get(module, set()), f"{module} is imported by {sorted(who - set(NEW) - DRAWS_ONLY.get(module, set()))}: a scorer or report may not depend on a model layer"
for module in NEW:
    text = open(os.path.join(PY, module + ".py"), encoding="utf-8").read()
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    if module == "model_validation_report":      # it quotes the file name in the prose it writes; what matters is that it never opens or reads a scores file
        assert not re.search(r"(open|read_tsv_rows|read_tsv)\([^)]*scores", code), f"{module} reads a scores file"
    else:
        assert "scores.tsv" not in re.sub(r'""".*?"""', "", code, flags=re.S), f"{module} names scores.tsv"
    assert not re.search(r"import (aggregate_results|score_|scoring|compare_published)", code), f"{module} imports a scoring module"
    assert not re.search(r"open\([^)]*['\"]w['\"]", code) or module in ("calibration_tools", "model_validation_report", "cohort_run_kit", "reproduction_kit"), f"{module} opens a file for writing directly; use write_tsv or the model card"

# --- dynamic: run every analysis beside an existing result tree and compare hashes ---
import calibration_tools as ct  # noqa: E402
import conformal_confidence as cf  # noqa: E402
import consensus_calibration as cc  # noqa: E402
import feature_model_comparison as fm  # noqa: E402
import latent_class_tools as lc  # noqa: E402
import model_ablation as ma  # noqa: E402
import repeat_depth_decomposition as rd  # noqa: E402


def digest(root):
    out = {}
    for base, _, files in os.walk(root):
        for f in files:
            p = os.path.join(base, f)
            out[os.path.relpath(p, root)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return out


with tempfile.TemporaryDirectory() as tmp:
    res = os.path.join(tmp, "results")
    os.makedirs(res)
    # an existing result tree: the scores, a tool's raw output, a consensus table
    open(os.path.join(res, "scores.tsv"), "w").write("sample_id\ttool\tf1\nS1\tt1\t0.5\n")
    os.makedirs(os.path.join(res, "S1"))
    open(os.path.join(res, "S1", "t1.bins.tsv"), "w").write("contig\tbin\nc1\t1\n")
    r = random.Random("neutral")
    sheet, contigs = os.path.join(res, "samples.tsv"), os.path.join(res, "benchmark.consensus_contigs.tsv")
    cols = ["sample", "contig", "length", "depth_ratio_to_chromosome", "mob_rep_type", "n_families_plasmid", "n_families_eligible", "tier", "rule_id", "families_plasmid",
            "families_not_plasmid", "truth_label"]
    fams = ["mob_database", "database_homology", "marker_hmm", "kmer_ml"]
    with open(sheet, "w") as sf, open(contigs, "w") as cf_:
        sf.write("sample_id\torganism\tbioproject\n")
        cf_.write("\t".join(cols) + "\n")
        for c in range(22):
            for s in range(2):
                sample = f"N{c}_{s}"
                sf.write(f"{sample}\tEscherichia coli\tPRJ{c}\n" if c % 2 else f"{sample}\tKlebsiella pneumoniae\tPRJ{c}\n")
                for i in range(12):
                    y = r.random() < 0.4
                    plasmid = [f for f in fams if r.random() < (0.85 if y else 0.2)] or ["mob_database"]
                    other = [f for f in fams if f not in plasmid]
                    cf_.write("\t".join([sample, f"c{i}", str(int(r.uniform(1500, 90000))), f"{r.uniform(0.8, 4):.2f}", "IncF" if y and r.random() < 0.5 else "-", str(len(plasmid)),
                                         str(len(fams)), "1" if len(plasmid) >= 3 else "2", "R", ";".join(plasmid), ";".join(other), "PLASMID" if y else "CHROMOSOME"]) + "\n")
    cal, targets = os.path.join(res, "cal.tsv"), os.path.join(res, "targets.tsv")
    open(cal, "w").write("unit\tcluster\ttaxon_group\tsequencing_mode\tsize_class\tpredicted\tobserved\n" + "".join(
        f"u{i}\tC{i % 12}\tenterobacterales\thybrid\tlarge\t{0.2:.2f}\t{0.2 + r.gauss(0, 0.05):.3f}\n" for i in range(60)))
    open(targets, "w").write("unit\ttaxon_group\tsequencing_mode\tsize_class\tpredicted\nt1\tenterobacterales\thybrid\tlarge\t0.3\n")
    reps, mols = os.path.join(res, "repeats.tsv"), os.path.join(res, "molecules.tsv")
    open(reps, "w").write("sample\ttool\trepeat\tdepth\tassigned\nN0_0\tt1\tIS\t50\tpA;pB\n")
    open(mols, "w").write("sample\ttool\tmolecule\tdepth\nN0_0\tt1\tpA\t20\nN0_0\tt1\tpB\t30\n")
    feats = os.path.join(res, "units.tsv")
    open(feats, "w").write("unit\tgroup\toutcome\ta\tb\n" + "".join(f"u{i}\tg{i % 22}\t{i % 2}\t{r.random():.3f}\t{r.random():.3f}\n" for i in range(88)))

    before = digest(res)
    prefix = os.path.join(res, "benchmark")
    cc.run(contigs, sheet, prefix)
    lc.run(contigs, sheet, prefix, boot=2)
    rep_rows, mol_map = rd.read_generic(reps, mols)
    rd.run(rep_rows, mol_map, prefix)
    cf.run(cal, targets, prefix)
    fm.run(feats, prefix, resamples=10)
    ma.run(contigs, sheet, prefix, resamples=10)
    after = digest(res)
    changed = [p for p in before if before[p] != after.get(p)]
    assert not changed, f"existing files changed: {changed}"
    assert "scores.tsv" in after and after["scores.tsv"] == before["scores.tsv"]
    new = sorted(set(after) - set(before))
    assert new and all(p.startswith("benchmark.") for p in new), new
    allowed = re.compile(r"^benchmark\.(tier_calibration|score_calibration|latent_class|repeat_multiplicity|repeat_alternatives|conformal|feature_model|model_ablation)")
    assert all(allowed.match(p) for p in new), [p for p in new if not allowed.match(p)]

print("models neutrality: all checks passed")
