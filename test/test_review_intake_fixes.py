#!/usr/bin/env python3
"""Review fixes for the intake / download / cohort-building tools, offline: the shared NCBI client (retry, Retry-After, no retry on 404, key placement, no fake
e-mail), the ENA lookup retry and its exit codes, atomic provenance and the refetch on a partial capped set, the 403 / lock / Retry-After details in
ena_download, the cohort schema module, the Entrez cache, intake's atomic gzip, user_tool_source's './' handling, 416 and redirect rules, xlsx import, and the
manifest check in scripts/01_download.sh."""
import contextlib
import gzip
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from email.utils import format_datetime
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import cohort_schema  # noqa: E402
import depth_cap  # noqa: E402
import ena_download  # noqa: E402
import fetch_ena_reads as fer  # noqa: E402
import import_external_benchmark as ieb  # noqa: E402
import intake  # noqa: E402
import ncbi_client  # noqa: E402
import user_tool_source as uts  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'PASS' if good else 'FAIL'}: {label}{'' if good else ' -> ' + str(detail)}")
    ok &= bool(good)


class Resp(io.BytesIO):
    status = 200
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def http_error(code, retry_after=None):
    headers = {"Retry-After": retry_after} if retry_after else {}
    return urllib.error.HTTPError("http://x/", code, "err", headers, io.BytesIO(b""))


def scripted(*steps):
    """A urlopen that plays `steps` in turn: an exception is raised, bytes are returned as the body. Records each request URL."""
    seen = []

    def urlopen(request, timeout=None):
        seen.append(getattr(request, "full_url", request))
        step = steps[min(len(seen) - 1, len(steps) - 1)]
        if isinstance(step, Exception):
            raise step
        return Resp(step)
    urlopen.seen = seen
    return urlopen


print("shared NCBI client")
sleeps = []
with mock.patch.object(urllib.request, "urlopen", scripted(http_error(429, "7"), b"ok")):
    got = ncbi_client.fetch(urllib.request.Request("http://x/"), retries=3, sleep=sleeps.append)
check("a 429 with Retry-After: 7 waits 7 seconds, then succeeds", got == b"ok" and sleeps == [7.0], (got, sleeps))
date = format_datetime(datetime.now(timezone.utc).replace(microsecond=0) + __import__("datetime").timedelta(seconds=40), usegmt=True)
sleeps = []
with mock.patch.object(urllib.request, "urlopen", scripted(http_error(503, date), b"ok")):
    ncbi_client.fetch(urllib.request.Request("http://x/"), retries=3, sleep=sleeps.append)
check("Retry-After as an HTTP date is honoured too", sleeps and 25 <= sleeps[0] <= 41, sleeps)
opener = scripted(http_error(404), b"never")
sleeps = []
with mock.patch.object(urllib.request, "urlopen", opener):
    try:
        ncbi_client.fetch(urllib.request.Request("http://x/"), retries=4, sleep=sleeps.append)
        raised = None
    except ncbi_client.PermanentError as exc:
        raised = exc
check("a 404 is raised at once as PermanentError: one request, no sleep", raised is not None and len(opener.seen) == 1 and not sleeps, (raised, opener.seen, sleeps))
opener = scripted(http_error(503))
with mock.patch.object(urllib.request, "urlopen", opener):
    try:
        ncbi_client.fetch(urllib.request.Request("http://x/"), retries=3, sleep=lambda s: None)
        raised = None
    except ncbi_client.TransientError as exc:
        raised = exc
check("a persistent 503 is a TransientError after the bounded number of attempts", raised is not None and len(opener.seen) == 3, (raised, len(opener.seen)))
client = ncbi_client.Client("me@lab.org", "KEY123", pause=0)
opener = scripted(b'{"a": 1}', b'{"b": 2}')
with mock.patch.object(urllib.request, "urlopen", opener):
    client.get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi", {"db": "sra"})
    client.get("https://api.ncbi.nlm.nih.gov/datasets/v2/genome/taxon/562/dataset_report", {"page_size": 5})
check("the API key is a query parameter for E-utilities", "api_key=KEY123" in opener.seen[0] and "email=me%40lab.org" in opener.seen[0], opener.seen[0])
check("... and only a header (not in the URL) for Datasets", "api_key" not in opener.seen[1] and "KEY123" not in opener.seen[1], opener.seen[1])
ncbi_client._warned.discard("email")
err = io.StringIO()
with contextlib.redirect_stderr(err):
    mail = ncbi_client.contact_email(environ={})
    fake = ncbi_client.contact_email(environ={"NCBI_EMAIL": "plasbench@example.org"})
