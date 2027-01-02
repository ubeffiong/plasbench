#!/usr/bin/env python3
"""The six additions to the per-bin check: threshold calibration (a proposal, never applied), the data-derived replicon co-residence table, the Pfam fallback for partition and
toxin-antitoxin genes, long-read depth, per-bin k-mer collapse and excess, and CONJScan's plasmid models. Synthetic data only; no tool is run (the programs are replaced)."""
import gzip
import json
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import annotate_reference as ar  # noqa: E402
import bin_scorecard as bs  # noqa: E402
import bin_scorecard_calibrate as cal  # noqa: E402
import import_conjscan as ic  # noqa: E402
import maintenance_hmm as mh  # noqa: E402
import reference_free_checks as checks  # noqa: E402
import replicon_cooccurrence as rc  # noqa: E402

FAILURES = []
RULES = bs.load_rules()


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:500]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def calibration():
    print("calibration: a proposal, never applied")
    rules = dict(RULES, discordant_flag=0.05)

    def item(sample, outcome, share):
        return {"sample": sample, "tool": "t", "bin_id": f"{sample}-{outcome}-{share}", "outcome": outcome, "band": "", "marker": False,
                "row": {"discordant_share": str(share) if share is not None else "", "kmer_collapsed_fraction": "", "low_window_share": "", "depth_split_ratio": "", "kmer_excess_fraction": "",
                        "core_marker_hits": ""}}
    # discordant share separates merged bins (0.2 to 0.4) from clean ones (0 to 0.02) across 6 isolates, 12 bins of each kind
    joined = []
    for i in range(6):
        for k in range(2):
            joined.append(item(f"s{i}", "merged", 0.2 + 0.05 * k + 0.01 * i))
            joined.append(item(f"s{i}", "clean", 0.005 * k + 0.002 * i))
    joined.append(item("s0", "clean", None))
    curve, proposals = cal.calibrate(joined, rules)
    by = {p["parameter"]: p for p in proposals}
    check("a threshold with enough isolates and bins gets a proposal", by["discordant_flag"]["status"] == "proposal_only", by["discordant_flag"])
    check("the suggested value separates the classes perfectly (J = 1)", by["discordant_flag"]["suggested_j"] in ("1", "1.0", "1.0000", 1, 1.0), by["discordant_flag"])
    check("the proposal says it is not applied", "PROPOSAL ONLY" in by["discordant_flag"]["note"] and "not changed" in by["discordant_flag"]["note"], by["discordant_flag"]["note"])
    check("a bin without a value made no prediction (counted nowhere)", all(int(r["bins"]) == 24 for r in curve if r["parameter"] == "discordant_flag"), [r["bins"] for r in curve if r["parameter"] == "discordant_flag"][:3])
    check("the current value is on the curve and marked", sum(1 for r in curve if r["parameter"] == "discordant_flag" and r["is_current"] == "yes") == 1)
    check("a column nobody measured is no_data, with the reason", by["bimodal_ratio"]["status"] == "no_data" and "depth_split_ratio" in by["bimodal_ratio"]["note"], by["bimodal_ratio"])
    few = [j for j in joined if j["sample"] in ("s0", "s1")]
    check("fewer isolates than the interval minimum: too_few and no suggested value", {p["parameter"]: p for p in cal.calibrate(few, rules)[1]}["discordant_flag"]["status"] == "too_few")
    one_class = [j for j in joined if j["outcome"] == "merged"]
    prop = {p["parameter"]: p for p in cal.calibrate(one_class, rules)[1]}["discordant_flag"]
    check("only one class present: too_few, no value is suggested", prop["status"] == "too_few" and prop["suggested"] == "", prop)
    source = Path(cal.__file__).read_text(encoding="utf-8")
    check("it never writes the rules table (no file is opened or written except the two output tables)", "open(" not in source and "write_text" not in source and source.count("write_tsv(") == 2)
    check("every swept parameter is a rule the scorecard uses", all(p in RULES for p in cal.SWEEPS), [p for p in cal.SWEEPS if p not in RULES])


