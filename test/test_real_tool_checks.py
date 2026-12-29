#!/usr/bin/env python3
"""The real-binary check (test/real_tools/check_real_tool.py) and its workflow, tested without any real binary (plan E1).

The checks run offline against stand-in tool OUTPUT, passed through the REAL adapters, so a change in the adapters' contract, in contig naming or in the
database handling is caught here, and the scheduled workflow only has to prove that the real binaries still write what the stand-ins imitate.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "test" / "real_tools"))
import check_real_tool as crt  # noqa: E402

BASH = os.environ.get("PLASBENCH_BASH") or shutil.which("bash")


def bash_works():
    try:
        return subprocess.run([BASH, "-c", "true"], capture_output=True, timeout=30).returncode == 0
    except (OSError, TypeError, subprocess.TimeoutExpired):
        return False


def main():
    ok = True

    def check(label, condition, detail=""):
        nonlocal ok
        ok &= bool(condition)
        print(f"  {'PASS' if condition else 'FAIL'}: {label}" + (f"  {detail}" if detail and not condition else ""))

    print("the checks")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        asm = t / "asm.fasta"
        asm.write_text(">NODE_1_length_5000_cov_20.5\n" + "ACGT" * 1250 + "\n>NODE_2_length_100_cov_3.0\n" + "ACGT" * 25 + "\n")
        ids = [n for n, _l in crt.fasta_records(asm)]
        check("record ids are the first word of the header", ids == ["NODE_1_length_5000_cov_20.5", "NODE_2_length_100_cov_3.0"], ids)
        pred, bins = t / "pred.plasmid.fasta", t / "pred.bins.tsv"
        pred.write_text(">NODE_1_length_5000_cov_20.5 plasmid_x\n" + "ACGT" * 1250 + "\n")
        bins.write_text("bin_id\tsequence_id\nplasmid_x\tNODE_1_length_5000_cov_20.5\n")
        check("a sound output has no problems", crt.validate_output("mob_recon", pred, bins, ids) == [])
        pred.write_text(">contig_1\n" + "ACGT" * 10 + "\n")
        bins.write_text("bin_id\tsequence_id\nplasmid_x\tcontig_1\n")
        bad = crt.validate_output("mob_recon", pred, bins, ids)
        check("a tool that renames contigs is caught, in both the FASTA and the bins", sum("not contigs of the input" in p for p in bad) == 2, bad)
        check("a re-assembler's own contig names are not a problem", crt.validate_output("plasmidspades", pred, bins, ids) == [])
        bins.write_text("bin\tseq\nx\tNODE_1_length_5000_cov_20.5\n")
        check("a wrong bins header is caught", any("header" in p for p in crt.validate_output("platon", pred, bins, ids)))
        bins.write_text("bin_id\tsequence_id\nb1\ta\nb2\ta\n")
        check("a sequence in two bins is caught", any("more than one bin" in p for p in crt.validate_output("platon", pred, bins, ["a"])))
        check("a missing bins table is caught", any("no bins table" in p for p in crt.validate_output("platon", pred, t / "none.tsv", ids)))
        check("a missing predicted FASTA is caught", crt.validate_output("platon", t / "none.fasta", bins, ids) == ["the adapter wrote no none.fasta"])
        share = crt.plasmid_share(pred, asm)
        check("the plasmid share is bases called over input bases", abs(share - 40 / 5100) < 1e-9, share)

    print("the database")
    check("a tool that needs no database has no database problem", crt.database_problem("mob_recon", {}) is None)
    check("an unset database variable is named before the tool runs", "PLATON_DB is not set" in (crt.database_problem("platon", {}) or ""))
    check("a database path that is not a directory is named", "is not a directory" in (crt.database_problem("platon", {"PLATON_DB": "/no/such/dir"}) or ""))
    with tempfile.TemporaryDirectory() as t:
        check("a configured database directory is accepted", crt.database_problem("platon", {"PLATON_DB": t}) is None)

    with tempfile.TemporaryDirectory() as t:
        check("geNomad's database folder must hold genomad_db", "has no genomad_db folder" in (crt.database_problem("genomad", {"GENOMAD_DB": t}) or ""))
        (Path(t) / "genomad_db").mkdir()
        check("geNomad's database is accepted with its genomad_db folder", crt.database_problem("genomad", {"GENOMAD_DB": t}) is None)

    print("the run recipes of geNomad and gplas2_mob")
    with tempfile.TemporaryDirectory() as t:
        os.environ["GENOMAD_DB"] = t
        command, version, adapter, out, pred, bins = crt.run_tool("genomad", "asm.fasta", t)
        check("geNomad runs end-to-end on the assembly with the database folder", command[:2] == ["genomad", "end-to-end"] and command[-1] == str(Path(t) / "genomad_db") and "asm.fasta" in command, command)
        check("geNomad uses its adapter and names its prediction", adapter == "adapt_genomad.sh" and pred.name == "pred_genomad.plasmid.fasta" and bins.name == "pred_genomad.bins.tsv")
        try:
            crt.run_tool("gplas2_mob", "asm.fasta", t)
            needs_graph = False
        except SystemExit:
            needs_graph = True
        check("gplas2_mob refuses to run without an assembly graph", needs_graph)
        steps, version, adapter, out, pred, bins = crt.run_tool("gplas2_mob", "asm.fasta", t, graph="g.gfa")
        names = [(argv[0] if not argv[0].endswith("python") and "python" not in Path(argv[0]).name else Path(argv[1]).name) for argv, _cwd in steps]
        check("gplas2_mob has the five steps of stage 4, in order", names == ["gfa_nodes_to_fasta.py", "gplas", "mob_recon", "mob_to_gplas_classifier.py", "gplas"], names)
        check("gplas2_mob extracts and predicts with gplas in its own folder", steps[1][0][4] == "extract" and steps[4][0][4] == "predict" and steps[1][1] == Path(t) and steps[4][1] == Path(t))
        check("gplas2_mob's adapter reads gplas's results folder", adapter == "adapt_gplas.sh" and out == Path(t) / "results")
        del os.environ["GENOMAD_DB"]
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        (t / "truth.fasta").write_text(">p\n" + "ACGT" * 25 + "\n")
        (t / "pred.fasta").write_text(">n1\n" + "ACGT" * 25 + "\n>n2\n" + "TTGA" * 25 + "\n")
        check("with a known plasmid, share is bases called over the plasmid's bases", abs(crt.plasmid_share(t / "pred.fasta", t / "truth.fasta") - 2.0) < 1e-9)
        check("with a known plasmid, recovery is the plasmid's own k-mers found", crt.plasmid_recovered(t / "pred.fasta", t / "truth.fasta") == 1.0)

    print("the run recipes of the short-read tools")
    with tempfile.TemporaryDirectory() as t:
        asm = Path(t) / "asm.fasta"
        asm.write_text(">c1\nACGTACGTAC\n")
        os.environ["PLASCOPE_ECOLI_DB"] = str(Path(t) / "db" / "chromosome_plasmid_db")
        expected = {"plasmidhunter": ("plasmidhunter", "adapt_plasmidhunter.sh"), "rfplasmid": ("rfplasmid", "adapt_rfplasmid.sh"), "plascope": ("plaScope.sh", "adapt_plascope.sh"),
                    "plasmidec": ("plasmidEC.sh", "adapt_plasmidec.sh")}
        for tool, (program, adapter_name) in expected.items():
            command, version, adapter, out, pred, bins = crt.run_tool(tool, str(asm), Path(t) / tool)
            check(f"{tool} runs {program} with its adapter {adapter_name}", command[0] == program and adapter == adapter_name and pred.name == f"pred_{tool}.plasmid.fasta", command[:2])
            check(f"{tool}'s predictions are checked against the input's contig names", tool in crt.SUBSET_OF_INPUT)
        check("rfplasmid takes a folder holding the assembly and asks for the Enterobacteriaceae model of E. coli", (Path(t) / "rfplasmid" / "rfplasmid_input" / "fixture.fasta").is_file() and "Enterobacteriaceae" in crt.run_tool("rfplasmid", str(asm), Path(t) / "rf2")[0])
        pe = crt.run_tool("plasmidec", str(asm), Path(t) / "pe2")[0]
        check("plasmidEC is given the species, the length floor and a forced rerun", "Escherichia coli" in pe and pe[pe.index("-l") + 1] == "1000" and "-f" in pe, pe)
        check("plascope needs its Centrifuge index and names a missing one", "chromosome_plasmid_db.1.cf" in (crt.database_problem("plascope", {"PLASCOPE_ECOLI_DB": str(Path(t) / "db" / "chromosome_plasmid_db")}) or ""))
        (Path(t) / "db").mkdir()
        (Path(t) / "db" / "chromosome_plasmid_db.1.cf").write_text("x")
        check("plascope's index is accepted when its first file is there", crt.database_problem("plascope", {"PLASCOPE_ECOLI_DB": str(Path(t) / "db" / "chromosome_plasmid_db")}) is None)
        for tool in ("plasgraph2", "gplas2_external"):
            try:
                crt.run_tool(tool, str(asm), Path(t) / tool)
                refused = False
            except SystemExit:
                refused = True
            check(f"{tool} refuses to run without a graph", refused)
        steps, version, adapter, out, pred, bins = crt.run_tool("plasgraph2", str(asm), Path(t) / "pg", graph="g.gfa")
        check("plasgraph2 gzips the graph, classifies it and hands the adapter the csv and the graph", len(steps) == 2 and steps[1][0][0] == "plASgraph2_classify.py" and steps[1][0][1] == "gfa" and adapter[0] == "adapt_plasgraph2.sh" and adapter[2] == "g.gfa", adapter)
        steps, version, adapter, out, pred, bins = crt.run_tool("gplas2_external", str(asm), Path(t) / "ge", graph="g.gfa", classifier="c.tsv")
        check("gplas2_external validates the classifier, then runs gplas predict on the graph as stage 4 does", steps[0][0][1].endswith("validate_gplas_classifier.py") and steps[1][0][:6] == ["gplas", "-i", "g.gfa", "-c", "predict", "-P"] and adapter == "adapt_gplas.sh", steps)
        del os.environ["PLASCOPE_ECOLI_DB"]

    print("the verdict")
    check("clean run passes", crt.judge([], 0, 0, 0.5, 0.0)[0] == "pass")
    check("a share of 0 fails even against a floor of 0: calling nothing as plasmid on a plasmid is a failure", crt.judge([], 0, 0, 0.0, 0.0)[0] == "fail")
    check("a small positive share passes while the floor is unset (0)", crt.judge([], 0, 0, 0.02, 0.0)[0] == "pass")
    check("a share under an enforced floor fails", crt.judge([], 0, 0, 0.1, 0.5)[0] == "fail")
    check("a tool exit fails", crt.judge([], 1, -1, None, 0.0)[0] == "fail")
    check("the shipped floors are all present and numeric", all(crt.expected_floor(t) >= 0 for t in ("mob_recon", "platon", "plasmidspades")))

    print("recovery of the plasmid (a size comparison cannot see a tool that returns the wrong sequence)")
    import random
    import tempfile as _tempfile
    rng = random.Random(1)
    plasmid, other = ("".join(rng.choice("ACGT") for _ in range(n)) for n in (2000, 5000))
    reverse = plasmid[::-1].translate(str.maketrans("ACGT", "TGCA"))
    with _tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / "in.fa").write_text(">p\n" + plasmid + "\n")
        (t / "whole.fa").write_text(">a\n" + other + "\n>b\n" + plasmid + "\n")
        (t / "half.fa").write_text(">a\n" + plasmid[:1000] + "\n")
        (t / "reverse.fa").write_text(">a\n" + reverse + "\n")
        (t / "wrong.fa").write_text(">a\n" + other + "\n")
        check("the whole plasmid inside larger output is fully recovered", crt.plasmid_recovered(t / "whole.fa", t / "in.fa") == 1.0)
        check("half the plasmid is about half recovered", abs(crt.plasmid_recovered(t / "half.fa", t / "in.fa") - 0.5) < 0.02)
        check("the reverse strand counts", crt.plasmid_recovered(t / "reverse.fa", t / "in.fa") == 1.0)
        check("wrong sequence, even if large, recovers nothing", crt.plasmid_recovered(t / "wrong.fa", t / "in.fa") == 0.0)
        check("a missing predicted FASTA recovers nothing", crt.plasmid_recovered(t / "none.fa", t / "in.fa") == 0.0)
    check("a large share with nothing recovered fails", crt.judge([], 0, 0, 7.0, 0.0, 0.0, 0.0)[0] == "fail")
    check("a recovery under an enforced floor fails", crt.judge([], 0, 0, 1.0, 0.0, 0.5, 0.9)[0] == "fail")
    check("a recovery at the floor passes", crt.judge([], 0, 0, 1.0, 0.0, 0.95, 0.9)[0] == "pass")
    check("the shipped recovery floors are all present and numeric", all(crt.expected_recovered(t) >= 0 for t in ("mob_recon", "platon", "plasmidspades")))

    print("the real adapters on stand-in output")
    if not bash_works():
        print("  SKIP: no working bash for the adapters (set PLASBENCH_BASH)")
    else:
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            asm = t / "asm.fasta"
            asm.write_text(">NODE_1_length_5000_cov_20.5\n" + "ACGT" * 1250 + "\n>NODE_2_length_300_cov_9.0\n" + "ACGT" * 75 + "\n")
            ids = [n for n, _l in crt.fasta_records(asm)]
            for tool, adapter, make in (
                    ("mob_recon", "adapt_mob_recon.sh", lambda d: (d / "plasmid_AA123.fasta").write_text(">NODE_1_length_5000_cov_20.5 rep_cluster_1\n" + "ACGT" * 1250 + "\n")),
                    ("platon", "adapt_platon.sh", lambda d: (d / "fixture.plasmid.fasta").write_text(">NODE_1_length_5000_cov_20.5\n" + "ACGT" * 1250 + "\n")),
                    ("plasmidspades", "adapt_plasmidspades.sh", lambda d: (d / "contigs.fasta").write_text(">NODE_1_length_4400_cov_300.2\n" + "ACGT" * 1100 + "\n"))):
                out = t / tool
                out.mkdir()
                make(out)
                pred = t / f"pred_{tool}.plasmid.fasta"
                done = subprocess.run([BASH, str(ROOT / "adapters" / adapter), str(out), str(asm), str(pred)], capture_output=True, text=True)
                bins = Path(str(pred).replace(".plasmid.fasta", ".bins.tsv"))
                check(f"{tool}: the adapter runs and its output passes every check", done.returncode == 0 and crt.validate_output(tool, pred, bins, ids) == [], done.stderr[-300:])
            empty = t / "empty"
            empty.mkdir()
            (empty / "contig_report.txt").write_text("contig_id\tmolecule_type\n")   # the tool ran and found no plasmid; a folder with no result file is a failed run (AU-008)
            pred = t / "pred_mob_recon.plasmid.fasta"
            done = subprocess.run([BASH, str(ROOT / "adapters" / "adapt_mob_recon.sh"), str(empty), str(asm), str(pred)], capture_output=True, text=True)
            check("an output directory with no plasmids is a valid empty prediction, not a failure", done.returncode == 0 and pred.read_text() == "" and "predicted no plasmids" in done.stderr)

    print("the workflow")
    text = (ROOT / ".github" / "workflows" / "real-tools.yml").read_text(encoding="utf-8")
    triggers = text.split("\non:", 1)[1].split("\npermissions:", 1)[0]
    check("it runs on a schedule, on request and on version tags, never on a pull request or a branch push",
          "schedule:" in triggers and "workflow_dispatch:" in triggers and "pull_request" not in text and "tags:" in triggers and "branches" not in triggers)
    check("a manual run keeps each tool's own known plasmid (a non-empty default would replace it for every tool)", "default: ''" in triggers and "NZ_CP054231.1" in text)
    check("it covers the three tools", all(tool in text for tool in ("mob_recon", "platon", "plasmidspades")))
    check("it has no write permission and every third-party action is pinned to a commit, with its version noted", "contents: read" in text and all(re.search(r"uses: [^@\s]+@[0-9a-f]{40}\s+# v\d+", line) for line in text.splitlines() if "uses:" in line))
    check("a tool failure does not cancel the others", "fail-fast: false" in text)
    extra = text.split("  fixture-extra:", 1)[1] if "  fixture-extra:" in text else ""
    original = text.split("  fixture-extra:", 1)[0]
    check("the eight local-run tools have their own jobs, started only by a person who sets extra_tools (never weekly, never on a tag)",
          "extra_tools:" in triggers and extra.count("github.event_name == 'workflow_dispatch' && github.event.inputs.extra_tools == 'true'") == 2 and "github.event.inputs.extra_tools" not in original.split("jobs:", 1)[1])
    check("the weekly matrix still covers only the three original tools, and the extra jobs add no matrix of those",
          "tool: [mob_recon, platon, plasmidspades]" in original and "tool: [" not in extra)
    check("the extra legs cover all eight tools", all(name in extra for name in ("genomad", "gplas2_mob", "gplas2_external", "plasmidhunter", "rfplasmid", "plascope", "plasgraph2", "plasmidec")))
    check("the extra jobs say they install with install-tools and have not been run on a runner yet", "install-tools" in extra and "has not been run on a runner yet" in text)
    check("the checker it runs exists", (ROOT / "test" / "real_tools" / "check_real_tool.py").is_file() and "test/real_tools/check_real_tool.py" in text)
    print()
    if not ok:
        print("REAL TOOL CHECK TESTS FAILED")
        sys.exit(1)
    print("ALL REAL TOOL CHECK TESTS PASSED")


if __name__ == "__main__":
    main()