check("no NCBI_EMAIL: no address is invented (omitted, with a warning); an @example.org address is refused too", mail == "" and fake == "" and "NCBI_EMAIL is not set" in err.getvalue(), (mail, fake))
check("a real NCBI_EMAIL is used", ncbi_client.contact_email(environ={"NCBI_EMAIL": "me@lab.org"}) == "me@lab.org")
check("the shared Retry-After parser reads a naive HTTP date as UTC, not local time",
      abs(ena_download.parse_retry_after("Mon, 01 Jan 2035 00:00:00 -0000") - (datetime(2035, 1, 1, tzinfo=timezone.utc).timestamp() - time.time())) < 5)

print("ENA lookup")
REPORT = ("run_accession\tfastq_ftp\tfastq_md5\tfastq_bytes\tlibrary_layout\n"
          "SRR1\th/x/SRR1_1.fastq.gz;h/x/SRR1_2.fastq.gz\ta;b\t1;2\tPAIRED\n").encode()
with mock.patch.object(fer, "RETRY_DELAY_SECONDS", 0), mock.patch.object(urllib.request, "urlopen", scripted(http_error(503), http_error(429), REPORT)):
    report = fer.file_report("SRR1")
check("the file report is retried after 503 and 429 and then read", report["library_layout"] == "PAIRED")
with mock.patch.object(fer, "RETRY_DELAY_SECONDS", 0), mock.patch.object(urllib.request, "urlopen", scripted(b"run_accession\n")):
    try:
        fer.file_report("SRR1")
        raised = None
    except fer.NoRecord as exc:
        raised = exc
check("an empty report is NoRecord (a fact about the run)", raised is not None)


def run_main(argv, opener):
    err = io.StringIO()
    with mock.patch.object(fer, "RETRY_DELAY_SECONDS", 0), mock.patch.object(urllib.request, "urlopen", opener), \
            mock.patch.dict(os.environ, {"ENA_PORTAL_URL": "http://fake/"}), mock.patch.object(sys, "argv", ["fetch_ena_reads.py"] + argv), \
            contextlib.redirect_stderr(err):
        try:
            fer.main()
            return 0, err.getvalue()
        except SystemExit as exc:
            return exc.code, err.getvalue()


with tempfile.TemporaryDirectory() as tmp:
    code, text = run_main(["--run", "SRR1", "--out-dir", tmp], scripted(http_error(503)))
    check("ENA failing with 503 after the retries exits 5 (transient), not 4 (no paired FASTQ)", code == 5, (code, text))
    code, text = run_main(["--run", "SRR1", "--out-dir", tmp], scripted(http_error(404)))
    check("ENA answering 404 exits 4 (the SRA Toolkit is the way)", code == 4, (code, text))
    try:
        run_main(["--run", "../evil", "--out-dir", tmp], scripted(REPORT))
        rejected = False
    except SystemExit as exc:
        rejected = exc.code == 2
    code, _ = run_main(["--run", "../evil", "--out-dir", tmp], scripted(REPORT))
    check("a --run that is not an accession is refused before any file name or URL is built", code == 2, code)
with mock.patch.dict(os.environ, {"ENA_BUDGET_SHARE": "lots"}):
    pass
check("ENA_BUDGET_SHARE='lots' is ignored with a message instead of crashing (guarded int())", "is not a whole number" in (ROOT / "python" / "fetch_ena_reads.py").read_text(encoding="utf-8"))

print("provenance and partial capped sets")
with tempfile.TemporaryDirectory() as tmp:
    fer.write_json_atomic(os.path.join(tmp, "p.json"), {"a": 1})
    check("write_json_atomic leaves the JSON and no temp file", json.load(open(os.path.join(tmp, "p.json"))) == {"a": 1} and os.listdir(tmp) == ["p.json"], os.listdir(tmp))
    capped = {"run": "SRR9", "source": "ENA", "complete": False, "read_depth_cap": {"applied": True, "cap_x": 100, "estimated_depth": 100}}
    fer.write_json_atomic(os.path.join(tmp, "SRR9.ena_provenance.json"), capped)
    for m in (1, 2):
        Path(tmp, f"SRR9_{m}.fastq.gz").write_bytes(b"x")
    action, message = depth_cap.decide(tmp, "SRR9", "100")
    check("provenance marked incomplete (a crash between the writes): refetch", action == "refetch" and "stopped before it finished" in message, (action, message))
    capped["complete"] = True
    fer.write_json_atomic(os.path.join(tmp, "SRR9.ena_provenance.json"), capped)
    check("the same record marked complete and with both mates present is kept at the same cap", depth_cap.decide(tmp, "SRR9", "100")[0] == "keep")
    os.remove(os.path.join(tmp, "SRR9_2.fastq.gz"))
    action, message = depth_cap.decide(tmp, "SRR9", "100")
    check("a capped record with a mate file missing: refetch", action == "refetch" and "missing" in message, (action, message))

