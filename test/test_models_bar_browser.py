#!/usr/bin/env python3
"""The command bar of the Reliability and models view in a real browser (headless Chrome or Edge).

Renders the view from in-test tables, appends a script that types like a reader and reads the DOM back:
  * the bar is hidden in the HTML and shown by the script; the count says how many table rows are shown of how many;
  * a query over a column hides the rows that fail it, a blank never passes a number test, and a bad query says why and hides nothing;
  * the state filter and the text search narrow the model board and the cards; Clear restores every row;
  * the address records the filter and a reload of that address restores it; a pb:filter event is sent for other views;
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
import calibration_tools as ct  # noqa: E402
import export_report_pdf as pdf  # noqa: E402
import report_models_view as mv  # noqa: E402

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
 function rows(){return qa("#gs-rel_conformal_coverage table tbody tr:not([hidden])").length;}
 var events=[];document.addEventListener('pb:filter',function(e){events.push(e.detail.shown);});
 try{
 R.bar_visible=!q('#rel-bar').hidden;R.rows_start=rows();R.count_start=q('#rel-count').textContent;
 input('#rel-q','heldout_units >= 200');R.ge200=rows();R.count=q('#rel-count').textContent;
 input('#rel-q','observed_coverage < 1');R.blank_not_zero=rows();
 input('#rel-q','heldout_units >');R.bad_rows=rows();R.bad_msg=q('#rel-err').textContent;R.bad_shown=!q('#rel-err').hidden;
 input('#rel-q','stratum = all or status = ok');R.or_msg=q('#rel-err').textContent;
 input('#rel-q','');R.restored=rows();R.err_hidden=q('#rel-err').hidden;
 input('#rel-text','klebsiella');R.text=rows();input('#rel-text','');
 var sel=q('#rel-status');sel.value='too_few_clusters';sel.dispatchEvent(new Event('change',{bubbles:true}));R.board_rows=qa('table.rel-board tbody tr:not([hidden])').length;R.cards=qa('details.rel-card:not([hidden])').length;
 q('#rel-clear').click();R.board_all=qa('table.rel-board tbody tr:not([hidden])').length;
 input('#rel-q','heldout_units >= 200');R.hash=location.hash;R.events=events.length>0;
 input('#rel-q','heldout_units >= 100000');R.card_folded=q('#gs-rel_conformal_coverage').hidden;input('#rel-q','');R.card_back=!q('#gs-rel_conformal_coverage').hidden;
 var cc='#gs-rel_conformal_coverage ';
 function dimRows(){var seen={};qa(cc+'svg [data-off]').forEach(function(e){seen[e.getAttribute('data-row')]=1;});return Object.keys(seen).sort();}
 function markRows(){var seen={};qa(cc+'svg [data-row]').forEach(function(e){seen[e.getAttribute('data-row')]=1;});return Object.keys(seen).sort();}
 R.mark_rows=markRows();R.linked=q(cc.trim()).getAttribute('data-linked');
 input('#rel-q','');R.dim_none=dimRows();
 input('#rel-q','heldout_units >= 200');R.dim_ge200=dimRows();R.chart_note=(q(cc+'.gs-linknote')||{}).textContent;
 R.opacity=qa(cc+'svg [data-off]').map(function(e){return e.getAttribute('opacity');}).filter(function(v,i,a){return a.indexOf(v)===i;});
 input('#rel-q','heldout_units >= 100000');R.dim_all=dimRows();
 input('#rel-text','klebsiella');input('#rel-q','');R.dim_text=dimRows();input('#rel-text','');
 input('#rel-q','');R.dim_cleared=dimRows();R.note_cleared=(q(cc+'.gs-linknote')||{}).hidden;
 R.pack=window.pbPack?window.pbPack.collect("section[id^='rel-'] .gs-card").map(function(f){return f.name;}):null;
 }catch(e){R.error=String(e)+' '+(e.stack||'');}
 var pre=document.createElement('pre');pre.id='result';pre.textContent=JSON.stringify(R);document.body.appendChild(pre);
});
</script>"""