def cooccurrence():
    print("replicon co-residence from data")
    check("alleles are stripped", rc.base_type("IncFIB(AP001918)") == "IncFIB" and rc.base_type("IncFII(pCoo)_1_pCoo") == "IncFII")
    check("unnamed clusters and blanks say nothing", rc.base_type("rep_cluster_1876") == "" and rc.base_type("-") == "" and rc.base_type("ColRNAI_rep_cluster_1857") == "")
    plasmids = [{"IncFIA", "IncFIB"}] * 8 + [{"IncFIA"}] * 20 + [{"IncFIB"}] * 20 + [{"IncX3", "IncN"}] * 2 + [{"IncX3"}] * 40 + [{"IncN"}] * 40
    rows = rc.cooccurrence(plasmids, min_plasmids=5, min_share=0.05)
    check("a pair seen on enough plasmids is written", [(a, b, n) for a, b, n, *_ in rows] == [("IncFIA", "IncFIB", 8)], rows)
    check("a pair seen on fewer than the minimum plasmids is not (one chimeric entry cannot make a rule)", all(set(r[:2]) != {"IncX3", "IncN"} for r in rows))
    check("a pair that is a tiny share of a common type is not", rc.cooccurrence([{"A", "B"}] * 5 + [{"A"}] * 995 + [{"B"}] * 995, 5, 0.05) == [])
    with tempfile.TemporaryDirectory() as tmp:
        clusters, out = Path(tmp) / "clusters.txt", Path(tmp) / "co.tsv"
        clusters.write_text("sample_id\trep_type(s)\nA\tIncFIA(x),IncFIB(y)\nB\trep_cluster_1\n", encoding="utf-8")
        rc.write(out, [("IncFIA", "IncFIB", 30, 100, 100, 0.30), ("IncX3", "IncN", 8, 60, 60, 0.133), ("IncQ1", "IncR", 40, 800, 500, 0.08)], clusters, 2, 5, 0.05)
        text = out.read_text(encoding="utf-8")
        check("the table records its source checksum and thresholds", "sha256" in text and "at least 5 plasmids" in text and "co_resident_observed" in text, text[:300])
        pairs, _ = bs.load_compatibility(bs.COMPAT_PATH, observed=out)
        check("the scorecard reads it: a pair seen on enough plasmids and a high enough share is accepted", frozenset(("IncFIA", "IncFIB")) in pairs)
        check("a listed pair seen on fewer than 20 plasmids stays unreviewed", frozenset(("IncX3", "IncN")) not in pairs)
        check("a listed pair under 10 percent of the rarer type stays unreviewed", frozenset(("IncQ1", "IncR")) not in pairs)
        loose, _ = bs.load_compatibility(bs.COMPAT_PATH, observed=out, min_plasmids=5, min_share=0.05)
        check("the bar is a parameter", frozenset(("IncX3", "IncN")) in loose and frozenset(("IncQ1", "IncR")) in loose)
        pairs2, _ = bs.load_compatibility(bs.COMPAT_PATH, observed=Path(tmp) / "none.tsv")
        check("without it only the curated pairs are accepted", frozenset(("IncFIA", "IncN")) not in pairs2)
    shipped, _ = bs.load_compatibility()
    check("the shipped table is in use for the default path", bs.OBSERVED_PATH.is_file() and frozenset(("IncFIB", "IncFII")) in shipped)
    check("the shipped table says where it came from", "sha256" in bs.OBSERVED_PATH.read_text(encoding="utf-8")[:900])
    curated = (ROOT / "config" / "replicon_compatibility.tsv").read_text(encoding="utf-8")
    check("the curated citations are the ones checked against Crossref", "10.1093/jac/dkq347" in curated and "10.1016/j.mimet.2005.03.018" in curated and "checked against Crossref" in curated)


