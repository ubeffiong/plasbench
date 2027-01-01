#!/usr/bin/env python3
"""The text box shared between the Reliability and models bar and the Bins search, in one report page (headless Chrome or Edge).

  * typing in the models bar narrows the bins table and puts the same text in the Bins search box;
  * typing in the Bins search puts the text in the models bar;
  * the two views do not loop (each answers once) and no script error is raised; the figure pack of the Bins view collects its cards.
Skips (and says so) when no browser is installed.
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
import calibration_tools as ct  # noqa: E402
import export_report_pdf as pdf  # noqa: E402
import report_models_view as mv  # noqa: E402
import report_bins_view as bv  # noqa: E402
import bin_view_fixture as fx  # noqa: E402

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
 var events=0;document.addEventListener('pb:filter',function(){events++;});
 try{
 R.bins=qa('tr.bn-row').length;
 input('#rel-text','toolc');R.after_models=qa('tr.bn-row:not([hidden])').length;R.bn_box=q('#bn-q').value;R.events_once=events;
 input('#rel-text','');R.restored=qa('tr.bn-row:not([hidden])').length;
 input('#bn-q','toolb');R.rel_box=q('#rel-text').value;
 R.pack_bins=window.pbPack.collect("section[id^='bins'] .gs-card").length;
 }catch(e){R.error=String(e)+' '+(e.stack||'');}
 var pre=document.createElement('pre');pre.id='result';pre.textContent=JSON.stringify(R);document.body.appendChild(pre);
});
</script>"""

with tempfile.TemporaryDirectory() as tmp:
    fx.make(tmp)
    for m in mv.MODELS:
        ct.write_model_card(os.path.join(tmp, "benchmark.%s.card.json" % m["card"]), m["script"], "1", params={"p": 1}, seeds=["s"], iterations=1, converged=True, work={"w": 1},
                            strata={"clusters": 3}, gates={"min_clusters": 20}, inputs={"x": __file__}, contract_version="1", status="too_few_clusters")
    page = mv.inject("<html><head><meta charset='utf-8'></head><body><nav><a href='#recommendations'>R</a></nav><section id='recommendations'>R</section></body></html>", tmp)
    page = bv.inject(page, tmp)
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
    r = result or {}
    check("the page ran its script and answered", isinstance(result, dict), (stderr or "")[-300:])
    check("no script error was raised", "error" not in r and "Uncaught" not in (stderr or ""), r.get("error") or (stderr or "")[-300:])
    n_c = None
    check("typing in the models bar narrows the bins table and fills the Bins search", 0 < r.get("after_models", 0) < r.get("bins", 0) and r.get("bn_box") == "toolc", r)
    check("clearing it restores every bin", r.get("restored") == r.get("bins"), r)
    check("typing in the Bins search fills the models bar", r.get("rel_box") == "toolb", r.get("rel_box"))
    check("the two views do not loop", 0 < r.get("events_once", 0) <= 6, r.get("events_once"))
    check("the Bins figure pack collects its cards", r.get("pack_bins", 0) >= 4, r.get("pack_bins"))

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
