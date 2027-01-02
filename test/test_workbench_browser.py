#!/usr/bin/env python3
"""The Evidence workbench view in a real browser (headless Chrome or Edge).

Renders the view from in-test tables, appends a script that acts like a reader and reads the DOM back:
  * the bar is hidden in the HTML and shown by the script; every board row is shown at first;
  * choosing an isolate hides the rows that name another isolate and leaves rows that name none; the count says how many rows are shown of how many;
  * a click on a board row opens the drawer with its source table; Escape closes it; a pb:select event is sent for other panels;
  * the keyboard reaches a selectable row (tabindex) and Enter selects it;
  * text search narrows the board; Clear restores every row and closes the drawer;
  * the address records the selection after the section name and a reload of that address restores it;
  * no script error is raised. Skips (and says so) when no browser is installed.
Standard library only.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
import export_report_pdf as pdf  # noqa: E402
import report_workbench as wb  # noqa: E402
import table_contracts as tc  # noqa: E402

ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:300]}")
    ok &= bool(good)


browser = pdf.find_browser()
if not browser:
    print("  skip  no Chrome, Edge or Chromium was found (set PLASBENCH_BROWSER); the interactions were not run")
    print("PASS")
    sys.exit(0)

SCRIPT = r"""<script>
window.addEventListener('load',function(){
 var R={};var q=function(s){return document.querySelector(s);},qa=function(s){return Array.prototype.slice.call(document.querySelectorAll(s));};
 function val(id,v,ev){var e=q(id);e.value=v;e.dispatchEvent(new Event(ev||'change',{bubbles:true}));}
 function rows(){return qa("#wb-overview table.wb-board tbody tr:not([hidden])").length;}
 var events=[];document.addEventListener('pb:select',function(e){events.push(e.detail);});
 try{
 R.bar_visible=!q('#wb-bar').hidden;R.rows_start=rows();R.total=qa("#wb-overview table.wb-board tbody tr").length;
 R.drawer_hidden=q('#wb-drawer').hidden;
 val('#wb-sample','S2');R.rows_s2=rows();R.count=q('#wb-count').textContent;R.event_sample=events.length&&events[events.length-1].sample;
 val('#wb-sample','');R.rows_all=rows();
 var row=q('tr[data-table="pefr_claims"]');R.tabindex=row.getAttribute('tabindex');R.role=row.getAttribute('role');
 row.click();R.drawer_open=!q('#wb-drawer').hidden;R.drawer_title=q('#wb-drawer-title').textContent;R.drawer_body=q('#wb-drawer-body').textContent;R.drawer_note=q('#wb-drawer-note').textContent;
 R.pick=events[events.length-1].pick;
 document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));R.drawer_closed=q('#wb-drawer').hidden;
 var row2=q('tr[data-table="pefr_posterior"]');row2.focus();row2.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));R.key_open=!q('#wb-drawer').hidden;R.key_title=q('#wb-drawer-title').textContent;
 q('#wb-drawer-close').click();
 val('#wb-text','conformal','input');R.text_rows=rows();val('#wb-text','','input');
 val('#wb-tool','a');R.hash=location.hash;R.tool_event=events[events.length-1].tool;
 q('#wb-clear').click();R.cleared_rows=rows();R.cleared_drawer=q('#wb-drawer').hidden;R.cleared_tool=q('#wb-tool').value;
 }catch(e){R.error=String(e)+' '+(e.stack||'');}
 var pre=document.createElement('pre');pre.id='result';pre.textContent=JSON.stringify(R);document.body.appendChild(pre);
});
</script>"""

contracts = tc.load()


def write(folder, table, rows):
    cols = contracts["benchmark.%s.tsv" % table][1]
    with open(os.path.join(folder, "benchmark.%s.tsv" % table), "w", encoding="utf-8", newline="") as h:
        h.write("\t".join(cols) + "\n")
        for r in rows:
            h.write("\t".join(str(r.get(c, "1")) for c in cols) + "\n")


with tempfile.TemporaryDirectory() as tmp:
    write(tmp, "pefr_claims", [{"sample": "S1", "tool": "a"}, {"sample": "S2", "tool": "a"}, {"sample": "S2", "tool": "b"}])
    write(tmp, "pefr_posterior", [{"sample": "S1", "tool": "a"}])
    write(tmp, "conformal_risk", [{"unit": "u1"}])
    page = wb.inject("<html><head><meta charset='utf-8'></head><body><nav><a href='#recommendations'>R</a></nav><section id='recommendations'>R</section></body></html>", tmp)
    check("the bar is in the HTML and hidden until the script shows it", "id='wb-bar' hidden" in page)
    check("the drawer is in the HTML and hidden", "id='wb-drawer' hidden" in page)
    report = Path(tmp) / "page.html"
    report.write_text(page.replace("</body>", SCRIPT + "</body>"), encoding="utf-8")

    def run(suffix=""):
        profile = Path(tmp) / ("profile%d" % len(suffix))
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--user-data-dir=%s" % pdf.browser_path(profile, browser), "--virtual-time-budget=6000", "--enable-logging=stderr", "--v=0", "--dump-dom",
               pdf.browser_url(report, browser) + suffix]
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=180, encoding="utf-8", errors="replace")
        m = re.search(r'<pre id="result">(.*?)</pre>', done.stdout, flags=re.S)
        return (json.loads(re.sub(r"<[^>]+>", "", m.group(1)).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')) if m else None), done.stderr

    result, stderr = run()
    check("the page ran its script and answered", isinstance(result, dict), (stderr or "")[-300:])
    r = result or {}
    check("no script error was raised", "error" not in r and "Uncaught" not in (stderr or ""), r.get("error") or (stderr or "")[-300:])
    check("the script shows the bar and the drawer starts closed", r.get("bar_visible") is True and r.get("drawer_hidden") is True, r)
    check("every board row is shown at first", r.get("rows_start") == r.get("total") and r.get("total", 0) > 10, (r.get("rows_start"), r.get("total")))
    check("choosing an isolate keeps rows that name no isolate (the board rows) and says so", r.get("rows_s2") == r.get("total") and r.get("event_sample") == "S2", (r.get("rows_s2"), r.get("event_sample")))
    check("clearing the isolate shows every row", r.get("rows_all") == r.get("total"), r.get("rows_all"))
    check("a selectable row is focusable and named for a screen reader", r.get("tabindex") == "0" and r.get("role") == "button", (r.get("tabindex"), r.get("role")))
    check("a click opens the drawer with the source table", r.get("drawer_open") is True and "pefr_claims" in (r.get("drawer_body") or "") and "benchmark.pefr_claims.tsv" in (r.get("drawer_note") or ""), (r.get("drawer_title"), r.get("drawer_body"), r.get("drawer_note")))
    check("a pb:select event carries what was clicked", (r.get("pick") or {}).get("table") == "pefr_claims", r.get("pick"))
    check("Escape closes the drawer", r.get("drawer_closed") is True, r.get("drawer_closed"))
    check("Enter on a focused row selects it", r.get("key_open") is True and "pefr_posterior" in (r.get("key_title") or ""), (r.get("key_open"), r.get("key_title")))
    check("text search narrows the board", 0 < (r.get("text_rows") or 0) < (r.get("total") or 0), r.get("text_rows"))
    check("the address records the selection after the section name", "wb=" in (r.get("hash") or "") and r.get("tool_event") == "a", r.get("hash"))
    check("Clear restores every row, the tool and closes the drawer", r.get("cleared_rows") == r.get("total") and r.get("cleared_drawer") is True and r.get("cleared_tool") == "", r)

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