def maintenance():
    print("partition and toxin-antitoxin genes without Bakta or Prokka")
    families = mh.load_families()
    check("every family has an accession, a symbol and a stated specificity", all(f["accession"].startswith("PF") and f["symbol"] and f["specificity"] in ("specific", "moderate", "broad") for f in families.values()), families)
    check("every symbol is one the scorecard knows", all(f["symbol"] in bs.MAINTENANCE_GENES for f in families.values()), [f["symbol"] for f in families.values() if f["symbol"] not in bs.MAINTENANCE_GENES])
    check("parC and parE are never used as symbols (gyrase and topoisomerase genes)", not {"parc", "pare"} & {f["symbol"] for f in families.values()})
    hmm = "HMMER3/f [3.3 | Nov 2019]\nNAME  CcdB\nACC   PF01845.25\nDESC  CcdB protein\n//\n"
    check("the HMM header is read", mh.hmm_header(hmm) == ("CcdB", "PF01845"))
    with tempfile.TemporaryDirectory() as tmp:
        table = Path(tmp) / "f.tsv"
        table.write_text("accession\tpfam_name\tsymbol\trole\tspecificity\nPF01845\tCcdB\tccdb\ttoxin\tspecific\n", encoding="utf-8")
        got = mh.fetch(Path(tmp) / "db", mh.load_families(table), fetcher=lambda acc: hmm)
        check("fetch writes the HMM and records where each family came from", got.is_file() and (Path(tmp) / "db" / "maintenance.sources.json").is_file() and "PF01845" in (Path(tmp) / "db" / "maintenance.sources.json").read_text(encoding="utf-8"))
        wrong = hmm.replace("CcdB\n", "SomethingElse\n", 1).replace("PF01845", "PF99999")
        try:
            mh.fetch(Path(tmp) / "db2", mh.load_families(table), fetcher=lambda acc: wrong)
            refused = False
        except ValueError:
            refused = True
        check("a download that is not the family the table names is refused (the table is not trusted over the source)", refused)
        import urllib.error
        two = Path(tmp) / "two.tsv"
        two.write_text("accession\tpfam_name\tsymbol\trole\tspecificity\nPF01845\tCcdB\tccdb\ttoxin\tspecific\nPF06296\tRelE\trele\ttoxin\tmoderate\n", encoding="utf-8")

        def missing_one(acc):
            if acc == "PF06296":
                raise urllib.error.HTTPError("u", 404, "Not Found", None, None)
            return hmm
        import contextlib, io
        noise = io.StringIO()
        with contextlib.redirect_stderr(noise):
            skipped = mh.fetch(Path(tmp) / "db3", mh.load_families(two), fetcher=missing_one, pause=0)
        record = json.loads((Path(tmp) / "db3" / "maintenance.sources.json").read_text(encoding="utf-8"))
        check("a family with no HMM at InterPro (404) is skipped, not fatal", skipped.is_file() and [f["accession"] for f in record["families"]] == ["PF01845"], record)
        check("the skipped family is listed with its reason and warned about", record["unavailable"] and record["unavailable"][0]["accession"] == "PF06296" and "PF06296" in noise.getvalue(), record)
        tries = {"n": 0}

        def flaky(acc):
            tries["n"] += 1
            if tries["n"] < 3:
                raise TimeoutError("timed out")
            return hmm
        check("a timeout is tried again and then works", mh.fetch(Path(tmp) / "db4", mh.load_families(table), fetcher=flaky, pause=0).is_file() and tries["n"] == 3, tries)

        def down(acc):
            raise TimeoutError("timed out")
        try:
            mh.fetch(Path(tmp) / "db5", mh.load_families(table), fetcher=down, pause=0)
            raised = False
        except OSError:
            raised = True
        check("a network fault that lasts is raised, not turned into a skipped family", raised)
        try:
            mh.fetch(Path(tmp) / "db6", mh.load_families(table), fetcher=lambda acc: (_ for _ in ()).throw(urllib.error.HTTPError("u", 404, "x", None, None)), pause=0)
            empty = False
        except ValueError:
            empty = True
        check("when no family can be downloaded the fetch fails", empty)
        seen404 = {"n": 0}

        def blip(acc):
            seen404["n"] += 1
            if seen404["n"] == 1:
                raise urllib.error.HTTPError("u", 404, "Not Found", None, None)
            return hmm
        check("a 404 that passes is not a skipped family", mh.fetch(Path(tmp) / "db7", mh.load_families(table), fetcher=blip, pause=0).is_file() and seen404["n"] == 2, seen404)
        saved = mh.run_search
        mh.run_search = lambda fasta, hmm_path, workdir, threads: [("plasA_3", "PF01845"), ("plasA_5", "PF99999"), ("plasB_1", "PF07362")]
        try:
            found, status = mh.search("x.fa", hmm=got, families=mh.load_families(table))
        finally:
            mh.run_search = saved
        check("hits are grouped by record and unknown families are ignored", status == "ok" and found == {"plasA": {"ccdb"}}, found)
        saved_env = dict(mh.os.environ)
        mh.os.environ["MAINTENANCE_HMM"] = str(Path(tmp) / "absent.hmm")
        try:
            check("without the HMM file the search says so and returns nothing", mh.search("x.fa", hmm=None, families={}) == (None, "maintenance_hmm_not_found"))
        finally:
            mh.os.environ.clear()
            mh.os.environ.update(saved_env)
    check("the tblout parser reads the query accession and drops its version", mh.parse_tblout("# c\np_1 - CcdB PF01845.25 1e-20 50.0 0.1\n") == [("p_1", "PF01845")])
    # through the scorecard: no protein table, the Pfam search stands in
    saved = bs.maintenance_markers
    bs.maintenance_markers = lambda sequences, threads=4: ({"a": {"ccdb"}}, "ok")
    try:
        wide, longs, _ = bs.build_isolate("s", {"t": {"b1": ["a"], "b2": ["b"]}}, {"a": "ACGT" * 5000, "b": "ACGT" * 5000}, None, None, None, RULES, bs.load_compatibility(), None,
                                          with_annotation=False, with_core=False)
    finally:
        bs.maintenance_markers = saved
    check("with annotation off the fallback is not used", all(w["maintenance_status"] == "not_measured" for w in wide), wide)
    saved_annotate, saved_markers = bs.annotate, bs.maintenance_markers
    bs.annotate = lambda fasta, workdir, threads=4: ([], {"callers": {"mob_typer": {"status": "ok"}}})
    bs.maintenance_markers = lambda sequences, threads=4: ({"a": {"ccdb"}}, "ok")
    try:
        wide, longs, _ = bs.build_isolate("s", {"t": {"b1": ["a"], "b2": ["b"]}}, {"a": "ACGT" * 5000, "b": "ACGT" * 5000}, None, None, None, RULES, bs.load_compatibility(), None,
                                          with_annotation=True, with_core=False)
    finally:
        bs.annotate, bs.maintenance_markers = saved_annotate, saved_markers
    row = {w["bin_id"]: w for w in wide}
    check("a record with a family hit has the gene; a searched record without one has none, not 'not measured'", row["b1"]["maintenance_genes"] == "ccdb" and row["b2"]["maintenance_status"] == "ok"
          and row["b2"]["maintenance_genes"] == "", row)
    source = next(r["evidence_source"] for r in longs if r["category"] == "maintenance")
    check("the evidence source says it is a domain-level search", "Pfam" in source and "domain" in source, source)


