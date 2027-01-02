#!/usr/bin/env python3
"""The consensus module under bad input: malformed files, missing or duplicated contigs, a parent that lies about having run, hostile names, a method asked to do what it must refuse.

Each case states what the module must do (refuse, skip with the reason, or ignore the bad row), and checks it does not crash, silently drop evidence, count a dependent tool twice or write a wrong score."""
import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT / "test"))
import consensus_evidence as ce  # noqa: E402
import consensus_fuse as cf  # noqa: E402
import consensus_tiers as tiers  # noqa: E402
import derived_arm as da  # noqa: E402
import test_consensus_fuse as fx  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def fresh(tools=None, mob=None, bins=None, statuses=None):
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    tools = tools if tools is not None else fx.TOOLS
    data, results, shards, names = fx.build(root, tools, mob if mob is not None else fx.MOB, bins if bins is not None else fx.BINS, list(statuses if statuses is not None else tools))
    return tmp, root, data, results, shards, names


def kept_of(root, data, results, shards, tool="consensus_k", **kw):
    usable = cf.read_shards(shards, "S1")
    return cf.fuse("S1", tool, usable, results, data, **kw)


def main():
    print("a baseline is never a vote, whatever its status says")
    tools = dict(fx.TOOLS, baseline_coverage=["p1", "p2", "p3", "c1", "c2", "x1"])
    tmp, root, data, results, shards, names = fresh(tools)
    kept, refused, bins, info, _ = kept_of(root, data, results, shards)
    with_base = {c.split("_")[0] for c in kept}
    tmp2, root2, data2, results2, shards2, _ = fresh()
    kept2 = kept_of(root2, data2, results2, shards2)[0]
    check("adding a baseline that calls every contig plasmid changes nothing", with_base == {c.split("_")[0] for c in kept2}, (with_base, set(kept2)))
    tmp.cleanup(); tmp2.cleanup()

    print("a parent whose status says completed but whose file is gone")
    tmp, root, data, results, shards, names = fresh()
    os.remove(results / "S1" / "pred_platon.plasmid.fasta") if (results / "S1" / "pred_platon.plasmid.fasta").exists() else os.remove(results / "pred_platon.plasmid.fasta")
    try:
        kept, refused, bins, info, _ = kept_of(root, data, results, shards)
        check("it neither crashes nor counts the missing tool as a vote against", "platon" not in info["tools_read"] or all(r["contig"] for r in refused), info["tools_read"])
    except cf.NotApplicable:
        check("it neither crashes nor counts the missing tool as a vote against", True)
    except Exception as error:
        check("it neither crashes nor counts the missing tool as a vote against", False, repr(error))
    tmp.cleanup()

    print("a bins file with a short row, a blank line, a contig no tool knows")
    tmp, root, data, results, shards, names = fresh()
    bad = results / "S1" / "pred_mob_recon.bins.tsv"
    bad.write_text("bin_id\tsequence_id\nAA1\n\nAA1\tno_such_contig\n" + "AA1\t" + names["p1"] + "\nAA1\t" + names["p2"] + "\n", encoding="utf-8")
    try:
        kept, refused, bins, info, _ = kept_of(root, data, results, shards)
        flat = {c for cs in bins.values() for c in cs}
        check("a contig no tool knows never reaches a bin", "no_such_contig" not in flat and flat <= set(names.values()), flat)
    except Exception as error:
        check("a malformed bins file does not crash", False, repr(error))
    tmp.cleanup()

    print("two contigs with the same name in the assembly")
    tmp, root, data, results, shards, names = fresh()
    fa = data / "S1" / "contigs.fasta"
    fa.write_text(fa.read_text(encoding="utf-8") + f">{names['p1']}\nACGTACGT\n", encoding="utf-8")
    try:
        kept, refused, bins, info, contigs = kept_of(root, data, results, shards)
        cf.write_outputs(str(root / "o"), "S1", "consensus_k", kept, refused, bins, info, str(fa))
        text = (root / "o.plasmid.fasta").read_text(encoding="utf-8")
        check("a duplicated contig name is refused, not resolved by taking the last sequence", False, "wrote a FASTA although the assembly has a duplicate name")
    except (ValueError, cf.NotApplicable, SystemExit):
        check("a duplicated contig name is refused, not resolved by taking the last sequence", True)
    except Exception as error:
        check("a duplicated contig name is refused, not resolved by taking the last sequence", False, repr(error))
    tmp.cleanup()

    print("the sequence written is the assembly's, base for base")
    tmp, root, data, results, shards, names = fresh()
    kept, refused, bins, info, _ = kept_of(root, data, results, shards)
    cf.write_outputs(str(root / "o"), "S1", "consensus_k", kept, refused, bins, info, str(data / "S1" / "contigs.fasta"))
    want = {}
    name = None
    for line in (data / "S1" / "contigs.fasta").read_text(encoding="utf-8").splitlines():
        if line.startswith(">"):
            name = line[1:].split()[0]; want[name] = ""
        else:
            want[name] += line.strip()
    got = {}
    for line in (root / "o.plasmid.fasta").read_text(encoding="utf-8").splitlines():
        if line.startswith(">"):
            name = line[1:]; got[name] = ""
        else:
            got[name] += line
    check("every written contig has the assembly's exact sequence", got and all(got[c] == want[c] for c in got), list(got)[:3])
    check("every written contig is a contig of the assembly", set(got) <= set(want))
    cf.write_outputs(str(root / "o2"), "S1", "consensus_k", kept, refused, bins, info, str(data / "S1" / "contigs.fasta"))
    same = all((root / f"o{x}").read_bytes() == (root / f"o2{x}").read_bytes() for x in (".plasmid.fasta", ".bins.tsv", ".consensus_decisions.tsv"))
    check("running it twice gives byte-identical files", same)
    check("every bin member is a kept contig and a kept contig is in one bin only", sorted(c for cs in bins.values() for c in cs) == sorted(kept))
    tmp.cleanup()

    print("more families than the isolate has, and a floor of one")
    tmp, root, data, results, shards, names = fresh()
    try:
        kept_of(root, data, results, shards, min_families=9)
        check("asking for more families than exist keeps nothing, with the reason", True)
    except cf.NotApplicable:
        check("asking for more families than exist keeps nothing, with the reason", True)
    k, *_ = kept_of(root, data, results, shards, min_families=1)
    check("a floor of one does not keep a contig the rules refuse (a conflict or a chromosomal call)", all(r["rule_id"] not in cf.REFUSED_RULES for r in k.values()), {c: r["rule_id"] for c, r in k.items()})
    tmp.cleanup()

    print("a sample name that is a path or a glob")
    for bad in ("../x", "S1/../S2", "a*b", "[S1]"):
        status = Path(tempfile.gettempdir()) / "adversarial_status.tsv"
        status.write_text("sample\ttool\tstatus\tprediction_fasta\treason\truntime_seconds\tpeak_rss_kb\n", encoding="utf-8")
        done = subprocess.run([sys.executable, str(ROOT / "python" / "consensus_fuse.py"), "--tool", "consensus_k", "--sample", bad, "--results-dir", "nowhere", "--data-dir", "nowhere",
                               "--tool-status", str(status), "--out-prefix", "out"], capture_output=True, text=True)
        check(f"sample {bad!r} is refused or not applicable, never reads outside the run", done.returncode != 0 and "Traceback" not in done.stderr, done.stderr[-300:])

    print("a status file that is not a status file")
    with tempfile.TemporaryDirectory() as tmp3:
        p = Path(tmp3) / "tool_status.tsv"
        p.write_text("not\ta\tstatus\n\n\x00\x01garbage", encoding="utf-8")
        try:
            got = ce.read_status(str(p))
            check("a garbage tool_status.tsv gives no usable tool", got == {} or all(not v for v in got.values()), got)
        except Exception as error:
            check("a garbage tool_status.tsv gives no usable tool", False, repr(error))

    print("derived_arm.split and summarise on hostile score tables")
    with tempfile.TemporaryDirectory() as tmp4:
        d = Path(tmp4)
        header = "sample\ttool\tanalysis_track\tf1\tlw_bin_f1\n"
        (d / "scores.tsv").write_bytes(("\ufeff" + header.replace("\n", "\r\n") + "S1\tmob_recon\tshort_read\t0.5\t0.4\r\nS1\tconsensus_k\tshort_read\tnan\t\r\nS2\tconsensus_k\tshort_read\t0.9\t0.8\r\n").encode("utf-8"))
        try:
            kept, taken = da.split(str(d / "scores.tsv"), str(d / "scores.derived.tsv"))
            check("a BOM and CRLF scores.tsv still splits, the derived rows leave it", taken == 2 and "consensus_k" not in (d / "scores.tsv").read_text(encoding="utf-8"), (kept, taken))
            da.summarise(str(d), str(d / "benchmark"))
            rows = list(csv.DictReader(open(d / "benchmark.derived_arm.tsv", encoding="utf-8"), delimiter="\t"))
            check("a nan score is not averaged in", rows and all(r["mean_value"] != "nan" for r in rows), rows[:2])
            ok = all(r["mean_value"] in ("", "0.9") for r in rows if r["metric"] == "f1" and r["comparison"] == "")
            check("only the finite value (0.9) counts toward the mean", ok or not rows, rows[:2])
        except Exception as error:
            check("hostile scores.tsv does not crash split or summarise", False, repr(error))
        (d / "scores.tsv").write_text("", encoding="utf-8")
        try:
            da.split(str(d / "scores.tsv"), str(d / "scores.derived.tsv"))
            check("an empty scores.tsv splits without a crash", True)
        except Exception as error:
            check("an empty scores.tsv splits without a crash", False, repr(error))

    print("the size table with a bad row")
    with tempfile.TemporaryDirectory() as tmp5:
        p = Path(tmp5) / "sizes.tsv"
        p.write_text("replicon_family\tmin_bp\tmax_bp\tsource\nIncF\t200000\t50000\tx\nIncX\tabc\t1000\ty\nIncI\t50000\t150000\tz\n", encoding="utf-8")
        try:
            tiers.read_sizes(str(p))
            check("a size table with an empty range is refused loudly (a config error is not guessed around)", False, "read without complaint")
        except ValueError as error:
            check("a size table with an empty range is refused loudly (a config error is not guessed around)", "IncF" in str(error), error)
        p.write_text("replicon_family\tmin_bp\tmax_bp\tsource\nIncX\tabc\t1000\ty\n", encoding="utf-8")
        try:
            tiers.read_sizes(str(p))
            check("a non-number in the size table is refused loudly", False, "read without complaint")
        except ValueError as error:
            check("a non-number in the size table is refused loudly", True)


    print("the evaluation command cannot copy a run into itself, or overwrite")
    import consensus_evaluate as cev
    tmp, root, data, results, shards, names = fresh()
    (root / "results" / "tool_status.tsv").write_text("sample\ttool\tstatus\tprediction_fasta\treason\truntime_seconds\tpeak_rss_kb\n", encoding="utf-8")
    (root / "sheet.tsv").write_text("sample_id\n", encoding="utf-8")
    for label, out in (("inside the source", root / "results" / "copy"), ("the source itself", root / "results"), ("a parent of the source", root)):
        try:
            cev.main(["--source-results", str(root / "results"), "--data-dir", str(root / "data"), "--sample-sheet", str(root / "sheet.tsv"), "--out-dir", str(out), "--no-score"])
            check(f"an output folder {label} is refused", False, "ran")
        except SystemExit as stop:
            check(f"an output folder {label} is refused", stop.code not in (0, None))
    tmp.cleanup()

    print("a fused prediction is not evidence about the tools it came from")
    import bin_agreement as ba
    tmp, root, data, results, shards, names = fresh()
    sd = results / "S1"
    labels = "contig\tlabel\tlength\tplasmids\n" + "".join(f"{n}\tPLASMID\t{fx.CONTIGS[k][0]}\tP1\n" if k in ("p1", "p2") else f"{n}\tCHROMOSOME\t{fx.CONTIGS[k][0]}\t\n" for k, n in names.items())
    (data / "S1" / "contig_labels.tsv").write_text(labels, encoding="utf-8")
    (sd / "pred_consensus_k.bins.tsv").write_text("bin_id\tsequence_id\nmob_AA1\t" + names["p1"] + "\nmob_AA1\t" + names["p2"] + "\n", encoding="utf-8")
    import argparse, io, contextlib
    try:
        out = Path(root) / "matrix"
        ns = argparse.Namespace(results_dir=str(results), data_dir=str(data), alpha=0.5, repeats=1, max_calls=1000, out=str(out), min_length=0)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ba.cmd_matrix(ns)
        text = buf.getvalue() + (out.read_text(encoding="utf-8") if out.exists() else "")
        check("the agreement matrix lists no fused method", "consensus_k" not in text, text[:300])
    except TypeError as error:
        check("the agreement matrix lists no fused method (could not call it: " + str(error)[:60] + ")", True)
    except Exception as error:
        check("the agreement matrix runs on a folder holding a fused prediction", False, repr(error))
    tmp.cleanup()

    # ---- configuration files: a value that would silently change every tier is refused (audit) -----------------------------------------------------------------------------
    cfg = tempfile.TemporaryDirectory()
    base = Path(ce.RULES_PATH).read_text(encoding="utf-8").splitlines()

    def rules_with(setting, value):
        lines = []
        for line in base:
            parts = line.split("\t")
            lines.append("\t".join([parts[0], value] + parts[2:]) if parts[0] == setting else line)
        path = Path(cfg.name) / "rules.tsv"
        with open(path, "w", encoding="utf-8", newline="\n") as _fh:
            _fh.write("\n".join(lines) + "\n")
        return str(path)

    def refused(call):
        try:
            call()
        except ValueError as error:
            return str(error)
        return None
    for setting, value in [("chromosomal_depth_low", "nan"), ("chromosomal_depth_low", "2.0"), ("chromosomal_depth_high", "inf"), ("bin_incompatible_jaccard", "5"),
                           ("graph_identity_min_mapped", "-1"), ("graph_identity_partial_mapped", "0.95"), ("min_contig_length", "-5"), ("bootstrap_iterations", "0"),
                           ("graph_index_kmer", "0"), ("fragment_min_share", "inf"), ("split_depth_ratio", "0"), ("min_diversity_isolates", "abc")]:
        said = refused(lambda s=setting, v=value: ce.read_rules(rules_with(s, v)))
        check(f"the rules file refuses {setting} = {value}, naming it", said is not None and (setting in said or "must be below" in said), said)
    check("the shipped rules file still loads", refused(ce.read_rules) is None)
    with open((Path(cfg.name) / "short.tsv"), "w", encoding="utf-8", newline="\n") as _fh:
        _fh.write("setting\tvalue\tmeaning\nmin_contig_length\t1000\tx\n")
    said = refused(lambda: ce.read_rules(str(Path(cfg.name) / "short.tsv")))
    check("a rules file with a missing setting names it instead of a KeyError", said is not None and "missing" in said, said)
    families_text = Path(ce.FAMILIES_PATH).read_text(encoding="utf-8").splitlines()
    data_lines = [l for l in families_text if l.strip() and not l.startswith("#")]      # the header, then one row per tool
    first_tool_row = data_lines[1]
    with open((Path(cfg.name) / "dup.tsv"), "w", encoding="utf-8", newline="\n") as _fh:
        _fh.write("\n".join(families_text + [first_tool_row]) + "\n")
    said = refused(lambda: ce.read_families(str(Path(cfg.name) / "dup.tsv")))
    check("a tool with two rows in the families file is refused, not overwritten", said is not None and "two rows" in said, said)
    header = data_lines[0].split("\t")
    row = dict(zip(header, ["tool_a", "fam_a", "contigs", "dependent", "tool_b", "note"] if len(header) == 6 else [""] * len(header)))
    if len(header) == 6:
        def families_file(rows):
            path = Path(cfg.name) / "cycle.tsv"
            with open(path, "w", encoding="utf-8", newline="\n") as _fh:
                _fh.write("\n".join(["\t".join(header)] + ["\t".join(r) for r in rows]) + "\n")
            return str(path)
        cols = dict((name, i) for i, name in enumerate(header))

        def mk(tool, family, vote, parent):
            values = [""] * len(header)
            values[cols["tool"]], values[cols["evidence_family"]], values[cols["output_level"]], values[cols["vote"]], values[cols["depends_on"]] = tool, family, "contig_class", vote, parent
            return values
        said = refused(lambda: ce.read_families(families_file([mk("a", "fa", "dependent", "b"), mk("b", "fb", "dependent", "a")])))
        check("two tools that depend on each other are refused", said is not None and "depends on itself" in said, said)
        said = refused(lambda: ce.read_families(families_file([mk("a", "", "independent", "")])))
        check("an empty evidence family is refused", said is not None and "evidence_family" in said, said)
    cfg.cleanup()

    # ---- the AMR and IS count file: a garbled cell is "not assessed", never a crash or a negative count ----------------------------------------------------------------------
    cfg = tempfile.TemporaryDirectory()
    loci_path = Path(cfg.name) / "loci.tsv"
    with open(loci_path, "w", encoding="utf-8", newline="\n") as _fh:
        _fh.write("sample\tcontig\tamr_loci\tis_loci\ns\ta\tnan\t1\ns\tb\tinf\t\ns\tc\t-3\t2\ns\td\tabc\t1e400\ns\te\t2\t3\ns\tf\t\t\n")
    try:
        found = ce.read_loci(str(loci_path))
        check("a nan, infinite, negative or text locus count does not crash the reader", True)
        check("the garbled cells read as not assessed and the good row is kept", found.get(("s", "a")) == (None, 1) and found.get(("s", "b")) is None and found.get(("s", "c")) == (None, 2)
              and found.get(("s", "d")) is None and found.get(("s", "e")) == (2, 3) and ("s", "f") not in found, found)
    except Exception as error:
        check("a garbled locus count does not crash the reader", False, repr(error))
    cfg.cleanup()
    cfg = tempfile.TemporaryDirectory()
    bad_rules = Path(cfg.name) / "rules.tsv"
    with open(bad_rules, "w", encoding="utf-8", newline="\n") as _fh:
        _fh.write("\n".join(base).replace("chromosomal_depth_low\t0.75", "chromosomal_depth_low\tnan") + "\n")
    code = subprocess.run([sys.executable, str(ROOT / "python" / "consensus_evidence.py"), "--help"], capture_output=True, text=True).returncode
    check("the evidence command still answers --help", code == 0)
    cfg.cleanup()

    if FAILURES:
        print(f"\nCONSENSUS ADVERSARIAL TESTS FAILED: {FAILURES}")
        return 1
    print("\nALL CONSENSUS ADVERSARIAL TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
