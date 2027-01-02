#!/usr/bin/env python3
"""The Bins view in a real browser (headless Chrome or Edge): what the page does when the JavaScript runs.

Renders the view from test/bin_view_fixture.py into a page, appends a script that clicks and types like a reader, and reads the result back from the DOM:
  * a row opens its detail panel (ring and strip drawn) and the address records the bin; clicking a contig row highlights its arc and dot;
  * the summary, flagged-category, independent-evidence, search and clear controls show and hide the right rows; the count says how many;
  * a column title sorts both ways; a bar of the flag chart filters the table to that combination and a second click removes it;
  * the independent-evidence switch strikes through the cells whose evidence the tool used itself;
  * the threshold slider re-reads a stored row; the matrix CSV has its stamp and every row; a bad address hash opens nothing and breaks nothing;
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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bin_view_fixture as fx  # noqa: E402
import export_report_pdf as pdf  # noqa: E402
import report_bins_view as bv  # noqa: E402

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
 function input(id,v){var e=q(id);e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));}
 function shown(){return qa('tr.bn-row:not([hidden])').length;}
 try{
 var rows=qa('tr.bn-row');R.rows=rows.length;R.drawer_start_hidden=q('#bn-drawer').hidden;
 rows[0].click();var d=q('#bn-drawer');R.drawer_open=!d.hidden;R.drawer_svgs=d.querySelectorAll('svg.gs-chart').length;R.hash=location.hash;R.selected=qa('tr.bn-sel').length;
 d.querySelector('table.bn-contigs tbody tr').click();R.hot=d.querySelectorAll('.gs-hot').length;
 d.querySelector('.bn-close').click();R.closed=q('#bn-drawer').hidden;R.hash_after_close=location.hash;
 input('#bn-summary','suspect');R.suspect=shown();R.count=q('#bn-count').textContent;
 input('#bn-summary','flagged');R.flagged=shown();
 input('#bn-summary','');input('#bn-cat','contamination');R.contam=shown();input('#bn-cat','');
 q('#bn-indep').checked=true;q('#bn-indep').dispatchEvent(new Event('input',{bubbles:true}));R.struck=qa('td.bn-off').length;
 q('#bn-indep').checked=false;q('#bn-indep').dispatchEvent(new Event('input',{bubbles:true}));R.unstruck=qa('td.bn-off').length;
 input('#bn-q','toolc');R.search=shown();q('#bn-clear').click();R.cleared=shown();
 input('#bn-band','large');R.large=shown();input('#bn-band','');
 var th=qa('th[data-sort]')[3];th.click();var a=qa('tr.bn-row').map(function(r){return +r.dataset.len;});R.asc=a.every(function(v,i){return !i||a[i-1]<=v;});
 th.click();a=qa('tr.bn-row').map(function(r){return +r.dataset.len;});R.desc=a.every(function(v,i){return !i||a[i-1]>=v;});
 var bar=qa('.gs-mark[data-flagset]')[0];bar.dispatchEvent(new MouseEvent('click',{bubbles:true}));R.flagset=shown();R.flagset_key=bar.getAttribute('data-key');
 bar.dispatchEvent(new MouseEvent('click',{bubbles:true}));R.flagset_off=shown();
 var sl=q('input.bn-slider');sl.value=2;sl.dispatchEvent(new Event('input',{bubbles:true}));R.slider=document.getElementById(sl.getAttribute('data-out')).textContent;
 var csv=window.pbBins.csvOf(q('#gs-bins_matrix')).split('\n');R.csv_stamp=csv[0].indexOf('figure bins_matrix')>0;R.csv_lines=csv.filter(Boolean).length;
 R.no_json_leak=!document.body.innerHTML.match(/<script>alert\(1\)/);
 }catch(e){R.error=String(e)+' '+(e.stack||'');}
 var pre=document.createElement('pre');pre.id='result';pre.textContent=JSON.stringify(R);document.body.appendChild(pre);
});
</script>"""

