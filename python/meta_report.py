"""The self-contained metagenomic dashboard (metagenomics.report.html), built from the result tables in one folder.

The script is a plain string with one __PAYLOAD__ placeholder (no format escaping), and test/test_metagenomic_report_dashboard.py parses it with node.
Nothing here averages across information regimes, truth statuses or comparison groups."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from meta_common import atomic_text, read_tsv, standards  # noqa: E402
from meta_insight import EVIDENCE_TIERS, tier  # noqa: E402

REPORT_NAME = "metagenomics.report.html"
TABLES = {"reconstruction": "metagenomics.summary.tsv", "bins": "metagenomics.bin_metrics.tsv",
          "classification": "metagenomics.classification_metrics.tsv", "plasmids": "metagenomics.plasmid_metrics.tsv",
          "methods": "metagenomics.method_summary.tsv", "pairs": "metagenomics.paired_comparisons.tsv", "strata": "metagenomics.strata.tsv",
          "evidence": "metagenomics.mobilome_evidence.tsv",
          "hosts": "metagenomics.host_evidence.tsv", "profiles": "metagenomics.tool_profiles.tsv",
          "failures": "metagenomics.failures.tsv"}
CONTEXT_FIELDS = ("information_regime", "truth_status", "comparability_group", "input_read_technology", "preprocessing_profile", "assembly_profile",
                  "assembly_profile_version", "coassembly_id", "source_study", "source_environment", "community_complexity", "phage_burden",
                  "contamination_level", "host_assignment_evidence", "reference_cluster_id")

STYLE = """
:root{--ink:#172d27;--muted:#5f7169;--paper:#f4f7f4;--card:#fff;--line:#d8e2db;--green:#176347;--amber:#a8660b}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:15px/1.5 Georgia,serif}
header{background:linear-gradient(120deg,#123b31,#176347 64%,#2f8061);color:#fff;padding:48px max(24px,calc((100vw - 1360px)/2))}
header h1,h2,h3,button,select,input,th,.nav,.metric{font-family:Arial,sans-serif}header h1{margin:0;font-size:clamp(28px,5vw,48px)}
main{max-width:1360px;margin:auto;padding:25px}.nav{position:sticky;top:0;z-index:5;display:flex;gap:4px;padding:7px;background:#fff;border:1px solid var(--line);overflow:auto}
.nav a{padding:7px 11px;white-space:nowrap;color:var(--muted);font:bold 12px Arial;text-decoration:none}section{margin:30px 0;scroll-margin-top:60px}
h2{font-size:22px;margin:0 0 4px}.lead,.muted{color:var(--muted)}.notice{border-left:6px solid var(--amber);background:#fff4da;padding:16px 20px;margin:20px 0}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:11px}.metric,.panel,.chart{background:var(--card);border:1px solid var(--line);padding:15px;overflow:auto;margin-bottom:12px}
.metric{border-top:4px solid var(--green)}.metric small{display:block;font:10px Arial;color:var(--muted);text-transform:uppercase}.metric strong{display:block;font-size:27px}
.controls{display:flex;flex-wrap:wrap;gap:10px;align-items:end;margin:14px 0}label{font:12px Arial;color:var(--muted);display:grid;gap:4px}
select,button{padding:7px;border:1px solid var(--line);background:#fff}button{font-weight:bold;cursor:pointer}
table{border-collapse:collapse;width:100%;font:12px Arial}th{padding:9px;text-align:left;background:#ebf2ed;text-transform:uppercase;font-size:10px}
td{padding:8px;border-top:1px solid var(--line);white-space:nowrap}.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.bar-row{display:grid;grid-template-columns:150px 1fr 56px;gap:8px;align-items:center;font:12px Arial;margin:8px 0}.bar{height:16px;background:#e8eeea;overflow:hidden}
.bar i{display:block;height:100%;background:var(--green)}.heatmap td{text-align:center;font-weight:bold;cursor:pointer}.na{background:#edf0ee;color:#78837d}
.detail{min-height:80px;white-space:pre-wrap;font:13px ui-monospace,monospace;background:#11241e;color:#e1f4e7;padding:14px}
.file-list{columns:2;font:13px Arial}.file-list a{color:var(--green)}svg text{font:10px Arial;fill:#5f7169}
@media(max-width:850px){.grid2{grid-template-columns:1fr}main{padding:16px}.file-list{columns:1}}
"""

BODY = """
<header><small>PlasBench · Separate metagenomic track · experimental</small><h1>Community plasmid evidence dashboard</h1>
<p>Truth-backed reconstruction and classification are compared only within the same information regime, truth status, comparison group and evaluation type.</p></header>
<main><nav class="nav"><a href="#overview">Overview</a><a href="#performance">Performance</a><a href="#statistics">Statistics</a><a href="#profiles">Profiles</a><a href="#matrix">Community matrix</a>
<a href="#bins">Drilldown</a><a href="#plasmids">Plasmids</a><a href="#evidence">Evidence</a><a href="#context">Provenance</a><a href="#files">Files</a><a href="#guide">Interpretation</a></nav>
<div class="notice"><strong>Decision boundary:</strong> a candidate bin is not a host assignment, closed plasmid, or clinical confirmation. Mobilome annotations are contextual evidence only.
Host linkage needs independent long-read, Hi-C, methylation, or validated co-abundance evidence. This report names no overall winner.</div>
<section id="overview"><h2>Run overview</h2><p class="lead">Filter every view below. CSV export contains exactly the currently visible observations.</p>
<div class="controls"><label>Comparison group<select id="group"></select></label><label>Tool<select id="tool"></select></label>
<button id="export" type="button">Export filtered CSV</button><span id="count" class="muted"></span></div><div id="metrics" class="metrics"></div></section>
<section id="performance"><h2>Method performance</h2><p class="lead">Mean of the communities each tool was scored on, one chart per comparison group. Check the coverage columns under Statistics:
a tool scored on fewer communities is not directly comparable.</p><div class="grid2">
<div><h3>Reconstruction: mean bin F1 by tool</h3><div id="reconstruction-bars"></div></div><div><h3>Classification: mean macro F1 by tool</h3><div id="classification-bars"></div></div></div></section>
<section id="statistics"><h2>Coverage, intervals and paired tests</h2><p class="lead">Intervals and tests need enough independent communities; when there are too few the table says so instead of giving a number.</p>
<div class="panel"><h3>Per tool and metric</h3><div id="method-table"></div></div><div class="panel"><h3>Paired comparisons on shared communities (Holm adjusted)</h3><div id="pair-table"></div></div>
<div class="panel"><h3>Plasmid classification precision-recall</h3><div id="pr-curves"></div></div></section>
<section id="profiles"><h2>Tool profiles and failures</h2><p class="lead">One line per dimension; dimensions are never combined into a score. "Evidence" says how much a line can carry.</p>
<div class="panel"><h3>Evidence tiers of the communities</h3><div id="tier-table"></div></div>
<div class="panel"><h3>Performance by dimension, with runtime and memory when the workflow recorded them</h3><div id="profile-table"></div></div>
<div class="panel"><h3>Where results fell short</h3><div id="failure-table"></div></div></section>
<section id="matrix"><h2>Community × tool matrix</h2><p class="lead">Reconstruction and classification are separate tables. Click a cell for the drilldown. A dash means no comparable result, not poor performance.</p>
<div class="panel"><h3>Reconstruction</h3><div id="heatmap-reconstruction"></div></div><div class="panel"><h3>Classification</h3><div id="heatmap-classification"></div></div></section>
<section id="bins"><h2>Bin and classification drilldown</h2><div class="controls"><label>Community<select id="community"></select></label><label>Selected tool<select id="detail-tool"></select></label></div>
<div id="selection-note" class="muted"></div><div class="panel"><h3>Predicted-bin composition</h3><div id="bin-table"></div></div><div class="panel"><h3>Three-class calls</h3><div id="class-table"></div></div>
<h3>Selected record</h3><div id="detail" class="detail">Select a matrix cell or choose a community and tool.</div></section>
<section id="plasmids"><h2>Truth plasmids and strata</h2><p class="lead">Quality tiers use the thresholds listed under Interpretation.</p><div class="panel"><h3>Per truth plasmid (selected community and tool)</h3><div id="plasmid-table"></div></div>
<div class="panel"><h3>Recovery by length, abundance, copy number and community setting</h3><div id="strata-table"></div></div></section>
<section id="evidence"><h2>Mobilome evidence timeline</h2><p class="lead">Supporting annotations never alter benchmark truth scores.</p><div class="panel" id="evidence-table"></div>
<div class="panel"><h3>Host evidence (never scored)</h3><p class="muted">A predicted host is not a linkage. "Independent" means long-read, Hi-C, methylation or validated co-abundance evidence was declared; PlasBench does not verify it.</p><div id="host-table"></div></div></section>
<section id="context"><h2>Community and upstream-processing provenance</h2><p class="lead">Preprocessing and assembly settings explain what each method received; they are not method-quality metrics.</p><div class="panel" id="context-table"></div></section>
<section id="files"><h2>Artifact explorer</h2><p class="lead">Scores, evidence, manifests and adapter artifacts in this result folder.</p><ul id="files-list" class="file-list"></ul></section>
<section id="guide"><h2>Reading this report</h2><div class="grid2"><div class="panel"><h3>Reconstruction</h3><p><strong>Bin precision</strong> is the fraction of binned contigs that belong to the matched truth plasmid;
<strong>bin recall</strong> is the recovered fraction of truth plasmid contigs. The bp columns weight contigs by length. Splits, merges, false positives and contamination stay visible.</p></div>
<div class="panel"><h3>Classification</h3><p><strong>Macro F1</strong> averages the classes the tool supports and the truth contains. A two-class classifier is never credited for phage calls it cannot make.</p></div>
<div class="panel"><h3>Operational evidence</h3><p>For communities without truth, PlasBench keeps outputs and evidence but does not rank tools or assert host linkage.</p></div>
<div class="panel"><h3>Comparability</h3><p>Do not compare results across information regimes, assemblies, read technologies, database releases or unreviewed truth sources as one leaderboard.</p></div></div>
<div class="panel"><h3>Declared thresholds</h3><div id="standards-table"></div></div></section></main>
"""

SCRIPT = r"""
const DATA=__PAYLOAD__;
const $=id=>document.getElementById(id);
const esc=x=>String(x??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const PRIMARY={reconstruction:'bin_f1',classification:'macro_f1'};
const groupOf=r=>[r.information_regime,r.truth_status,r.comparability_group].filter(Boolean).join(' · ')||'ungrouped';
const contextGroup=c=>groupOf(DATA.context[c]||{});
const all=['reconstruction','classification'].flatMap(kind=>DATA[kind].map(r=>({...r,evaluation:kind,group:contextGroup(r.community_id),status:r.status||'scored'})));
const unique=a=>[...new Set(a.filter(Boolean))].sort();
const options=(id,values,allLabel)=>{$(id).innerHTML=(allLabel?'<option value="">'+allLabel+'</option>':'')+values.map(v=>`<option value="${esc(v)}">${esc(v)}</option>`).join('')};
function table(rows,keys){
  if(!rows.length)return '<p class="muted">No comparable records for this filter.</p>';
  keys=keys||Object.keys(rows[0]);
  return '<table><thead><tr>'+keys.map(k=>`<th>${esc(k.replaceAll('_',' '))}</th>`).join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+keys.map(k=>`<td>${esc(r[k])}</td>`).join('')+'</tr>').join('')+'</tbody></table>';
}
const value=r=>{const v=r[PRIMARY[r.evaluation]];return v===''||v===undefined||v===null?null:Number(v)};
const inView=r=>(!$('group').value||r.group===$('group').value)&&(!$('tool').value||r.tool===$('tool').value);
const rowsFor=name=>DATA[name].filter(r=>{const g=r.community_id?contextGroup(r.community_id):groupOf(r);return (!$('group').value||g===$('group').value)&&(!$('tool').value||!r.tool||r.tool===$('tool').value)});
function bars(kind){
  const rows=all.filter(r=>r.evaluation===kind&&inView(r)&&r.status==='scored'&&value(r)!==null);
  $(kind+'-bars').innerHTML=unique(rows.map(r=>r.group)).map(group=>{
    const byTool={};rows.filter(r=>r.group===group).forEach(r=>(byTool[r.tool]??=[]).push(value(r)));
    const ranked=Object.entries(byTool).map(([tool,v])=>({tool,mean:v.reduce((a,b)=>a+b,0)/v.length,n:v.length})).sort((a,b)=>b.mean-a.mean);
    return `<div class="chart"><div class="muted">${esc(group)}</div>`+ranked.map(x=>`<div class="bar-row"><span>${esc(x.tool)} (n=${x.n})</span><span class="bar"><i style="width:${Math.max(0,Math.min(100,x.mean*100))}%"></i></span><strong>${x.mean.toFixed(3)}</strong></div>`).join('')+'</div>';
  }).join('')||'<p class="muted">No comparable results.</p>';
}
function matrix(kind){
  const rows=all.filter(r=>r.evaluation===kind&&inView(r));
  const communities=unique(rows.map(r=>r.community_id)),tools=unique(rows.map(r=>r.tool));
  const map=new Map(rows.map(r=>[r.community_id+'|'+r.tool,r]));
  $('heatmap-'+kind).innerHTML=communities.length?'<table class="heatmap"><thead><tr><th>Community</th>'+tools.map(t=>`<th>${esc(t)}</th>`).join('')+'</tr></thead><tbody>'+communities.map(c=>'<tr><th>'+esc(c)+'</th>'+tools.map(t=>{
    const r=map.get(c+'|'+t),v=r&&r.status==='scored'?value(r):null;
    const label=v===null?(r&&r.status!=='scored'?r.status:'—'):v.toFixed(2);
    const style=v===null?'':`background:hsl(142,${Math.round(35+v*35)}%,${Math.round(96-v*55)}%)`;
    return `<td class="${v===null?'na':''}" data-c="${esc(c)}" data-t="${esc(t)}" style="${style}">${esc(label)}</td>`}).join('')+'</tr>').join('')+'</tbody></table>':'<p class="muted">No truth-backed observations.</p>';
  document.querySelectorAll('#heatmap-'+kind+' td[data-c]').forEach(cell=>cell.onclick=()=>{$('community').value=cell.dataset.c;$('detail-tool').value=cell.dataset.t;drill()});
}
function drill(){
  const c=$('community').value,t=$('detail-tool').value,here=r=>r.community_id===c&&r.tool===t;
  $('selection-note').textContent=c&&t?`Showing ${c} / ${t}.`:'';
  $('bin-table').innerHTML=table(DATA.bins.filter(here).map(x=>({...x,composition:`P ${x.true_plasmid_contigs} · C ${x.chromosome_contigs} · V ${x.virus_contigs} · U ${x.unknown_contigs}`})),
    ['predicted_bin_id','matched_truth_bin_id','contigs','bin_length','bin_precision','bin_recall','bin_f1','chromosome_contamination_fraction','virus_contamination_fraction','composition']);
  $('class-table').innerHTML=table(DATA.classification.filter(here),['status','supported_classes','assessed_classes','macro_f1','plasmid_f1','chromosome_f1','virus_f1','plasmid_mcc','plasmid_auprc','uncertain_call_fraction','classified_contigs']);
  $('plasmid-table').innerHTML=table(DATA.plasmids.filter(here),['truth_plasmid_id','truth_contigs','length','matched_bin_id','precision','recall','quality_tier','quality_basis','abundance','copy_number','truth_circular','novelty']);
  const records=all.filter(here);
  $('detail').textContent=records.length?JSON.stringify(records,null,2):'No metric for this selection. Check provenance and raw artifacts.';
}
function curves(){
  const rows=DATA.pr_curves.filter(inView);
  $('pr-curves').innerHTML=rows.slice(0,24).map(r=>{
    const points=r.points.map(([x,y])=>`${30+x*200},${210-y*200}`).join(' ');
    return `<svg width="250" height="240" role="img" aria-label="precision recall ${esc(r.community_id)} ${esc(r.tool)}"><rect x="30" y="10" width="200" height="200" fill="none" stroke="#d8e2db"/><polyline points="${points}" fill="none" stroke="#176347" stroke-width="2"/><text x="30" y="225">recall → ${esc(r.community_id)} · ${esc(r.tool)}</text><text x="2" y="18">prec.</text></svg>`}).join('')||'<p class="muted">No classifier probabilities with plasmid truth.</p>';
  if(rows.length>24)$('pr-curves').innerHTML+=`<p class="muted">Showing 24 of ${rows.length}; filter by group or tool.</p>`;
}
function render(){
  const rows=all.filter(inView),scored=rows.filter(r=>r.status==='scored');
  $('count').textContent=`${rows.length} visible comparable observation(s)`;
  $('metrics').innerHTML=[['Communities',unique(rows.map(r=>r.community_id)).length],['Tools',unique(rows.map(r=>r.tool)).length],['Scored results',scored.length],
    ['Missing or failed',rows.length-scored.length],['Evidence features',DATA.evidence.length]].map(x=>`<article class="metric"><small>${x[0]}</small><strong>${x[1]}</strong></article>`).join('');
  ['reconstruction','classification'].forEach(kind=>{bars(kind);matrix(kind)});
  $('method-table').innerHTML=table(rowsFor('methods'));
  $('profile-table').innerHTML=table(rowsFor('profiles'),['tool','dimension','metric','value','better','communities','evidence']);
  $('failure-table').innerHTML=table(rowsFor('failures'));
  $('tier-table').innerHTML=table(DATA.tiers);
  $('pair-table').innerHTML=table(rowsFor('pairs'));
  $('strata-table').innerHTML=table(rowsFor('strata'));
  $('evidence-table').innerHTML=table(rowsFor('evidence'));
  $('host-table').innerHTML=table(rowsFor('hosts'));
  $('context-table').innerHTML=table(Object.entries(DATA.context).map(([community_id,x])=>({community_id,...x})).filter(x=>!$('group').value||groupOf(x)===$('group').value));
  curves();drill();
}
options('group',unique(Object.values(DATA.context).map(groupOf)),'All groups (shown separately)');
options('tool',unique(all.map(r=>r.tool)),'All');
options('community',Object.keys(DATA.context).sort());
options('detail-tool',unique(all.map(r=>r.tool)));
$('files-list').innerHTML=DATA.artifacts.map(x=>`<li><a href="${esc(x.path)}" download>${esc(x.path)}</a> <small>${(x.bytes/1024).toFixed(1)} KiB</small></li>`).join('')||'<li>No generated artifacts yet.</li>';
$('standards-table').innerHTML=table(DATA.standards);
['group','tool'].forEach(id=>$(id).onchange=render);$('community').onchange=drill;$('detail-tool').onchange=drill;
$('export').onclick=()=>{
  const keys=['community_id','tool','evaluation','group','status','bin_f1','bp_f1','macro_f1','plasmid_mcc','plasmid_auprc'];
  const text=keys.join(',')+'\n'+all.filter(inView).map(r=>keys.map(k=>JSON.stringify(r[k]??'')).join(',')).join('\n')+'\n';
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'text/csv'}));a.download='plasbench-metagenomics-filtered.csv';a.click();URL.revokeObjectURL(a.href)};
render();
"""


def build_report(results_dir: Path, manifest_rows: list[dict[str, str]]) -> Path:
    """Build the dashboard from whatever result tables the folder holds."""
    results_dir = Path(results_dir)
    data: dict[str, object] = {key: read_tsv(results_dir / name) if (results_dir / name).is_file() else [] for key, name in TABLES.items()}
    context = {row["community_id"]: {key: row.get(key, "") for key in CONTEXT_FIELDS} for row in manifest_rows}
    curves = results_dir / "metagenomics.pr_curves.json"
    data["pr_curves"] = json.loads(curves.read_text(encoding="utf-8")) if curves.is_file() else []
    data["context"] = context
    statuses = sorted({row.get("truth_status", "") for row in manifest_rows} - {""})
    data["tiers"] = [{"truth_status": s, "evidence_tier": tier(s), "means": EVIDENCE_TIERS.get(tier(s), "")} for s in statuses]
    data["standards"] = [{key: row[key] for key in ("id", "value", "unit", "definition", "source", "last_reviewed")}
                         for row in standards().values() if row["kind"] == "threshold"]
    data["artifacts"] = [{"path": p.relative_to(results_dir).as_posix(), "bytes": p.stat().st_size}
                         for p in sorted(results_dir.rglob("*")) if p.is_file() and p.name != REPORT_NAME and not p.name.startswith(".")]
    # The payload comes from cohort and tool files: escape HTML-significant characters so a value cannot end the script element.
    payload = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    document = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                "<title>PlasBench: A Reproducible, Evidence-Calibrated Benchmarking Framework for Plasmid Reconstruction Tools · Metagenomic dashboard</title>"
                f"<style>{STYLE}</style></head><body>{BODY}<script>{SCRIPT.replace('__PAYLOAD__', payload)}</script></body></html>")
    report = results_dir / REPORT_NAME
    atomic_text(report, document)
    return report