with tempfile.TemporaryDirectory() as tmp:
    for m in mv.MODELS:
        ct.write_model_card(os.path.join(tmp, "benchmark.%s.card.json" % m["card"]), m["script"], "1", params={"p": 1}, seeds=["s"], iterations=1, converged=True, work={"w": 1},
                            strata={"clusters": 3}, gates={"min_clusters": 20}, inputs={"x": __file__}, contract_version="1", status="too_few_clusters" if m["id"] != "latent_class" else "ok")
    head = ["stratum", "heldout_units", "heldout_clusters", "nominal", "observed_coverage", "se", "z", "claim_allowed", "status", "reason"]
    rows = [["all", 250, 30, 0.95, 0.94, 0.01, -1, "yes", "ok", ""], ["Escherichia", 40, 5, 0.95, "", "", "", "no", "withheld", "under the gate"], ["Klebsiella", 1e2, 9, 0.95, 0.9, 0.03, -1.6, "no", "ok", ""]]
    with open(os.path.join(tmp, "benchmark.conformal_coverage.tsv"), "w", encoding="utf-8", newline="") as h:
        h.write("\t".join(head) + "\n" + "\n".join("\t".join(str(x) for x in r) for r in rows) + "\n")
    page = mv.inject("<html><head><meta charset='utf-8'></head><body><nav><a href='#recommendations'>R</a></nav><section id='recommendations'>R</section></body></html>", tmp)
    check("the bar is in the HTML and hidden until the script shows it", "id='rel-bar' hidden" in page)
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
    check("the script shows the bar and every row is shown at first", r.get("bar_visible") is True and r.get("rows_start") == 3 and re.fullmatch(r"showing (\d+) of \1 table rows", r.get("count_start", "")) is not None, r)
    check("a numeric query keeps 250 and hides 100 (written 1e2) and 40", r.get("ge200") == 1, r.get("ge200"))
    check("the count says how many rows are shown", "showing" in r.get("count", "") and "table rows" in r.get("count", ""), r.get("count"))
    check("a blank coverage is not below 1 (not zero)", r.get("blank_not_zero") == 2, r.get("blank_not_zero"))
    check("a bad query says why and hides nothing on its own", r.get("bad_shown") is True and "cannot read" in r.get("bad_msg", "") and r.get("bad_rows") == 3, (r.get("bad_msg"), r.get("bad_rows")))
    check("'or' is refused with a reason", "only 'and'" in r.get("or_msg", ""), r.get("or_msg"))
    check("an empty query restores every row and clears the message", r.get("restored") == 3 and r.get("err_hidden") is True, r)
    check("text search narrows the rows", r.get("text") == 1, r.get("text"))
    check("the state filter narrows the model board and the cards, and Clear restores them", 0 < (r.get("board_rows") or 0) < (r.get("board_all") or 0) and r.get("cards", 99) < 7, (r.get("board_rows"), r.get("board_all"), r.get("cards")))
    check("the address records the filter and an event is sent for other views", "rel=" in r.get("hash", "") and r.get("events") is True, r.get("hash"))
    check("a card with no matching row is folded away and comes back", r.get("card_folded") is True and r.get("card_back") is True, (r.get("card_folded"), r.get("card_back")))
    check("the figure pack collects the visible cards as SVG and CSV", isinstance(r.get("pack"), list) and any(n.endswith(".svg") for n in r["pack"]) and any(n.endswith(".csv") for n in r["pack"]), r.get("pack"))
    check("the chart marks are linked to their table rows", (r.get("linked") or "0") != "0" and r.get("mark_rows") == ["0", "2"], (r.get("linked"), r.get("mark_rows")))
    check("with no filter no mark is dimmed", r.get("dim_none") == [], r.get("dim_none"))
    check("a query dims the marks of the rows it hides and only those (250 kept; the row written 1e2 is hidden)", r.get("dim_ge200") == ["2"], r.get("dim_ge200"))
    check("a dimmed mark is dimmed in its own attribute, so an exported SVG shows it too", r.get("opacity") == ["0.15"], r.get("opacity"))
    check("the card says how many of the drawn rows are shown", "1 of 2" in (r.get("chart_note") or ""), r.get("chart_note"))
    check("a query nothing satisfies dims every drawn mark", r.get("dim_all") == ["0", "2"], r.get("dim_all"))
    check("text search dims the marks of the rows it hides", r.get("dim_text") == ["0"], r.get("dim_text"))
    check("clearing the filter restores every mark and hides the note", r.get("dim_cleared") == [] and r.get("note_cleared") is True, (r.get("dim_cleared"), r.get("note_cleared")))
    again, stderr2 = run("#rel-overview?rel=" + "%7B%22q%22%3A%22heldout_units%20%3E%3D%20200%22%7D")
    check("a reload of that address restores the filter", (again or {}).get("rows_start") == (r.get("ge200")), (again or {}).get("rows_start"))

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
