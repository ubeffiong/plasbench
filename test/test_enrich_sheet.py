#!/usr/bin/env python3
"""`plasbench enrich-sheet` (plasbench/enrich_sheet.py) with a fake NCBI client: no network. Columns, blanks only, exact cells, cache and resume,
offline give-up, never in place, and the command is refused cleanly offline."""
import csv
import io
import os
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "python"))
from plasbench import cli, enrich_sheet as es  # noqa: E402
from ncbi_client import PermanentError, TransientError  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        FAILED.append(name)


BIOSAMPLE_XML = """<BioSampleSet><BioSample accession="{acc}"><Attributes>
<Attribute attribute_name="collection_date" harmonized_name="collection_date">{date}</Attribute>
<Attribute attribute_name="geographic location" harmonized_name="geo_loc_name">{geo}</Attribute>
<Attribute attribute_name="host" harmonized_name="host">{host}</Attribute>
<Attribute attribute_name="isolation source" harmonized_name="isolation_source">{src}</Attribute>
</Attributes></BioSample></BioSampleSet>"""
RUNINFO = "Run,ReleaseDate,BioSample\n{run},2020-02-03 10:11:12,{bs}\n"
# assembly accession -> (biosample, collection date, geo_loc_name, host, isolation source, assembly release)
DATA = {"GCF_1.1": ("SAMN1", "2019-05", "Switzerland: Bern", "Homo sapiens", "blood", "2020/01/15 00:00"),
        "GCF_2.1": ("SAMN2", "2021", "USA: Ohio", "", "river water", "2021/06/01 00:00")}


class FakeClient:
    """Answers the E-utilities calls the way NCBI does; records every call; can fail."""

    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    def get(self, url, params=None, headers=None, as_json=True, label=None, post=False):
        self.calls.append((url.rsplit("/", 1)[-1], dict(params or {})))
        if self.fail:
            raise self.fail
        params = params or {}
        if url.endswith("esearch.fcgi"):
            acc = params["term"].split("[")[0]
            if acc in ("GCF_404.1", "SRRNONE"):
                return {"esearchresult": {"idlist": []}}
            return {"esearchresult": {"idlist": ["uid-" + acc]}}
        if url.endswith("esummary.fcgi"):
            acc = params["id"][4:]
            bs, _date, _geo, _host, _src, rel = DATA[acc]
            return {"result": {params["id"]: {"asmreleasedate_genbank": rel, "biosampleaccn": bs}}}
        if params.get("db") == "sra":
            run = params["id"][4:]
            return RUNINFO.format(run=run, bs="SAMN" + run[-1])
        acc = params["id"][4:]
        for _a, (bs, date, geo, host, src, _rel) in DATA.items():
            if bs == acc:
                return BIOSAMPLE_XML.format(acc=bs, date=date, geo=geo, host=host, src=src)
        raise PermanentError("no such biosample")


tmp = Path(tempfile.mkdtemp())
sheet = tmp / "mine.tsv"
raw = "# my isolates\nsample_id\tassembly_accession\tsra_run\torganism\thost\nx1\tGCF_1.1\tSRR1\tE. coli\t\nx2\tGCF_2.1\tSRR2\tKlebsiella\tpig\nx3\tGCF_404.1\tSRRNONE\tS. aureus\t\n"
sheet.write_bytes(raw.encode())
out = tmp / "out" / "mine.enriched.tsv"

print("enrich with a fake client")
client = FakeClient()
rep = es.enrich(sheet, out, es.NcbiSource(client), tmp / "cache")
rows = list(csv.DictReader([ln for ln in out.read_text().splitlines() if not ln.startswith("#")], delimiter="\t"))
check("the input is not modified", sheet.read_bytes().decode() == raw)
check("the comment line is kept and existing columns come first", out.read_text().startswith("# my isolates\nsample_id\tassembly_accession\tsra_run\torganism\thost\t"))
check("new columns are added", {"collection_date", "release_date", "sra_first_public", "geo_loc_name", "country", "host", "isolation_source", "isolation_source_category", "biosample"} <= set(rows[0]))
check("dates come from BioSample, assembly and SRA", rows[0]["collection_date"] == "2019-05" and rows[0]["release_date"] == "2020-01-15" and rows[0]["sra_first_public"] == "2020-02-03", rows[0])
check("country is the part of geo_loc_name before the colon", rows[0]["country"] == "Switzerland" and rows[1]["country"] == "USA")
check("a blank host is filled, a host the sheet has is kept", rows[0]["host"] == "Homo sapiens" and rows[1]["host"] == "pig")
check("the biosample accession is taken from the assembly", rows[0]["biosample"] == "SAMN1")
check("the source category is a keyword guess", rows[0]["isolation_source_category"] == "Human clinical" and rows[1]["isolation_source_category"] == "Environmental", rows[:2])
check("an accession NCBI does not know leaves blanks and is reported, not an error", rows[2]["collection_date"] == "" and rep["lookups"]["not_found"] >= 1 and rep["rows"] == 3, rep["lookups"])
check("a report file is written", out.with_name("mine.enriched.enrich_report.json").is_file())

