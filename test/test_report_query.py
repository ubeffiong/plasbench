#!/usr/bin/env python3
"""The command bar's query language: the Python twin and the JavaScript one give the same answer on the same cases, and neither can run code.

The JavaScript is the text of assets/report/models_kit.html, run in Node inside a sandbox with no document, so only the two pure functions (parse, matches) are
exercised here; the bar itself is driven by the browser test. Node is needed for the parity half; without it that half says so and is skipped (never reported as passed).
Standard library only.
"""
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import report_query as rq  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:400]}")
    ok &= bool(good)


ROWS = [{"stratum": "all", "heldout_units": "250", "observed_coverage": "0.94", "status": "ok"},
        {"stratum": "Escherichia", "heldout_units": "40", "observed_coverage": "", "status": "withheld"},
        {"stratum": "Klebsiella", "heldout_units": "1e2", "observed_coverage": "0.9", "status": "ok"}]
CASES = ["", "stratum = all", "STRATUM = ALL", "heldout_units >= 100", "heldout_units < 100 and status = withheld", "observed_coverage < 1", "observed_coverage >= 0",
         "stratum ~ ella", "status != ok", "heldout_units = 100", "nope = 1", "stratum", "stratum = a AND status = ok", "heldout_units > abc", "stratum = all or status = ok", "__import__('os') = 1"]


def py(case):
    p = rq.parse(case)
    if not p["ok"]:
        return {"ok": False}
    return {"ok": True, "rows": [i for i, r in enumerate(ROWS) if rq.matches(p["clauses"], r)]}


print("the Python grammar")
check("an empty query keeps every row", py("")["rows"] == [0, 1, 2])
check("column names ignore case", py("STRATUM = ALL")["rows"] == [0])
check("numbers compare as numbers, including 1e2", py("heldout_units >= 100")["rows"] == [0, 2])
check("a blank never satisfies a number test (not zero)", py("observed_coverage < 1")["rows"] == [0, 2] and py("observed_coverage >= 0")["rows"] == [0, 2])
check("a number test against text matches nothing", py("heldout_units > abc")["rows"] == [])
check("!= and ~ work on text", py("status != ok")["rows"] == [1] and py("stratum ~ ella")["rows"] == [2])
check("two clauses are both required; AND in any case", py("stratum = a AND status = ok")["rows"] == [] and py("heldout_units < 100 and status = withheld")["rows"] == [1])
check("an unknown column matches nothing", py("nope = 1")["rows"] == [])
check("a clause without an operator, and 'or', are errors not guesses", not py("stratum")["ok"] and not py("stratum = all or status = ok")["ok"] and not py("not stratum = all")["ok"])
check("code in a query is only text to compare", not py("__import__('os') = 1")["ok"])

print("the JavaScript twin")
node = shutil.which("node")
if not node:
    print("  skip  Node is not installed: the parity half did not run")
else:
    kit = open(os.path.join(ROOT, "assets", "report", "models_kit.html"), encoding="utf-8").read()
    script = re.search(r"<script>(.*)</script>", kit, re.S).group(1)
    harness = ("const vm=require('vm');const w={};const doc={addEventListener(){},getElementById(){return null;}};"
               "vm.runInNewContext(%s,{window:w,document:doc,navigator:{},location:{hash:''},history:{},CustomEvent:function(){},Blob:function(){}});"
               "const rows=%s,cases=%s;const out=cases.map(c=>{const p=w.pbQuery.parse(c);if(!p.ok)return{ok:false};return{ok:true,rows:rows.map((r,i)=>w.pbQuery.matches(p.clauses,r)?i:-1).filter(i=>i>=0)};});"
               "console.log(JSON.stringify(out));" % (json.dumps(script), json.dumps(ROWS), json.dumps(CASES)))
    res = subprocess.run([node, "-e", harness], capture_output=True, text=True, timeout=60)
    check("the kit script loads without a page", res.returncode == 0, res.stderr)
    if res.returncode == 0:
        js = json.loads(res.stdout.strip().splitlines()[-1])
        for case, a in zip(CASES, js):
            check("same answer in both: %r" % case, a == py(case), (a, py(case)))

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