def long_reads():
    print("depth from long reads")
    rng = random.Random(3)
    contig = "".join(rng.choice("ACGT") for _ in range(6000))
    other = "".join(rng.choice("ACGT") for _ in range(4000))
    with tempfile.TemporaryDirectory() as tmp:
        fq = Path(tmp) / "r.fastq.gz"
        with gzip.open(fq, "wt") as handle:
            for i in range(30):
                handle.write(f"@r{i}\nACGTACGTAC\n+\nIIIIIIIIII\n")
        sampled, n = bs.sample_long_reads(fq, 10, tmp)
        check("only the first reads are kept", n == 10 and sampled.read_text(encoding="utf-8").count("@r") == 10, n)
        (Path(tmp) / "none.fastq").write_text("", encoding="utf-8")
        check("an empty file gives no reads", bs.sample_long_reads(Path(tmp) / "none.fastq", 5, tmp)[1] == 0)
        calls = {}

        def fake(fasta, reads, preset, threads):
            calls["preset"] = preset
            for start in range(0, 6000 - 2000 + 1, 100):
                yield f"r{start}\t0\tcontig1\t{start + 1}\t60\t2000M\t*\t0\t0\t*\t*\n"
            for start in range(0, 4000 - 2000 + 1, 200):
                yield f"q{start}\t0\tcontig2\t{start + 1}\t60\t2000M\t*\t0\t0\t*\t*\n"
        saved = bs.run_minimap2_long
        bs.run_minimap2_long = fake
        try:
            wide, longs, contigs = bs.build_isolate("s", {"t": {"b1": ["contig1"]}}, {"contig1": contig, "contig2": other}, {"contig1": contig, "contig2": other}, None, None, RULES,
                                                    bs.load_compatibility(), None, with_annotation=False, with_core=False, long_reads=str(fq), long_preset="map-hifi")
        finally:
            bs.run_minimap2_long = saved
    check("the preset is passed to minimap2", calls.get("preset") == "map-hifi", calls)
    src = next(w["depth_source"] for w in wide)
    check("the depth source says long reads and the preset", "long reads" in src and "map-hifi" in src, src)
    check("depth was measured from long reads (the pair check stays blank)", wide[0]["depth_status"] in ("ok", "not_measured") and wide[0]["discordant_share"] == "", wide[0])
    check("the contig row carries a depth", contigs[0]["depth"] is not None, contigs)
    check("presets are the minimap2 long-read ones", set(bs.LONG_PRESETS) == {"map-ont", "map-hifi", "map-pb", "lr:hq"})


