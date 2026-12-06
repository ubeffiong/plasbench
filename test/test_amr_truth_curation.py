#!/usr/bin/env python3
"""AMR truth curation and the store (python/amr_truth_curation.py, python/amr_truth_store.py): drafting from several sources, every refusal of
promotion, and automatic pickup. Everything is synthetic and in a temporary folder; the names are invented. No network."""
import csv
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import amr_truth_curation as cur  # noqa: E402
import amr_truth_store as store_mod  # noqa: E402
import annotate_reference as ann  # noqa: E402
import report_scoring_spec as spec  # noqa: E402
import write_manifest  # noqa: E402
from plasbench_common import read_tsv_rows, sha256  # noqa: E402

FAILURES = []
ACC = "GCF_000000000.1"          # not a real assembly
ALICE, BEN = "Ngozi Adeyemi", "Marek Zielinski"      # invented
VERSIONS = ["amrfinderplus=2099-01-01.1", "abricate_ncbi=2099-Jan-01", "pgap=6.99"]


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'}: {label}" + (f"  [{str(detail)[:400]}]" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


def refused(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except (ValueError, OSError) as exc:
        return str(exc)
    return ""


def table(path, fields, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def feature(start, end, label, source, seq="p1", kind="amr"):
    return {"sequence_id": seq, "start": start, "end": end, "feature_type": kind, "label": label, "source": source, "version": "tool 1.0"}


def make_sample(folder):
    """A 1000 bp plasmid and a 2000 bp chromosome with calls that exercise every agreement level."""
    folder.mkdir(parents=True)
    (folder / "reference.fna").write_bytes(b">p1\n" + b"ACGT" * 250 + b"\n>chr\n" + b"ACGT" * 500 + b"\n")
    (folder / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\np1\tPLASMID\t1000\nchr\tCHROMOSOME\t2000\n")
    amr_calls = [feature(10, 100, "blaCTX-M-15", "amrfinderplus"), feature(10, 100, "blaCTX-M-15", "abricate:ncbi"),      # identical: agree
                 feature(200, 300, "sul1", "amrfinderplus"), feature(205, 300, "sul2", "abricate:ncbi"),                 # names differ: disagree
                 feature(400, 500, "tet(A)", "amrfinderplus"),                                                            # one source
                 feature(600, 700, "blaTEM", "amrfinderplus"), feature(600, 700, "blaTEM-1", "abricate:ncbi"),           # family
                 feature(10, 100, "blaOXA-1", "amrfinderplus", seq="chr")]                                               # not a plasmid
    # truth_features.tsv holds one row of the identical pair, as annotate_reference.py writes it
    table(folder / "truth_features.tsv", ann.FIELDS, [r for r in amr_calls if not (r["start"] == 10 and r["source"] == "amrfinderplus" and r["sequence_id"] == "p1")])
    (folder / "annotation_provenance.json").write_text(json.dumps(
        {"amr_calls": amr_calls, "callers": {"amrfinder": {"status": "ok", "version": "4.0"}, "abricate_amr": {"status": "ok", "version": "1.0"}}}))
    (folder / "genomic.gff").write_text(
        "##gff-version 3\n"
        "p1\tRefSeq\tgene\t11\t100\t.\t+\t.\tID=g1;gene=blaCTX-M-15\n"
        "p1\tProtein Homology\tCDS\t11\t100\t.\t+\t0\tID=c1;gene=blaCTX-M-15\n"
        "p1\tProtein Homology\tCDS\t401\t500\t.\t+\t0\tID=c2;product=hypothetical protein\n"
        "p1\tProtein Homology\tCDS\t801\t900\t.\t+\t0\tID=c3;gene=mcr-1\n"
        "p1\tProtein Homology\tCDS\t901\t990\t.\t+\t0\tID=c4;gene=repA\n"
        "##FASTA\n>p1\nACGT\n")
    return folder


def draft_of(sample, out, **kwargs):
    kwargs.setdefault("gff", str(sample / "genomic.gff"))
    return cur.draft(str(sample / "truth_features.tsv"), str(sample / "truth.tsv"), str(sample / "reference.fna"), ACC, str(out), **kwargs)


def fill(review, out, reject=("tet(A)",), edit=None):
    """A curator's table: accept every locus with its first call unless the first call is listed in `reject`."""
    rows = read_tsv_rows(str(review), comments=False)
    for row in rows:
        locus = {s + "_call": row[s + "_call"] for s in cur.SOURCES}
        gene, start, end = next(c for s in cur.SOURCES for c in cur.named_calls(locus, s))
        if gene in reject:
            row["decision"] = "reject"
        else:
            row.update(decision="accept", final_gene_name=gene, final_start=start, final_end=end)
    if edit:
        edit(rows)
    table(out, cur.REVIEW_FIELDS, rows)
    return str(out)


def promote(sample, review_table, store, tier="curated", curators=(ALICE,), reviews=(), versions=VERSIONS, date="2026-01-02", confirmed=True, **kwargs):
    return cur.promote(str(review_table) + ".record.json", list(reviews), str(sample / "truth.tsv"), str(kwargs.pop("reference", sample / "reference.fna")),
                       tier, list(curators), list(versions), date, confirmed, str(store), today=datetime.date(2026, 6, 1), **kwargs)


def drafting(tmp, sample):
    print("drafting")
    review = tmp / "review.tsv"
    loci, warnings = draft_of(sample, review)
    by_start = {int(x["start"]): x for x in loci}
    check("one locus per place, plasmid only", sorted(by_start) == [10, 200, 400, 600, 800], sorted(by_start))
    check("identical calls of two sources are both seen and agree", by_start[10]["agreement"] == "agree" and by_start[10]["name_match"] == "exact"
          and all(by_start[10][s + "_call"] for s in cur.SOURCES), by_start[10])
    check("different gene names at overlapping coordinates disagree", by_start[200]["agreement"] == "disagree")
    check("one source, beside an unnamed GFF CDS, is single source", by_start[400]["agreement"] == "single_source" and "(unnamed)" in by_start[400]["pgap_call"], by_start[400])
    check("family and allele agree, and say so", by_start[600]["agreement"] == "agree" and by_start[600]["name_match"] == "family")
    check("a GFF resistance gene alone is a single-source locus; repA makes none", by_start[800]["agreement"] == "single_source" and 900 not in by_start)
    check("chromosome calls are reported as left out", any("not on a plasmid" in w for w in warnings), warnings)
    rows = read_tsv_rows(str(review), comments=False)
    check("the decision columns are empty and nothing says curated", all(not r[c] for r in rows for c in cur.DECISIONS) and "curated" not in review.read_text())
    record = json.loads((tmp / "review.tsv.record.json").read_text())
    check("the record ties the draft to the reference and warns about agreement", record["reference_sha256"] == sha256(str(sample / "reference.fna")) and "not curation" in record["note"])
    check("a filled table is not overwritten", "already exists" in refused(draft_of, sample, review))
    check("a draft is never named truth_amr.tsv", "never" in refused(draft_of, sample, tmp / "truth_amr.tsv"))
    check("a bad accession is refused", "accession" in refused(cur.draft, str(sample / "truth_features.tsv"), str(sample / "truth.tsv"), str(sample / "reference.fna"), "x/../y", str(tmp / "a.tsv")))
    _, warnings = draft_of(sample, tmp / "noprov.tsv", provenance=str(tmp / "absent.json"), gff=None)
    check("without the per-source calls the draft warns that agreement is understated", any("understated" in w for w in warnings))
    (tmp / "other.gff").write_text("NZ_X\tR\tCDS\t1\t9\t.\t+\t0\tgene=sul1\n")
    check("a GFF of other sequence names is refused", "no sequence id" in refused(draft_of, sample, tmp / "b.tsv", gff=str(tmp / "other.gff")))
    (tmp / "bad.gff").write_text("not a gff\n")
    check("a file that is no GFF is refused", "GFF3" in refused(draft_of, sample, tmp / "b.tsv", gff=str(tmp / "bad.gff")))
    (tmp / "short.fna").write_text(">p1\nACGT\n")
    check("truth.tsv of another genome is refused", "disagree" in refused(cur.draft, str(sample / "truth_features.tsv"), str(sample / "truth.tsv"), str(tmp / "short.fna"), ACC, str(tmp / "c.tsv")))
    check("an apostrophe is part of a gene name", cur.vat.GENE.match("aac(6')-Ib-cr") and not cur.vat.GENE.match("two words"))
    check("compatibility: allele numbers must match", cur.compatible("blaCTX-M-15", "blaCTX-M-27") == "" and cur.compatible("Sul1", "sul1") == "exact" and cur.compatible("sul", "sulfate") == "")
    check("less than half overlap is two loci", not cur._overlap({"sequence_id": "p", "start": 0, "end": 100}, {"sequence_id": "p", "start": 60, "end": 160}))
    return review


def refusals(tmp, sample, review):
    print("promotion refusals")
    store = tmp / "store_refusals"
    a, b = fill(review, tmp / "a.tsv"), fill(review, tmp / "b.tsv")

    def no(label, expected, **kwargs):
        kwargs.setdefault("reviews", [a])
        message = refused(promote, sample, review, store, **kwargs)
        check(label, expected in message and not store.exists(), message or "accepted")

    no("no confirmation", "confirm-reviewed", confirmed=False)
    for name in ("", "test", "Test Curator", "John Doe", "<name>", "NAME", "x", "reviewer 1", "Claude", "your name"):
        no(f"placeholder curator {name!r}", "curator", curators=[name])
    no("no curator at all", "exactly 1", curators=[])
    no("two names for the single tier", "exactly 1", curators=[ALICE, BEN])
    no("one curator for double", "exactly 2", tier="curated_double", reviews=[a, b])
    for second in (ALICE, "ngozi  ADEYEMI", "Adeyemi, Ngozi"):
        no(f"the same person twice ({second!r})", "two different people", tier="curated_double", curators=[ALICE, second], reviews=[a, b])
    no("one table for double", "2 --review", tier="curated_double", curators=[ALICE, BEN])
    no("the same file twice for double", "two review tables", tier="curated_double", curators=[ALICE, BEN], reviews=[a, a])
    no("no review table for curated", "1 --review", reviews=[])
    no("a draft that names a curator", "exactly 0", tier="draft", reviews=[])
    no("no date", "--date", date="")
    no("an unreadable date", "--date", date="2 January")
    no("a future date", "future", date="2027-01-01")
    no("no database versions", "--database-version", versions=[])
    no("a source without its version", "pgap", versions=VERSIONS[:2])
    no("a placeholder version", "real version", versions=["amrfinderplus=unreported"] + VERSIONS[1:])

    def altered(label, expected, edit):
        no(label, expected, reviews=[fill(review, tmp / "edited.tsv", edit=edit)])

    altered("an undecided row", "undecided", lambda rows: rows[0].update(decision=""))
    altered("a removed row", "removed", lambda rows: rows.pop(0))
    altered("an altered automated column", "automated column", lambda rows: rows[0].update(agreement="agree", start="11"))
    altered("a repeated row", "repeated", lambda rows: rows.append(dict(rows[0])))
    altered("accepted without a name", "final_gene_name", lambda rows: rows[0].update(final_gene_name=""))
    altered("accepted without coordinates", "final_start", lambda rows: rows[0].update(final_end=""))
    altered("everything rejected", "empty truth", lambda rows: [r.update(decision="reject") for r in rows])
    message = refused(promote, sample, review, store, reviews=[fill(review, tmp / "edited.tsv", edit=lambda rows: rows[0].update(final_end="5000"))])
    check("coordinates outside the plasmid are refused and leave no file", "outside the plasmid" in message and not os.listdir(store), message)
    shutil.rmtree(store)
    (tmp / "changed.fna").write_bytes((sample / "reference.fna").read_bytes().replace(b"ACGT", b"AGGT", 1))
    no("a reference other than the drafted one", "SHA-256 differs", reference=tmp / "changed.fna")
    different = fill(review, tmp / "differs.tsv", reject=("tet(A)", "sul1"))
    no("curators who differ", "differ on 1", tier="curated_double", curators=[ALICE, BEN], reviews=[a, different])
    check("compare reports the disagreement with exit 1", cur.main(["compare", "--record", str(review) + ".record.json", "--review", a, "--review", different]) == 1)
    check("compare exits 0 when they agree", cur.main(["compare", "--record", str(review) + ".record.json", "--review", a, "--review", b]) == 0)
    return a, b


def tiers(tmp, sample, review, a, b):
    print("tiers")
    store = tmp / "store"
    info = promote(sample, review, store, reviews=[a])
    rows = read_tsv_rows(str(store / (ACC + ".truth_amr.tsv")), comments=False)
    check("curated: accepted rows only, tier and versions recorded",
          info["tier"] == "curated" and info["curators"] == [ALICE] and [r["gene_name"] for r in rows] == ["blaCTX-M-15", "sul1", "blaTEM", "mcr-1"]
          and {r["evidence_tier"] for r in rows} == {"curated"} and "amrfinderplus=2099-01-01.1" in rows[0]["database_version"], rows)
    check("provenance ties accession, reference and truth file", info["accession"] == ACC and info["reference_sha256"] == sha256(str(sample / "reference.fna"))
          and info["truth_sha256"] == sha256(str(store / (ACC + ".truth_amr.tsv"))) and info["date"] == "2026-01-02")
    check("an existing entry is not replaced without --force", "already has an entry" in refused(promote, sample, review, store, reviews=[a]))
    added = fill(review, tmp / "added.tsv", edit=lambda rows: rows.append(dict({k: "" for k in cur.REVIEW_FIELDS}, locus_id="added-1", sequence_id="p1",
                                                                          decision="accept", final_gene_name="qnrS1", final_start="950", final_end="990")))
    added2 = tmp / "added2.tsv"
    shutil.copyfile(added, added2)
    info = promote(sample, review, store, tier="curated_double", curators=[ALICE, BEN], reviews=[added, str(added2)], force=True)
    rows = read_tsv_rows(str(store / (ACC + ".truth_amr.tsv")), comments=False)
    check("curated_double with a row the curators added", info["tier"] == "curated_double" and info["curators"] == [ALICE, BEN] and len(info["review_sha256"]) == 2
          and rows[-1]["gene_name"] == "qnrS1" and rows[-1]["database"] == "added_by_curator", rows)
    check("the store passes its check", store_mod.main(["check", "--store", str(store)]) == 0)
    drafts = tmp / "store_draft"
    info = promote(sample, review, drafts, tier="draft", curators=[], reviews=[])
    rows = read_tsv_rows(str(drafts / (ACC + ".truth_amr.tsv")), comments=False)
    check("a draft entry is marked auto_derived", info["tier"] == "draft" and {r["evidence_tier"] for r in rows} == {"auto_derived"} and len(rows) == 5)
    return store, drafts


def pickups(tmp, sample, store, drafts):
    print("pickup")
    count = [0]

    def run_dir():
        count[0] += 1
        folder = tmp / f"run{count[0]}"
        folder.mkdir()
        for name in ("reference.fna", "truth.tsv"):
            shutil.copyfile(sample / name, folder / name)
        return folder

    entry = (store / (ACC + ".truth_amr.tsv")).read_bytes()
    d = run_dir()
    record = store_mod.pickup(str(d), ACC, str(store))
    check("a matching curated entry is installed and says tier and curators",
          record["status"] == "installed" and record["tier"] == "curated_double" and record["curators"] == [ALICE, BEN] and (d / "truth_amr.tsv").read_bytes() == entry, record)
    check("running again keeps it", store_mod.pickup(str(d), ACC, str(store))["status"] == "installed")
    off = store_mod.pickup(str(d), ACC, str(store), enabled=False)
    check("switching pickup off withdraws the installed copy", off["status"] == "disabled" and not (d / "truth_amr.tsv").exists())

    d = run_dir()
    (d / "truth_amr.tsv").write_text("mine\n")
    for enabled in (True, False, True):
        record = store_mod.pickup(str(d), ACC, str(store), enabled=enabled)
    check("your own truth_amr.tsv is never overwritten or removed", record["status"] == "user_file" and record["store_status"] == "ready" and (d / "truth_amr.tsv").read_text() == "mine\n")

    d = run_dir()
    store_mod.pickup(str(d), ACC, str(store))
    with open(d / "truth_amr.tsv", "ab") as handle:
        handle.write(b"edited\n")
    record = store_mod.pickup(str(d), ACC, str(store))
    check("an edited copy becomes yours and is kept", record["status"] == "user_file" and "edited" in record["note"] and (d / "truth_amr.tsv").read_bytes().endswith(b"edited\n"), record)

    d = run_dir()
    store_mod.pickup(str(d), ACC, str(store))
    (d / "reference.fna").write_bytes((d / "reference.fna").read_bytes() + b"\n")
    record = store_mod.pickup(str(d), ACC, str(store))
    check("a changed reference is a mismatch and the installed copy is withdrawn", record["status"] == "mismatch" and not (d / "truth_amr.tsv").exists(), record)
    d = run_dir()
    store_mod.pickup(str(d), ACC, str(store))
    (d / "truth_amr.tsv").write_bytes(b"altered by a stage\n")
    (d / "reference.fna").write_bytes(b">p1\nA\n")
    record = store_mod.pickup(str(d), ACC, str(store))
    check("an altered copy of a changed reference is set aside, not used and not deleted", not (d / "truth_amr.tsv").exists() and (d / "truth_amr.tsv.set-aside").exists(), record)

    for label, accession in (("another accession for the same bytes", "GCF_999999999.1"), ("no accession", "NA")):
        d = run_dir()
        record = store_mod.pickup(str(d), accession, str(store))
        check(f"{label} is not matched", record["status"] == "mismatch" and not (d / "truth_amr.tsv").exists(), record)
    d = run_dir()
    check("a drafted entry is never used", store_mod.pickup(str(d), ACC, str(drafts))["status"] == "draft_ignored" and not (d / "truth_amr.tsv").exists())
    check("an empty or absent store says no entry", store_mod.pickup(str(d), ACC, str(tmp / "absent"))["status"] == "no_entry")
    (d / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\np1\tCHROMOSOME\t1000\n")
    check("an entry that does not fit this truth.tsv is not installed", store_mod.pickup(str(d), ACC, str(store))["status"] == "invalid_for_run" and not (d / "truth_amr.tsv").exists())

    def damaged(label, damage):
        broken = tmp / "broken"
        shutil.rmtree(broken, ignore_errors=True)
        shutil.copytree(store, broken)
        d = run_dir()
        store_mod.pickup(str(d), ACC, str(broken))
        damage(broken / (ACC + ".truth_amr.tsv"), broken / (ACC + ".provenance.json"))
        record = store_mod.pickup(str(d), ACC, str(broken))
        check(f"damaged ({label}): reported, not used, earlier copy withdrawn",
              record["status"] == "damaged" and record["detail"] and not (d / "truth_amr.tsv").exists() and store_mod.main(["check", "--store", str(broken)]) == 1, record)

    def rewrite(**changes):
        def damage(_truth, provenance):
            data = json.loads(provenance.read_text())
            data.update(changes)
            provenance.write_text(json.dumps(data))
        return damage

    damaged("truth file edited", lambda truth, _p: truth.write_bytes(truth.read_bytes() + b"x\n"))
    damaged("truth file missing", lambda truth, _p: truth.unlink())
    damaged("record missing", lambda _t, provenance: provenance.unlink())
    damaged("record not JSON", lambda _t, provenance: provenance.write_text("{"))
    damaged("the same person twice", rewrite(curators=[ALICE, ALICE]))
    damaged("placeholder curator", rewrite(tier="curated", curators=["test"]))
    damaged("unknown tier", rewrite(tier="gold"))
    damaged("no database versions", rewrite(database_versions={}))


def wiring(tmp, sample, store):
    print("wiring")
    d = tmp / "data" / "s1"
    shutil.copytree(sample, d)
    store_mod.pickup(str(d), ACC, str(store))
    manifest = {"amr_truth": write_manifest.amr_truth_records(str(tmp / "data"), [{"sample_id": "s1"}, {"sample_id": "absent"}])}
    check("the manifest records the tier and curators per isolate", manifest["amr_truth"]["s1"]["tier"] == "curated_double" and list(manifest["amr_truth"]) == ["s1"], manifest)
    html = spec.amr_section([], None, manifest)
    check("the report names tier and curators", all(w in html for w in ("curated_double", ALICE, BEN, "s1")), html)
    check("the report says nothing when the store had no entry", "Where the AMR truth" not in spec.amr_section([], None, {"amr_truth": {"s1": {"status": "no_entry"}}}))

    bash = shutil.which("bash")
    usable = bash and subprocess.run([bash, "-c", "command -v python3 && python3 -c 'import sys'"], capture_output=True).returncode == 0
    if usable:
        script = tmp / "run_pickup.sh"
        with open(script, "w", newline="\n", encoding="utf-8") as handle:       # Path.write_text(newline=) needs Python 3.10
            handle.write(f'set -euo pipefail\nwarn() {{ echo "WARN $*" >&2; }}\nsource "{(ROOT / "scripts" / "lib.sh").as_posix()}"\namr_truth_pickup "$1" "$2"\n')
        for enabled, expected in (("1", "installed"), ("0", "disabled")):
            target = tmp / f"shell{enabled}"
            shutil.copytree(sample, target)
            env = dict(os.environ, AMR_TRUTH_STORE=store.as_posix(), AMR_TRUTH_PICKUP=enabled)
            done = subprocess.run([bash, script.as_posix(), target.as_posix(), ACC], capture_output=True, text=True, env=env, timeout=120)
            check(f"the stages' shell helper with AMR_TRUTH_PICKUP={enabled} gives {expected}",
                  done.returncode == 0 and store_mod.read_record(str(target)).get("status") == expected, done.stdout + done.stderr)
    else:
        print("  SKIP: no bash with python3; the shell helper was not run")
    for stage in ("02_truth.sh", "05_score.sh"):
        check(f"{stage} calls the pickup", 'amr_truth_pickup "$SDIR"' in (ROOT / "scripts" / stage).read_text(encoding="utf-8"))
    check("the setting is on by default", 'AMR_TRUTH_PICKUP="${AMR_TRUTH_PICKUP:-1}"' in (ROOT / "config" / "config.sh").read_text(encoding="utf-8"))
    check("the shipped store is empty", sorted(os.listdir(ROOT / "cohorts" / "amr_truth")) == ["README.md"] and not store_mod.entries(store_mod.DEFAULT_STORE))


def annotation_record(tmp):
    print("annotation record")
    reference = tmp / "ref.fna"
    reference.write_text(">p1\n" + "ACGT" * 100 + "\n")
    saved = (ann.call_amrfinder, ann.call_abricate, sys.argv, dict(os.environ))
    try:
        ann.call_amrfinder = lambda *a, **k: ([feature(1, 50, "sul1", "amrfinderplus")], {"status": "ok", "version": "4"})
        ann.call_abricate = lambda ref, database, timeout, sequences, kind=None, threads=1: (
            ([feature(1, 50, "sul1", "abricate:ncbi")], {"status": "ok", "version": "1"}) if kind is None else ([], {"status": "ok", "version": "1"}))
        os.environ.update({switch: "0" for switch in ("ANNOTATE_WITH_MOB_TYPER", "ANNOTATE_WITH_ISESCAN", "ANNOTATE_WITH_BARRNAP")})
        sys.argv = ["annotate_reference.py", "--reference", str(reference), "--out", str(tmp / "f.tsv"), "--provenance", str(tmp / "p.json")]
        ann.main()
    finally:
        ann.call_amrfinder, ann.call_abricate, sys.argv = saved[:3]
        os.environ.clear()
        os.environ.update(saved[3])
    record = json.loads((tmp / "p.json").read_text())
    check("both sources of an identical call are recorded; truth_features.tsv is as before",
          sorted(r["source"] for r in record["amr_calls"]) == ["abricate:ncbi", "amrfinderplus"] and len(read_tsv_rows(str(tmp / "f.tsv"), comments=False)) == 1, record)


def command_line(tmp, sample):
    print("command line")
    env = dict(os.environ, PYTHONPATH=str(ROOT))

    def cli(*args):
        return subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(ROOT), "amr-truth", *args], cwd=tmp, env=env, capture_output=True, text=True, timeout=180)

    # relative paths are the user's, not the PlasBench folder's
    done = cli("draft", "--features", "sample/truth_features.tsv", "--truth", "sample/truth.tsv", "--reference", "sample/reference.fna", "--accession", ACC,
               "--out", "cli.tsv", "--gff", "sample/genomic.gff")
    check("plasbench amr-truth draft", done.returncode == 0 and (tmp / "cli.tsv").is_file() and "DRAFT" in done.stdout, done.stdout + done.stderr)
    fill(tmp / "cli.tsv", tmp / "cli_a.tsv")
    arguments = ["promote", "--record", "cli.tsv.record.json", "--truth", "sample/truth.tsv", "--reference", "sample/reference.fna", "--tier", "curated",
                 "--curator", ALICE, "--review", "cli_a.tsv", "--date", "2026-01-02", "--store", "cli_store"]
    for version in VERSIONS:
        arguments += ["--database-version", version]
    done = cli(*arguments)
    check("promotion without --confirm-reviewed fails", done.returncode != 0 and "confirm-reviewed" in done.stderr and not (tmp / "cli_store").exists(), done.stderr)
    done = cli(*arguments, "--confirm-reviewed")
    check("plasbench amr-truth promote", done.returncode == 0 and (tmp / "cli_store" / (ACC + ".provenance.json")).is_file(), done.stdout + done.stderr)
    done = cli("check", "--store", "cli_store")
    check("plasbench amr-truth check", done.returncode == 0 and ALICE in done.stdout, done.stdout + done.stderr)


def main():
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        sample = make_sample(tmp / "sample")
        review = drafting(tmp, sample)
        a, b = refusals(tmp, sample, review)
        store, drafts = tiers(tmp, sample, review, a, b)
        pickups(tmp, sample, store, drafts)
        wiring(tmp, sample, store)
        annotation_record(tmp)
        command_line(tmp, sample)
    if FAILURES:
        print("AMR TRUTH CURATION TESTS FAILED: " + "; ".join(FAILURES))
        return 1
    print("ALL AMR TRUTH CURATION TESTS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
