#!/usr/bin/env python3
"""IntegronFinder and MobileElementFinder as stage 2 callers (python/annotate_reference.py): switches, outputs, never overwriting a curated table. The tools are faked."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import annotate_reference as ar  # noqa: E402
import is_census as census  # noqa: E402

failures = []


def check(label, ok, detail=""):
    print(("  PASS: " if ok else "  FAIL: ") + label + ("" if ok else "  [%s]" % (detail,)))
    if not ok:
        failures.append(label)


HEAD = "ID_integron\tID_replicon\telement\tpos_beg\tpos_end\tstrand\tevalue\ttype_elt\tannotation\tmodel\ttype\tdefault\tdistance_2attC\tconsidered_topology"
INTEGRONS = ("# integron_finder 2.0.6 \n" + HEAD + "\n"
             "integron_01\tp1\tp1_1\t1000\t1400\t-1\tNA\tprotein\tprotein\tNA\tcomplete\tNo\tNA\tlin\n"
             "integron_01\tp1\tattc_001\t1500\t1560\t-1\t1e-07\tattC\tattC\tattc_4\tcomplete\tNo\tNA\tlin\n"
             "integron_01\tp1\tp1_2\t1600\t2500\t1\t3e-23\tprotein\tintI\tintersection_tyr_intI\tcomplete\tNo\tNA\tlin\n"
             "integron_01\tother\tother_1\t10\t500\t1\t3e-23\tprotein\tintI\tintersection_tyr_intI\tcomplete\tNo\tNA\tlin\n")
MEF = ("#mge_finder version: 1.1.2\nmge_no,name,synonyms,prediction,type,allele_len,depth,e_value,identity,coverage,gaps,substitution,contig,start,end,cigar\n"
       "1,cn_9_IS26,,putative,composite transposon,9000,,0,1.0,1.0,0,0,s0,2000,11000,\n"
       "2,ISKpn1,,predicted,insertion sequence,1445,,0,1.0,1.0,0,0,s0,100,1545,M1445\n")

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    ref = tmp / "ref.fna"
    ref.write_text(">p1 plasmid one\nACGT\n>chr\nACGT\n", encoding="utf-8")
    exe = tmp / "fake_tool"
    exe.write_text("#!/bin/sh\n", encoding="utf-8")
    os.environ["INTEGRON_FINDER"] = str(exe)
    os.environ["MEFINDER"] = str(exe)
    seen = {}

    def fake_run(command, timeout):
        seen["command"] = command
        if "--outdir" in command:                                  # IntegronFinder
            out = Path(command[command.index("--outdir") + 1]) / "Results_Integron_Finder_ref"
            out.mkdir(parents=True, exist_ok=True)
            (out / "ref.integrons").write_text(INTEGRONS, encoding="utf-8")
        else:                                                      # MobileElementFinder: <prefix>.csv beside the prefix
            prefix = Path(command[-1])
            seen["input"] = Path(command[command.index("--contig") + 1]).read_text(encoding="utf-8")
            Path(str(prefix) + ".csv").write_text(MEF, encoding="utf-8")
        return "", ""

    real_run, real_version = ar.run, ar.tool_version
    ar.run = fake_run
    ar.tool_version = lambda exe, flags=(): "fake 1.0"
    try:
        ar.ELEMENTS.clear()
        features, status = ar.call_integron_finder(ref, 60, {"p1"}, tmp / "w", 2)
        check("IntegronFinder: no feature-table rows, its status says how many elements", features == [] and status["status"] == "ok" and status["elements"] == 2, status)
        check("IntegronFinder: only sequences in the reference's scope are kept", {r["sequence_id"] for r in ar.ELEMENTS} == {"p1"}, ar.ELEMENTS)
        check("IntegronFinder: an integron and one cassette", sorted(r["element_type"] for r in ar.ELEMENTS) == ["gene_cassette", "integron"], ar.ELEMENTS)
        features, status = ar.call_mefinder(ref, 60, {"p1"}, tmp / "w", 2)
        check("MobileElementFinder runs on plain ids and the names come back", seen["input"].startswith(">s0\n") and "plasmid one" not in seen["input"], seen["input"])
        mef_rows = [r for r in ar.ELEMENTS if r["element_type"] == "composite_transposon"]
        check("MobileElementFinder: the composite transposon is kept, the IS is not, the id is the plasmid's", len(mef_rows) == 1 and mef_rows[0]["sequence_id"] == "p1", mef_rows)
        out = ar.write_elements(tmp / "truth_mobile_elements.tsv", ar.ELEMENTS)
        rows = census.read_tsv(out)
        check("the table is written, sorted, every row says it is a prediction", out.name == "truth_mobile_elements.tsv" and len(rows) == 3 and all("not curated" in r["source"] for r in rows), rows)
        out2 = ar.write_elements(tmp / "truth_mobile_elements.tsv", ar.ELEMENTS)
        check("a table of predictions is replaced on a rerun", out2.name == "truth_mobile_elements.tsv")
        (tmp / "truth_mobile_elements.tsv").write_text("sequence_id\tstart\tend\telement_type\tname\tparent\tsource\np1\t0\t100\tintegron\tcurated_one\t\thand curated\n", encoding="utf-8")
        out3 = ar.write_elements(tmp / "truth_mobile_elements.tsv", ar.ELEMENTS)
        check("a hand-curated table is never overwritten: the predictions go beside it",
              out3.name == "truth_mobile_elements.predicted.tsv" and "curated_one" in (tmp / "truth_mobile_elements.tsv").read_text(encoding="utf-8"))
        ar.run = lambda command, timeout: (None, "timed out after 5 s")
        _, failed = ar.call_integron_finder(ref, 5, {"p1"}, tmp / "w2", 1)
        check("a timeout is recorded as timed_out, not as 'no integron'", failed["status"] == "timed_out" and failed.get("version") == "fake 1.0", failed)
        # CONJScan: needs a chromosome named by the truth table, prodigal beside the tool, and gives ICE/IME rows for chromosome sequences only
        (tmp / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\np1\tPLASMID\t4\nchr\tCHROMOSOME\t4\n", encoding="utf-8")
        check("chromosome ids come from the truth table", ar.chromosome_ids(tmp / "truth.tsv") == {"chr"} and ar.chromosome_ids(tmp / "none.tsv") == set())
        os.environ["MACSYFINDER"] = str(exe)
        _, none = ar.call_conjscan(ref, 5, {"p1", "chr"}, tmp / "w4", 1, set())
        check("CONJScan without a chromosome is not_evaluated with the reason", none["status"] == "not_evaluated" and "chromosome" in none["reason"], none)
        prodigal = tmp / "prodigal"
        prodigal.write_text("#!/bin/sh\n", encoding="utf-8")
        prodigal.chmod(0o755)
        exe.chmod(0o755)
        PROT = "\n".join(">chr_%d # %d # %d # 1 # ID=1_%d\nM" % (n, n * 1000, n * 1000 + 900, n) for n in (10, 20)) + "\n"
        COLS = "replicon\thit_id\tgene_name\thit_pos\tmodel_fqn\tsys_id"
        SOL = COLS + "\nchr\tchr_10\tg\t10\tCONJScan/Chromosome/T4SS_typeG\tchr_T4SS_typeG_1\nchr\tchr_20\tg\t20\tCONJScan/Chromosome/MOB\tchr_MOB_1\np1\tp1_5\tg\t5\tCONJScan/Chromosome/MOB\tp1_MOB_2\n"
        PROT += ">p1_5 # 5000 # 5900 # 1 # ID=1_5\nM\n"

        def fake_conj(command, timeout):
            seen["conj"] = command
            if "-a" in command:                                    # Prodigal writes the proteins
                Path(command[command.index("-a") + 1]).write_text(PROT, encoding="utf-8")
            else:                                                  # MacSyFinder writes best_solution.tsv
                out = Path(command[command.index("-o") + 1])
                out.mkdir(parents=True, exist_ok=True)
                (out / "best_solution.tsv").write_text(SOL, encoding="utf-8")
            return "", ""

        ar.run = fake_conj
        ar.ELEMENTS.clear()
        _, conj = ar.call_conjscan(ref, 5, {"p1", "chr"}, tmp / "w5", 1, {"chr"})
        check("CONJScan: an ICE on the chromosome; the relaxase on the plasmid is not an element of the chromosome models",
              conj["status"] == "ok" and [(r["element_type"], r["sequence_id"]) for r in ar.ELEMENTS] == [("ice", "chr")] and conj["applies_to"] == "chromosome sequences only", (conj, ar.ELEMENTS))
        check("the tools run with their own folder first on PATH (POSIX)", os.name != "posix" or seen["conj"][0] == "env" and seen["conj"][1].startswith("PATH=%s" % tmp.resolve()), seen["conj"][:2])
        ar.run = lambda command, timeout: (None, "timed out after 5 s")
        os.environ["INTEGRON_FINDER"] = str(tmp / "missing")
        _, missing = ar.call_integron_finder(ref, 5, {"p1"}, tmp / "w3", 1)
        check("a tool that is not installed is not_evaluated, never zero found", missing["status"] == "not_evaluated" and "not installed" in missing["reason"], missing)
    finally:
        ar.run, ar.tool_version = real_run, real_version

env_off = {}
check("all three callers are opt-in: off unless switched on", {"integron_finder", "mefinder", "conjscan"} <= set(ar.callers_switched_off(env_off)))
check("their switches turn them on", not ({"integron_finder", "mefinder", "conjscan"} & set(ar.callers_switched_off({"ANNOTATE_WITH_INTEGRONFINDER": "1", "ANNOTATE_WITH_MEFINDER": "1", "ANNOTATE_WITH_CONJSCAN": "1"}))))
check("they are element callers, not feature-table callers", set(ar.ELEMENT_CALLERS) == {"integron_finder", "mefinder", "conjscan"})

if failures:
    print("%d FAILED" % len(failures))
    sys.exit(1)
print("ALL ELEMENT CALLER TESTS PASSED")