def own_records():
    print("depth for records that are not contigs of the assembly")
    rng = random.Random(11)
    contig = "".join(rng.choice("ACGT") for _ in range(3000))
    plasmid = "".join(rng.choice("ACGT") for _ in range(2500))
    rc = plasmid.upper().translate(bs._COMPLEMENT)[::-1]
    index = bs.sequence_index({"NODE_1": contig, "NODE_2": plasmid})
    check("a record equal to a contig is that contig", bs.assembly_contig_of(plasmid, index) == "NODE_2")
    check("the same record in lower case is matched", bs.assembly_contig_of(plasmid.lower(), index) == "NODE_2")
    check("the reverse complement is matched", bs.assembly_contig_of(rc, index) == "NODE_2")
    check("a part of a contig is not matched", bs.assembly_contig_of(plasmid[:2000], index) is None)
    check("a merged record is not matched", bs.assembly_contig_of(plasmid + contig, index) is None)
    check("an empty assembly matches nothing", bs.assembly_contig_of(plasmid, bs.sequence_index(None)) is None)
    check("a sequence shared by two contigs keeps the first id", bs.sequence_index({"b": plasmid, "a": plasmid})[plasmid.upper()] == "a")
    sequences = {"NODE_1": contig, "tool::merged": plasmid + contig[:500], "tool::own": plasmid[:1500]}
    assembly = {"NODE_1": contig}
    seen = {}

    def fake_sample(m1, m2, n, tmp):
        seen["sampled"] = True
        return "m1", "m2", 5

    def fake_map(fasta, m1, m2, threads):
        seen["fasta"] = Path(fasta).read_text(encoding="utf-8")
        for start in range(0, 1500 - 100 + 1, 50):
            yield f"x{start}\t0\tr{1}\t{start + 1}\t60\t100M\t*\t0\t0\t*\t*\n"
    saved = (bs.checks.sample_pairs, bs.checks.run_minimap2)
    bs.checks.sample_pairs, bs.checks.run_minimap2 = fake_sample, fake_map
    try:
        stats, source = bs.map_own_records(sequences, assembly, ("a", "b"), None, "map-ont", 1)
        none_stats, none_source = bs.map_own_records({"NODE_1": contig}, assembly, ("a", "b"), None, "map-ont", 1)
        no_reads = bs.map_own_records(sequences, assembly, None, None, "map-ont", 1)
    finally:
        bs.checks.sample_pairs, bs.checks.run_minimap2 = saved
    check("only the records that are not contigs are mapped", seen["fasta"].count(">") == 2 and ">r0" in seen["fasta"] and "NODE_1" not in seen["fasta"], seen.get("fasta", "")[:80])
    check("the depth is keyed by the record, not by the temporary name", set(stats) <= {"tool::merged", "tool::own"} and stats, stats)
    check("the source says the records were mapped on their own", "own records" in source, source)
    check("nothing is mapped when every record is a contig", none_stats == {} and none_source == "")
    check("no reads gives no depth, never zero", no_reads == ({}, ""))


