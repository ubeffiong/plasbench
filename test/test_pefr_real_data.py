#!/usr/bin/env python3
"""PEFR on real data (docs/PEFR.md, "Real data"): the training-data fetcher (offline, with the network replaced), leave-genus-out validation of the encoder, and the long-read bridge check
against a closed assembly. Hand-built inputs whose right answer is known; no network, no minimap2 needed (the mapping calls are replaced).
"""
import csv
import io
import json
import os
import random
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import pefr_encoder as enc  # noqa: E402
import pefr_orthogonal_check as chk  # noqa: E402
import pefr_training_data as td  # noqa: E402

FAILURES = []
TMP = tempfile.mkdtemp(prefix="pefr_real_")


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:400]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def dna(rng, n, gc):
    return "".join(rng.choices("ACGT", weights=[(1 - gc) / 2, gc / 2, gc / 2, (1 - gc) / 2], k=n))


def fasta_text(records):
    return "".join(f">{h}\n{s}\n" for h, s in records)


def fetcher_tests():
    print("the training-data fetcher: labels from headers, never a benchmark isolate")
    check("a header that names a plasmid is a plasmid", td.classify("NZ_CP1.1 Escherichia coli strain X plasmid pX1, complete sequence") == "plasmid")
    check("a chromosome header is a chromosome", td.classify("NZ_CP2.1 Escherichia coli strain X chromosome, complete genome") == "chromosome")
    check("a header naming both is a plasmid (the plasmid word wins)", td.classify("chromosome-derived plasmid pZ") == "plasmid")
    check("a header naming neither is skipped, not guessed", td.classify("NZ_CP3.1 Escherichia coli strain X contig 4") is None)
    check("records are read with their headers and upper-cased", td.read_records(">a one\nacg\nt\n>b\nGG\n") == [("a one", "ACGT"), ("b", "GG")])
    check("an empty FASTA reads as no records", td.read_records("") == [])
    cohorts = Path(TMP) / "cohorts"
    cohorts.mkdir()
    (cohorts / "x.tsv").write_text("sample\tassembly\tbiosample\ns1\tGCF_000111111.2\tSAMN111\ns2\tGCA_000222222.1\t\n", encoding="utf-8")
    (cohorts / "deep").mkdir()
    (cohorts / "deep" / "y.json").write_text('{"a": "GCF_000333333.1"}', encoding="utf-8")
    (cohorts / "binary.bin").write_bytes(b"GCF_000999999.1")
    banned = td.excluded_identifiers(cohorts)
    check("every assembly and BioSample under the cohorts is excluded, without version", {"GCF_000111111", "GCA_000222222", "SAMN111", "GCF_000333333"} <= banned, banned)
    check("a file type the reader does not parse is not read", "GCF_000999999" not in banned)

    rng = random.Random(5)
    chrom = dna(rng, 600000, 0.5)
    plas = dna(rng, 20000, 0.4)
    real_get = td.get

    def fake_get(url, retries=3, pause=2.0):
        if "dataset_report" in url:
            genus = url.split("/taxon/")[1].split("/")[0]
            reports = [{"accession": "GCF_000111111.1", "paired_accession": "GCA_000111111.1", "organism": {"organism_name": genus + " a"}, "assembly_info": {"biosample": {"accession": genus + "SAMN1"}}},
                       {"accession": "GCF_000555555.1", "paired_accession": "GCA_000555555.1", "organism": {"organism_name": genus + " b"}, "assembly_info": {"biosample": {"accession": "SAMN111"}}},
                       {"accession": "GCF_000666666.1", "paired_accession": "GCA_000666666.1", "organism": {"organism_name": genus + " c"}, "assembly_info": {"biosample": {"accession": genus + "SAMN6"}}},
                       {"accession": "GCF_000777777.1", "paired_accession": "GCA_000777777.1", "organism": {"organism_name": genus + " d"}, "assembly_info": {"biosample": {"accession": genus + "SAMN7"}}},
                       {"accession": "GCF_000888888.1", "paired_accession": "GCA_000888888.1", "organism": {"organism_name": genus + " e"}, "assembly_info": {"biosample": {"accession": genus + "SAMN6"}}}]
            return json.dumps({"reports": reports}).encode()
        accession = url.split("/accession/")[1].split("/")[0]
        records = [(f"{accession} x chromosome, complete genome", chrom)]
        if accession != "GCF_000777777.1":                                        # this one has no plasmid
            records.append((f"{accession} x plasmid pA, complete sequence", plas))
            records.append((f"{accession} x plasmid pTiny, complete sequence", "ACGT" * 100))   # too short to be a usable plasmid sample
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("ncbi_dataset/data/x/genomic.fna", fasta_text(records))
        return buffer.getvalue()
    td.get = fake_get
    try:
        out = Path(TMP) / "train"
        code = td.main(["--out-dir", str(out), "--cohorts", str(cohorts), "--genera", "Alpha,Beta", "--per-genus", "3", "--look", "5"])
    finally:
        td.get = real_get
    labels = list(csv.DictReader(open(out / "labels.tsv", encoding="utf-8"), delimiter="\t"))
    isolates = {r["isolate"] for r in labels}
    check("the fetch runs and writes its tables", code == 0 and labels, code)
    check("a cohort assembly is never used (by accession)", not any("000111111" in i for i in isolates), isolates)
    check("a cohort BioSample is never used (the same biosample under another accession)", not any("000555555" in i for i in isolates), isolates)
    check("a second assembly of a BioSample already taken is skipped", not any("000888888" in i for i in isolates), isolates)
    check("an assembly with no plasmid is skipped", not any("000777777" in i for i in isolates), isolates)
    check("each kept isolate has both classes and carries its genus as the group", all({r["class"] for r in labels if r["isolate"] == i} == {"plasmid", "chromosome"} for i in isolates)
          and {r["group"] for r in labels} == {"alpha", "beta"}, labels[:2])
    manifest = list(csv.DictReader(open(out / "manifest.tsv", encoding="utf-8"), delimiter="\t"))
    plasmid_row = next(r for r in manifest if r["class"] == "plasmid")
    check("a plasmid shorter than the minimum is left out of the plasmid file", plasmid_row["records"] == "1" and int(plasmid_row["bp"]) == len(plas), plasmid_row)
    import hashlib
    check("the manifest's SHA-256 is the file's", all(hashlib.sha256(Path(r["fasta"]).read_bytes()).hexdigest() == r["sha256"] for r in manifest))
    check("--per-genus 0 is refused", td.main(["--out-dir", str(Path(TMP) / "x"), "--per-genus", "0"]) == 2)

    def failing_get(url, retries=3, pause=2.0):
        raise RuntimeError("no network")
    td.get = failing_get
    try:
        code = td.main(["--out-dir", str(Path(TMP) / "down"), "--cohorts", str(cohorts), "--genera", "Alpha"])
    finally:
        td.get = real_get
    check("with the network down it fails loudly (exit 1) and writes empty tables, not a partial model input", code == 1 and not list(csv.DictReader(open(Path(TMP) / "down" / "labels.tsv", encoding="utf-8"), delimiter="\t")))


