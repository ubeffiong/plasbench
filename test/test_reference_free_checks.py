#!/usr/bin/env python3
"""reference_free_checks.py: the reads mapped back, k-mer support, marker genes and the per-contig consensus, with no reference.

Synthetic genomes and reads with known answers, and SAM lines written by hand, so no mapper, gene finder or database is needed. The external programs are replaced where the
whole path is run; what happens when one is missing is checked too (a blank with its reason, never a zero).
"""
import gzip
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import reference_free_checks as rfc  # noqa: E402
import reference_free_evidence as rfe  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def genome(length, seed):
    rng = random.Random(seed)
    return "".join(rng.choice("ACGT") for _ in range(length))


def sam(name, pos, length=100, flag=99, mapq=60, mate="=", mate_pos=300):
    return "\t".join([f"r{pos}", str(flag), name, str(pos), str(mapq), f"{length}M", mate, str(mate_pos), "300", "N" * length, "I" * length])


def uniform_sam(name, size, step=10):
    return [sam(name, p) for p in range(1, size - 99, step) for _ in range(5)]


def reads_of(sequence, depth, seed, length=100):
    rng = random.Random(seed)
    return [sequence[s:s + length] for s in (rng.randrange(0, len(sequence) - length) for _ in range(len(sequence) * depth // length))]


def main():
    # ---- read mapping ----
    even = rfc.mapping_metrics(rfc.sam_stats(uniform_sam("p", 3000), {"p": 3000}))
    check("uniform reads give a flat depth: tiny spread, nothing uncovered, no drops", even["window_depth_cv"][0] < 0.2 and even["uncovered_fraction"][0] < 0.04
          and even["low_depth_window_fraction"][0] == 0 and even["mean_depth_x"][0] > 40, even)
    holed = [l for l in uniform_sam("p", 3000) if not 1000 <= int(l.split("\t")[3]) < 1700]
    drop = rfc.mapping_metrics(rfc.sam_stats(holed, {"p": 3000}))
    check("a stretch with no reads is uncovered and shows as low-depth windows", 0.2 < drop["uncovered_fraction"][0] < 0.3 and drop["low_depth_window_fraction"][0] > 0.2
          and drop["window_depth_cv"][0] > even["window_depth_cv"][0], drop)
    check("depth is counted over the alignment's span (deletions count, soft clips do not)",
          sum(rfc.sam_stats(["\t".join(["r", "99", "p", "1", "60", "5S10M2D5M", "=", "50", "100", "*", "*"])], {"p": 100})["depth"]["p"]) == 17)
    mixed = uniform_sam("p", 3000) + [sam("p", 100, flag=65, mate="=") for _ in range(20)] + [sam("p", 200, flag=73, mate="=") for _ in range(5)]
    pairs = rfc.sam_stats(mixed, {"p": 3000})
    check("a read whose mate maps to the record but not as a proper pair is discordant; one whose mate is unmapped is not assessed",
          pairs["discordant"] == 20 and pairs["pairs"] == len(uniform_sam("p", 3000)) + 20, (pairs["pairs"], pairs["discordant"]))
    check("secondary, supplementary and unmapped records add nothing and a MAPQ 0 read adds no depth",
          rfc.sam_stats([sam("p", 1, flag=355), sam("p", 1, flag=2147), sam("p", 1, flag=77, mate="*"), sam("p", 1, mapq=0)], {"p": 500})["ambiguous"] == 1
          and sum(rfc.sam_stats([sam("p", 1, mapq=0)], {"p": 500})["depth"]["p"]) == 0)
    none = rfc.mapping_metrics(rfc.sam_stats([], {"p": 3000}))
    check("no read mapped: every metric is blank with the reason, none is zero", all(v == "" and s == "no_reads_mapped" for v, s in none.values()), none)

    # ---- k-mer support ----
    base = genome(4000, 1)
    reads = reads_of(base, 40, 2)
    supported = rfc.kmer_metrics(rfc.prediction_kmers({"p": base}), rfc.count_reads(reads, rfc.prediction_kmers({"p": base})))
    check("a prediction the reads fully support has no unsupported k-mer and a finite QV bound", supported["kmer_unsupported_fraction"][0] < 0.02
          and supported["kmer_qv"][0] > 25 and supported["kmer_collapsed_fraction"][0] < 0.05 and supported["kmer_excess_fraction"][1] == "no_repeated_kmers", supported)
    invented = base + genome(1000, 99)
    wrong = rfc.kmer_metrics(rfc.prediction_kmers({"p": invented}), rfc.count_reads(reads, rfc.prediction_kmers({"p": invented})))
    check("a sequence the reads never saw is unsupported (about a fifth of the k-mers) and lowers the QV",
          0.15 < wrong["kmer_unsupported_fraction"][0] < 0.25 and wrong["kmer_qv"][0] < supported["kmer_qv"][0], wrong)
    twice = base[:1500] + base[:1500] + base[1500:]
    excess = rfc.kmer_metrics(rfc.prediction_kmers({"p": twice}), rfc.count_reads(reads, rfc.prediction_kmers({"p": twice})))
    check("a region the prediction holds twice that the reads show once is reported as excess", excess["kmer_excess_fraction"][0] > 0.8, excess)
    shared = base[:1500]
    doubled = reads + reads_of(shared, 40, 3)          # the region exists a second time elsewhere in the isolate
    collapsed = rfc.kmer_metrics(rfc.prediction_kmers({"p": base}), rfc.count_reads(doubled, rfc.prediction_kmers({"p": base})))
    check("a region the reads show about twice but the prediction holds once is reported as collapsed", 0.28 < collapsed["kmer_collapsed_fraction"][0] < 0.45, collapsed)
    shallow = rfc.kmer_metrics(rfc.prediction_kmers({"p": base}), rfc.count_reads(reads_of(base, 2, 4), rfc.prediction_kmers({"p": base})))
    check("with too little depth the copy-number figures are blank, not guessed", shallow["kmer_collapsed_fraction"] == ("", "depth_too_low") and shallow["kmer_unsupported_fraction"][1] == "ok", shallow)
    both = "ACGTTGCAAGGCTTAACCGGTTAAGCCATGCA"
    reverse = both.translate(str.maketrans("ACGT", "TGCA"))[::-1]
    check("a sequence and its reverse complement have the same canonical k-mers", set(rfc.canonical_kmers(both)) == set(rfc.canonical_kmers(reverse)))
    check("k-mers with an N are left out", not any("N" in k for k in rfc.canonical_kmers("ACGTACGTACGTACGTACGTACGTNACGTACGTACGTACGTACGTACGT")))

    # ---- core genes ----
    table = ("# target name accession query name accession E-value score bias\n"
             "NODE_1_1 - TIGR00001 - 1e-40 100 0 1e-40 100 0 1 1 0 0 0 0 x\n"
             "NODE_1_1 - TIGR00002 - 1e-30 90 0 1e-30 90 0 1 1 0 0 0 0 x\n"
             "NODE_2_7 - TIGR00001 - 1e-20 80 0 1e-20 80 0 1 1 0 0 0 0 x\n"
             "NODE_2_9 - TIGR00003 - 0.5 3 0 0.5 3 0 1 1 0 0 0 0 x\n")
    hits = rfc.parse_tblout(table)
    got = rfc.core_gene_metrics(hits)
    check("hmmsearch hits under the E-value limit are counted: markers, proteins and records", got["core_gene_markers"][0] == 2 and got["core_gene_hits"][0] == 2 and got["core_gene_records"][0] == 2
          and len(hits) == 3, got)
    check("no hit is a real zero (the search ran)", rfc.core_gene_metrics([])["core_gene_markers"] == (0, "ok"))

    # ---- consensus ----
    contigs = {"A": {"length": 1000, "depth": 40.0}, "B": {"length": 500, "depth": 41.0}, "C": {"length": 300, "depth": None}}
    bins = {"t1": {"b1": ["A", "B"]}, "t2": {"x": ["A"], "y": ["C"]}, "t3": {"z": ["A", "B", "C"]}}
    rows = {r["contig"]: r for r in rfc.consensus_rows("s", bins, contigs, {"C": {"amr_loci": 1, "is_loci": 0}, "B": {"amr_loci": 0, "is_loci": 0}})}
    check("a contig every eligible tool placed is 'all'", rows["A"]["agreement_class"] == "all" and rows["A"]["n_assigning"] == 3 and rows["A"]["n_eligible"] == 3)
    check("two of three tools is a majority, and a majority contig is never flagged even with an AMR gene", rows["B"]["agreement_class"] == "majority" and rows["B"]["flag"] == ""
          and rows["C"]["agreement_class"] == "majority" and rows["C"]["amr_loci"] == 1 and rows["C"]["flag"] == "", (rows["B"], rows["C"]))
    lone = {r["contig"]: r for r in rfc.consensus_rows("s", {"t1": {"b": ["A"]}, "t2": {"b": ["B"]}}, contigs, {"A": {"amr_loci": 2, "is_loci": 0}, "B": {"amr_loci": 0, "is_loci": 0}})}
    check("a contig only one tool placed that carries an AMR gene is flagged; one without is not", lone["A"]["agreement_class"] == "single_tool" and lone["A"]["flag"] == "uncertain"
          and lone["B"]["flag"] == "", lone)
    unannotated = rfc.consensus_rows("s", {"t1": {"b": ["A"]}, "t2": {"b": ["B"]}}, contigs, None)
    check("with no annotation the AMR and IS columns are blank and nothing is flagged", all(r["amr_loci"] == "" and r["is_loci"] == "" and r["flag"] == "" for r in unannotated))
    check("one tool alone cannot agree with anyone", rfc.consensus_rows("s", {"t1": {"b": ["A"]}}, contigs)[0]["agreement_class"] == "not_assessed")

    # ---- reads on disk, and the whole path with the programs replaced ----
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        sample = t / "iso"
        sample.mkdir()
        plasmid = genome(3000, 5)
        for mate, off in ((1, 0), (2, 1)):
            with gzip.open(sample / f"RUN1_{mate}.trim.fastq.gz", "wt") as handle:
                for i, r in enumerate(reads_of(plasmid, 30, 7 + off)):
                    handle.write(f"@r{i}\n{r}\n+\n{'I' * len(r)}\n")
        (t / "pred_a.plasmid.fasta").write_text(f">p1\n{plasmid}\n", encoding="utf-8")
        check("trimmed reads are found by run name and by pattern", rfc.find_reads(sample, "RUN1") == (sample / "RUN1_1.trim.fastq.gz", sample / "RUN1_2.trim.fastq.gz")
              and rfc.find_reads(sample, "") is not None and rfc.find_reads(t / "none", "X") is None)
        one, two, count = rfc.sample_pairs(*rfc.find_reads(sample, "RUN1"), 100, t)
        check("the first pairs are sampled, in step", count == 100 and len(list(rfc.read_sequences(one))) == 100 and len(list(rfc.read_sequences(two, 40))) == 40)

        rfc.run_minimap2 = lambda fasta, a, b, threads: iter(uniform_sam("p1", 3000))
        rfc.run_core_genes = lambda fasta, hmm, work, threads: [("p1_3", "TIGR00001")]
        done = rfc.observe({"a": t / "pred_a.plasmid.fasta", "b": None}, sample, "RUN1", "short_read", hmm=t / "marker.hmm")
        by = {(c, m): (v, s) for c, m, v, _, s in done["a"]}
        check("every category is observed for a tool that wrote a prediction", {c for c, _, _, _, _ in done["a"]} == {"read_mapping", "kmer_support", "core_genes"}, done["a"][:3])
        check("the mapped depth, the k-mer support and the marker gene come through", by[("read_mapping", "mean_depth_x")][1] == "ok" and by[("kmer_support", "kmer_unsupported_fraction")][1] == "ok"
              and by[("kmer_support", "kmer_unsupported_fraction")][0] < 0.05 and by[("core_genes", "core_gene_markers")] == (1, "ok"), by)
        check("a tool with no prediction is blank with the reason", all(v == "" and s == "no_prediction" for _, _, v, _, s in done["b"]) and len(done["b"]) == 12, done["b"][:2])

        def missing(*a, **k):
            raise OSError("not installed")
            yield
        rfc.run_minimap2 = missing
        rfc.run_core_genes = lambda *a, **k: (_ for _ in ()).throw(OSError("not installed"))
        gone = {(c, m): (v, s) for c, m, v, _, s in rfc.observe({"a": t / "pred_a.plasmid.fasta"}, sample, "RUN1", "short_read", hmm=t / "marker.hmm")["a"]}
        check("a missing mapper or gene finder leaves a blank with its name, not a zero", gone[("read_mapping", "mean_depth_x")] == ("", "minimap2_not_installed")
              and gone[("core_genes", "core_gene_markers")] == ("", "prodigal_or_hmmsearch_not_installed"), gone)
        nohmm = {(c, m): (v, s) for c, m, v, _, s in rfc.observe({"a": t / "pred_a.plasmid.fasta"}, sample, "RUN1", "short_read", hmm=None)["a"]}
        check("with no marker HMM the core-gene check says so", nohmm.get(("core_genes", "core_gene_markers"), ("", ""))[1] in ("marker_hmm_not_found", "prodigal_or_hmmsearch_not_installed")
              or rfc.default_core_hmm() is not None)
        none_reads = rfc.observe({"a": t / "pred_a.plasmid.fasta"}, t / "empty", "R", "short_read", hmm=None)["a"]
        check("an isolate whose reads are not on disk says so for the reads-based checks", {s for c, _, _, _, s in none_reads if c in ("read_mapping", "kmer_support")} == {"no_reads"})
        long = rfc.observe({"a": t / "pred_a.plasmid.fasta"}, sample, "RUN1", "long_read", hmm=None)["a"]
        check("long reads are not mapped here", {s for c, _, _, _, s in long if c == "read_mapping"} == {"not_applicable_long_reads"})

    # ---- through reference_free_evidence ----
    check("read mapping is circular for a tool that uses read depth; k-mer support is never read as independent",
          rfe.uses("read_mapping", "gplas2_mob", "mean_depth_x") == "yes" and rfe.uses("read_mapping", "mlplasmids", "mean_depth_x") == "no"
          and rfe.uses("kmer_support", "mlplasmids", "kmer_qv") == "unknown" and rfe.uses("core_genes", "mlplasmids", "core_gene_markers") == "unknown")


main()
if FAILURES:
    print("REFERENCE-FREE CHECKS TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL REFERENCE-FREE CHECKS TESTS PASSED")