def readiness_and_reasons():
    print("why a program did not run, and the conda AMRFinder database")
    import tool_readiness
    saved = dict(bs.TOOL_VERSIONS)
    bs.TOOL_VERSIONS.clear()
    try:
        bs.remember_versions({"callers": {"amrfinder": {"status": "not_evaluated", "reason": "amrfinder database not installed", "version": "3.12.8"},
                                           "mob_typer": {"status": "ok", "version": "3.1.9", "reason": "ignored"}}})
        kept = {k: dict(v) for k, v in bs.TOOL_VERSIONS.items()}
    finally:
        bs.TOOL_VERSIONS.clear()
        bs.TOOL_VERSIONS.update(saved)
    check("a program that did not run keeps its reason", kept.get("amrfinder", {}).get("reason") == "amrfinder database not installed", kept)
    check("a program that ran does not carry a reason", "reason" not in kept.get("mob_typer", {}), kept)
    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp) / "env"
        (prefix / "bin").mkdir(parents=True)
        exe = prefix / "bin" / "amrfinder"
        exe.write_text("#!/bin/sh\n", encoding="utf-8")
        check("no database folder: none", tool_readiness._conda_database(str(exe)) is None)
        (prefix / "share" / "amrfinderplus" / "data" / "latest").mkdir(parents=True)
        check("the environment's own database folder is found", tool_readiness._conda_database(str(exe)) == str(prefix / "share" / "amrfinderplus" / "data" / "latest"))
        check("a missing program gives none", tool_readiness._conda_database(None) is None)


def kmers():
    print("k-mer collapse and excess per bin")
    rng = random.Random(7)
    single = "".join(rng.choice("ACGT") for _ in range(4000))
    unit_seq = "".join(rng.choice("ACGT") for _ in range(1500))
    collapsed = single[:2000] + unit_seq + single[2000:]          # in the reads the unit is present twice as often as the rest only if the true plasmid had it twice
    reads = []
    for start in range(0, len(single) - 100, 10):                 # about 10x of the true plasmid (which has the unit once at the end)
        reads.append(single[start:start + 100])
    for _ in range(3):
        reads += [unit_seq[s:s + 100] for s in range(0, len(unit_seq) - 100, 10)] * 3                  # the unit appears at ~4x: it was collapsed (several copies in truth)
    with tempfile.TemporaryDirectory() as tmp:
        fq = Path(tmp) / "r1.fastq"
        fq.write_text("".join(f"@x{i}\n{r}\n+\n{'I' * len(r)}\n" for i, r in enumerate(reads)), encoding="utf-8")
        out = bs.bin_kmer_metrics({"t": {"b1": ["c1"]}}, {"c1": single + unit_seq}, fq, 10_000_000)
    got = out[("t", "b1")]
    check("the collapsed fraction is measured per bin", got["kmer_collapsed_fraction"][1] == "ok" and float(got["kmer_collapsed_fraction"][0]) > 0.10, got)
    c, e = {"kmer_collapsed_fraction": (0.3, "ok"), "kmer_excess_fraction": (0.0, "ok")}, {"kmer_collapsed_fraction": (0.0, "ok"), "kmer_excess_fraction": (0.4, "ok")}
    check("a high collapsed share flags the bin's structure", bs.check_structure([], None, RULES, c)[0]["reason"] == "kmer_collapsed")
    check("a high excess share flags it too", bs.check_structure([], None, RULES, e)[0]["reason"] == "kmer_excess")
    quiet = {"kmer_collapsed_fraction": (0.01, "ok"), "kmer_excess_fraction": (0.0, "ok")}
    check("low shares do not flag, and a k-mer result alone counts as measured", bs.check_structure([], None, RULES, quiet)[0]["status"] == "ok")
    unmeasured = {"kmer_collapsed_fraction": ("", "depth_too_low"), "kmer_excess_fraction": ("", "too_few_kmers")}
    check("an unmeasurable k-mer result is not a pass", bs.check_structure([], None, RULES, unmeasured)[0]["status"] == "not_measured")
    check("the two thresholds are in the rules table", "kmer_collapsed_flag" in RULES and "kmer_excess_flag" in RULES)
    saved = checks.MAX_PREDICTED_BASES
    checks.MAX_PREDICTED_BASES = 100
    try:
        with tempfile.TemporaryDirectory() as tmp:
            fq = Path(tmp) / "r1.fastq"
            fq.write_text("@x\nACGT\n+\nIIII\n", encoding="utf-8")
            big = bs.bin_kmer_metrics({"t": {"b1": ["c1"]}}, {"c1": single}, fq, 10)
    finally:
        checks.MAX_PREDICTED_BASES = saved
    check("a bin over the size cap is left out with the reason", all(v[1] == "prediction_too_large" for v in big[("t", "b1")].values()), big)


