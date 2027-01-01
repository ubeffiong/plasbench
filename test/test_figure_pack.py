#!/usr/bin/env python3
"""The figure pack (assets/report/figure_pack.html): the zip it writes is a valid archive with the right bytes, and it packs only the figures that are visible.

  * Node builds a zip of two files with the kit's own writer; Python's zipfile opens it, finds no bad member, and reads back exactly the bytes and names;
  * the checksums match (the kit's crc32 of 'hello' is the standard one);
  * a hidden card is not packed, the same figure is packed once, and a figure with no chart gives no SVG and no empty CSV.
Skips (and says so) when Node is not installed. Standard library only.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
import zlib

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
kit = open(os.path.join(ROOT, "assets", "report", "figure_pack.html"), encoding="utf-8").read()
script = re.search(r"<script>(.*)</script>", kit, re.S).group(1)
harness = """const vm=require('vm');const w={};
const mk=(fig,src,svg,csv,hidden)=>({hidden:!!hidden,closest:()=>null,getAttribute:k=>({'data-figure':fig,'data-sources':src})[k]||null,
  querySelector:s=>s==='svg.gs-chart'?(svg?{cloneNode:()=>({setAttribute(){},appendChild(){},_s:svg}),viewBox:{baseVal:{height:100}}}:null):(s==='script.gs-data'?(csv?{textContent:csv}:null):null)});
const cards=[mk('a','t1','<svg id="a"/>','[{"x":1,"y":"a,b"}]'),mk('b','t2','<svg id="b"/>','[{"x":2}]',true),mk('a','t1','<svg id="dup"/>','[{"x":9}]'),mk('c','t3',null,'[]')];
const doc={querySelectorAll:()=>cards,querySelector:()=>({content:'PlasBench test stamp'}),createElementNS:()=>({setAttribute(){},set textContent(v){}}),body:{}};
class XS{serializeToString(n){return n._s||'<svg/>';}}
vm.runInNewContext(%s,{window:w,document:doc,TextEncoder,XMLSerializer:XS,Uint8Array,Blob:function(){},URL:{}});
const files=w.pbPack.collect('x');const enc=new TextEncoder();
const z=w.pbPack.zip([{name:'one.txt',data:enc.encode('hello')},{name:'dir/two.csv',data:enc.encode('a,b\\n1,2\\n')}]);
console.log(JSON.stringify({crc:w.pbPack.crc32(enc.encode('hello')),names:files.map(f=>f.name),csv:new TextDecoder().decode(files.find(f=>f.name==='a.csv').data),zip:Buffer.from(z).toString('base64')}));""" % json.dumps(script)
res = subprocess.run([node, "-e", harness], capture_output=True, text=True, timeout=60)
check("the kit loads without a page", res.returncode == 0, res.stderr)
if res.returncode == 0:
    import base64
    r = json.loads(res.stdout.strip().splitlines()[-1])
    check("the kit's crc32 is the standard one", r["crc"] == zlib.crc32(b"hello") & 0xFFFFFFFF, r["crc"])
    z = zipfile.ZipFile(io.BytesIO(base64.b64decode(r["zip"])))
    check("the zip opens and every member passes its checksum", z.testzip() is None, z.testzip())
    check("names and bytes come back exactly", z.namelist() == ["one.txt", "dir/two.csv"] and z.read("one.txt") == b"hello" and z.read("dir/two.csv") == b"a,b\n1,2\n", z.namelist())
    check("a hidden card is not packed, a repeated figure is packed once, a figure with no chart gives nothing", r["names"] == ["a.svg", "a.csv"], r["names"])
    check("the csv carries the stamp and quotes a comma", r["csv"].startswith("# PlasBench test stamp | figure a") and '"a,b"' in r["csv"], r["csv"])

print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
