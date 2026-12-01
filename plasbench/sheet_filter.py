"""Choose which isolates of a cohort or sample sheet a run uses, by metadata (`plasbench run/report --organism ... --date-from ...`).

One engine, used by the command line (`plasbench run`, `report`, `cohort-summary`), by the window's "Filter isolates" step and by anything that
needs to split a sheet later (batching): `load_sheet()` reads a sheet, `filter_sheet()` applies a FilterSpec and returns the kept rows, the
per-filter counts and, when asked, writes the filtered COPY next to the results. The cohort file itself is never changed, so its lock still matches.

What a filter means
  * Every option is a filter; the filters are ANDed. Repeating one option (--organism A --organism B) is an OR inside that option.
  * A sheet without collection_date / country / host / isolation_source (public-v4 keeps them in cohorts/public-v4.lock.json) gets them from the
    cohort's lock, matched by sample_id; a column the sheet has itself always wins.
  * Dates may be partial: 2019 is the whole year, 2019-05 the whole month, 2019-05-17 one day. NCBI forms are read too (2019-06-01/2019-08-31 and
    2005/2009 ranges, 2022-10-24T13:30:11Z, 17-May-2019, May 2019). 'missing', 'not collected', 'not applicable', 'NA' and friends are no date. A row's date is
    a span (a year is 1 Jan to 31 Dec); a row matches --date-from/--date-to when its span overlaps the window, so an isolate recorded only as '2019'
    is kept by --date-from 2019-06 (it may well be from June) and dropped by --date-from 2020.
  * A row with a missing value in a filtered field is EXCLUDED and counted, unless --include-missing keeps it.
  * Zero rows after filtering is an error that says which filter removed what, never an empty run.

The filtered copy keeps every kept line exactly as written (like plasbench/sheet_limit.py), starts with `#` comment lines that record the filters and
their counts, and a machine-readable record `sheet_filter.json` is written beside it. Neither contains a time stamp: the same sheet and filters
give the same bytes.

Standard library only.
"""
from __future__ import annotations

import calendar
import csv
import datetime as _dt
import difflib
import hashlib
import json
import os
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

SCHEMA_VERSION = 1
RECORD_NAME = "sheet_filter.json"

# Columns the lock can supply when the sheet lacks them (cohort_info.info() joins the same ones).
LOCK_COLUMNS = ("country", "geo_loc_name", "host", "isolation_source", "collection_date")
DATE_FIELD_ORDER = ("collection_date", "truth_release_date", "first_read_year", "release_date")
DATE_NAME = re.compile(r"date|year", re.I)

# Text values that mean "nobody recorded this" (INSDC missing-value terms, NCBI's own, and what PlasBench cohorts write).
_MISSING_EXACT = {"", "na", "n/a", "nd", "none", "null", "nan", "unknown", "unspecified", "unavailable", "obscured", "-", "--", "?", "missing", "empty", "blank",
                  "restricted access", "unknown geography", "unclassified", "not recorded"}
_MISSING_PREFIX = ("missing", "not collected", "not applicable", "not available", "not provided", "not determined", "not recorded", "not reported", "unknown:")

# What the option --NAME looks at: (columns tried, how a value is compared, plain name for messages).
TEXT_FIELDS = {
    "organism": (("organism",), "organism", "organism"),
    "region": (("region", "africa_subregion"), "word", "region"),
    "country": (("country", "geo_loc_name", "source_country"), "word", "country"),
    "source_category": (("isolation_source_category", "isolation_source"), "word", "isolation source category"),
    "source_study": (("source_study", "bioproject"), "contains", "source study"),
    "technology": (("truth_technology", "assembly_sequencing_technology"), "word", "sequencing technology"),
}
TOP_FIELDS = (("organism", ("organism",)), ("region", ("region",)), ("country", ("country",)), ("isolation_source_category", ("isolation_source_category",)),
              ("source_study", ("source_study",)), ("truth_technology", ("truth_technology",)), ("truth_quality_tier", ("truth_quality_tier",)))


class FilterError(ValueError):
    """The filters cannot be used (bad option) or select nothing. .result holds the counts when the filters ran."""

    def __init__(self, message, result=None):
        super().__init__(message)
        self.result = result


# ------------------------------------------------------------------------------------------------------------------------ values

def is_missing(value) -> bool:
    v = " ".join(str(value if value is not None else "").split()).lower()
    return v in _MISSING_EXACT or v.startswith(_MISSING_PREFIX)


def _norm(value) -> str:
    return " ".join(str(value or "").replace("_", " ").split()).lower()


def _num(value):
    try:
        x = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    return x if x == x and x not in (float("inf"), float("-inf")) else None


_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
_MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_name) if m})
_ISO = re.compile(r"^(\d{4})(?:[-/.](\d{1,2})(?:[-/.](\d{1,2}))?)?(?:[T ]\d{1,2}:\d{2}.*)?$")
_COMPACT = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_DMY = re.compile(r"^(?:(\d{1,2})[-\s ]+)?([A-Za-z]{3,9})\.?,?[-\s ]+(?:(\d{1,2}),?[-\s ]+)?(\d{4})$")


