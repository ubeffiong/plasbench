"""Two richer views of a published board, drawn without any chart library. Both are shown only when the board has passed every gate.

  matrix    measures (rows) against species (columns), every tool in its own colour, in the manner of challenge result matrices
  maps      each reference plasmid as a circle, with one ring per tool showing the positions it recovered (from the scorer's retained alignments)

Standard library only.
"""
import csv
import html
import json
from pathlib import Path

# colour-blind-safe, with the text colour that reads on each
PALETTE = [("#0072B2", "#fff"), ("#E69F00", "#000"), ("#009E73", "#000"), ("#CC79A7", "#000"), ("#56B4E9", "#000"), ("#D55E00", "#fff"), ("#F0E442", "#000"), ("#555555", "#fff")]
HEADLINE = {"classification": ("f1", "F1"), "binning_reconstruction": ("lw_bin_f1", "Binning F1"), "sequence_reassembly": ("sample_cprr", "CPRR")}


def esc(value, limit=120):
    return html.escape(" ".join(str(value).split())[:limit], quote=True)


def read_tsv(path):
    path = Path(path)
    if not path.is_file():
        return []
    return list(csv.DictReader(path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").splitlines(), delimiter="\t"))


def colours(tools):
    return {tool: PALETTE[i % len(PALETTE)] for i, tool in enumerate(sorted(tools))}


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def matrix(task, per_isolate, species, status_samples):
    """status_samples: every isolate of the panel. A tool with no score for an isolate counts zero there, as on the board."""
    if not per_isolate or not species:
        return ""
    tools = sorted({r["tool"] for r in per_isolate})
    colour = colours(tools)
    groups = ["All isolates"] + sorted({species.get(s, "unknown") for s in status_samples})
    headline, label = HEADLINE.get(task, ("f1", "F1"))
    measures = [(label, headline)] + [(name, key) for name, key in (("Precision", "precision"), ("Recall", "recall")) if key != headline and any(r.get(key) for r in per_isolate)]
    table = {(r["tool"], r["sample"]): r for r in per_isolate}
    head = "".join(f'<th><span style="display:inline-block;writing-mode:vertical-rl;transform:rotate(180deg);white-space:nowrap">{esc(g)}</span></th>' for g in groups)
    body = ""
    for name, key in measures:
        cells = {}
        for group in groups:
            members = [s for s in status_samples if group == "All isolates" or species.get(s, "unknown") == group]
            values = [(sum(number(table.get((t, s), {}).get(key)) or 0.0 for s in members) / len(members), t) for t in tools] if members else []
            cells[group] = sorted(values, key=lambda x: (-x[0], x[1]))
        for place in range(len(tools)):
            row = f'<th rowspan="{len(tools)}">{esc(name)}</th>' if place == 0 else ""
            for group in groups:
                if place < len(cells[group]):
                    value, tool = cells[group][place]
                    back, ink = colour[tool]
                    row += f'<td class="num" style="background:{back};color:{ink}" title="{esc(tool)} · {esc(group)} · {esc(name)} {value:.3f}">{value:.3f}</td>'
                else:
                    row += "<td></td>"
            body += f"<tr>{row}</tr>"
    legend = "".join(f'<span style="background:{colour[t][0]};color:{colour[t][1]};padding:.15rem .6rem;border-radius:4px;margin:0 .3rem .3rem 0;display:inline-block">{esc(t)}</span>' for t in tools)
    return (f'<h3>Matrix by species</h3><div class="scroll"><table class="matrix"><tr><th></th>{head}</tr>{body}</table></div><p>{legend}</p>'
            "<p>Means over every panel isolate of the group, a missing result counting zero. Cells are ordered by value for reading; no test separates tools within a "
            "species, so this order is not a ranking claim.</p>")


MAP_SCRIPT = """(function(){const box=document.currentScript.previousElementSibling,data=JSON.parse(box.querySelector("script").textContent),
select=box.querySelector("select"),stage=box.querySelector(".maps"),NS="http://www.w3.org/2000/svg";
function el(n,a,t){const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);if(t!==undefined)e.textContent=t;return e;}
function at(f,r){const a=f*2*Math.PI-Math.PI/2;return[(150+r*Math.cos(a)).toFixed(2),(150+r*Math.sin(a)).toFixed(2)];}
function arc(s,e,r){if(e-s>=0.9999)e=s+0.9999;const p=at(s,r),q=at(e,r);return"M"+p+" A"+r+" "+r+" 0 "+(e-s>0.5?1:0)+" 1 "+q;}
function draw(){stage.textContent="";const iso=data.isolates[select.value];if(!iso)return;
for(const p of iso){const fig=document.createElement("figure"),svg=el("svg",{viewBox:"0 0 300 300",role:"img","aria-label":"Recovery of "+p.id});
data.tools.forEach((t,i)=>{const r=118-i*14,[colour]=data.colours[t],runs=p.runs[t]||[];let bases=0;
svg.appendChild(el("circle",{cx:150,cy:150,r:r,fill:"none",stroke:"var(--line)","stroke-width":11}));
for(const[a,b]of runs){bases+=b-a;const path=el("path",{d:arc(a/p.length,b/p.length,r),fill:"none",stroke:colour,"stroke-width":11});
path.appendChild(el("title",{},t+": "+a.toLocaleString()+"-"+b.toLocaleString()+" bp"));svg.appendChild(path);}
svg.appendChild(el("title",{},t+" recovered "+(100*bases/p.length).toFixed(1)+"% of "+p.id));});
for(let k=0;k<8;k++){const q=at(k/8,134);svg.appendChild(el("text",{x:q[0],y:q[1],"font-size":9,"text-anchor":"middle",fill:"var(--muted)"},Math.round(p.length*k/8/1000)+"k"));}
svg.appendChild(el("text",{x:150,y:148,"text-anchor":"middle","font-size":12,fill:"var(--fg)"},p.id.slice(0,22)));
svg.appendChild(el("text",{x:150,y:164,"text-anchor":"middle","font-size":11,fill:"var(--muted)"},p.length.toLocaleString()+" bp"));
const cap=document.createElement("figcaption");cap.textContent=data.tools.map(t=>t+" "+(100*(p.runs[t]||[]).reduce((n,[a,b])=>n+b-a,0)/p.length).toFixed(1)+"%").join(" · ");
fig.append(svg,cap);stage.appendChild(fig);}}
select.addEventListener("change",draw);draw();})();"""


def maps(coverage_rows, species, first_tool=None):
    """A selector of isolates and the circular map of each of its plasmids. coverage_rows: sample, tool, plasmid, length, intervals (start-end;...)."""
    isolates = {}
    for row in coverage_rows:
        try:
            length = int(row["length"])
            runs = [[int(x) for x in part.split("-")] for part in row.get("intervals", "").split(";") if part]
        except (ValueError, KeyError):
            continue
        if length <= 0 or any(len(r) != 2 or not 0 <= r[0] < r[1] <= length for r in runs):
            continue
        plasmid = isolates.setdefault(row["sample"], {}).setdefault(row["plasmid"], {"id": row["plasmid"][:60], "length": length, "runs": {}})
        plasmid["runs"][row["tool"]] = runs
    if not isolates:
        return ""
    tools = sorted({r["tool"] for r in coverage_rows})
    if first_tool in tools:
        tools = [first_tool] + [t for t in tools if t != first_tool]
    tools = tools[:6]
    colour = colours({r["tool"] for r in coverage_rows})
    data = {"tools": tools, "colours": colour, "isolates": {s: sorted(p.values(), key=lambda x: -x["length"]) for s, p in sorted(isolates.items())}}
    blob = json.dumps(data).replace("<", "\\u003c")
    options = "".join(f'<option value="{esc(s, 80)}">{esc(s, 80)} · {esc(species.get(s, "unknown"), 60)} · {len(isolates[s])} plasmid(s)</option>' for s in sorted(isolates))
    legend = " ".join(f'<span style="border-bottom:5px solid {colour[t][0]};margin-right:.8rem">{esc(t)}</span>' for t in tools)
    return (f'<h3>Plasmid maps</h3><div class="plasmidmaps"><script type="application/json">{blob}</script><p><label>Isolate <select>{options}</select></label></p>'
            f'<p>{legend} Outer ring first. A coloured arc is reference sequence the tool recovered; grey is missed.</p>'
            '<div class="maps" style="display:flex;flex-wrap:wrap;gap:1rem"></div></div>'
            f"<script>{MAP_SCRIPT}</script>")