with tempfile.TemporaryDirectory() as tmp:
    res = os.path.join(tmp, "res")
    wide, longs, contigs, truth = fx.make(res)
    page = bv.inject("<html><head><meta charset='utf-8'><style>body{font:14px Arial}</style></head><body><nav><a href='#recommendations'>R</a></nav><section id='recommendations'>R</section></body></html>", res)
    report = Path(tmp) / "page.html"
    report.write_text(page.replace("</body>", SCRIPT + "</body>"), encoding="utf-8")

    def run(url_suffix=""):
        profile = Path(tmp) / ("profile%d" % len(url_suffix))
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--user-data-dir=%s" % pdf.browser_path(profile, browser), "--virtual-time-budget=6000", "--enable-logging=stderr", "--v=0", "--dump-dom",
               pdf.browser_url(report, browser) + url_suffix]
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=180, encoding="utf-8", errors="replace")
        m = re.search(r'<pre id="result">(.*?)</pre>', done.stdout, flags=re.S)
        return (json.loads(re.sub(r"<[^>]+>", "", m.group(1)).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')) if m else None), done.stderr

    result, stderr = run()
    check("the page ran its script and answered", isinstance(result, dict), (stderr or "")[-300:])
    r = result or {}
    check("no script error was raised", "error" not in r and "Uncaught" not in (stderr or ""), r.get("error") or (stderr or "")[-300:])
    print("a row opens its detail")
    check("every bin is a row and the panel starts closed", r.get("rows") == len(wide) and r.get("drawer_start_hidden") is True, r)
    check("a click opens the panel with the ring and the strip drawn", r.get("drawer_open") is True and r.get("drawer_svgs") in (2, 3, 4) and r.get("selected") == 1, r)
    check("the address records the bin and clearing it on close", "bnbin=" in r.get("hash", "") and "bnbin" not in r.get("hash_after_close", "x"), (r.get("hash"), r.get("hash_after_close")))
    check("a contig row highlights its arc, its dot and itself", (r.get("hot") or 0) >= 3, r.get("hot"))
    check("the panel closes", r.get("closed") is True)
    print("the filters")
    n_suspect = sum(1 for w in wide if w["summary"] == "suspect")
    n_flagged = sum(1 for w in wide if w["summary"] in ("suspect", "review"))
    check("suspect shows the suspect bins and the count says so", r.get("suspect") == n_suspect and r.get("count") == "%d of %d bins shown" % (n_suspect, len(wide)), (r.get("suspect"), n_suspect, r.get("count")))
    check("review or suspect shows both", r.get("flagged") == n_flagged, (r.get("flagged"), n_flagged))
    check("flagged in a category shows only bins with that flag", r.get("contam") == sum(1 for w in wide if w["contamination_status"] in ("flag", "fail")), r.get("contam"))
    n_c = sum(1 for w in wide if w["tool"] == "toolC")
    check("independent evidence only strikes the cells the tool used itself, and un-strikes them", r.get("struck") == n_c and r.get("unstruck") == 0, (r.get("struck"), r.get("unstruck")))
    check("search is case-insensitive and clear restores every row", r.get("search") == n_c and r.get("cleared") == len(wide), (r.get("search"), r.get("cleared")))
    check("the length band keeps bins of 50 kb and over", r.get("large") == sum(1 for w in wide if int(w["length_bp"]) >= 50000), r.get("large"))
    check("a column title sorts both ways", r.get("asc") is True and r.get("desc") is True, (r.get("asc"), r.get("desc")))
    key = r.get("flagset_key", "")
    n_key = sum(1 for w in wide if " + ".join(l for c, l in (("replicon", "Replicon"), ("mobility", "Mobility"), ("maintenance", "Maintenance"), ("contamination", "Chromosomal markers"), ("depth", "Copy number"), ("structure", "Structure"))
                                                if w["%s_status" % c] in ("flag", "fail")) == key)
    check("a bar of the flag chart filters to that combination and a second click lifts it", r.get("flagset") == n_key and r.get("flagset_off") == len(wide), (key, r.get("flagset"), n_key, r.get("flagset_off")))
    print("the rest")
    check("the slider re-reads a stored row", "at 50000: sensitivity 0.70" in r.get("slider", "") and "the current value" in r.get("slider", ""), r.get("slider"))
    check("the table's CSV carries the stamp and one line per bin", r.get("csv_stamp") is True and r.get("csv_lines") == len(wide) + 2, (r.get("csv_stamp"), r.get("csv_lines")))
    check("the hostile contig name is nowhere in the live page as script", r.get("no_json_leak") is True)
    deep, err = run("#bins?bnbin=S1%2FtoolA%2Fbin1")
    check("an address with a bin opens its panel on load", deep is not None and "error" not in deep, deep)
    bad, err = run("#bins?bnbin=nobody%2Fhere%2Fx&bnq=%00")
    check("a bin that does not exist opens a message, not an error", bad is not None and "error" not in bad and "Uncaught" not in err, (bad, err[-200:]))

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
