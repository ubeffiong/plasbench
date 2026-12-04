"""The plasmid explorer of a published panel (plasmids/<panel>.html): three levels, all from the recovered positions the board keeps.

  1. species   for each tool how many reference plasmids were recovered fully, partly or not; recovery against plasmid length; one row per plasmid
  2. isolate   the plasmids of one isolate side by side
  3. plasmid   the circular map: where each tool recovered sequence and where it did not

Plasmids are never overlaid on one another: they do not share coordinates. Standard library only.
"""
import html
import json
from pathlib import Path

import visuals

FULL = 0.95          # a plasmid counts as fully recovered from this share of its length
FEW = 20             # species with fewer isolates are described, with no conclusion drawn


def esc(value, limit=160):
    return html.escape(" ".join(str(value).split())[:limit], quote=True)


def data(coverage_rows, species):
    """{"tools", "colours", "plasmids": [{id, sample, species, length, runs: {tool: [[a, b]]}, share: {tool: fraction}}]}; impossible rows are dropped."""
    plasmids = {}
    for row in coverage_rows:
        try:
            length = int(row["length"])
            runs = [[int(x) for x in part.split("-")] for part in row.get("intervals", "").split(";") if part]
        except (ValueError, KeyError):
            continue
        if length <= 0 or any(len(r) != 2 or not 0 <= r[0] < r[1] <= length for r in runs):
            continue
        item = plasmids.setdefault((row["sample"], row["plasmid"]), {"id": row["plasmid"][:60], "sample": row["sample"][:80], "species": species.get(row["sample"], "unknown")[:60],
                                                                     "length": length, "runs": {}, "share": {}})
        item["runs"][row["tool"]] = runs
        item["share"][row["tool"]] = round(sum(b - a for a, b in runs) / length, 4)
    tools = sorted({t for p in plasmids.values() for t in p["share"]})[:6]
    colour = visuals.colours(tools)
    return {"tools": tools, "colours": {t: colour[t][0] for t in tools}, "full": FULL, "few": FEW,
            "plasmids": sorted(plasmids.values(), key=lambda p: (p["species"], -p["length"], p["sample"], p["id"]))}