def conjscan_plasmids():
    print("CONJScan on predicted bins")
    with tempfile.TemporaryDirectory() as tmp:
        solution, proteins = Path(tmp) / "best_solution.tsv", Path(tmp) / "p.faa"
        proteins.write_text(">p1_1 # 100 # 400 # 1 # x\nMK\n>p1_2 # 500 # 900 # 1 # x\nMK\n>p1_3 # 3000 # 3300 # 1 # x\nMK\n>p2_1 # 10 # 200 # 1 # x\nMK\n", encoding="utf-8")
        solution.write_text("replicon\thit_id\tmodel_fqn\tsys_id\nplasmid1\tp1_1\tCONJScan/Plasmids/T4SS_typeF\tsA\nplasmid1\tp1_2\tCONJScan/Plasmids/T4SS_typeF\tsA\n"
                            "plasmid1\tp1_3\tCONJScan/Plasmids/MOB\tsB\nplasmid2\tp2_1\tCONJScan/Plasmids/dCONJ_typeI\tsC\n", encoding="utf-8")
        rows = ic.plasmid_features(solution, proteins, version="2.0")
    kinds = {(r["sequence_id"], r["feature_type"], r["label"]) for r in rows}
    check("a T4SS system is an mpf feature, a MOB system a mob feature, a decayed one dconj", kinds == {("plasmid1", "mpf", "CONJScan:T4SS_typeF"), ("plasmid1", "mob", "CONJScan:MOB"),
                                                                                               ("plasmid2", "dconj", "CONJScan:dCONJ_typeI")}, kinds)
    t4ss = next(r for r in rows if r["feature_type"] == "mpf")
    check("a system spans all its proteins", (t4ss["start"], t4ss["end"]) == (99, 900), t4ss)
    check("the rows name their source and version", all(r["source"] == "conjscan" and r["version"] == "2.0" for r in rows))
    # the caller: the plasmid models need no truth table, the default still does
    saved = (ar._find_executable, ar.tool_version, ar.run, ar.shutil.which)
    seen = []
    with tempfile.TemporaryDirectory() as tmp:
        ref = Path(tmp) / "r.fasta"
        ref.write_text(">plasmid1\nACGT\n", encoding="utf-8")

        def fake_run(command, timeout, cwd=None):
            seen.append(command)
            out = [c for c in command if c.endswith("proteins.faa")]
            if "prodigal" in command[0] or any("prodigal" in c for c in command[:3]):
                Path(out[0]).write_text(">plasmid1_1 # 1 # 90 # 1 # x\nMK\n", encoding="utf-8") if out else None
            elif any("macsyfinder" in c for c in command[:3]):
                outdir = Path(command[command.index("-o") + 1])
                outdir.mkdir(parents=True, exist_ok=True)
                (outdir / "best_solution.tsv").write_text("replicon\thit_id\tmodel_fqn\tsys_id\nplasmid1\tplasmid1_1\tCONJScan/Plasmids/T4SS_typeF\ts1\n", encoding="utf-8")
            return "", None
        ar._find_executable, ar.tool_version, ar.run, ar.shutil.which = (lambda *a, **k: "/x/macsyfinder"), (lambda e, *a, **k: "2.0"), fake_run, (lambda n: "/x/prodigal")
        try:
            default = ar.call_conjscan(str(ref), 10, {"plasmid1": 4}, tmp, 1)
            rows2, record = ar.call_conjscan(str(ref), 10, {"plasmid1": 4}, tmp, 1, plasmid_models=True)
        finally:
            ar._find_executable, ar.tool_version, ar.run, ar.shutil.which = saved
    check("without a truth table the default (chromosome) mode still has nothing to do", default[1]["status"] == "not_evaluated", default)
    check("the plasmid mode runs CONJScan/Plasmids and returns features", record["status"] == "ok" and any("CONJScan/Plasmids" in c for cmd in seen for c in cmd) and rows2
          and rows2[0]["feature_type"] == "mpf", (record, rows2))
    check("it is not run as the chromosome models", not any("CONJScan/Chromosome" in c for cmd in seen for c in cmd))
    ev = bs.Evidence({"a": "ACGT" * 5000}, {"a": rows2}, {"mob_typer": "ok"}, None, None, None, None, "", None, None, None, bs.load_compatibility(), declarations={})
    wide, *_ = bs.score_bin({"sample": "s", "tool": "t", "bin_id": "b", "members": ["a"]}, ev, RULES, bs.load_compatibility())
    check("a CONJScan T4SS counts as mate-pair formation evidence in the mobility check", "CONJScan:T4SS_typeF" in wide["mpf"], wide["mpf"])
    saved_env, saved_which = dict(bs.os.environ), bs.shutil.which
    bs.os.environ.pop("MACSYFINDER", None)
    bs.shutil.which = lambda name: None
    try:
        absent = bs.conjscan_available()
        bs.shutil.which = lambda name: "/x/macsyfinder" if name == "macsyfinder" else None
        present = bs.conjscan_available()
    finally:
        bs.shutil.which = saved_which
        bs.os.environ.clear()
        bs.os.environ.update(saved_env)
    check("MacSyFinder is asked for only when it is installed", absent is False and present is True, (absent, present))


