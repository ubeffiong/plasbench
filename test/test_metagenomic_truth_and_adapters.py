#!/usr/bin/env python3
"""Simulation, truth projection, sheet creation, Bioboxes, comparison and adapters. Alignments are supplied as PAF, so no aligner is needed."""
import csv
import gzip
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
sys.path.insert(0, str(ROOT))
import meta_adapters  # noqa: E402
import meta_formats  # noqa: E402
import meta_truth  # noqa: E402
import meta_workflow  # noqa: E402
from meta_common import validate_manifest, validate_prediction, validate_truth  # noqa: E402


def table(path):
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def sequence(rng, n):
    return "".join(rng.choice("ACGT") for _ in range(n))


def paf(query, qlen, target, tlen, qstart, qend, tstart, identity=1.0):
    block = qend - qstart
    return "\t".join(map(str, [query, qlen, qstart, qend, "+", target, tlen, tstart, tstart + block, int(block * identity), block, 60])) + "\n"


def new_features():
    """PlasEval costs, circular claims, depth and novelty strata, host evidence, references, CAMISIM truth, long reads, registry and cluster script."""
    import datetime
    import hashlib
    import re
    import meta_external
    import meta_references
    from meta_common import stale_standards, thresholds
    from meta_score import score_prediction
    from meta_stats import strata
    truth = {c: {"contig_id": c, "truth_bin_id": b, "biological_class": "plasmid", "length": "1000", "circular": o, "novelty": n}
             for c, b, o, n in (("a", "p1", "yes", "novel"), ("b", "p1", "yes", "novel"), ("c", "p2", "no", "known"))}

    def bins(*rows):
        return [{"predicted_bin_id": b, "contig_id": c, "graph_path": "", "orientation": "?", "path_confidence": "1",
                 "ambiguity_status": "resolved", "circular": o} for b, c, o in rows]

    _, perfect, plasmids = score_prediction(bins(("x", "a", "yes"), ("x", "b", "yes"), ("y", "c", "yes")), truth, "s", "t")
    assert perfect["plaseval_dissimilarity"] == 0 and perfect["nmi_bp"] == 1 and perfect["split_cost"] == 0, perfect
    assert (perfect["circular_claims"], perfect["circular_claims_confirmed"]) == (2, 1), perfect     # p2 is linear: that claim is wrong
    _, split, _ = score_prediction(bins(("x", "a", ""), ("z", "b", ""), ("y", "c", "")), truth, "s", "t")
    assert split["split_cost"] == 0 and split["merge_cost"] > 0, split
    assert split["plaseval_dissimilarity"] > 0
    info = {"s": {"information_regime": "single_sample", "truth_status": "synthetic", "comparability_group": "", "read_depth_x": "100"}}
    found = {(r["stratum_type"], r["stratum"]) for r in strata(plasmids, info, thresholds())}
    assert {("depth", "high"), ("database_novelty", "novel"), ("database_novelty", "known")} <= found, found
    assert stale_standards(datetime.date(2026, 12, 3)) == [] and "nc_min_recall" in stale_standards(datetime.date(2028, 6, 1))
    with tempfile.TemporaryDirectory() as temporary:
        tmp = Path(temporary)
        (tmp / "hosts.tsv").write_text("contig_id\thost\tmethod\nc1\tE. coli\tprediction\nc2\tK. pneumoniae\thic\n", encoding="utf-8")
        out = tmp / "metagenomics.host_evidence.tsv"
        assert meta_formats.import_host_evidence(tmp / "hosts.tsv", "s", "x", out) == 2
        assert meta_formats.import_host_evidence(tmp / "hosts.tsv", "s", "x", out) == 0
        assert [r["evidence_kind"] for r in table(out)] == ["prediction_only", "independent_declared"]

        # pinned references: a matching record is accepted, a changed one refused
        sequence = "ACGT" * 10
        (tmp / "panel.tsv").write_text("replicon_id\taccession\tstart\tstop\tlength\tsha256\tbiological_class\tgenome_id\tcircular\tcopy_number\tabundance\n"
                                       f"p\tX1\t\t\t40\t{hashlib.sha256(sequence.encode()).hexdigest()}\tplasmid\tg\tyes\t2\t1\n", encoding="utf-8")
        assert meta_references.fetch(tmp / "ok", tmp / "panel.tsv", download=lambda url, n: f">X1\n{sequence}\n").is_file()
        try:
            meta_references.fetch(tmp / "bad", tmp / "panel.tsv", download=lambda url, n: ">X1\nACGT\n")
        except ValueError as exc:
            assert "checksum" in str(exc)
        else:
            raise AssertionError("a changed reference record must be refused")

        # CAMISIM: the source record, not the genome, decides what is a plasmid; renamed ids are followed
        genomes = tmp / "source_genomes"
        genomes.mkdir()
        (genomes / "g1.fasta").write_text(">chr1 Some bacterium chromosome\nACGTACGT\n>pl1 Some bacterium plasmid pA\nACGT\n", encoding="utf-8")
        (tmp / "ids.txt").write_text("g1\tpl1\trenamed7\n", encoding="utf-8")
        (tmp / "gsa.tsv").write_text("#contig\tgenome\ttax\tsource\treads\tstart\tend\n"
                                     "k1\tg1\t1\tchr1\t5\t0\t499\nk2\tg1\t1\trenamed7\t5\t100\t399\nk3\tg1\t1\tother\t1\t1\t10\n", encoding="utf-8")
        meta_external.camisim_truth(tmp / "gsa.tsv", genomes, tmp / "truth.tsv", tmp / "ids.txt")
        got = validate_truth(tmp / "truth.tsv")
        assert [got[k]["biological_class"] for k in ("k1", "k2", "k3")] == ["chromosome", "plasmid", "unknown"] and got["k2"]["truth_bin_id"] == "pl1"
        assert meta_external.replicons_from_genomes(genomes, tmp / "replicons.tsv") == {"records": 2, "plasmids": 1}
        meta_truth.read_replicons(tmp / "replicons.tsv")

        # PlasMAAG's documented table: headerless, sample-prefixed contig names
        import meta_adapters
        (tmp / "asm.fasta").write_text(">NODE_1_length_5" + chr(10) + "ACGTA" + chr(10), encoding="utf-8")
        (tmp / "cand.tsv").write_text("nneighs_7" + chr(9) + "Ssample0CNODE_1_length_5" + chr(10), encoding="utf-8")
        assert meta_adapters.from_plasmaag(tmp / "cand.tsv", tmp / "asm.fasta", tmp / "maag.bins.tsv") == 1
        assert validate_prediction(tmp / "maag.bins.tsv")[0]["contig_id"] == "NODE_1_length_5"
        (tmp / "cand.tsv").write_text("nneighs_7" + chr(9) + "Ssample0CNODE_9" + chr(10), encoding="utf-8")
        try:
            meta_adapters.from_plasmaag(tmp / "cand.tsv", tmp / "asm.fasta", tmp / "maag.bins.tsv")
        except ValueError as exc:
            assert "not in the community assembly" in str(exc)
        else:
            raise AssertionError("contigs of another assembly must be refused")

        # long reads
        (tmp / "r.fasta").write_text(">r\n" + "ACGTTGCA" * 2000 + "\n", encoding="utf-8")
        (tmp / "r.tsv").write_text("replicon_id\tfasta\tbiological_class\nr\tr.fasta\tplasmid\n", encoding="utf-8")
        meta_truth.simulate_long(tmp / "r.tsv", tmp / "long", "c", 1, 5.0, 0.02)
        assert not validate_manifest(tmp / "long" / "metagenomics.simulated.tsv")[1]

    # registry: the command line, the window and the guide agree on what has run on real software
    from plasbench import cli_meta
    status = cli_meta.tool_status(ROOT)
    assert set(status) == set(cli_meta.TOOLS)
    window = (ROOT / "plasbench" / "data" / "ui.html").read_text(encoding="utf-8")
    guide = (ROOT / "docs" / "METAGENOMICS.md").read_text(encoding="utf-8")
    for name, row in status.items():
        entry = re.search(r'\["%s", "[^"]*", "([^"]*)"\]' % name, window).group(1)
        assert ("not yet run on real data" in entry) == (row["real_run"] == "no"), (name, entry, row["real_run"])
        line = next(l for l in guide.splitlines() if l.startswith(f"| `{name}`"))
        assert ("**no**" in line) == (row["real_run"] == "no"), (name, line)
    with tempfile.TemporaryDirectory() as temporary:
        import subprocess
        out = Path(temporary) / "run.sbatch"
        result = subprocess.run([sys.executable, "-c", "from plasbench.cli import main; main()", "--project-root", str(ROOT), "meta", "hpc-script",
                                 "-s", "s.tsv", "-o", "res", "--scheduler", "slurm", "--meta-tools", "genomad", "--out", str(out)],
                                cwd=ROOT, capture_output=True, text=True)
        text = out.read_text(encoding="utf-8") if out.is_file() else ""
        assert result.returncode == 0 and "#SBATCH --cpus-per-task=16" in text and "--meta-tools genomad" in text, result.stderr


