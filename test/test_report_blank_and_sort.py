#!/usr/bin/env python3
"""The report's small rules: an undefined F1 is in no band and no mean (PB-010); column sorting uses the clicked column of its own table (PB-009); a map link with a
query opens its section (PB-011). The sort script runs under node against a tiny table when node is present."""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import build_html_report as report  # noqa: E402

FAILED = []


def check(name, ok, detail=""):
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        FAILED.append(name)


check("an undefined score is in no band", report.score_band(None) == "undefined")
source = (ROOT / "python" / "build_html_report.py").read_text(encoding="utf-8")
line = next(x for x in source.splitlines() if x.startswith("document.querySelectorAll('table.sortable th')"))
script = line.replace("{{", "{").replace("}}", "}")
layout = (ROOT / "assets" / "report" / "layout_script.html").read_text(encoding="utf-8")
check("routing drops the query before looking up the id", "getElementById(h.split('?')[0])" in layout)
node = shutil.which("node")
if not node:
    print("SKIP: node is not installed")
else:
    harness = """
const cell=t=>({innerText:t});
function table(rows){
  const body={rows:rows.map(r=>({cells:r.map(cell)})),appendChild(r){this.rows.splice(this.rows.indexOf(r),1);this.rows.push(r)}};
  const t={tBodies:[body],body,querySelectorAll:()=>heads};
  const heads=rows[0].map((_,i)=>({cellIndex:i,dataset:{},h:{},closest:()=>t,addEventListener(k,f){this.h[k]=f},setAttribute(){},removeAttribute(){}}));
  t.heads=heads;return t}
const first=table([['z','1'],['a','2']]), second=table([['b','0.9','x10'],['a','0.10','x2'],['c','-','x1']]);
const document={querySelectorAll:()=>[...first.heads,...second.heads]};
""" + script + """
const col=i=>second.body.rows.map(r=>r.cells[i].innerText).join(',');
second.heads[0].h.click(); if(col(0)!=='a,b,c') throw new Error('text column: '+col(0));
second.heads[2].h.click(); if(col(2)!=='x1,x2,x10') throw new Error('text with numbers: '+col(2));
second.heads[1].h.click(); if(col(1).indexOf('0.10,0.9')<0) throw new Error('number column: '+col(1));
"""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "sort.js"
        path.write_text(harness, encoding="utf-8")
        done = subprocess.run([node, str(path)], capture_output=True, text=True, timeout=120)
    check("sorting orders the clicked column of the second table", done.returncode == 0, done.stderr[-400:])
if FAILED:
    sys.exit("FAILED: " + ", ".join(FAILED))