print("cache and resume")
first_calls = len(client.calls)
client2 = FakeClient()
before = out.read_bytes()
rep2 = es.enrich(sheet, out, es.NcbiSource(client2), tmp / "cache")
check("a repeat run asks NCBI for nothing (answers and 'not found' come from the cache)", len(client2.calls) == 0 and rep2["lookups"]["from_cache"] > 0, client2.calls)
check("the repeat run gives the same file", out.read_bytes() == before and rep2["cells_filled"] == rep["cells_filled"])
check("the first run did fetch", first_calls > 0)

print("offline: failures leave blanks")
off = FakeClient(fail=TransientError("connection refused"))
out2 = tmp / "off.tsv"
many = tmp / "many.tsv"
many.write_text("sample_id\tassembly_accession\n" + "".join(f"s{i}\tGCF_{i}.1\n" for i in range(20)))
rep3 = es.enrich(many, out2, es.NcbiSource(off), tmp / "cache_off")
check("the file is still written, with blank cells", out2.is_file() and rep3["rows"] == 20 and rep3["cells_filled"]["collection_date"] == 0)
check("after 5 failures in a row NCBI is considered unreachable", rep3["gave_up_offline"] and len(off.calls) <= 6 and rep3["lookups"]["not_attempted"] >= 14, (len(off.calls), rep3["lookups"]))
check("failures are not cached as 'not found': a later run can fill them", not list((tmp / "cache_off").rglob("*.json")))
check("failures are listed", rep3["n_failures"] >= 5 and rep3["failures"][0]["kind"] == "assembly")

print("safety")
try:
    es.enrich(sheet, sheet, es.NcbiSource(FakeClient()), tmp / "c3")
    check("--out equal to the input is refused", False)
except ValueError as exc:
    check("--out equal to the input is refused", "in place" in str(exc) and sheet.read_bytes().decode() == raw)
nocols = tmp / "nocols.tsv"
nocols.write_text("sample_id\torganism\nz\tx\n")
try:
    es.enrich(nocols, tmp / "n.tsv", es.NcbiSource(FakeClient()), tmp / "c4")
    check("a sheet with nothing to look up is refused", False)
except ValueError as exc:
    check("a sheet with nothing to look up is refused", "nothing to look up" in str(exc))
check("categorise keywords", es.categorise("retail chicken meat", "Gallus gallus") == "Food" and es.categorise("", "Homo sapiens") == "Human clinical"
      and es.categorise("pond water", "") == "Environmental" and es.categorise("", "Bos taurus cattle") == "Animal" and es.categorise("", "") == "Unclassified")

print("command line")
args = type("A", (), {"samples": sheet, "out": tmp / "viacmd.tsv", "cache": tmp / "c5", "email": None, "api_key": None})()
buf = io.StringIO()
with redirect_stdout(buf):
    code = es.command(args, ROOT, source=es.NcbiSource(FakeClient()))
check("the command reports what it wrote and the lookups", code == 0 and "wrote" in buf.getvalue() and "lookups:" in buf.getvalue(), buf.getvalue())
env = dict(os.environ, PLASBENCH_OFFLINE="1")
p = subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(ROOT), "enrich-sheet", "--samples", str(sheet), "--out", str(tmp / "refused.tsv")],
                   capture_output=True, text=True, cwd=ROOT, env=env, timeout=120)
check("offline the command is refused cleanly by the network pre-flight, and writes nothing", p.returncode == 3 and "needs the internet" in p.stderr and not (tmp / "refused.tsv").exists(), p.stderr[-400:])
table = cli.network_commands(ROOT)
check("enrich-sheet is declared in config/network_services.tsv", ("enrich-sheet", "") in table and "ncbi" in table[("enrich-sheet", "")]["services"])

print("FAILED: " + ", ".join(FAILED) if FAILED else "all passed")
sys.exit(1 if FAILED else 0)