def encoder_tests():
    print("the encoder is validated by leaving whole genera out")
    rng = random.Random(9)
    rows = []
    for g, genus in enumerate(("alpha", "beta", "gamma", "delta")):
        for i in range(3):
            isolate = f"{genus}_{i}"
            for cls, gc, n in (("plasmid", 0.38 + 0.01 * g, 30000), ("chromosome", 0.52 + 0.01 * g, 60000)):
                path = Path(TMP) / f"{isolate}.{cls}.fasta"
                path.write_text(fasta_text([(f"{isolate}_{cls}", dna(rng, n, gc))]), encoding="utf-8")
                rows.append({"isolate": isolate, "class": cls, "fasta": str(path), "group": genus})
    model, cv = enc.train(rows)
    metrics = {(r["scope"], r["metric"]): r for r in cv}
    check("with a group column a leave-genus-out AUROC is reported", ("heldout_group", "group_auroc") in metrics and metrics[("heldout_group", "group_auroc")]["value"] != "", cv)
    check("a clean composition difference validates under both checks", model is not None and model["validated"] is True and model["groups"] == ["alpha", "beta", "delta", "gamma"], model and model.get("heldout_group_auroc"))
    check("the model records the genera it was trained on", model.get("min_groups") == enc.MIN_GROUPS and model.get("heldout_group_auroc") is not None)
    no_group = [{k: v for k, v in r.items() if k != "group"} for r in rows]
    model2, cv2 = enc.train(no_group)
    note = next(r["note"] for r in cv2 if r["scope"] == "heldout_group" and r["metric"] == "group_auroc")
    check("without a group column the genus check is not run, and says so", "not run" in note and model2["groups"] == [])
    partial = [dict(r, group="") if r["isolate"] == "alpha_0" else r for r in rows]
    model3, _ = enc.train(partial)
    check("an isolate with no group means the genus check is not run (it cannot be applied to part of the set)", model3["groups"] == [])
    two = [dict(r, group="alpha" if r["group"] in ("alpha", "beta") else "gamma") for r in rows]
    model4, cv4 = enc.train(two)
    note4 = next(r["note"] for r in cv4 if r["scope"] == "heldout_group" and r["metric"] == "group_auroc")
    check("fewer than three genera: the genus check is not run", "not run" in note4 and model4["groups"] == [])
    # a composition that differs only by genus, not by class: held-out genera must expose it
    flip = []
    for g, genus in enumerate(("alpha", "beta", "gamma", "delta")):
        for i in range(3):
            isolate = f"{genus}_{i}"
            for cls in ("plasmid", "chromosome"):
                gc = 0.35 + 0.1 * g                                    # same GC for both classes of an isolate: the genus is the only signal
                path = Path(TMP) / f"f_{isolate}.{cls}.fasta"
                path.write_text(fasta_text([(f"{isolate}_{cls}", dna(rng, 30000 if cls == "plasmid" else 60000, gc))]), encoding="utf-8")
                flip.append({"isolate": isolate, "class": cls, "fasta": str(path), "group": genus})
    model5, cv5 = enc.train(flip)
    check("a signal that is only the genus does not validate when genera are held out", model5 is not None and model5["validated"] is False, model5 and (model5["heldout_auroc"], model5["heldout_group_auroc"]))