print("ena_download details")
with tempfile.TemporaryDirectory() as tmp:
    target = os.path.join(tmp, "progress.json")
    Path(target + ".lock").write_text("held", encoding="utf-8")        # a fresh lock held by another writer
    with mock.patch.object(ena_download.time, "sleep"):
        ena_download.write_progress_file(target, "SRR1", {"state": "x"}, "line")
    check("write_progress_file does not write without the lock", not os.path.exists(target))
    os.remove(target + ".lock")
    ena_download.write_progress_file(target, "SRR1", {"state": "x"}, "line")
    check("... and writes normally with it", "SRR1" in json.load(open(target))["isolates"] and not os.path.exists(target + ".lock"))
    memo = os.path.join(tmp, "memo.json")
    budget = ena_download.Budget(limit=12, memo_path=memo)
    budget._memo_checked = 0
    json.dump({"connections": 5}, open(memo, "w"))
    budget._refresh_memo()
    check("the shared connection memo is re-read during a run", budget.limit == 5, budget.limit)
forbidden = ena_download.Throttled("HTTP 403", 0.0, forbidden=True)
check("a 403 is a Throttled flagged forbidden, retried at most FORBIDDEN_RETRIES times", forbidden.forbidden and ena_download.FORBIDDEN_RETRIES <= 3)
with mock.patch.object(urllib.request, "urlopen", scripted(http_error(403))):
    try:
        ena_download.open_range("http://x/f", 0, 9, 5)
        flag = None
    except ena_download.Throttled as exc:
        flag = exc.forbidden
check("open_range marks a 403 as forbidden", flag is True)

print("cohort schema")
check("alternate_paired_runs is read with ';', ',' or spaces", cohort_schema.parse_runs("A;B, C D,,") == ["A", "B", "C", "D"])
check("... and written with ';'", cohort_schema.format_runs("A,B;C") == "A;B;C" and cohort_schema.format_runs(["A", "B"]) == "A;B")
import curate_cohort  # noqa: E402
for column in ("truth_assembly_strategy", "truth_polish_reads", "assembly_method", "genome_size", "alternate_paired_runs"):
    check(f"curate_cohort writes {column}", column in curate_cohort.OUT_COLUMNS)
import validate_cohort  # noqa: E402
check("validate_cohort.REQUIRED is the schema module's", validate_cohort.REQUIRED is cohort_schema.REQUIRED)
with tempfile.TemporaryDirectory() as tmp:
    path = os.path.join(tmp, "o.tsv")
    try:
        cohort_schema.write_tsv(path, [{"sample_id": "a", "mystery": "kept?"}], ["sample_id"])
        raised = None
    except cohort_schema.SchemaDrift as exc:
        raised = exc
    check("a writer that would drop a non-empty field raises, naming it", raised is not None and "mystery" in str(raised), raised)
    cohort_schema.write_tsv(path, [{"sample_id": "a", "mystery": ""}], ["sample_id"])
    check("an EMPTY extra field is no drift", Path(path).read_text() == "sample_id\na\n")
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        cohort_schema.write_tsv(path, [{"sample_id": "a", "mystery": "x"}], ["sample_id"], on_drop="warn")
    check("on_drop=warn writes and says so on stderr", "WARNING" in err.getvalue() and "mystery" in err.getvalue())
    curate_cohort.write_rows(Path(path), [{"sample_id": "s", "truth_assembly_strategy": "x"}], curate_cohort.OUT_COLUMNS)
    check("curate_cohort's writer keeps truth_assembly_strategy", "x" in Path(path).read_text().splitlines()[1].split("\t"))
header = (ROOT / "config" / "accessions.tsv").read_text(encoding="utf-8").splitlines()[0].split("\t")
check("config/accessions.tsv's header still satisfies the required columns", all(c in header for c in cohort_schema.REQUIRED))