SCRIPT = """(function(){const D=JSON.parse(document.getElementById("d").textContent),NS="http://www.w3.org/2000/svg",$=i=>document.getElementById(i);
function el(n,a,t){const e=document.createElementNS(NS,n);for(const k in a)e.setAttribute(k,a[k]);if(t!==undefined)e.textContent=t;return e;}
function h(n,t,c){const e=document.createElement(n);if(t!==undefined)e.textContent=t;if(c)e.className=c;return e;}
const species=[...new Set(D.plasmids.map(p=>p.species))];let shown=200;
for(const s of ["All species",...species]){const o=h("option",s);o.value=s;$("sp").appendChild(o);}
function chosen(){return D.plasmids.filter(p=>$("sp").value==="All species"||p.species===$("sp").value);}
function level1(){const P=chosen(),n=new Set(P.map(p=>p.sample)).size;
$("count").textContent=P.length+" reference plasmids in "+n+" isolates."+(n<D.few?" Fewer than "+D.few+" isolates: counts only, no conclusion.":"");
const bars=$("bars");bars.textContent="";
for(const t of D.tools){let f=0,p=0,z=0;for(const x of P){const s=x.share[t]||0;if(s>=D.full)f++;else if(s>0)p++;else z++;}
const svg=el("svg",{viewBox:"0 0 600 26",role:"img","aria-label":t+": "+f+" fully, "+p+" partly, "+z+" not recovered"});let x=110;const W=380,T=Math.max(P.length,1);
svg.appendChild(el("text",{x:104,y:17,"text-anchor":"end","font-size":12,fill:"var(--fg)"},t));
for(const[v,o,l] of [[f,1,"fully"],[p,.45,"partly"],[z,0,"not"]]){const w=W*v/T,r=el("rect",{x:x,y:5,width:w,height:16,fill:o?D.colours[t]:"var(--line)","fill-opacity":o||1});r.appendChild(el("title",{},v+" "+l+" recovered"));svg.appendChild(r);x+=w;}
svg.appendChild(el("text",{x:498,y:17,"font-size":11,fill:"var(--muted)"},f+" / "+p+" / "+z));bars.appendChild(svg);}
const sc=$("scatter");sc.textContent="";const top=Math.max(...P.map(p=>p.length),1000),lo=Math.log10(500),hi=Math.log10(top);
const X=v=>50+520*(Math.log10(Math.max(v,500))-lo)/Math.max(hi-lo,.1),Y=v=>230-200*v;
const svg=el("svg",{viewBox:"0 0 600 270",role:"img","aria-label":"Recovery against plasmid length"});
for(const v of [0,.5,1]){svg.appendChild(el("line",{x1:50,x2:570,y1:Y(v),y2:Y(v),stroke:"var(--line)"}));svg.appendChild(el("text",{x:42,y:Y(v)+4,"text-anchor":"end","font-size":11,fill:"var(--muted)"},(v*100)+"%"));}
for(const v of [1000,10000,100000,1000000])if(v<=top*1.05)svg.appendChild(el("text",{x:X(v),y:248,"text-anchor":"middle","font-size":11,fill:"var(--muted)"},(v/1000)+" kbp"));
svg.appendChild(el("text",{x:310,y:266,"text-anchor":"middle","font-size":11,fill:"var(--fg)"},"plasmid length (log scale)"));
for(const t of D.tools)for(const p of P){const c=el("circle",{cx:X(p.length),cy:Y(p.share[t]||0),r:3.5,fill:D.colours[t],"fill-opacity":.65});c.appendChild(el("title",{},t+" · "+p.id+" · "+p.length.toLocaleString()+" bp · "+Math.round(100*(p.share[t]||0))+"%"));c.style.cursor="pointer";c.onclick=()=>open(p);svg.appendChild(c);}
sc.appendChild(svg);
const body=$("heat");body.textContent="";const head=h("tr");for(const c of ["Plasmid","Isolate","Species","Length",...D.tools])head.appendChild(h("th",c));body.appendChild(head);
for(const p of P.slice(0,shown)){const tr=h("tr"),td=h("td"),b=h("button",p.id,"link");b.type="button";b.onclick=()=>open(p);td.appendChild(b);tr.appendChild(td);
tr.appendChild(h("td",p.sample));tr.appendChild(h("td",p.species));tr.appendChild(h("td",p.length.toLocaleString(),"num"));
for(const t of D.tools){const s=p.share[t]||0,c=h("td",Math.round(100*s)+"%","num");c.style.background="color-mix(in srgb, "+D.colours[t]+" "+Math.round(70*s)+"%, transparent)";tr.appendChild(c);}body.appendChild(tr);}
$("more").hidden=P.length<=shown;$("more").textContent="Show more ("+(P.length-shown)+" left)";}
function at(f,r){const a=f*2*Math.PI-Math.PI/2;return[(150+r*Math.cos(a)).toFixed(2),(150+r*Math.sin(a)).toFixed(2)];}
function arc(s,e,r){if(e-s>=0.9999)e=s+0.9999;const p=at(s,r),q=at(e,r);return"M"+p+" A"+r+" "+r+" 0 "+(e-s>0.5?1:0)+" 1 "+q;}
function circle(p){const fig=h("figure"),svg=el("svg",{viewBox:"0 0 300 300",role:"img","aria-label":"Recovery of "+p.id});
D.tools.forEach((t,i)=>{const r=118-i*14;svg.appendChild(el("circle",{cx:150,cy:150,r:r,fill:"none",stroke:"var(--line)","stroke-width":11}));
for(const[a,b]of(p.runs[t]||[])){const path=el("path",{d:arc(a/p.length,b/p.length,r),fill:"none",stroke:D.colours[t],"stroke-width":11});path.appendChild(el("title",{},t+": "+a.toLocaleString()+"-"+b.toLocaleString()+" bp"));svg.appendChild(path);}});
for(let k=0;k<8;k++){const q=at(k/8,134);svg.appendChild(el("text",{x:q[0],y:q[1],"font-size":9,"text-anchor":"middle",fill:"var(--muted)"},Math.round(p.length*k/8/1000)+"k"));}
svg.appendChild(el("text",{x:150,y:148,"text-anchor":"middle","font-size":12,fill:"var(--fg)"},p.id.slice(0,22)));svg.appendChild(el("text",{x:150,y:164,"text-anchor":"middle","font-size":11,fill:"var(--muted)"},p.length.toLocaleString()+" bp"));
const cap=h("figcaption",D.tools.map(t=>t+" "+Math.round(1000*(p.share[t]||0))/10+"%").join(" · "));fig.append(svg,cap);return fig;}
function isolate(s){$("iso").value=s;$("maps").textContent="";for(const p of D.plasmids.filter(p=>p.sample===s))$("maps").appendChild(circle(p));}
function open(p){isolate(p.sample);const i=D.plasmids.filter(x=>x.sample===p.sample).indexOf(p),f=$("maps").children[i];if(f){f.style.outline="3px solid var(--accent)";f.scrollIntoView({behavior:"smooth",block:"center"});}}
for(const s of [...new Set(D.plasmids.map(p=>p.sample))].sort()){const o=h("option",s);o.value=s;$("iso").appendChild(o);}
$("sp").onchange=()=>{shown=200;level1();};$("iso").onchange=()=>isolate($("iso").value);$("more").onclick=()=>{shown+=200;level1();};
level1();if(D.plasmids.length)isolate(D.plasmids[0].sample);})();"""