def _span(year, month=None, day=None):
    """(first day, last day) of a possibly partial date; ValueError when it is not a real date."""
    if not 1800 <= year <= 2100:
        raise ValueError("year out of range")
    if month is None:
        return _dt.date(year, 1, 1), _dt.date(year, 12, 31)
    if not 1 <= month <= 12:
        raise ValueError("month out of range")
    if day is None:
        return _dt.date(year, month, 1), _dt.date(year, month, calendar.monthrange(year, month)[1])
    d = _dt.date(year, month, day)
    return d, d


def _one_date(text):
    text = text.strip()
    m = re.match(r"^(\d{4})\.0$", text)
    if m:
        text = m.group(1)
    m = _ISO.match(text)
    if m:
        y, mo, d = m.group(1), m.group(2), m.group(3)
        return _span(int(y), int(mo) if mo else None, int(d) if d else None)
    m = _COMPACT.match(text)
    if m:
        return _span(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    m = _DMY.match(text)
    if m and m.group(2).lower() in _MONTHS:
        day = m.group(1) or m.group(3)
        return _span(int(m.group(4)), _MONTHS[m.group(2).lower()], int(day) if day else None)
    raise ValueError("not a date")


def date_value(text):
    """('ok', (first, last)) | ('missing', None) | ('bad', None). A year is the span 1 Jan to 31 Dec; a range (2019-06-01/2019-08-31) the span between its ends."""
    if text is None or is_missing(text):
        return "missing", None
    text = str(text).strip()
    try:
        parts = text.split("/")
        if len(parts) == 2 and all(re.match(r"^\d{4}", p.strip()) for p in parts):
            try:
                a, b = _one_date(parts[0]), _one_date(parts[1])
                return "ok", (min(a[0], b[0]), max(a[1], b[1]))
            except ValueError:
                pass
        return "ok", _one_date(text)
    except ValueError:
        return "bad", None


def parse_date(text):
    """(first, last) of a date as people type it for --date-from/--date-to; ValueError with the accepted forms when it is not one."""
    kind, span = date_value(text)
    if kind != "ok":
        raise ValueError(f"'{text}' is not a date; use YYYY, YYYY-MM or YYYY-MM-DD (for example 2019, 2019-05, 2019-05-17)")
    return span


def _show(d):
    return d.isoformat()


# ------------------------------------------------------------------------------------------------------------------------ the spec

_WHERE_OP = re.compile(r"^\s*([^\s=!<>~]+)\s*(!=|>=|<=|==|!~|=|>|<|~)\s*(.*?)\s*$")
_WHERE_IN = re.compile(r"^\s*(\S+)\s+(not\s+in|in)\s+(.*?)\s*$", re.I)


def _unquote(s):
    s = s.strip()
    return s[1:-1] if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"" else s


def parse_where(text):
    """'COL OP VALUE' -> (column, op, value); op is one of = != >= <= > < ~ !~ in not-in (value of in / not-in is a list)."""
    s = str(text or "")
    m = _WHERE_OP.match(s)
    if m and m.group(1).lower() not in ("in", "not"):
        col, op, value = m.group(1), m.group(2), _unquote(m.group(3))
        return col, ("=" if op == "==" else op), value
    m = _WHERE_IN.match(s)
    if m:
        items = [_unquote(x) for x in m.group(3).split(",") if x.strip()]
        if not items:
            raise FilterError(f"--where \"{s}\": 'in' needs a comma-separated list, for example --where \"organism in Escherichia coli,Klebsiella\"")
        return m.group(1), ("!in" if m.group(2).lower().startswith("not") else "in"), items
    raise FilterError(f"--where \"{s}\" is not understood; write COLUMN OPERATOR VALUE with an operator from  =  !=  >=  <=  >  <  ~ (contains)  !~  in  not in "
                      "(for example --where \"read_depth_x >= 50\" or --where \"source_study ~ Zhou\")")


@dataclass
class FilterSpec:
    organism: list = field(default_factory=list)
    date_field: str = ""
    date_from: str = ""
    date_to: str = ""
    region: list = field(default_factory=list)
    country: list = field(default_factory=list)
    source_category: list = field(default_factory=list)
    source_study: list = field(default_factory=list)
    technology: list = field(default_factory=list)
    where: list = field(default_factory=list)
    include_missing: bool = False

    LISTS = ("organism", "region", "country", "source_category", "source_study", "technology", "where")

    @classmethod
    def from_args(cls, args):
        """From an argparse namespace (or any object with the option names as attributes)."""
        return cls.from_dict({k: getattr(args, k, None) for k in (*cls.LISTS, "date_field", "date_from", "date_to", "include_missing")})

    @classmethod
    def from_dict(cls, data):
        data = data or {}
        spec = cls()
        for key in cls.LISTS:
            value = data.get(key) or []
            if isinstance(value, str):
                value = [value]
            setattr(spec, key, [str(v).strip() for v in value if str(v).strip()])
        for key in ("date_field", "date_from", "date_to"):
            setattr(spec, key, str(data.get(key) or "").strip())
        spec.include_missing = bool(data.get("include_missing"))
        return spec

    def to_dict(self):
        out = {k: list(getattr(self, k)) for k in self.LISTS}
        out.update(date_field=self.date_field, date_from=self.date_from, date_to=self.date_to, include_missing=self.include_missing)
        return out

    def is_empty(self):
        return not (any(getattr(self, k) for k in self.LISTS) or self.date_from or self.date_to)

    def validate(self):
        """Raise FilterError for an option that can never work (a bad date, a malformed --where); sheet-dependent checks happen when the filters run."""
        for key in ("date_from", "date_to"):
            if getattr(self, key):
                try:
                    parse_date(getattr(self, key))
                except ValueError as exc:
                    raise FilterError(f"--{key.replace('_', '-')}: {exc}") from exc
        if self.date_from and self.date_to and parse_date(self.date_from)[0] > parse_date(self.date_to)[1]:
            raise FilterError(f"--date-from {self.date_from} is after --date-to {self.date_to}: the window is empty")
        if self.date_field and not (self.date_from or self.date_to):
            raise FilterError("--date-field needs --date-from and/or --date-to")
        for w in self.where:
            col, op, value = parse_where(w)
            if op not in ("in", "!in") and DATE_NAME.search(col) and op not in ("~", "!~") and not is_missing(value):
                try:
                    parse_date(value)
                except ValueError as exc:
                    raise FilterError(f"--where \"{w}\": {exc}") from exc
        return self

    def describe(self):
        """The filters as the options that would give them, one string each, in the order they are applied."""
        out = []
        for key in ("organism", "region", "country", "source_category", "source_study", "technology"):
            out += [f"--{key.replace('_', '-')} {v}" for v in getattr(self, key)]
        if self.date_from or self.date_to:
            out.insert(1 if self.organism else 0, " ".join(x for x in (f"--date-field {self.date_field}" if self.date_field else "",
                                                                       f"--date-from {self.date_from}" if self.date_from else "",
                                                                       f"--date-to {self.date_to}" if self.date_to else "") if x))
        out += [f'--where "{w}"' for w in self.where]
        if self.include_missing:
            out.append("--include-missing")
        return out

    def argv(self):
        """The command-line flags for this spec (for a window or a batch plan that starts `plasbench run`)."""
        out = []
        for key in ("organism", "region", "country", "source_category", "source_study", "technology", "where"):
            for v in getattr(self, key):
                out += [f"--{key.replace('_', '-')}", v]
        for key in ("date_field", "date_from", "date_to"):
            if getattr(self, key):
                out += [f"--{key.replace('_', '-')}", getattr(self, key)]
        if self.include_missing:
            out.append("--include-missing")
        return out


def add_filter_options(group):
    """The filter options of `plasbench run` and `report` (one place, so the window, the docs and the parser agree)."""
    group.add_argument("--organism", action="append", metavar="NAME", help="Run only isolates of this organism: a species ('Escherichia coli'), a genus ('Klebsiella'), an abbreviation ('E. coli') or a prefix with * ('Kleb*'); "
                                                                         "case-insensitive; repeat for several (any of them). Filters are applied before --independent-truth-only and --max-isolates.")
    group.add_argument("--date-field", metavar="COLUMN", help="Which date --date-from/--date-to use: collection_date, truth_release_date, first_read_year, release_date or any date column of the sheet. "
                                                              "Default: the first of those that dates at least half the rows; the run says which.")
    group.add_argument("--date-from", metavar="DATE", help="Keep isolates dated on or after this: YYYY, YYYY-MM or YYYY-MM-DD (2019 means from 1 January 2019). A partial date in the sheet counts as its whole year or month.")
    group.add_argument("--date-to", metavar="DATE", help="Keep isolates dated on or before this: YYYY, YYYY-MM or YYYY-MM-DD (2019 means up to 31 December 2019).")
    group.add_argument("--region", action="append", metavar="TEXT", help="Keep isolates of this region (public-v4: 'Western Europe', 'Africa', ...); repeat for several.")
    group.add_argument("--country", action="append", metavar="TEXT", help="Keep isolates from this country (from the sheet, or the cohort lock's geo_loc_name); repeat for several.")
    group.add_argument("--source-category", action="append", metavar="TEXT", help="Keep isolates of this isolation-source category ('Human clinical', 'Environmental', 'Food', 'Animal'); repeat for several.")
    group.add_argument("--source-study", action="append", metavar="TEXT", help="Keep isolates whose source_study or BioProject contains this text; repeat for several.")
    group.add_argument("--technology", action="append", metavar="TEXT", help="Keep isolates whose reference was made with this technology (hybrid, long_read, or text of the sequencing platform); repeat for several.")
    group.add_argument("--where", action="append", metavar="'COLUMN OP VALUE'", help="Any column: OP is = != >= <= > < ~ (contains) !~ in (comma list) not in; numbers and dates are compared as such. "
                                                                                      "Example: --where \"read_depth_x >= 50\". 'COLUMN = missing' selects isolates with no value. Repeat to AND several.")
    group.add_argument("--include-missing", action="store_true", help="Keep isolates whose value is missing in a filtered field (by default they are dropped and counted).")


def has_filters(args) -> bool:
    return not FilterSpec.from_args(args).is_empty()


# ------------------------------------------------------------------------------------------------------------------------ reading a sheet

@dataclass
class Sheet:
    path: Path
    sha256: str
    comments: list
    header: str                  # the header line, as written
    columns: list                # columns of the sheet itself
    lines: list                  # data lines, as written (with their line ends)
    records: list                # one dict per data line: sheet columns, plus lock-supplied columns the sheet lacks
    lock_columns: list = field(default_factory=list)    # columns that came from the lock
    lock_path: str = ""
    lock_matched: int = 0
    eol: str = "\n"

    @property
    def all_columns(self):
        return list(self.columns) + [c for c in self.lock_columns if c not in self.columns]


def _split_lines(text):
    return [ln for ln in re.split(r"(?<=\n)", text) if ln]


def _lock_for(path: Path, lock_path=None):
    candidates = [Path(lock_path)] if lock_path else [path.with_name(path.stem + ".lock.json"), path.with_name(path.stem.split(".")[0] + ".lock.json")]
    for c in candidates:
        if c.is_file():
            try:
                data = json.loads(c.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(data, dict) and isinstance(data.get("evidence"), list):
                return c, data
    return None, None


def _country(geo):
    return (geo or "").split(":")[0].strip()


def load_sheet(path, lock_path=None, use_lock=True) -> Sheet:
    """Read a sample sheet exactly (comment and blank lines skipped, data lines kept as written) and join the cohort lock for the fields the sheet lacks."""
    path = Path(path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise FilterError(f"cannot read the sample sheet {path}: {exc}") from exc
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise FilterError(f"the sample sheet {path} is not UTF-8 text: {exc}") from exc
    comments, header, lines = [], None, []
    for line in _split_lines(text):
        if not line.strip() or line.lstrip().startswith("#"):
            if header is None and line.strip():
                comments.append(line.strip().lstrip("#").strip())
            continue
        if header is None:
            header = line
        else:
            lines.append(line)
    if header is None:
        raise FilterError(f"the sample sheet {path} has no header row")
    columns = next(csv.reader([header.rstrip("\r\n")], delimiter="\t"))
    records = []
    for ln in lines:
        cells = next(csv.reader([ln.rstrip("\r\n")], delimiter="\t"))
        records.append({c: (cells[i] if i < len(cells) else "") for i, c in enumerate(columns)})
    sheet = Sheet(path, hashlib.sha256(raw).hexdigest(), comments, header, columns, lines, records, eol="\r\n" if header.endswith("\r\n") else "\n")
    if use_lock:
        lp, lock = _lock_for(path, lock_path)
        if lock:
            evidence = {e.get("sample_id"): e for e in lock["evidence"] if isinstance(e, dict)}
            want = [c for c in LOCK_COLUMNS if c not in columns]
            sheet.lock_path = str(lp)
            sheet.lock_columns = want
            for r in records:
                e = evidence.get(r.get("sample_id"))
                if e is not None:
                    sheet.lock_matched += 1
                a = (e or {}).get("assembly") or {}
                extra = {"geo_loc_name": a.get("geo_loc_name", ""), "country": _country(a.get("geo_loc_name", "")), "host": a.get("host", ""),
                         "isolation_source": a.get("isolation_source", ""), "collection_date": a.get("collection_date", "")}
                for c in want:
                    r[c] = extra[c]
    if "country" not in sheet.all_columns and "geo_loc_name" in sheet.all_columns:      # derived, so --country works on an enriched sheet
        sheet.lock_columns.append("country")
        for r in records:
            r["country"] = _country(r.get("geo_loc_name", ""))
    return sheet


# ------------------------------------------------------------------------------------------------------------------------ matching

def organism_match(value, term) -> bool:
    """Case-insensitive: the species exactly, a genus or species prefix at a word boundary ('Klebsiella' matches 'Klebsiella pneumoniae'), an abbreviation
    ('E. coli' matches 'Escherichia coli'), or a raw prefix when the term ends with '*' ('Kleb*')."""
    v, t = _norm(value), _norm(term)
    if not t:
        return False
    if t.endswith("*"):
        return v.startswith(t[:-1].rstrip())
    if v == t or v.startswith(t + " "):
        return True
    m = re.fullmatch(r"([a-z])\.\s*([a-z][a-z .-]*)", t)
    if m:
        parts = v.split(" ", 1)
        if len(parts) == 2 and parts[0].startswith(m.group(1)):
            rest = m.group(2).strip()
            return parts[1] == rest or parts[1].startswith(rest + " ")
    return False


def _word_match(value, term) -> bool:
    v, t = _norm(value), _norm(term)
    return bool(t) and (v == t or re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", v) is not None)


def _contains_match(value, term) -> bool:
    return bool(_norm(term)) and _norm(term) in _norm(value)


_MATCHERS = {"organism": organism_match, "word": _word_match, "contains": _contains_match}


def _overlaps(span, lo, hi):
    return (hi is None or span[0] <= hi) and (lo is None or span[1] >= lo)


# ------------------------------------------------------------------------------------------------------------------------ steps

@dataclass
class Step:
    label: str                   # the option(s) as typed
    kind: str                    # organism | date | text | where
    test: object                 # record -> 'match' | 'nomatch' | 'missing' | 'bad'
    detail: str = ""


def pick_date_field(sheet, requested=""):
    """(column, why). A requested column must exist; otherwise the first of collection_date, truth_release_date, first_read_year, release_date that dates
    at least half the rows, else the one that dates the most."""
    cols = sheet.all_columns
    if requested:
        if requested in cols:
            return requested, "as requested"
        near = difflib.get_close_matches(requested, cols, 3)
        raise FilterError(f"--date-field {requested}: the sheet has no such column" + (f" (did you mean {', '.join(near)}?)" if near else "") +
                          f"; date-like columns here: {', '.join(c for c in cols if DATE_NAME.search(c)) or 'none (try `plasbench enrich-sheet`)'}")
    cands = [c for c in DATE_FIELD_ORDER if c in cols]
    if not cands:
        raise FilterError("this sheet has no date column (looked for " + ", ".join(DATE_FIELD_ORDER) + "), so --date-from/--date-to cannot be used; "
                          "`plasbench enrich-sheet --samples FILE` fetches collection and release dates from NCBI")
    dated = {c: sum(1 for r in sheet.records if date_value(r.get(c))[0] == "ok") for c in cands}
    for c in cands:
        if dated[c] * 2 >= len(sheet.records):
            return c, f"first of {', '.join(cands)} that dates at least half of the rows ({dated[c]} of {len(sheet.records)})"
    best = max(cands, key=lambda c: (dated[c], -cands.index(c)))
    return best, f"the date column with the most dated rows ({dated[best]} of {len(sheet.records)})"


def _text_step(name, terms, sheet):
    cols, mode, plain = TEXT_FIELDS[name]
    present = [c for c in cols if c in sheet.all_columns]
    flag = "--" + name.replace("_", "-")
    if not present:
        raise FilterError(f"{flag}: this sheet has no {' or '.join(cols)} column, so isolates cannot be chosen by {plain}"
                          + ("; `plasbench enrich-sheet --samples FILE` can add country, host and source from NCBI" if name in ("country", "source_category") else ""))
    match = _MATCHERS[mode]
    literal_missing = [t for t in terms if is_missing(t)]

    def test(rec):
        values = [rec.get(c, "") for c in present]
        real = [v for v in values if not is_missing(v)]
        literal = any(_norm(t) == _norm(v) for v in values for t in literal_missing)      # --source-category unclassified asks for exactly that value
        if real:
            return "match" if literal or any(match(v, t) for v in real for t in terms) else "nomatch"
        return "match" if literal else "missing"
    return Step(f"{flag} " + " | ".join(terms), "organism" if name == "organism" else "text", test, f"column {' / '.join(present)}")


def _date_step(spec, sheet):
    col, why = pick_date_field(sheet, spec.date_field)
    lo = parse_date(spec.date_from)[0] if spec.date_from else None
    hi = parse_date(spec.date_to)[1] if spec.date_to else None

    def test(rec):
        kind, span = date_value(rec.get(col))
        if kind != "ok":
            return "missing" if kind == "missing" else "bad"
        return "match" if _overlaps(span, lo, hi) else "nomatch"
    label = "date " + col + " " + (f"from {spec.date_from} " if lo else "") + (f"to {spec.date_to}" if hi else "")
    return Step(label.strip(), "date", test, f"{col} ({why})")


def _where_step(text, sheet):
    col, op, value = parse_where(text)
    cols = sheet.all_columns
    if col not in cols:
        ci = [c for c in cols if c.lower() == col.lower()]
        if len(ci) == 1:
            col = ci[0]
        else:
            near = difflib.get_close_matches(col, cols, 3, 0.5)
            raise FilterError(f"--where \"{text}\": the sheet has no column '{col}'" + (f" (did you mean {', '.join(near)}?)" if near else "") + f". Columns: {', '.join(cols)}")
    is_date = bool(DATE_NAME.search(col)) and op not in ("~", "!~")
    values = value if isinstance(value, list) else [value]
    missing_words = {"missing", "na", "n/a", "null", "empty", "blank", ""}
    want_missing = any(v.strip().lower() in missing_words for v in values) and op in ("=", "!=", "in", "!in")
    negate_in = op in ("!=", "!in")

    def one(raw, v):
        """Does the cell raw equal value v (op '=' semantics)?  None when not comparable."""
        if is_date:
            k, span = date_value(raw)
            if k != "ok":
                return None
            lo, hi = parse_date(v)
            return _overlaps(span, lo, hi)
        a, b = _num(raw), _num(v)
        if a is not None and b is not None:
            return a == b
        return _norm(raw) == _norm(v)

    def test(rec):
        raw = rec.get(col, "")
        absent = is_missing(raw)
        if want_missing and op in ("=", "!=", "in", "!in"):
            if absent:
                return "nomatch" if negate_in else "match"
            real = [v for v in values if v.strip().lower() not in missing_words]
            if not real:
                return "match" if negate_in else "nomatch"
        else:
            real = values
        if absent:
            return "missing"
        if op in ("=", "!=", "in", "!in"):
            results = [one(raw, v) for v in real]
            if all(r is None for r in results):
                return "bad"
            hit = any(r for r in results)
            return "match" if hit != negate_in else "nomatch"
        if op in ("~", "!~"):
            hit = _norm(value) in _norm(raw)
            return "match" if hit == (op == "~") else "nomatch"
        # ordered comparison
        if is_date:
            k, span = date_value(raw)
            if k != "ok":
                return "bad"
            lo, hi = parse_date(value)
            hit = {">": span[0] > hi, ">=": span[1] >= lo, "<": span[1] < lo, "<=": span[0] <= hi}[op]
            return "match" if hit else "nomatch"
        a, b = _num(raw), _num(value)
        if a is not None and b is not None:
            hit = {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[op]
        elif b is None:       # a text bound: compare text
            x, y = _norm(raw), _norm(value)
            hit = {">": x > y, ">=": x >= y, "<": x < y, "<=": x <= y}[op]
        else:
            return "bad"
        return "match" if hit else "nomatch"
    shown = ",".join(values) if isinstance(value, list) else value
    return Step(f"--where {col} {op.replace('!in', 'not in')} {shown}", "where", test, f"column {col}" + (" (dates)" if is_date else ""))


def compile_steps(spec: FilterSpec, sheet: Sheet):
    spec.validate()
    steps = []
    if spec.organism:
        steps.append(_text_step("organism", spec.organism, sheet))
    if spec.date_from or spec.date_to:
        steps.append(_date_step(spec, sheet))
    for name in ("region", "country", "source_category", "source_study", "technology"):
        if getattr(spec, name):
            steps.append(_text_step(name, getattr(spec, name), sheet))
    steps += [_where_step(w, sheet) for w in spec.where]
    return steps


# ------------------------------------------------------------------------------------------------------------------------ applying

@dataclass
class FilterResult:
    source: Path
    total: int
    kept: int
    steps: list                  # one dict per filter, in the order applied
    date_field: str = ""
    path: Path | None = None     # the filtered copy, when one was written
    record: Path | None = None   # sheet_filter.json
    rows: list = field(default_factory=list)          # kept data lines, as written
    sample_ids: list = field(default_factory=list)
    spec: FilterSpec = field(default_factory=FilterSpec)
    lock: dict = field(default_factory=dict)

    def to_dict(self):
        return {"source": str(self.source), "total": self.total, "kept": self.kept, "steps": self.steps, "date_field": self.date_field,
                "filters": self.spec.to_dict(), "lock": self.lock}


def apply_filters(sheet: Sheet, spec: FilterSpec):
    """Run the filters over a loaded sheet. Returns (kept row indexes, step stats, date field); never writes anything and never raises for an empty result."""
    steps = compile_steps(spec, sheet)
    alive = list(range(len(sheet.records)))
    stats, date_field = [], ""
    for st in steps:
        if st.kind == "date":
            date_field = st.detail.split(" ")[0]
        outcomes = {i: st.test(sheet.records[i]) for i in range(len(sheet.records))}
        n_in = len(alive)
        keep, dropped_missing, dropped_nomatch, kept_missing, bad = [], 0, 0, 0, 0
        for i in alive:
            o = outcomes[i]
            if o == "match":
                keep.append(i)
            elif o in ("missing", "bad"):
                bad += o == "bad"
                if spec.include_missing:
                    keep.append(i)
                    kept_missing += 1
                else:
                    dropped_missing += 1
            else:
                dropped_nomatch += 1
        stats.append({"filter": st.label, "detail": st.detail, "in": n_in, "kept": len(keep), "dropped": n_in - len(keep),
                      "dropped_no_match": dropped_nomatch, "dropped_missing": dropped_missing, "kept_missing": kept_missing, "unparseable": bad,
                      "alone_matches": sum(1 for o in outcomes.values() if o == "match"),
                      "alone_missing": sum(1 for o in outcomes.values() if o in ("missing", "bad"))})
        alive = keep
    return alive, stats, date_field


def explain(stats, total, include_missing=False):
    """Plain lines for the per-filter counts."""
    lines = []
    for s in stats:
        what = f"{s['filter']}: kept {s['kept']} of {s['in']}"
        bits = []
        if s["dropped_no_match"]:
            bits.append(f"{s['dropped_no_match']} did not match")
        if s["dropped_missing"]:
            bits.append(f"{s['dropped_missing']} dropped for a missing value" + (f" ({s['unparseable']} unreadable)" if s["unparseable"] else ""))
        if s["kept_missing"]:
            bits.append(f"{s['kept_missing']} kept with a missing value (--include-missing)")
        lines.append(what + (" (" + "; ".join(bits) + ")" if bits else ""))
    return lines


def _zero_message(stats, total, sheet, spec):
    lines = [f"No isolate of {sheet.path.name} matches the filters: 0 of {total}."]
    for s in stats:
        lines.append(f"  {s['filter']}: {s['alone_matches']} of {total} match this filter alone; {s['alone_missing']} have no usable value"
                     f" ({s['detail']})")
    lines += ["  " + ln for ln in explain(stats, total, spec.include_missing)]
    hint = []
    if any(s["alone_missing"] for s in stats) and not spec.include_missing:
        hint.append("--include-missing keeps isolates whose value is missing")
    hint.append("`plasbench cohort-summary` lists the values and dates this sheet has")
    return "\n".join(lines) + "\nTry: " + "; ".join(hint) + "."


def _atomic_write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def filter_sheet(source, spec: FilterSpec, dest_dir=None, lock_path=None, sheet: Sheet | None = None) -> FilterResult:
    """Apply `spec` to the sheet at `source`.

    dest_dir=None only counts (the window's live preview, batching plans); with a folder it writes `<stem>.filtered.tsv` (every kept line exactly as written,
    after `#` comment lines that say which filters and counts) and `sheet_filter.json` there. An empty spec returns every row and writes nothing.
    Zero rows left raises FilterError (its .result has the counts) and writes nothing."""
    sheet = sheet or load_sheet(source, lock_path)
    spec = FilterSpec.from_dict(spec.to_dict())
    if spec.is_empty():
        return FilterResult(sheet.path, len(sheet.records), len(sheet.records), [], rows=list(sheet.lines), spec=spec,
                            sample_ids=[r.get("sample_id", "") for r in sheet.records], lock=_lock_info(sheet))
    alive, stats, date_field = apply_filters(sheet, spec)
    result = FilterResult(sheet.path, len(sheet.records), len(alive), stats, date_field, rows=[sheet.lines[i] for i in alive], spec=spec,
                          sample_ids=[sheet.records[i].get("sample_id", "") for i in alive], lock=_lock_info(sheet))
    if not alive:
        raise FilterError(_zero_message(stats, len(sheet.records), sheet, spec), result)
    if dest_dir is not None:
        dest = Path(dest_dir)
        out = dest / f"{sheet.path.stem}.filtered{sheet.path.suffix or '.tsv'}"
        eol = sheet.eol
        head = [f"# PlasBench filters: {len(alive)} of {len(sheet.records)} isolates of {sheet.path.name} (sha256 {sheet.sha256})."]
        head += [f"# filter {i}: {ln}" for i, ln in enumerate(explain(stats, len(sheet.records)), 1)]
        if spec.include_missing:
            head.append("# --include-missing: isolates with a missing value in a filtered field were kept.")
        if sheet.lock_columns and sheet.lock_path:
            head.append(f"# Fields not in the sheet ({', '.join(sheet.lock_columns)}) were read from {Path(sheet.lock_path).name}.")
        body = "".join(head[i] + eol for i in range(len(head))) + (sheet.header if sheet.header.endswith("\n") else sheet.header + eol)
        body += "".join(r if r.endswith("\n") else r + eol for r in result.rows)
        _atomic_write(out, body.encode("utf-8"))
        record = {"schema_version": SCHEMA_VERSION, "source": str(sheet.path), "source_sha256": sheet.sha256, "filters": spec.to_dict(),
                  "options": spec.describe(), "date_field": date_field, "include_missing": spec.include_missing, "total": result.total,
                  "kept": result.kept, "steps": stats, "lock": result.lock, "copy": str(out),
                  "copy_sha256": hashlib.sha256(out.read_bytes()).hexdigest(), "kept_sample_ids_sha256": hashlib.sha256("\n".join(result.sample_ids).encode()).hexdigest()}
        rec_path = dest / RECORD_NAME
        _atomic_write(rec_path, (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        result.path, result.record = out, rec_path
    return result


def _lock_info(sheet):
    return {"path": sheet.lock_path, "columns": list(sheet.lock_columns), "matched": sheet.lock_matched} if sheet.lock_path else {}


def apply_cli(args, source_sheet, dest_dir):
    """The run/report hook: filter `source_sheet` by the options in `args`, print what happened and return the FilterResult (path is the copy, None when no
    filter was given). Raises FilterError with a plain message; the caller turns it into a usage error."""
    spec = FilterSpec.from_args(args)
    if spec.is_empty():
        return None
    res = filter_sheet(source_sheet, spec, dest_dir)
    name = Path(source_sheet).name
    print(f"[plasbench] filters: running {res.kept} of {res.total} isolates of {name} (copy: {res.path})")
    if res.date_field:
        print(f"[plasbench]   date field used: {res.date_field}")
    for ln in explain(res.steps, res.total, spec.include_missing):
        print(f"[plasbench]   {ln}")
    if res.lock.get("columns"):
        print(f"[plasbench]   {', '.join(res.lock['columns'])} read from {Path(res.lock['path']).name}")
    return res


# ------------------------------------------------------------------------------------------------------------------------ summary

def summarize(sheet: Sheet, top=8) -> dict:
    """What a sheet holds for choosing isolates: per date-like field the oldest and latest value, how many are missing; top values of the usual fields."""
    n = len(sheet.records)
    dates = []
    for c in sheet.all_columns:
        if not DATE_NAME.search(c):
            continue
        spans, missing, bad = [], 0, 0
        for r in sheet.records:
            k, span = date_value(r.get(c))
            if k == "ok":
                spans.append((span, str(r.get(c)).strip()))
            else:
                missing += k == "missing"
                bad += k == "bad"
        entry = {"field": c, "source": "cohort lock" if c in sheet.lock_columns else "sheet", "n_dated": len(spans), "n_missing": missing, "n_unparseable": bad,
                 "oldest": None, "latest": None}
        if spans:
            old = min(spans, key=lambda s: s[0][0])
            new = max(spans, key=lambda s: s[0][1])
            entry["oldest"] = {"value": old[1], "date": _show(old[0][0])}
            entry["latest"] = {"value": new[1], "date": _show(new[0][1])}
        dates.append(entry)
    tops = {}
    for name, cols in TOP_FIELDS:
        col = next((c for c in cols if c in sheet.all_columns), None)
        if col is None:
            continue
        cnt = Counter((r.get(col) or "").strip() for r in sheet.records)
        blank = lambda k: is_missing(k) and k.strip().lower() not in ("unclassified", "unknown geography")   # noqa: E731 - these two are values people filter on
        miss = sum(v for k, v in cnt.items() if blank(k))
        rows = [{"value": k, "n": v} for k, v in sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0])) if not blank(k)]
        tops[name] = {"column": col, "distinct": len(rows), "n_missing": miss, "top": rows[:top], "all": rows}
    best = None
    try:
        best = pick_date_field(sheet)[0] if sheet.records else None
    except FilterError:
        pass
    return {"sheet": str(sheet.path), "rows": n, "columns": sheet.all_columns, "lock": _lock_info(sheet), "dates": dates, "default_date_field": best, "values": tops}


def format_summary(s, top=8) -> str:
    out = [f"{Path(s['sheet']).name}: {s['rows']} isolates, {len(s['columns'])} columns"]
    if s["lock"]:
        out.append(f"  cohort lock {Path(s['lock']['path']).name} joined ({s['lock']['matched']} of {s['rows']} isolates; supplies {', '.join(s['lock']['columns']) or 'nothing the sheet lacks'})")
    out.append("")
    if s["dates"]:
        out.append("Dates (oldest / latest; a partial date counts as its whole year or month):")
        for d in s["dates"]:
            span = f"oldest {d['oldest']['value']}  latest {d['latest']['value']}" if d["oldest"] else "no readable dates"
            out.append(f"  {d['field']:<22} {span}   dated {d['n_dated']}, missing {d['n_missing']}" + (f", unreadable {d['n_unparseable']}" if d["n_unparseable"] else "")
                       + (f"   [{d['source']}]" if d["source"] != "sheet" else ""))
        if s["default_date_field"]:
            out.append(f"  --date-from/--date-to use {s['default_date_field']} unless --date-field says otherwise")
    else:
        out.append("No date columns: `plasbench enrich-sheet --samples FILE` can fetch collection and release dates from NCBI.")
    for name, t in s["values"].items():
        out.append("")
        out.append(f"{name} ({t['distinct']} values, {t['n_missing']} missing):")
        for v in t["top"][:top]:
            out.append(f"  {v['n']:>6}  {v['value']}")
        if t["distinct"] > top:
            out.append(f"  ... {t['distinct'] - top} more")
    return "\n".join(out)


def cohort_summary_command(args, root) -> int:
    """plasbench cohort-summary [--cohort NAME | --samples FILE] [--json]"""
    if args.cohort and args.samples:
        print("[plasbench] ERROR: give --cohort or --samples, not both", file=sys.stderr)
        return 2
    if args.cohort:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.cohort):
            print(f"[plasbench] ERROR: '{args.cohort}' is not a cohort name", file=sys.stderr)
            return 2
        path = Path(root) / "cohorts" / f"{args.cohort}.tsv"
        if not path.is_file():
            have = sorted(p.stem for p in (Path(root) / "cohorts").glob("*.tsv") if not p.stem.endswith(".accessions"))
            print(f"[plasbench] ERROR: no cohort '{args.cohort}' ({path} not found); available: {', '.join(have) or 'none'}", file=sys.stderr)
            return 2
    else:
        path = Path(args.samples or Path(root) / "config" / "accessions.tsv")
    try:
        s = summarize(load_sheet(path))
    except FilterError as exc:
        print(f"[plasbench] ERROR: {exc}", file=sys.stderr)
        return 2
    if args.json:
        for t in s["values"].values():
            t.pop("all", None)
        print(json.dumps(s, indent=2))
    else:
        print(format_summary(s))
    return 0