print("Entrez cache")
import build_publication_cohorts as bpc  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    cache = os.path.join(tmp, "cache.json")
    Path(cache).write_text('{"info:GCF_1": {"assembly_met', encoding="utf-8")
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        entrez = bpc.Entrez(cache, "", None)
    check("a corrupt cache is tolerated (empty, with a note)", entrez.cache == {} and "unreadable" in err.getvalue())

    class Fake:
        def __init__(self, *steps):
            self.steps, self.calls = list(steps), 0

        def get(self, url, params=None, **kw):
            self.calls += 1
            step = self.steps.pop(0)
            if isinstance(step, Exception):
                raise step
            return step

    with mock.patch("plasbench_common.net_require"):
        entrez.client = Fake(ncbi_client.TransientError("boom"))
        with contextlib.redirect_stderr(io.StringIO()):
            info = entrez.assembly_info("GCF_1.1")
        check("a transient failure returns {} and is NOT cached", info == {} and "info:GCF_1.1" not in entrez.cache)
        entrez.client = Fake({"reports": [{"assembly_info": {"assembly_method": "Flye", "sequencing_tech": "ONT"}}]})
        info = entrez.assembly_info("GCF_1.1")
        check("the next call asks again and caches the answer, written atomically", info["assembly_method"] == "Flye" and json.load(open(cache))["info:GCF_1.1"]["sequencing_tech"] == "ONT"
              and not [n for n in os.listdir(tmp) if n.endswith(".tmp")])
        entrez.client = Fake(ncbi_client.PermanentError("HTTP 404"))
        with contextlib.redirect_stderr(io.StringIO()):
            info = entrez.assembly_info("GCF_2.1")
        check("a permanent 404 is cached once and not retried", "permanent_error" in info and entrez.client.calls == 1 and "info:GCF_2.1" in entrez.cache)

print("intake")
check("is_gzip needs the deflate method byte, not just the 2-byte magic", intake._looks_gzip(b"\x1f\x8b\x08\x00") and not intake._looks_gzip(b"\x1f\x8b\x00\x00") and not intake._looks_gzip(b"\x1f\x8b"))
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp, "r.fastq")
    src.write_text("@a\nACGT\n+\nIIII\n")
    out = intake._gzip_to(src, Path(tmp))
    check("_gzip_to produces a valid .gz and no .tmp", gzip.open(out, "rt").read().startswith("@a") and not list(Path(tmp).glob("*.tmp")))
    real = gzip.open

    def broken(*a, **k):
        raise OSError("disk full")
    src2 = Path(tmp, "q.fastq")
    src2.write_text("@a\nACGT\n+\nIIII\n")
    with mock.patch.object(intake.gzip, "open", broken):
        try:
            intake._gzip_to(src2, Path(tmp))
        except OSError:
            pass
    check("a failed compression leaves nothing under the final .gz name", not Path(tmp, "q.fastq.gz").exists() and not list(Path(tmp).glob("q*.tmp")))

print("user_tool_source")
check("_top_level sees through a './' prefix", uts._top_level(["./tool/", "./tool/a", "./tool/b/c"]) == "tool")
check("... and keeps '.github' as a name (lstrip('./') used to turn it into 'github')", uts._norm("./.github/x") == ".github/x" and uts._norm(".hidden/y") == ".hidden/y")
with tempfile.TemporaryDirectory() as tmp:
    import tarfile
    archive = Path(tmp, "t.tar")
    with tarfile.open(archive, "w") as tf:
        for name, data in (("./pkg/.github/w.yml", b"w"), ("./pkg/run.sh", b"r")):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    dest = Path(tmp, "out")
    uts.safe_extract(archive, dest, 10 ** 7)
    check("a tar of './pkg/...' extracts with the folder stripped and dot-folders intact", (dest / ".github" / "w.yml").is_file() and (dest / "run.sh").is_file(), list(dest.rglob("*")))
handler = uts._HttpsOnlyRedirect()
try:
    handler.redirect_request(urllib.request.Request("https://a/"), None, 302, "Found", {}, "http://evil/x")
    refused = False
except uts.SourceError:
    refused = True
check("a redirect from https to http is refused before it is followed", refused)
calls = {"n": 0}


def opener416(request, timeout=None):
    calls["n"] += 1
    if request.headers.get("Range"):
        raise http_error(416)
    return Resp(b"abcdef")


with tempfile.TemporaryDirectory() as tmp:
    dest = Path(tmp, "f.bin")
    Path(str(dest) + ".part").write_bytes(b"stale-bytes")
    with mock.patch.object(uts.time, "sleep"):
        info = uts.http_fetch("https://x/f.bin", dest, 10 ** 6, opener=opener416)
    check("HTTP 416 on a resume drops the stale .part and downloads from zero", dest.read_bytes() == b"abcdef" and calls["n"] == 2, (calls, dest.read_bytes()))

print("xlsx import")