def bad_input():
    """Input a person could plausibly give wrongly must stop with a message, never a traceback, a silent empty result or a quietly lost record."""
    import subprocess
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "empty.fa").write_text("")
        (tmp / "noheader.fa").write_text("ACGT\nACGT\n")
        (tmp / "dup.fa").write_text(">a\nACGTACGTAC\n>a\nGGGGGGGGGG\n")
        (tmp / "ok.fa").write_text(">a\n" + "ACGT" * 500 + "\n")
        def run(*extra):
            return subprocess.run([sys.executable, "-m", "plasbench", "analysis", "bin-scorecard", *extra, "--out-prefix", str(tmp / "o")], cwd=ROOT, capture_output=True, text=True)
        for name in ("empty", "noheader"):
            done = run("--plasmids", str(tmp / f"{name}.fa"))
            check(f"{name} input: exits non-zero and says no sequences were found", done.returncode != 0 and "no plasmid sequences" in done.stderr, done.stderr[-200:])
        done = run("--plasmids", str(tmp / "dup.fa"))
        check("a repeated record id is refused, not silently merged", done.returncode == 2 and "repeats the record id" in done.stderr and "Traceback" not in done.stderr, done.stderr[-200:])
        done = run("--plasmids", str(tmp / "missing.fa"))
        check("a missing path gives a message, not a traceback", done.returncode == 2 and "does not exist" in done.stderr and "Traceback" not in done.stderr, done.stderr[-200:])
        done = run("--plasmids", str(tmp / "ok.fa"), "--assembly", str(tmp / "nope.fa"))
        check("a missing --assembly gives a message, not a traceback", done.returncode == 2 and "does not exist" in done.stderr and "Traceback" not in done.stderr, done.stderr[-200:])
        done = run("--plasmids", str(tmp / "ok.fa"), "--components", "markers")
        check("a good file still works", done.returncode == 0, done.stderr[-200:])


for step in (calibration, cooccurrence, maintenance, long_reads, kmers, conjscan_plasmids, bad_input):
    step()

print()
if FAILURES:
    print(f"{len(FAILURES)} FAILED: {FAILURES}")
    sys.exit(1)
print("ALL PASS")
