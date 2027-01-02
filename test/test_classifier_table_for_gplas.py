#!/usr/bin/env python3
"""classifier_table_for_gplas.py: a contig classifier's calls become the table gplas2_external is seeded with, through the graph, with its seed recorded.

Constructed assembly shaped like a real SPAdes one: contigs named NODE_x_length_.., graph segments named 5, 7, 19, so a name match finds nothing and the placement by sequence is what is tested."""
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import classifier_table_for_gplas as ct  # noqa: E402
import consensus_evidence as ce  # noqa: E402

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


A, B = "NODE_1_length_4000_cov_9.0", "NODE_2_length_2400_cov_30.0"


def build(root, called):
    s1, s2, s3, s4 = seq(1500, 21), seq(1200, 22), seq(1300, 23), seq(1100, 24)
    data, results = root / "data" / "S", root / "results" / "S"
    write(data / "contigs.fasta", f">{A}\n{s1 + s2 + s3}\n>{B}\n{ce._revcomp(s3) + s4}\n")
    write(data / "assembly_graph.gfa", "".join(f"S\t{n}\t{x}\tKC:i:100\n" for n, x in (("5", s1), ("7", s2), ("19", s3), ("23", s4))) + "L\t5\t+\t7\t+\t0M\n")
    write(results / "pred_platon.plasmid.fasta", "".join(f">{c}\nACGT\n" for c in called))
    return root / "data", root / "results"


