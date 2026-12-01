#!/usr/bin/env python3
"""Metadata filters (plasbench/sheet_filter.py): dates, organism matching, every --where operator, the missing-value policy, the cohort lock join,
byte-exact copies, determinism, and the command line (`cohort-summary`, `run --organism ... --write-script`). No network."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plasbench import sheet_filter as sf  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        FAILED.append(name)


def raises(fn, *needles):
    try:
        fn()
    except sf.FilterError as exc:
        return all(n.lower() in str(exc).lower() for n in needles)
    return False


tmp = Path(tempfile.mkdtemp())
HEADER = "sample_id\torganism\tcollection_date\tfirst_read_year\tregion\tisolation_source_category\tread_depth_x\tsource_study\n"
ROWS = [
    "a1\tEscherichia coli\t2019-05-17\t2019\tWestern Europe\tHuman clinical\t120.5\tZhou 2020\n",
    "a2\tEscherichia coli\t2019\t2019\tAfrica\tFood\t45\tPRJNA1\n",
    "a3\tKlebsiella pneumoniae\t2021-03\t2021\tWestern Europe\tUnclassified\t80\tZhou 2020\n",
    "a4\tKlebsiella oxytoca\tmissing\t2021\tNorth America\tEnvironmental\t9.5\t\n",
    "a5\tStaphylococcus aureus\tnot collected\t2023\tUnknown geography\tHuman clinical\t200\tLi 2022\n",
    "a6\tEscherichia fergusonii\t2005/2009\t2010\tJapan\tAnimal\t60\tZhou 2020\n",
    "a7\tEscherichia coli\t2022-10-24T13:30:11Z\t2022\tAfrica\tHuman clinical\tNA\t\n",
]
SHEET = tmp / "mini.tsv"
SHEET.write_bytes(("# comment kept out of the copy\n" + HEADER + "".join(ROWS)).encode())


def ids(**kw):
    return sf.filter_sheet(SHEET, sf.FilterSpec(**kw)).sample_ids


print("dates")
d = sf.date_value
check("year is the whole year", d("2019") == ("ok", (sf._dt.date(2019, 1, 1), sf._dt.date(2019, 12, 31))))
check("year-month is the whole month (leap February)", d("2020-02")[1] == (sf._dt.date(2020, 2, 1), sf._dt.date(2020, 2, 29)))
check("a full date is one day", d("2019-05-17")[1][0] == d("2019-05-17")[1][1])
check("NCBI date-time forms are read", d("2022-10-24T13:30:11Z")[0] == "ok" and d("2021-11-11T15:40Z")[0] == "ok")
check("NCBI ranges are read (ISO and year/year)", d("2019-06-01/2019-08-31")[1] == (sf._dt.date(2019, 6, 1), sf._dt.date(2019, 8, 31)) and d("2005/2009")[1][1] == sf._dt.date(2009, 12, 31))
check("day-month-name forms are read", d("17-May-2019")[1][0] == sf._dt.date(2019, 5, 17) and d("May 2019")[1][1] == sf._dt.date(2019, 5, 31))
check("slash-separated ISO dates are read", d("2019/05/17")[1][0] == sf._dt.date(2019, 5, 17))
for text in ("missing", "not collected", "not applicable", "NA", "n/a", "", "missing: lab stock", "Not provided", "restricted access"):
    check(f"'{text}' is no date", d(text)[0] == "missing", d(text))
check("an impossible date is unreadable, not missing", d("2019-02-30")[0] == "bad" and d("2019-13")[0] == "bad" and d("sometime")[0] == "bad")
check("a bad --date-from is explained", raises(lambda: sf.FilterSpec(date_from="last year").validate(), "YYYY"))
check("an inverted window is refused", raises(lambda: sf.FilterSpec(date_from="2021", date_to="2019").validate(), "after"))

print("date filters")
r = ids(date_from="2019-06", date_to="2021-12")
check("--date-from/--date-to together: a 2019 year-only row may be from June, May 17 is before, 2005/2009 is out", r == ["a2", "a3"], r)
r = ids(date_from="2020")
check("--date-from 2020 keeps 2021-03 and the 2022 date-time, drops 2019 and the 2005/2009 range", r == ["a3", "a7"], r)
r = ids(date_to="2019")
check("--date-to 2019 keeps the whole of 2019 and the 2005/2009 range, never a 2021 date", r == ["a1", "a2", "a6"], r)
r = ids(date_from="2019-06", date_to="2019-12")
check("a year-only row overlaps a month window (it may be from then); a May day does not", r == ["a2"], r)
r = ids(date_from="2019-05-17", date_to="2019-05-17")
check("a single-day window finds that day and the year that contains it", r == ["a1", "a2"], r)
r = ids(date_field="first_read_year", date_from="2022")
check("--date-field picks another column", r == ["a5", "a7"], r)
check("missing dates are excluded by default and counted", sf.filter_sheet(SHEET, sf.FilterSpec(date_from="2019")).steps[0]["dropped_missing"] == 2)
r = ids(date_from="2022", include_missing=True)
check("--include-missing keeps missing dates", r == ["a4", "a5", "a7"], r)
check("which date field was used is reported", sf.filter_sheet(SHEET, sf.FilterSpec(date_from="2019")).date_field == "collection_date")
check("an unknown --date-field is explained with the date columns", raises(lambda: ids(date_field="colection_date", date_from="2019"), "no such column", "collection_date"))
res = sf.filter_sheet(SHEET, sf.FilterSpec(date_from="2019"))
check("an unreadable date counts as missing and is reported separately",
      sf.filter_sheet(SHEET, sf.FilterSpec(where=["collection_date >= 2019"])).steps[0]["dropped_missing"] == 2)

print("organism matching")
check("exact species, case-insensitive", ids(organism=["escherichia COLI"]) == ["a1", "a2", "a7"])
check("a genus matches all its species", ids(organism=["Escherichia"]) == ["a1", "a2", "a6", "a7"])
check("a genus does not match inside a word", not sf.organism_match("Escherichia coli", "Esch") and not sf.organism_match("Escherichia coli", "coli"))
check("an abbreviation matches", sf.organism_match("Escherichia coli", "E. coli") and sf.organism_match("Klebsiella pneumoniae", "K. pneumoniae"))
check("an abbreviation does not match another species", not sf.organism_match("Escherichia fergusonii", "E. coli") and not sf.organism_match("Escherichia coli", "S. coli"))
check("a * prefix matches the start of a word", sf.organism_match("Klebsiella oxytoca", "Kleb*") and not sf.organism_match("Escherichia coli", "Kleb*"))
check("a subspecies/strain suffix is matched by its species", sf.organism_match("Escherichia coli O157:H7", "Escherichia coli"))
check("underscores and spacing are tolerated", sf.organism_match("Escherichia coli", "escherichia_coli") and sf.organism_match("Escherichia  coli", "Escherichia coli"))
check("repeated --organism is an OR", ids(organism=["Staphylococcus", "Klebsiella oxytoca"]) == ["a4", "a5"])
check("organism and country AND together", ids(organism=["Escherichia"], region=["Africa"]) == ["a2", "a7"])

print("text filters")
check("--region matches whole words, case-insensitively", ids(region=["africa"]) == ["a2", "a7"])
check("--source-category", ids(source_category=["Human clinical"]) == ["a1", "a5", "a7"])
check("a literal 'unclassified' is a value you can ask for", ids(source_category=["Unclassified"]) == ["a3"])
check("--source-study contains", ids(source_study=["zhou"]) == ["a1", "a3", "a6"])
check("a sheet without the column explains it", raises(lambda: ids(country=["Japan"]), "no country"))

print("--where operators")
W = lambda *w, **k: ids(where=list(w), **k)  # noqa: E731
check("= numeric", W("read_depth_x = 45") == ["a2"])
check("= text is case-insensitive", W("organism = escherichia coli") == ["a1", "a2", "a7"])
check("!= text (a missing value, here 'Unknown geography', is dropped by default)", W("region != Africa") == ["a1", "a3", "a4", "a6"], W("region != Africa"))
check(">= numeric (not text order: 9.5 < 45)", W("read_depth_x >= 45") == ["a1", "a2", "a3", "a5", "a6"], W("read_depth_x >= 45"))
check("<= numeric", W("read_depth_x <= 60") == ["a2", "a4", "a6"])
check("> numeric", W("read_depth_x > 120.5") == ["a5"])
check("< numeric", W("read_depth_x < 45") == ["a4"])
check("~ contains", W("organism ~ oxy") == ["a4"])
check("!~ does not contain", "a4" not in W("organism !~ oxy") and len(W("organism !~ oxy")) == 6)
check("in list", W("organism in Klebsiella pneumoniae, Staphylococcus aureus") == ["a3", "a5"])
check("not in list", W("region not in Africa,Japan,Western Europe") == ["a4"])
check("== is =", W("first_read_year == 2021") == ["a3", "a4"])
check("a date column compares as dates (> 2019 means after 2019)", W("collection_date > 2019") == ["a3", "a7"], W("collection_date > 2019"))
check("a date column with <=", W("collection_date <= 2019-05") == ["a1", "a2", "a6"], W("collection_date <= 2019-05"))
check("several --where are ANDed", W("read_depth_x >= 45", "region = Africa") == ["a2"])
check("COLUMN = missing selects rows with no value", W("collection_date = missing") == ["a4", "a5"], W("collection_date = missing"))
check("COLUMN != missing keeps rows that have a value", W("source_study != missing") == ["a1", "a2", "a3", "a5", "a6"], W("source_study != missing"))
check("a missing numeric cell is dropped by default and kept with --include-missing", W("read_depth_x >= 1") == ["a1", "a2", "a3", "a4", "a5", "a6"]
      and W("read_depth_x >= 1", include_missing=True) == ["a1", "a2", "a3", "a4", "a5", "a6", "a7"])
check("column names are matched case-insensitively and typos get a suggestion", W("READ_DEPTH_X > 100") == ["a1", "a5"] and raises(lambda: W("read_dept_x > 1"), "did you mean read_depth_x"))
check("an unknown operator is explained", raises(lambda: W("read_depth_x ?? 1"), "operator"))
check("a quoted value is unquoted", W('organism = "Escherichia coli"') == ["a1", "a2", "a7"])
check("a bad date in --where is refused up front", raises(lambda: sf.FilterSpec(where=["collection_date > someday"]).validate(), "not a date"))

print("zero rows, counts, copies")
try:
    sf.filter_sheet(SHEET, sf.FilterSpec(organism=["Escherichia"], region=["Japan"], date_from="2023"), tmp / "zero")
    check("zero rows is an error", False)
except sf.FilterError as exc:
    check("zero rows is an error that names every filter and the alone-counts", "0 of 7" in str(exc) and "--organism Escherichia" in str(exc) and "match this filter alone" in str(exc), str(exc))
    check("the error carries the counts", exc.result is not None and exc.result.kept == 0)
    check("nothing is written for an empty result", not (tmp / "zero").exists())
res = sf.filter_sheet(SHEET, sf.FilterSpec(organism=["Escherichia"], source_category=["Human clinical"], date_from="2019"), tmp / "out")
check("per-filter counts chain (in, kept)", [(s["in"], s["kept"]) for s in res.steps] == [(7, 4), (4, 3), (3, 2)], [(s["in"], s["kept"]) for s in res.steps])
check("alone-counts are reported", all("alone_matches" in s for s in res.steps))
copy = res.path.read_bytes().decode()
body = [ln for ln in copy.splitlines(keepends=True) if not ln.startswith("#")]
check("the copy starts with comment lines that list the filters and the source hash", copy.startswith("# PlasBench filters:") and "sha256" in copy.splitlines()[0] and "# filter 1:" in copy)
check("the header line is exact", body[0] == HEADER)
check("every kept data line is byte-identical to the source", body[1:] == [ln for ln in ROWS if ln.split("\t")[0] in res.sample_ids])
rec = json.loads((tmp / "out" / "sheet_filter.json").read_text())
import hashlib  # noqa: E402
check("sheet_filter.json records filters, counts, hashes", rec["kept"] == res.kept and rec["total"] == 7 and rec["source_sha256"] == hashlib.sha256(SHEET.read_bytes()).hexdigest()
      and rec["filters"]["organism"] == ["Escherichia"] and rec["copy_sha256"] == hashlib.sha256(res.path.read_bytes()).hexdigest())
res2 = sf.filter_sheet(SHEET, sf.FilterSpec(organism=["Escherichia"], source_category=["Human clinical"], date_from="2019"), tmp / "out2")
check("the same sheet and filters give the same bytes (no time stamps)", res.path.read_bytes() == res2.path.read_bytes()
      and {k: v for k, v in rec.items() if k != "copy"} == {k: v for k, v in json.loads((tmp / "out2" / "sheet_filter.json").read_text()).items() if k != "copy"})
check("an empty spec returns every row and writes nothing", sf.filter_sheet(SHEET, sf.FilterSpec(), tmp / "none").kept == 7 and not (tmp / "none").exists())
crlf = tmp / "crlf.tsv"
crlf.write_bytes((HEADER + "".join(ROWS)).replace("\n", "\r\n").encode())
rc = sf.filter_sheet(crlf, sf.FilterSpec(region=["Africa"]), tmp / "crlf_out")
check("CRLF sheets keep their line ends and have no stray CR in values", b"\r\n" in rc.path.read_bytes() and rc.kept == 2 and sf.load_sheet(crlf).records[0]["read_depth_x"] == "120.5")
spec = sf.FilterSpec.from_dict({"organism": ["E. coli"], "where": ["read_depth_x > 1"], "date_from": "2019", "include_missing": True})
check("a spec round-trips through dict and argv", sf.FilterSpec.from_dict(spec.to_dict()) == spec and spec.argv()[:2] == ["--organism", "E. coli"] and "--include-missing" in spec.argv())

print("cohort lock join (public-v4)")
sheet = sf.load_sheet(ROOT / "cohorts" / "public-v4.tsv")
check("the lock supplies the fields the sheet lacks", {"collection_date", "country", "host", "isolation_source"} <= set(sheet.lock_columns) and sheet.lock_matched == len(sheet.records))
check("a column the sheet has itself is not replaced", "organism" not in sheet.lock_columns and "truth_release_date" not in sheet.lock_columns)
v4 = sf.filter_sheet(ROOT / "cohorts" / "public-v4.tsv", sf.FilterSpec(country=["Switzerland"], date_from="2022", date_to="2023"))
check("filtering on lock-provided fields works for public-v4", 0 < v4.kept < 400 and v4.date_field == "collection_date" and v4.lock["columns"], v4.kept)
lock = json.loads((ROOT / "cohorts" / "public-v4.lock.json").read_text())
by_id = {e["sample_id"]: e["assembly"] for e in lock["evidence"]}
bad = [i for i in v4.sample_ids if not (sf.date_value(by_id[i]["collection_date"])[0] == "ok" and by_id[i]["geo_loc_name"].startswith("Switzerland")
                                         and sf._overlaps(sf.date_value(by_id[i]["collection_date"])[1], sf._dt.date(2022, 1, 1), sf._dt.date(2023, 12, 31)))]
check("every kept isolate really is Swiss and dated 2022-2023 in the lock", not bad, bad[:3])
check("a host filter on a lock field works", sf.filter_sheet(ROOT / "cohorts" / "public-v4.tsv", sf.FilterSpec(where=["host ~ sapiens"])).kept > 100)
check("--include-missing grows the result when lock dates are missing", sf.filter_sheet(ROOT / "cohorts" / "public-v4.tsv", sf.FilterSpec(organism=["E. coli"], date_from="2024", include_missing=True)).kept
      > sf.filter_sheet(ROOT / "cohorts" / "public-v4.tsv", sf.FilterSpec(organism=["E. coli"], date_from="2024")).kept)
check("organism abbreviation on a real cohort", sf.filter_sheet(ROOT / "cohorts" / "public-v4.tsv", sf.FilterSpec(organism=["E. coli"])).kept == sum(1 for r in sheet.records if r["organism"].startswith("Escherichia coli")))
no_lock = tmp / "nolock.tsv"
no_lock.write_text((ROOT / "cohorts" / "public-v4.tsv").read_text(encoding="utf-8").splitlines(keepends=True)[0] + "")
check("a sheet with no lock beside it joins nothing", sf.load_sheet(no_lock).lock_columns == [])

print("summary")
s = sf.summarize(sheet)
dates = {x["field"]: x for x in s["dates"]}
check("every date-like field is summarised with oldest and latest", {"collection_date", "truth_release_date", "first_read_year"} <= set(dates))
check("public-v4 oldest/latest truth_release_date", dates["truth_release_date"]["oldest"]["value"] == "2013-11-25" and dates["truth_release_date"]["latest"]["value"] == "2026-10-21")
check("public-v4 first_read_year range", dates["first_read_year"]["oldest"]["value"] == "2012" and dates["first_read_year"]["latest"]["value"] == "2026")
check("public-v4 collection_date range comes from the lock with missing counted", dates["collection_date"]["source"] == "cohort lock" and dates["collection_date"]["oldest"]["value"] == "1884"
      and dates["collection_date"]["n_missing"] == 1212 and dates["collection_date"]["n_dated"] == 6015)
check("top values with counts", s["values"]["organism"]["top"][0] == {"value": "Escherichia coli", "n": 1168} and s["values"]["truth_technology"]["distinct"] == 2)

print("command line")
env_run = lambda *a: subprocess.run([sys.executable, "-m", "plasbench", "--project-root", str(ROOT), *a], capture_output=True, text=True, cwd=ROOT, timeout=180)  # noqa: E731
p = env_run("cohort-summary", "--cohort", "public-v4")
check("cohort-summary prints oldest and latest of the date fields", p.returncode == 0 and "truth_release_date     oldest 2013-11-25  latest 2026-10-21" in p.stdout
      and "first_read_year        oldest 2012  latest 2026" in p.stdout and "collection_date        oldest 1884  latest 2026" in p.stdout, p.stdout[:600] + p.stderr[-300:])
p = env_run("cohort-summary", "--cohort", "public-v4", "--json")
js = json.loads(p.stdout)
check("cohort-summary --json is JSON", p.returncode == 0 and js["rows"] == 7227 and any(x["field"] == "collection_date" for x in js["dates"]))
p = env_run("cohort-summary", "--samples", str(SHEET))
check("cohort-summary on a sheet of your own", p.returncode == 0 and "7 isolates" in p.stdout and "region (" in p.stdout, p.stdout + p.stderr)
p = env_run("cohort-summary", "--cohort", "nope")
check("an unknown cohort is refused with the list", p.returncode == 2 and "available:" in p.stderr, p.stderr)
study = tmp / "ws"
script = tmp / "go.sh"
p = env_run("run", "--samples", str(SHEET), "--organism", "Escherichia", "--date-from", "2019", "--where", "read_depth_x >= 50", "--results-dir", str(study / "results"), "--write-script", str(script))
check("run --organism/--date-from/--where writes the filtered copy and points the run at it", p.returncode == 0 and (study / "results" / "mini.filtered.tsv").is_file()
      and "mini.filtered.tsv" in script.read_text(), p.stdout[-500:] + p.stderr[-500:])
check("the run says which isolates it keeps and why", "running 1 of 7 isolates" in p.stdout and "date field used: collection_date" in p.stdout, p.stdout)
check("the source sheet is untouched", SHEET.read_bytes().decode().endswith("".join(ROWS)))
p = env_run("run", "--samples", str(SHEET), "--organism", "Escherichia", "--max-isolates", "2", "--isolate-order", "file", "--results-dir", str(study / "r2"), "--write-script", str(script))
check("filters run before --max-isolates (2 of the 4 filtered rows)", "running 2 of 4 isolates of mini.filtered.tsv" in p.stdout, p.stdout)
p = env_run("run", "--samples", str(SHEET), "--organism", "Nothingella", "--results-dir", str(study / "r3"), "--write-script", str(script))
check("zero matches is a usage error with the counts, never an empty run", p.returncode == 2 and "0 of 7" in p.stderr and "match this filter alone" in p.stderr, p.stderr[-400:])
p = env_run("run", "--samples", str(SHEET), "--date-from", "tomorrow", "--results-dir", str(study / "r4"), "--write-script", str(script))
check("a bad date is a usage error", p.returncode == 2 and "YYYY" in p.stderr, p.stderr[-300:])
p = env_run("report", "--help")
check("report accepts the same filter options", all(f in p.stdout for f in ("--organism", "--date-from", "--where", "--include-missing", "--source-study")))
from plasbench import ui_schema  # noqa: E402
ok, msg = ui_schema.validate_argv(["run", "--cohort", "public-v4", "--organism", "Escherichia coli", "--organism", "Klebsiella", "--date-from", "2020", "--where", "read_depth_x >= 50", "--include-missing"])
check("the window's validator accepts the filter flags", ok, msg)

print("FAILED: " + ", ".join(FAILED) if FAILED else "all passed")
sys.exit(1 if FAILED else 0)