def main():
    rng = random.Random(1)
    with tempfile.TemporaryDirectory() as temporary:
        tmp = Path(temporary)
        (tmp / "genome.fasta").write_text(f">chr\n{sequence(rng, 6000)}\n>pA\n{sequence(rng, 2000)}\n", encoding="utf-8")
        (tmp / "b.fasta").write_text(f">pB\n{sequence(rng, 1000)}\n", encoding="utf-8")
        replicons = tmp / "replicons.tsv"
        replicons.write_text("replicon_id\tfasta\tbiological_class\tgenome_id\trecord\tcircular\tcopy_number\tabundance\n"
                             "chr\tgenome.fasta\tchromosome\tg1\tchr\tno\t1\t1\npA\tgenome.fasta\tplasmid\tg1\tpA\tyes\t4\t1\n"
                             "pB\tb.fasta\tplasmid\tg2\t\tyes\t2\t0.5\n", encoding="utf-8")
        # simulation is deterministic and depth follows copy number and abundance
        first = meta_truth.simulate(replicons, tmp / "one", "c", 7, 10.0, 100, 250, 0.01)
        second = meta_truth.simulate(replicons, tmp / "two", "c", 7, 10.0, 100, 250, 0.01)
        assert [r["sha256"] for r in first["reads"]] == [r["sha256"] for r in second["reads"]]
        depths = {r["replicon_id"]: float(r["depth"]) for r in table(tmp / "one" / "simulated_replicons.tsv")}
        assert depths == {"chr": 10.0, "pA": 40.0, "pB": 10.0}, depths
        with gzip.open(tmp / "one" / "c_1.fastq.gz", "rt") as handle:
            lines = handle.read().splitlines()
        assert len(lines[1]) == 100 and len(lines) % 4 == 0
        sheet = tmp / "one" / "metagenomics.simulated.tsv"
        assert not validate_manifest(sheet)[1], validate_manifest(sheet)[1]
        plan = meta_workflow.communities(sheet)[0]
        assert plan["reads_1"].endswith("c_1.fastq.gz") and plan["replicons"] and not plan["assembly"]

        # truth: chromosome, plasmid, a contig over a circle's join, a shared repeat, an ambiguous repeat, a low-identity hit, nothing
        assembly = tmp / "assembly.fasta"
        assembly.write_text("".join(f">{n} cov=1\n{'A' * size}\n" for n, size in
                                    (("c1", 3000), ("p1", 2000), ("join", 400), ("shared", 300), ("both", 300), ("low", 500), ("none", 200))),
                            encoding="utf-8")
        alignment = tmp / "x.paf"
        alignment.write_text(paf("c1", 3000, "chr", 6000, 0, 3000, 100) + paf("p1", 2000, "pA", 4000, 0, 2000, 0)
                             + paf("join", 400, "pA", 4000, 0, 400, 1800) + paf("shared", 300, "pA", 4000, 0, 300, 10)
                             + paf("shared", 300, "pB", 2000, 0, 300, 10) + paf("both", 300, "pB", 2000, 0, 300, 500)
                             + paf("both", 300, "chr", 6000, 0, 300, 5000) + paf("low", 500, "chr", 6000, 0, 500, 4000, identity=0.9), encoding="utf-8")
        out = tmp / "truth" / "truth_contigs.tsv"
        summary = meta_truth.build_truth(assembly, replicons, out, alignment, None, None, 1)
        truth = validate_truth(out)
        assert truth["c1"]["biological_class"] == "chromosome" and truth["c1"]["truth_bin_id"] == "g1"
        assert truth["p1"]["truth_bin_id"] == "pA" and truth["join"]["truth_bin_id"] == "pA"
        assert truth["shared"]["truth_bin_id"] == "pA|pB" and truth["shared"]["biological_class"] == "plasmid"
        assert truth["both"]["biological_class"] == "unknown" and truth["low"]["biological_class"] == "unknown"
        assert truth["none"]["biological_class"] == "unknown" and truth["p1"]["copy_number"] == "4.0"
        assert summary["min_identity"] == 0.97 and not summary["plasmids_without_any_contig"], summary
        ceiling = {r["replicon_id"]: r for r in table(tmp / "truth" / "truth_contigs.replicons.tsv")}
        assert float(ceiling["pA"]["fraction_in_assembly"]) == 1.0, ceiling["pA"]
        assert float(ceiling["pB"]["fraction_in_assembly"]) == 0.3, ceiling["pB"]

        # init-sheet pairs files and leaves a lone mate out
        reads = tmp / "reads"
        reads.mkdir()
        for name in ("a_R1.fastq.gz", "a_R2.fastq.gz", "b_1.fq", "b_2.fq", "lonely_R1.fastq"):
            (reads / name).write_bytes(b"")
        rows = meta_formats.init_sheet(reads, tmp / "init.tsv", "single_sample", None, "wastewater")
        assert [r["sample_id"] for r in rows] == ["a", "b"] and not validate_manifest(tmp / "init.tsv")[1]
        try:
            meta_formats.init_sheet(reads, tmp / "init.tsv", "single_sample", None, "x")
        except ValueError as exc:
            assert "already exists" in str(exc)
        else:
            raise AssertionError("an existing sheet must not be overwritten")

        # Bioboxes round trip
        community = tmp / "sheet.tsv"
        community.write_text("community_id\tsample_id\tinformation_regime\ttruth_status\tassembly_fasta\ttruth_contigs_tsv\n"
                             f"c\ts\tsingle_sample\tsynthetic\tassembly.fasta\ttruth/truth_contigs.tsv\n", encoding="utf-8")
        # plasmid sequences -> bins by mapping the community contigs onto them; a circle's join counts
        predicted = tmp / "plasmids.fasta"
        predicted.write_text(">found1\n" + "A" * 2400 + "\n", encoding="utf-8")
        mapping = tmp / "p.paf"
        mapping.write_text(paf("p1", 2000, "found1", 4800, 0, 2000, 0) + paf("join", 400, "found1", 4800, 0, 400, 2200)
                           + paf("c1", 3000, "found1", 4800, 0, 200, 0), encoding="utf-8")
        table_path = tmp / "pred" / "assembler" / "c.bins.tsv"
        assert meta_adapters.from_plasmid_fasta(assembly, predicted, "assembler", table_path, paf=mapping) == 1
        assert sorted(r["contig_id"] for r in validate_prediction(table_path)) == ["join", "p1"]
        empty = tmp / "empty.fasta"
        empty.write_text("", encoding="utf-8")
        assert meta_adapters.from_plasmid_fasta(assembly, empty, "assembler", tmp / "pred" / "assembler" / "n.bins.tsv") == 0

        written = meta_formats.export_bioboxes(community, tmp / "pred", tmp / "biobox")
        assert {p.name for p in written} == {"c.gold.binning", "c.assembler.binning"}
        gold = (tmp / "biobox" / "c.gold.binning").read_text(encoding="utf-8")
        assert "@@SEQUENCEID\tBINID\tLENGTH" in gold and "p1\tpA\t2000" in gold
        imported = meta_formats.import_bioboxes(tmp / "biobox" / "c.assembler.binning", "again", tmp / "pred", None)
        assert [(r["predicted_bin_id"], r["contig_id"]) for r in validate_prediction(imported[0])] == [("found1", "join"), ("found1", "p1")]

        # clusters kept only when the classifier supports them (length-weighted)
        classification = tmp / "c.classification.tsv"
        header = "contig_id\tpredicted_class\tplasmid_probability\tchromosome_probability\tphage_probability\tuncertainty_status\tsource_tool\n"
        classification.write_text(header + "p1\tplasmid\t0.9\t0.1\t0\tresolved\tg\njoin\tchromosome\t0.1\t0.9\t0\tresolved\tg\n"
                                  "c1\tchromosome\t0.05\t0.95\t0\tresolved\tg\n", encoding="utf-8")
        clusters = tmp / "clusters.tsv"
        clusters.write_text("clustername\tcontigname\nk1\tp1\nk1\tjoin\nk2\tc1\n", encoding="utf-8")
        assert meta_adapters.from_clusters(clusters, classification, assembly, "binned", tmp / "binned.bins.tsv") == 1
        assert {r["contig_id"] for r in validate_prediction(tmp / "binned.bins.tsv")} == {"p1", "join"}

        # comparing two result folders
        for name, value in (("r1", "0.5"), ("r2", "0.75")):
            (tmp / name).mkdir()
            (tmp / name / "metagenomics.summary.tsv").write_text(f"community_id\ttool\tstatus\tbin_f1\nc\tt\tscored\t{value}\n", encoding="utf-8")
        assert meta_formats.compare_results(tmp / "r1", tmp / "r2", tmp / "cmp.tsv")[0]["difference"] == 0.25
    new_features()
    print("METAGENOMIC TRUTH, FORMAT AND ADAPTER TEST PASSED")


if __name__ == "__main__":
    main()
