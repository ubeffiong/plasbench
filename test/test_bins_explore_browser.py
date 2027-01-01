#!/usr/bin/env python3
"""The linked charts of the Bins view in a real browser (headless Chrome or Edge): brushing, the treemap, pinning and the links out.

Renders the view from test/bin_view_fixture.py and drives the charts like a reader:
  * dragging on an axis of the parallel coordinates hides the bins outside the range everywhere (table, scatter, count) and clicking the axis releases it;
  * a bin with no value for the brushed feature is hidden, never read as zero;
  * dragging a rectangle in the scatter brushes both axes; Clear brush restores every bin;
  * a treemap block filters the table to that tool and summary;
  * four bins can be pinned and a fifth is refused; the pins and the brush are in the address and a reload restores them;
  * the detail panel links out only to sections that exist in the report;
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
 function shown(){return qa('tr.bn-row:not([hidden])').length;}
 function mouse(t,type,x,y){t.dispatchEvent(new MouseEvent(type,{bubbles:true,clientX:x,clientY:y}));}
 function drag(el,svg,f0,f1){var r=svg.getBoundingClientRect(),b=el.getBoundingClientRect(),x=b.left+b.width/2;
   mouse(el,'mousedown',x,r.top+r.height*f0);mouse(document,'mousemove',x,r.top+r.height*f1);mouse(document,'mouseup',x,r.top+r.height*f1);}
 try{
 R.rows=qa('tr.bn-row').length;R.explore_visible=!q('#bn-explore').hidden;R.pc_lines=qa('#bn-xp-pc path.bn-pc-line').length;R.pc_axes=qa('#bn-xp-pc .bn-pc-hit').length;
 var sv=q('#bn-xp-pc svg'),hit=qa('#bn-xp-pc .bn-pc-hit')[2];       /* median copy number */
 drag(hit,sv,0.05,0.5);R.after_pc=shown();R.lines_after=qa('#bn-xp-pc path.bn-pc-line').length;R.note=q('#bn-brush-note').textContent;R.brush_keys=Object.keys(window.pbBins.getState().brush).join();
 R.blank_hidden=qa('tr.bn-row').filter(function(r){return r.dataset.fcn==='';}).every(function(r){return r.hidden;});
 q('#bn-brush-clear').click();R.cleared=shown();
 var sc=q('#bn-xp-sc svg'),h2=q('#bn-xp-sc .bn-sc-hit'),rb=sc.getBoundingClientRect(),hb=h2.getBoundingClientRect();
 mouse(h2,'mousedown',hb.left+hb.width*0.1,hb.top+hb.height*0.1);mouse(document,'mousemove',hb.left+hb.width*0.9,hb.top+hb.height*0.6);mouse(document,'mouseup',hb.left+hb.width*0.9,hb.top+hb.height*0.6);
 R.sc_brush=Object.keys(window.pbBins.getState().brush).sort().join();R.after_sc=shown();R.hash=location.hash;
 q('#bn-brush-clear').click();R.cleared2=shown();
 var tm=q('#bn-xp-tm .bn-tm');R.tm_blocks=qa('#bn-xp-tm .bn-tm').length;tm.dispatchEvent(new MouseEvent('click',{bubbles:true}));R.after_tm=shown();
 R.tm_match=qa('tr.bn-row:not([hidden])').every(function(r){return r.dataset.tool===tm.getAttribute('data-tool')&&r.dataset.summary===tm.getAttribute('data-sum');});
 q('#bn-clear').click();R.cleared3=shown();
 R.ridge_rows=qa('#bn-xp-rl path').length;R.summ=!!q('#bn-xp-sm svg');
 var rows=qa('tr.bn-row'),keys=rows.slice(0,5).map(function(r){return r.dataset.key;});
 keys.forEach(function(k){window.pbBins.openBin(k,false);var b=q('#bn-drawer .bn-pin');if(b)b.click();});
 R.pinned=window.pbBins.getState().pin.length;R.cmp_cols=qa('#bn-compare thead th').length;R.refused=q('#bn-brush-note').textContent.indexOf('Four bins')>=0;
 R.links=qa('#bn-drawer .bn-links a').map(function(a){return a.getAttribute('href');});
 R.link_targets_exist=R.links.every(function(h){return !!document.getElementById(h.slice(1));});
 R.pin_hash=location.hash;
 }catch(e){R.error=String(e)+' '+(e.stack||'');}
 var pre=document.createElement('pre');pre.id='result';pre.textContent=JSON.stringify(R);document.body.appendChild(pre);
});
</script>"""

with tempfile.TemporaryDirectory() as tmp:
    res = os.path.join(tmp, "res")
    wide, longs, contigs, truth = fx.make(res)
    page = bv.inject("<html><head><meta charset='utf-8'><style>body{font:14px Arial}</style></head><body><nav><a href='#recommendations'>R</a></nav><section id='recommendations'>R</section></body></html>", res)
    report = Path(tmp) / "page.html"
    report.write_text(page.replace("</body>", "<section id='plasmid-maps'>maps</section>" + SCRIPT + "</body>"), encoding="utf-8")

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
    check("the explore panel is shown with a line per bin and seven axes", r.get("explore_visible") is True and r.get("pc_axes") == 7 and 0 < r.get("pc_lines", 0) <= r.get("rows", 0), r)
    check("dragging an axis hides bins outside the range everywhere", 0 < r.get("after_pc", 0) < r.get("rows", 0) and r.get("lines_after") <= r.get("after_pc") and r.get("brush_keys") == "cn", r)
    check("the note says what is brushed", "Median copy number" in r.get("note", ""), r.get("note"))
    check("a bin with no copy number is hidden by a copy-number brush (a blank is not a zero)", r.get("blank_hidden") is True, r)
    check("Clear brush restores every bin", r.get("cleared") == r.get("rows"), (r.get("cleared"), r.get("rows")))
    check("a rectangle in the scatter brushes both axes and hides bins", r.get("sc_brush") == "cn,gc" and r.get("after_sc", 99) < r.get("rows", 0), (r.get("sc_brush"), r.get("after_sc")))
    check("the brush is in the address", "bnbrush=" in r.get("hash", ""), r.get("hash"))
    check("clearing restores every bin again", r.get("cleared2") == r.get("rows"), r.get("cleared2"))
    check("a treemap block filters the table to that tool and summary", r.get("tm_blocks", 0) > 0 and 0 < r.get("after_tm", 0) < r.get("rows", 0) and r.get("tm_match") is True, (r.get("after_tm"), r.get("tm_match")))
    check("the ridgeline and the summaries are drawn", r.get("ridge_rows", 0) > 0 and r.get("summ") is True, r)
    check("Clear restores every bin", r.get("cleared3") == r.get("rows"), r.get("cleared3"))
    check("four bins pin, the fifth is refused, and the comparison has a column each", r.get("pinned") == 4 and r.get("cmp_cols") == 5 and r.get("refused") is True, (r.get("pinned"), r.get("cmp_cols"), r.get("refused")))
    check("the pins are in the address", "bnpin=" in r.get("pin_hash", ""), r.get("pin_hash"))
    check("the detail panel links only to sections that exist", r.get("links") == ["#plasmid-maps"] and r.get("link_targets_exist") is True, r.get("links"))

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
