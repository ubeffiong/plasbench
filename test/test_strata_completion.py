#!/usr/bin/env python3
"""The strata added to stratify_recovery.py: insertion-sequence load, ARGs next to an insertion sequence, share on the chromosome, and the isolate's assembly contiguity.
A stratum exists only where what it needs was measured."""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import stratify_recovery as sr  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main():
    check("band edges", (sr.is_band(0), sr.is_band(4), sr.is_band(5)) == ("none", "1-4", "5+") and (sr.chromosome_band(0.0099), sr.chromosome_band(0.0999), sr.chromosome_band(0.1)) == ("<1%", "1-10%", ">=10%")
          and (sr.n50_band(19_999), sr.n50_band(99_999), sr.n50_band(100_000)) == ("<20kb", "20-100kb", ">=100kb"))
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        results, data = tmp / "results", tmp / "data"
        feats = "sequence_id\tstart\tend\tfeature_type\tlabel\tsource\tversion\n"
        feats += "pA\t1000\t1800\tinsertion_sequence\tIS26\tisescan\t1\n" + "pA\t1900\t2700\tamr\tblaCTX-M-15\tamrfinder\t1\n"           # ARG 100 bp from an IS
        feats += "pB\t100\t900\tamr\tblaTEM\tamrfinder\t1\n"                                                                       # ARG, no IS on pB
        feats += "pC\t10\t20\treplicon\tColE1\tx\t1\n"
        put(data / "s1" / "truth_features.tsv", feats)
        put(data / "s1" / "annotation_provenance.json", json.dumps({"callers": {"isescan": {"status": "ok"}}}))
        put(data / "s1" / "truth_repeat_content.tsv", "sample\tsequence_id\tmolecule_type\tlength\tn_kmers\tinternal_repeat_fraction\tchromosome_shared_fraction\tshared_with_other_plasmids_fraction\trepeat_rich\tstatus\n"
            "s1\tpA\tPLASMID\t60000\t1\t0\t0.20\t0\tno\tok\ns1\tpB\tPLASMID\t8000\t1\t0\t0.005\t0\tno\tok\ns1\tpC\tPLASMID\t5000\t1\t0\t\t0\tno\tno_chromosome\n")
        # assembly_stats.tsv is the REFERENCE's (a chromosome-sized N50): it must be ignored. The isolate's own assembly is contigs.fasta, N50 45 kb (45 + 45 + 10 kb).
        put(data / "s1" / "assembly_stats.tsv", "sample_id\tassembly_size_bp\tcontig_count\tn50\tgc_percent\tplasmid_count\ns1\t5200000\t4\t4800000\t50\t3\n")
        put(data / "s1" / "contigs.fasta", ">c1\n" + "A" * 45000 + "\n>c2\n" + "C" * 45000 + "\n>c3\n" + "G" * 10000 + "\n")
        # a second isolate where no IS caller ran: absence of insertion sequences was never measured
        put(data / "s2" / "truth_features.tsv", "sequence_id\tstart\tend\tfeature_type\tlabel\tsource\tversion\npX\t1\t2\treplicon\tColE1\tx\t1\n")
        put(data / "s2" / "annotation_provenance.json", json.dumps({"callers": {"isescan": {"status": "not_evaluated"}}}))
        per = "sample\ttool\tanalysis_track\tsequence_id\tlength\tcovered_bp\tcompleteness\trecovered\n"
        put(results / "s1" / "t.per_plasmid.tsv", per + "s1\tt\tshort_read\tpA\t60000\t30000\t0.5\t0\ns1\tt\tshort_read\tpB\t8000\t8000\t1.0\t1\ns1\tt\tshort_read\tpC\t5000\t5000\t1.0\t1\n")
        put(results / "s2" / "t.per_plasmid.tsv", per + "s2\tt\tshort_read\tpX\t7000\t7000\t1.0\t1\n")
        rows, _ = sr.stratify(str(results), str(data), 1)
        got = {(r["feature_type"], r["label"]): r for r in rows}
        check("a plasmid with one IS is in `1-4`, and one with none is in `none` (an IS caller ran)", ("insertion_sequences", "1-4") in got and ("insertion_sequences", "none") in got, sorted(got))
        check("an ARG within 1 kb of an IS is `arg_near_is`; an ARG on a plasmid with no IS is `arg_not_near_is`", ("arg_context", "arg_near_is") in got and ("arg_context", "arg_not_near_is") in got)
        check("a plasmid sharing 20 percent with the chromosome is in `>=10%`; 0.5 percent in `<1%`", ("chromosome_shared", ">=10%") in got and ("chromosome_shared", "<1%") in got)
        check("a blank share is left out, never a band", sum(int(r["n_plasmids"]) for (k, _), r in got.items() if k == "chromosome_shared") == 2)
        check("the isolate's OWN assembly N50 (45 kb, from contigs.fasta; not the reference's 4.8 Mb) gives the band for each of its plasmids", got[("assembly_n50", "20-100kb")]["n_plasmids"] == 3, got.get(("assembly_n50", "20-100kb")))
        check("without an IS caller (isolate s2) its plasmid is in no insertion-sequence stratum, so `none` is not claimed for it", got[("insertion_sequences", "none")]["n_plasmids"] == 2 and got[("insertion_sequences", "1-4")]["n_plasmids"] == 1, got[("insertion_sequences", "none")])
        check("a group of one is flagged underpowered when --min-plasmids is 5", all(r["underpowered"] == "true" for r in sr.stratify(str(results), str(data), 5)[0]))
        check("the existing size band is unchanged", ("size_band", "<10kb") in got and ("size_band", ">50kb") in got)


main()
if FAILURES:
    print("STRATA COMPLETION TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL STRATA COMPLETION TESTS PASSED")