def main():
    print("segments get the label of the contigs they sit in")
    with tempfile.TemporaryDirectory() as tmp:
        data, results = build(Path(tmp), [A])
        labels, lengths, info = ct.segment_labels("S", "platon", data, results, 1000)
        check("segments only in the plasmid contig are plasmid", labels["5"] == "Plasmid" and labels["7"] == "Plasmid", labels)
        check("a segment only in the other contig is chromosome", labels["23"] == "Chromosome", labels)
        check("a repeat segment in one plasmid and one chromosomal contig is a tie: chromosome, and counted", labels["19"] == "Chromosome" and info["tied_labelled_chromosome"] == 1, info)
        check("the lengths are the segments' own", lengths == {"5": 1500, "7": 1200, "19": 1300, "23": 1100}, lengths)
        data, results = build(Path(tmp) / "b", [A, B])
        labels, _, _ = ct.segment_labels("S", "platon", data, results, 1000)
        check("a repeat segment in two plasmid contigs is plasmid", labels["19"] == "Plasmid" and labels["23"] == "Plasmid", labels)
        labels, lengths, _ = ct.segment_labels("S", "platon", data, results, 1250)
        check("segments under the extraction threshold are not in the table", set(labels) == {"5", "19"}, labels)

    print("the files")
    with tempfile.TemporaryDirectory() as tmp:
        data, results = build(Path(tmp), [A])
        out = Path(tmp) / "seeds"
        rc = subprocess.run([sys.executable, str(ROOT / "python" / "classifier_table_for_gplas.py"), "--sample", "S", "--seed-tool", "platon", "--data-dir", str(data), "--results-dir", str(results),
                             "--out-dir", str(out)], capture_output=True, text=True)
        check("the command runs", rc.returncode == 0, rc.stdout + rc.stderr)
        with open(out / "S.tsv", newline="", encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle, delimiter="\t"))
        check("the table has the columns gplas2_external's validator requires", list(rows[0]) == list(ct.REQUIRED), rows[0])
        by = {r["Contig_name"]: r for r in rows}
        check("hard labels: plasmid 0.0/1.0, chromosome 1.0/0.0", by["5"]["Prediction"] == "Plasmid" and by["5"]["Prob_Plasmid"] == "1.0" and by["23"]["Prob_Chromosome"] == "1.0", by)
        check("the table is accepted by the validator stage 4 runs before gplas", subprocess.run([sys.executable, str(ROOT / "python" / "validate_gplas_classifier.py"), "--graph", str(data / "S" / "assembly_graph.gfa"),
                                                                                             "--classifier", str(out / "S.tsv")], capture_output=True, text=True).returncode == 0)
        record = json.loads((out / "S.provenance.json").read_text(encoding="utf-8"))
        check("the provenance names the seed tool, its family and what was left unplaced", record["seed_tool"] == "platon" and record["seed_family"] == "database_homology" and "unplaced_labelled_chromosome" in record
              and "contigs" in record["inputs"] and len(record["inputs"]["contigs"]["sha256"]) == 64, record)
        check("it says the values are not probabilities", "not calibrated" in record["interpretation"])
        again = Path(tmp) / "again"
        subprocess.run([sys.executable, str(ROOT / "python" / "classifier_table_for_gplas.py"), "--sample", "S", "--seed-tool", "platon", "--data-dir", str(data), "--results-dir", str(results), "--out-dir", str(again)], capture_output=True)
        check("the same input gives the same table", (again / "S.tsv").read_bytes() == (out / "S.tsv").read_bytes())

    print("it refuses what it cannot do honestly")
    with tempfile.TemporaryDirectory() as tmp:
        data, results = build(Path(tmp), [A])
        run = lambda *extra: subprocess.run([sys.executable, str(ROOT / "python" / "classifier_table_for_gplas.py"), "--sample", "S", "--data-dir", str(data), "--results-dir", str(results),
                                             "--out-dir", str(Path(tmp) / "o"), *extra], capture_output=True, text=True)
        rc = run("--seed-tool", "baseline_coverage")
        check("a baseline cannot seed", rc.returncode != 0 and "cannot seed" in rc.stderr, rc.stderr[-200:])
        rc = run("--seed-tool", "plsmd")
        check("a tool that writes new sequences cannot seed", rc.returncode != 0, rc.stderr[-200:])
        rc = run("--seed-tool", "no_such_tool")
        check("a tool with no family row cannot seed", rc.returncode != 0 and "tool_families" in rc.stderr, rc.stderr[-200:])
        rc = run("--seed-tool", "rfplasmid")
        check("a seed with no prediction is refused with exit 3, and writes nothing", rc.returncode == 3 and not (Path(tmp) / "o").exists(), rc.stderr[-300:])
        write(Path(results) / "S" / "pred_platon.plasmid.fasta", ">999\nACGT\n")
        rc = run("--seed-tool", "platon")
        check("a seed whose ids are not contigs of this assembly is refused, not read as all chromosome", rc.returncode == 3, rc.stdout + rc.stderr)
        (Path(data) / "S" / "assembly_graph.gfa").unlink()
        rc = run("--seed-tool", "platon")
        check("no graph, no table", rc.returncode == 3 and "no assembly graph" in rc.stderr, rc.stderr[-200:])

    print("the recorded seed changes what gplas2_external counts as")
    fams = ce.read_families()
    with tempfile.TemporaryDirectory() as tmp:
        results = Path(tmp)
        check("with nothing recorded, gplas2_external depends on nobody", ce.isolate_families(fams, results, "S")[0]["gplas2_external"]["depends_on"] == [])
        write(results / "S" / "gplas2_external" / "seed_provenance.json", json.dumps({"seed_tool": "platon"}))
        f, seed = ce.isolate_families(fams, results, "S")
        check("a recorded seed makes gplas2_external repeat it, for that isolate only", seed == "platon" and f["gplas2_external"]["depends_on"] == ["platon"] and fams["gplas2_external"]["depends_on"] == [])
        write(results / "S" / "gplas2_external" / "seed_provenance.json", "not json")
        check("an unreadable record is no record", ce.isolate_families(fams, results, "S")[1] is None)
        write(results / "S" / "gplas2_external" / "seed_provenance.json", json.dumps({"seed_tool": "not_a_tool"}))
        check("a seed that is not a registered tool changes nothing", ce.isolate_families(fams, results, "S")[0]["gplas2_external"]["depends_on"] == [])

    if FAILURES:
        print(f"\n{len(FAILURES)} FAILED")
        for f in FAILURES:
            print(" -", f)
        sys.exit(1)
    print("ALL CLASSIFIER TABLE TESTS PASSED")


if __name__ == "__main__":
    main()
