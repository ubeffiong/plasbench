#!/usr/bin/env python3
"""Regression checks for deterministic MOB-to-gplas seed conversion."""
import csv
import json
import os
import subprocess
import sys
import tempfile


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "python", "mob_to_gplas_classifier.py")


def main():
    with tempfile.TemporaryDirectory() as directory:
        graph = os.path.join(directory, "assembly.gfa")
        mob = os.path.join(directory, "mob")
        os.mkdir(mob)
        open(graph, "w").write("H\tVN:Z:1.0\nS\tcontig_a\tAAAA\nS\tcontig_b\tCCCCC\nS\tshort\tTT\n")
        open(os.path.join(mob, "plasmid_1.fasta"), "w").write(">contig_a description\nAAAA\n")
        out = os.path.join(directory, "classifier.tsv")
        provenance = os.path.join(directory, "classifier.json")
        subprocess.run([sys.executable, SCRIPT, "--graph", graph, "--mob-output", mob,
                        "--out", out, "--provenance", provenance, "--min-contig-length", "4"], check=True)
        rows = list(csv.DictReader(open(out), delimiter="\t"))
        assert [row["Contig_name"] for row in rows] == ["contig_a", "contig_b"]
        assert rows[0]["Prediction"] == "Plasmid" and rows[0]["Prob_Plasmid"] == "1.0"
        assert rows[1]["Prediction"] == "Chromosome" and rows[1]["Prob_Chromosome"] == "1.0"
        evidence = json.load(open(provenance))
        assert evidence["method"] == "mob_recon_hard_label_transfer"
        assert evidence["matched_graph_plasmid_nodes"] == 1 and evidence["graph"]["eligible_nodes"] == 2

        open(os.path.join(mob, "plasmid_1.fasta"), "w").write(">not_a_graph_node\nAAAA\n")
        invalid = subprocess.run([sys.executable, SCRIPT, "--graph", graph, "--mob-output", mob,
                                  "--out", out, "--provenance", provenance, "--min-contig-length", "4"],
                                 text=True, capture_output=True)
        assert invalid.returncode != 0 and "do not match graph nodes" in invalid.stderr
        # gplas 1.1 wants the classifier file in the names `gplas -c extract` gave (S<segment>_DP:f:..._KC:i:...), and its own list of eligible nodes.
        extracted = os.path.join(directory, "extracted.fasta")
        open(extracted, "w").write(">Scontig_a_DP:f:10.5_KC:i:40\nAAAA\n>Scontig_b_DP:f:2_KC:i:9\nCCCCC\n")
        open(os.path.join(mob, "plasmid_1.fasta"), "w").write(">contig_a\nAAAA\n")
        subprocess.run([sys.executable, SCRIPT, "--graph", graph, "--mob-output", mob, "--gplas-nodes", extracted,
                        "--out", out, "--provenance", provenance, "--min-contig-length", "4"], check=True)
        rows = list(csv.DictReader(open(out), delimiter="\t"))
        assert [(row["Contig_name"], row["Prediction"], row["Contig_length"]) for row in rows] == [
            ("Scontig_a_DP:f:10.5_KC:i:40", "Plasmid", "4"), ("Scontig_b_DP:f:2_KC:i:9", "Chromosome", "5")]
        checker = os.path.join(ROOT, "python", "validate_gplas_classifier.py")
        assert subprocess.run([sys.executable, checker, "--graph", graph, "--classifier", out, "--min-contig-length", "4"], capture_output=True).returncode == 0, "the validator must accept gplas's node names"
        # The graph's segments, named as gplas2 names them, are what MOB-recon must be given (SPAdes contigs have other names).
        nodes = os.path.join(directory, "nodes.fasta")
        converter = os.path.join(ROOT, "python", "gfa_nodes_to_fasta.py")
        subprocess.run([sys.executable, converter, "--graph", graph, "--min-length", "4", "--out", nodes], check=True)
        assert open(nodes).read() == ">contig_a\nAAAA\n>contig_b\nCCCCC\n"
        # gplas 1.1 cannot read SPAdes 4's depth tag in front of the k-mer count; its graph copy drops only that tag.
        spades = os.path.join(directory, "spades.gfa")
        copy = os.path.join(directory, "gplas.gfa")
        open(spades, "w").write("H\tVN:Z:1.0\nS\t15\tACGTACGT\tDP:f:113.28\tKC:i:10535\nL\t15\t+\t15\t-\t77M\n")
        subprocess.run([sys.executable, converter, "--graph", spades, "--gplas-graph", copy, "--min-length", "4", "--out", nodes], check=True)
        assert open(copy).read() == "H\tVN:Z:1.0\nS\t15\tACGTACGT\tKC:i:10535\nL\t15\t+\t15\t-\t77M\n", open(copy).read()
        empty = subprocess.run([sys.executable, converter, "--graph", graph, "--min-length", "50", "--out", nodes], text=True, capture_output=True)
        assert empty.returncode != 0 and "no segment" in empty.stderr
    stage4 = open(os.path.join(ROOT, "scripts", "04_run_tools.sh"), encoding="utf-8").read()
    gplas = stage4[stage4.index("run_gplas2_mob()"):stage4.index("# Trivial baselines")]
    # The predict call moved into a helper that also records gplas's "no suitable plasmids" outcome, so read both places.
    helper = open(os.path.join(ROOT, "adapters", "_gplas_predict.sh"), encoding="utf-8").read()
    assert 'gplas_predict_or_none' in gplas, "the runner must call the predict helper"
    assert '-c extract' in gplas and '-c predict -P' in helper and '--gplas-nodes' in gplas, "gplas 1.1 needs extract first and -c predict"
    assert "gfa_nodes_to_fasta.py" in gplas and '--mob-output "$MOB_NODES_OUT"' in gplas and '--mob-output "$MOB_OUT"' not in gplas, "gplas2 must be seeded from segments"
    external = stage4[stage4.index("run_gplas2_external()"):stage4.index("genomad_splits() {")]
    assert 'gplas_predict_or_none "$OUT" "$GPLAS_GRAPH"' in external and 'gplas -i "$GRAPH"' not in external, "gplas2_external must predict on the graph copy without DP tags, not the raw SPAdes graph"
    assert '--gplas-graph "$GPLAS_GRAPH"' in external and "validate_gplas_classifier.py" in external and '--graph "$GRAPH" --classifier' in external, "the table is still checked against the original graph"
    plasmidec = stage4[stage4.index("run_plasmidec()"):stage4.index("run_plasgraph2()")]
    call = plasmidec[plasmidec.index("profile_exec $PLASMIDEC_CMD"):plasmidec.index("adapt_plasmidec.sh")]
    assert " -t " not in call, "plasmidEC.sh 1.3 declares -t without a value; passing a thread count breaks it"
    assert '--splits "$(genomad_splits)"' in stage4, "geNomad must be given --splits"
    function = stage4[stage4.index("genomad_splits() {"):stage4.index("run_genomad() {")]
    for kilobytes, expected in ((64_000_000, "0"), (12_000_000, "2"), (7_600_000, "4"), (3_000_000, "8")):
        with tempfile.TemporaryDirectory() as folder:
            meminfo = os.path.join(folder, "meminfo")
            open(meminfo, "w").write(f"MemTotal: 99999999 kB\nMemAvailable: {kilobytes} kB\n")
            answer = subprocess.run(["bash", "-c", function + "\ngenomad_splits"], env={**os.environ, "MEMINFO_FILE": meminfo}, text=True, capture_output=True)
            assert answer.stdout.strip() == expected, (kilobytes, answer.stdout, answer.stderr)
    assert subprocess.run(["bash", "-c", function + "\ngenomad_splits"], env={**os.environ, "GENOMAD_SPLITS": "3"}, text=True, capture_output=True).stdout.strip() == "3"
    print("ALL MOB-TO-GPLAS CLASSIFIER TESTS PASSED")


if __name__ == "__main__":
    main()