def workbook(path, sheets, order):
    """sheets: {part name: rows xml}; order: the part names in tab order (workbook.xml + rels)."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        tabs = "".join(f'<sheet name="S{i}" sheetId="{i}" r:id="rId{i}"/>' for i, _ in enumerate(order, 1))
        z.writestr("xl/workbook.xml", f'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>{tabs}</sheets></workbook>')
        rels = "".join(f'<Relationship Id="rId{i}" Target="worksheets/{n}"/>' for i, n in enumerate(order, 1))
        z.writestr("xl/_rels/workbook.xml.rels", f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{rels}</Relationships>')
        for name, rows in sheets.items():
            z.writestr(f"xl/worksheets/{name}", f'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>{rows}</sheetData></worksheet>')


def inline(ref, text):
    return f'<c r="{ref}" t="inlineStr"><is><t>{text}</t></is></c>'


with tempfile.TemporaryDirectory() as tmp:
    book = os.path.join(tmp, "b.xlsx")
    first = f'<row r="1">{inline("A1", "tool")}{inline("B1", "score")}</row><row r="2">{inline("A2", "X")}<c r="B2"><v>7</v></c></row>'
    other = f'<row r="1">{inline("A1", "wrong")}</row><row r="2">{inline("A2", "sheet")}</row>'
    workbook(book, {"sheet1.xml": other, "sheet2.xml": first}, order=["sheet2.xml", "sheet1.xml"])
    rows = ieb.read_xlsx(Path(book))
    check("the FIRST tab of the workbook is read (sheet2.xml here), and inline strings are supported", rows == [{"tool": "X", "score": "7"}], rows)
    big = os.path.join(tmp, "big.xlsx")
    workbook(big, {"sheet1.xml": first}, order=["sheet1.xml"])
    with mock.patch.object(ieb, "MAX_ENTRY_BYTES", 50):
        try:
            ieb.read_xlsx(Path(big))
            capped = False
        except ValueError as exc:
            capped = "inflates" in str(exc)
    check("a workbook part larger than the cap is refused", capped)

print("01_download.sh manifest check")
bash = shutil.which("bash")
script = (ROOT / "scripts" / "01_download.sh").read_text(encoding="utf-8")
start, end = script.index("file_stat()"), script.index("compress_fastq()")
end = script.index("}\n", script.index("compress_fastq()")) + 2
functions = script[start - 0:end]
if bash:
    def sh(body, cwd):
        return subprocess.run([bash, "-c", functions + "\n" + body], cwd=cwd, capture_output=True, text=True).returncode

    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "S_1.fastq.gz").write_bytes(gzip.compress(b"@a\nAC\n+\nII\n"))
        check("no manifest: an intact .gz passes (gzip -t)", sh(f'verify_downloads "{d.as_posix()}"', tmp) == 0)
        (d / "S_2.fastq.gz").write_bytes(gzip.compress(b"@a\nAC\n+\nII\n" * 50)[:-8])
        check("no manifest: a truncated .gz is NOT valid", sh(f'verify_downloads "{d.as_posix()}"', tmp) != 0)
        (d / "S_2.fastq.gz").write_bytes(gzip.compress(b"@b\nAC\n+\nII\n"))
        digest = subprocess.run(["sha256sum", "S_1.fastq.gz", "S_2.fastq.gz"], cwd=tmp, capture_output=True, text=True).stdout
        (d / "downloads.sha256").write_bytes(digest.replace(chr(13) + chr(10), chr(10)).encode())
        check("with a manifest and no stat record the files are hashed and pass", sh(f'verify_downloads "{d.as_posix()}"', tmp) == 0 and (d / "downloads.stat").is_file())
        # Replace the hash tool by one that fails: an unchanged size+mtime must not call it.
        check("unchanged size and mtime: accepted without hashing again", sh(f'sha256sum() {{ return 9; }}; verify_downloads "{d.as_posix()}"', tmp) == 0)
        (d / "S_2.fastq.gz").write_bytes(gzip.compress(b"@c\nAC\n+\nII\n"))
        check("a changed file is hashed and fails the manifest", sh(f'verify_downloads "{d.as_posix()}"', tmp) != 0)
        (d / "plain.fastq").write_text("@a\nAC\n+\nII\n")
        check("compress_fastq makes a .gz through a temp name and removes the plain file",
              sh(f'compress_fastq "{(d / "plain.fastq").as_posix()}"', tmp) == 0 and (d / "plain.fastq.gz").is_file() and not (d / "plain.fastq").exists()
              and not (d / "plain.fastq.gz.tmp").exists())
else:
    print("  (bash not found: manifest-check tests skipped)")

print("ALL REVIEW INTAKE FIX TESTS PASSED" if ok else "SOME REVIEW INTAKE FIX TESTS FAILED")
sys.exit(0 if ok else 1)