def page(title, payload, css):
    blob = json.dumps(payload).replace("<", "\\u003c")
    legend = " ".join(f'<span style="border-bottom:5px solid {payload["colours"][t]};margin-right:.8rem">{esc(t)}</span>' for t in payload["tools"])
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>Plasmid explorer · {esc(title)}</title><style>{css}\nbutton.link{{border:0;background:none;color:var(--accent);cursor:pointer;font:inherit;padding:0;text-decoration:underline}}</style></head><body>"
            f'<main class="wrap"><nav><a href="../">OPBI home</a><a href="../#leaderboard">Leaderboard</a></nav><h1>Plasmid explorer</h1><p>{esc(title)}</p><p>{legend}</p>'
            '<p class="note">Shown only for submissions whose researchers agreed to it. Public reference plasmids; a description of recovery, not a ranking.</p>'
            '<h2>1. By species</h2><p><label>Species <select id="sp"></select></label> <span id="count"></span></p>'
            f"<h3>Fully (at least {round(100 * FULL)}%), partly or not recovered</h3><div id=\"bars\"></div>"
            '<h3>Recovery against plasmid length</h3><figure class="zoom-me" id="scatter"></figure>'
            '<h3>Every plasmid (click a name for its map)</h3><div class="scroll"><table id="heat"></table></div><button type="button" class="link" id="more"></button>'
            '<h2>2 and 3. One isolate, plasmid by plasmid</h2><p><label>Isolate <select id="iso"></select></label> A coloured arc is recovered sequence; grey is missed. Outer ring first.</p>'
            '<div class="maps" id="maps" style="display:flex;flex-wrap:wrap;gap:1rem"></div></main>'
            f'<script type="application/json" id="d">{blob}</script><script>{SCRIPT}</script></body></html>\n')


def build(root, panels, species_of, site, css):
    """Write plasmids/<panel>.html for each PUBLISHED panel [(meta)]; returns {panel_id: relative link}."""
    links = {}
    for meta in panels:
        folder = Path(root) / "docs" / "leaderboard" / meta["panel_id"]
        payload = data(visuals.read_tsv(folder / "coverage.tsv"), species_of(root, meta))
        if not payload["plasmids"]:
            continue
        target = Path(site) / "plasmids"
        target.mkdir(parents=True, exist_ok=True)
        (target / f"{meta['panel_id']}.html").write_text(page(meta["title"], payload, css), encoding="utf-8", newline="\n")
        links[meta["panel_id"]] = f"plasmids/{meta['panel_id']}.html"
    return links
