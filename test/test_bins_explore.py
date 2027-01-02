#!/usr/bin/env python3
"""The pure parts of the Bins explore kit (assets/report/bins_explore.html), run in Node with no page: the smoothed density, the quartiles, the treemap layout and the brush test.

  * a density integrates to about one and peaks at the data; quartiles of 1..5 are 2, 3, 4;
  * treemap areas are proportional to the values and add up to the whole box; zero and blank values take no area;
  * a brush keeps a bin only when every brushed feature has a value inside the range: a blank is not a zero and is never kept.
Skips (and says so) when Node is not installed. Standard library only.
"""
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ok = True


def check(label, good, detail=""):
    global ok
    print(f"  {'ok  ' if good else 'FAIL'}  {label}{'' if good else ' -> ' + str(detail)[:300]}")
    ok &= bool(good)


node = shutil.which("node")
if not node:
    print("  skip  Node is not installed: nothing here ran")
    print("PASS")
    sys.exit(0)
kit = open(os.path.join(ROOT, "assets", "report", "bins_explore.html"), encoding="utf-8").read()
script = re.search(r"<script>(.*)</script>", kit, re.S).group(1)
harness = """const vm=require('vm');const w={};const doc={getElementById(){return null;},querySelector(){return null;},addEventListener(){}};
vm.runInNewContext(%s,{window:w,document:doc});const E=w.pbBinsExplore;
const d=E.kde([0,0.1,-0.1],-2,2,400,0.3);let area=0;for(let i=1;i<d.length;i++)area+=(d[i][0]-d[i-1][0])*(d[i][1]+d[i-1][1])/2;
const peak=d.reduce((a,p)=>p[1]>a[1]?p:a,[0,0]);
const tm=E.treemap([{label:'a',value:1},{label:'b',value:3},{label:'z',value:0},{label:'n',value:NaN}],0,0,100,40,false);
console.log(JSON.stringify({area,peak:peak[0],q:[E.quantile([1,2,3,4,5],.25),E.quantile([1,2,3,4,5],.5),E.quantile([1,2,3,4,5],.75)],empty:E.quantile([],.5),
 tm:tm.map(c=>[c.item.label,c.x,c.w,c.h]),tmv:E.treemap([{label:'a',value:1},{label:'b',value:1}],0,0,10,10,true).map(c=>[c.y,c.h]),tmz:E.treemap([{label:'a',value:0}],0,0,10,10,false).length,
 keep:[E.keepBrush({cn:[1,2]},{cn:'1.5'}),E.keepBrush({cn:[1,2]},{cn:''}),E.keepBrush({cn:[1,2]},{cn:'2.5'}),E.keepBrush({cn:[0,2]},{}),E.keepBrush({},{}),E.keepBrush({cn:[1,2],gc:[0,1]},{cn:'1.5',gc:'2'})]}));""" % json.dumps(script)
res = subprocess.run([node, "-e", harness], capture_output=True, text=True, timeout=60)
check("the kit loads without a page", res.returncode == 0, res.stderr)
if res.returncode == 0:
    r = json.loads(res.stdout.strip().splitlines()[-1])
    check("a density integrates to about one", abs(r["area"] - 1) < 0.02, r["area"])
    check("and peaks at the data", abs(r["peak"]) < 0.15, r["peak"])
    check("quartiles of 1 to 5 are 2, 3, 4, and of nothing is nothing", r["q"] == [2, 3, 4] and r["empty"] is None, r)
    check("treemap widths are proportional and fill the box; zero and blank take no area", [c[0] for c in r["tm"]] == ["a", "b"] and r["tm"][0][2] == 25 and r["tm"][1][1] == 25 and r["tm"][1][2] == 75, r["tm"])
    check("a vertical treemap splits the height", r["tmv"] == [[0, 5], [5, 5]], r["tmv"])
    check("nothing to lay out gives nothing", r["tmz"] == 0)
    check("a brush keeps a value in range, drops one outside, and never keeps a blank", r["keep"] == [True, False, False, False, True, False], r["keep"])

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
