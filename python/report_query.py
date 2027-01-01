#!/usr/bin/env python3
"""
report_query.py -- the small query language of the report's command bar, in Python, beside its twin in assets/report/models_kit.html (the browser runs the
JavaScript one; test/test_report_query.py runs both on the same cases and requires the same answers).

  clause    column OP value        OP is one of  =  !=  <  <=  >  >=  ~ (contains)
  query     clause [and clause ...]     ("and" in any case; there is no "or", no brackets, no function call)

A column is matched by its header text, ignoring case. < <= > >= compare numbers only; a blank or non-numeric cell never matches them (a blank is not a zero).
= and != compare numbers when both sides are numbers and text (ignoring case) otherwise; ~ is a case-insensitive substring test. Nothing is evaluated: the text
is split and compared, so a query cannot run code.

  parse(text)            -> {"ok": True, "clauses": [(column, op, value), ...]} or {"ok": False, "error": "..."}
  matches(clauses, row)  -> True when every clause holds for the row (a dict of column -> cell text)
Standard library only.
"""
import re

OPS = ["<=", ">=", "!=", "=", "<", ">", "~"]
CLAUSE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_ ]*?)\s*(<=|>=|!=|=|<|>|~)\s*(.+?)\s*$")
NUMBER = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")


def _num(text):
    text = (text or "").strip()
    return float(text) if NUMBER.match(text) else None


def parse(text):
    text = (text or "").strip()
    if not text:
        return {"ok": True, "clauses": []}
    out = []
    if re.search(r"(^|\s)(or|not)\s", text, flags=re.I) and not re.search(r"~\s*[^=<>!~]*(^|\s)(or|not)\s", text, flags=re.I):
        return {"ok": False, "error": "only 'and' is supported; 'or' and 'not' are not (use != for not equal)"}
    for part in re.split(r"\s+and\s+", text, flags=re.I):
        m = CLAUSE.match(part)
        if not m:
            return {"ok": False, "error": "cannot read '%s': write column, an operator (= != < <= > >= ~) and a value" % part.strip()}
        out.append((m.group(1).strip().lower(), m.group(2), m.group(3).strip()))
    return {"ok": True, "clauses": out}


def matches(clauses, row):
    cells = {str(k).strip().lower(): v for k, v in row.items()}
    for col, op, value in clauses:
        if col not in cells:
            return False
        cell = "" if cells[col] is None else str(cells[col]).strip()
        a, b = _num(cell), _num(value)
        if op in ("<", "<=", ">", ">="):
            if a is None or b is None:
                return False
            ok = {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]
        elif op == "~":
            ok = value.lower() in cell.lower()
        else:
            same = (a == b) if (a is not None and b is not None) else (cell.lower() == value.lower())
            ok = same if op == "=" else not same
        if not ok:
            return False
    return True