def orthogonal_tests():
    print("the long-read bridge check against a closed assembly")
    F = frozenset
    placed = {"c1": F({"chr"}), "c2": F({"chr"}), "p1": F({"pl"}), "p2": F({"pl"}), "rep": "mosaic", "lost": "unplaced", "is": F({"chr", "pl"})}
    check("a bridge inside one replicon is the same molecule", chk.judge(("c1+", "c2+", "c1-"), placed) == "same_molecule")
    check("a bridge across replicons crosses", chk.judge(("c1+", "p1+", "p2+"), placed) == "crosses")
    check("a mosaic contig is not judged", chk.judge(("c1+", "rep+", "p1+"), placed) == "not_judged")
    check("a read through a repeat found on both replicons joins flanks on the same one", chk.judge(("p1+", "is+", "p2+"), placed) == "same_molecule" and chk.judge(("c1+", "is+", "c2+"), placed) == "same_molecule")
    check("a repeat does not hide a join between the replicons it sits on", chk.judge(("c1+", "is+", "p1+"), placed) == "crosses")
    check("an unplaced contig is not judged", chk.judge(("lost+", "c1+", "c2+"), placed) == "not_judged")
    check("a contig the placement does not know is not judged", chk.judge(("zzz+", "c1+", "c2+"), placed) == "not_judged")

    def paf(read, hits):
        return [f"{read}\t10000\t{qs}\t{qe}\t{st}\t{t}\t{tl}\t{ts}\t{te}\t{qe - qs}\t{qe - qs}\t60\ttp:A:P" for qs, qe, st, t, tl, ts, te in hits]
    lines = []
    for n in range(3):                                           # three reads: chr contig c1, plasmid contig p1 (full), chr contig c2: a read that crosses molecules
        lines += paf(f"x{n}", [(0, 2000, "+", "c1", 5000, 3000, 5000), (2000, 4000, "+", "p1", 2000, 0, 2000), (4000, 6000, "+", "c2", 5000, 0, 2000)])
    for n in range(2):                                           # two reads: p2 (flank), p1 (full), p2 (flank): the same molecule
        lines += paf(f"y{n}", [(0, 1500, "+", "p2", 4000, 2500, 4000), (1500, 3500, "+", "p1", 2000, 0, 2000), (3500, 5000, "-", "p2", 4000, 0, 1500)])
    lines += paf("z0", [(0, 1500, "+", "p2", 4000, 2500, 4000), (1500, 3500, "+", "p1", 2000, 0, 2000), (3500, 5000, "+", "rep", 3000, 0, 1500)])
    rows, judged, _ = chk.check("unused", "unused", "unused", paf_lines=lines, placed=placed)
    values = {(r["scope"], r["metric"]): r for r in rows}
    check("the crossing bridge is found and judged as crossing", any(v == "crosses" for _, v in judged.values()), judged)
    check("the same-molecule bridge is counted with its two reads", any(v == "same_molecule" and n == 2 for n, v in judged.values()), judged)
    check("a bridge ending on a repeat contig is not judged", any(v == "not_judged" for _, v in judged.values()), judged)
    check("the share on one molecule counts only judged bridges", values[("bridges", "share_same_molecule")]["value"] == "0.5000" and values[("bridges", "share_same_molecule")]["n"] == 2, values[("bridges", "share_same_molecule")])
    by_replicon = {r["scope"]: r for r in rows if r["metric"] == "contigs_in_a_bridge"}
    check("each replicon gets a row of how many of its contigs sit in a same-molecule bridge", set(by_replicon) == {"replicon:chr", "replicon:pl"} and by_replicon["replicon:pl"]["value"] == "2", by_replicon)
    check("the chromosome contigs of the example are not in a same-molecule bridge", by_replicon["replicon:chr"]["value"] == "0", by_replicon)
    check("the table has the contract's columns", set(rows[0]) == set(chk.FIELDS))
    none, empty, _ = chk.check("unused", "unused", "unused", paf_lines=[], placed=placed)
    check("with no bridges the share is blank, not 0 or 1", {(r["scope"], r["metric"]): r for r in none}[("bridges", "share_same_molecule")]["value"] == "")
    check("the command refuses a missing file with exit 2", chk.main(["--contigs", "/nonexistent.fa", "--long-reads", "/n.fq", "--truth", "/n.fa", "--out-prefix", str(Path(TMP) / "o")]) == 2)


def main():
    fetcher_tests()
    encoder_tests()
    orthogonal_tests()
    if FAILURES:
        print(f"\nPEFR REAL DATA TESTS FAILED: {FAILURES}")
        return 1
    print("\nALL PEFR REAL DATA TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
