#!/usr/bin/env python3
"""Names that come from user data must reach the report's innerHTML escaped.

Sample, tool, plasmid and record names, and feature fields (type, category, source, version, confidence,
coordinates) are interpolated into HTML strings by the explorer scripts. A name such as
``<img src=x onerror=...>"'</script>`` must come out as text in every one of them.

The inline scripts are run in node against a minimal fake DOM (test/report_xss_harness.js) with that name
used for every sample, tool, plasmid, record and feature field; every HTML string they assign is checked.
A second, static check covers the standalone explorer and enterprise templates, which are not run here:
their data interpolations into HTML must go through pbEsc.

Node is optional: without it the dynamic half prints why it was skipped and exits 0.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "python"))

import build_html_report as bhr  # noqa: E402

HOSTILE = "<img src=x onerror=alert(1)>\"'</script><b>"


def scripts():
    base = bhr.visual_quality_section([], [], __import__("pathlib").Path(tempfile.mkdtemp()))
    parts = [base[base.index("</script><script>") + len("</script><script>"):]]
    for fn in (bhr.advanced_visual_script, bhr.record_dotplot_script, bhr.context_visual_script,
               bhr.plasmid_summary_script, bhr.structural_and_feature_tracks_script,
               bhr.protein_annotation_script, bhr.bin_flow_script, bhr.explorer_navigation_script,
               bhr.agreement_and_comparison_script):
        parts.append(fn())
    out = []
    for text in parts:
        text = re.sub(r"<style>.*?</style>", "", text, flags=re.S)
        out.extend(b for b in re.findall(r"<script>(.*?)</script>", text, flags=re.S) if b.strip())
    return out


def pb_esc_source():
    src = open(os.path.join(ROOT, "python", "build_html_report.py"), encoding="utf-8").read()
    line = next(l for l in src.splitlines() if l.startswith("<script>window.pbEsc="))
    line = line[len("<script>"):-len("</script>")]
    return line.replace("{{", "{").replace("}}", "}").replace(chr(92) * 2 + "u", chr(92) + "u")


def fixture():
    n = HOSTILE
    tool = {"plasmid_recovery": {n: {"completeness": 0.95, "covered_intervals": [[0, 100]]}},
            "blocks": [{"target": n, "target_start": 0, "target_end": 100, "record_id": n, "strand": "+", "query_start": 0,
                        "query_end": 100, "query_length": 100, "matches": 90, "block_length": 100, "mapq": 60,
                        "molecule_type": "PLASMID",
                        "local_alignment": {"reference": n, "prediction": n, "meaning": n}}],
            "blocks_omitted": 0, "bin_assignment_flows": [{"bin_id": n, "true_plasmid": n, "status": n, "aligned_bp": 10}],
            "structural_diagnostics": {}, "protein_features": []}
    feat = {"sequence_id": n, "feature_type": n, "label": n, "name": n, "product": n, "category": n, "start": n, "end": n,
            "strand": "+", "source": n, "version": n, "confidence": n, "status": "complete"}
    viz = {"truth_plasmids": {n: {"length": 5000}}, "tools": {n: tool}, "amr_features": [dict(feat, start=5, end=9)],
           "context_features": [dict(feat, start=1, end=2)], "protein_features": [feat], "circular_truth_plasmids": [n]}
    row = {"sample": n, "tool": n, "status": "scored", "f1": 0.9, "precision": 0.9, "recall": 0.9, "plasmid_recall": 1,
           "bin_f1": 0.5, "contamination": 0, "unmapped": 0, "composite": 0.9, "runtime_min": 1, "memory_gb": 1, "collinear": 1}
    return {"matrix": [row], "visualizations": {n: viz}, "visualization_sources": {}, "staging": {"mode": "inline"}}


def check_dynamic():
    node = shutil.which("node")
    if not node:
        print("SKIP dynamic escaping check: node is not installed")
        return
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "in.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"data": fixture(), "name": HOSTILE, "scripts": scripts(), "pbEsc": pb_esc_source()}, fh)
        run = subprocess.run([node, os.path.join(HERE, "report_xss_harness.js"), path], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert run.returncode == 0, run.stderr
    result = json.loads(run.stdout)
    html = result["html"]
    assert len(html) >= 6, "expected the explorer scripts to render something: %r" % result["errors"]
    joined = "\n".join(html)
    for bad in ("<img", "<b>", "</script", "onerror=alert(1)>\"", "\"'<"):
        assert bad not in joined, "unescaped %r reached innerHTML:\n%s" % (bad, [h for h in html if bad in h][:2])
    assert "&lt;img src=x onerror=alert(1)&gt;&quot;&#39;&lt;/script&gt;" in joined
    # The option/attribute sites must have been exercised, not silently skipped by a script error.
    assert any("<option value=\"&lt;img" in h for h in html), result["errors"]
    assert any("data-n=\"&lt;img" in h for h in html), result["errors"]
    assert any("<li>&lt;img" in h for h in html), result["errors"]


def check_static_templates():
    """The standalone templates are not run; their string-valued data fields must go through pbEsc."""
    explorer = open(os.path.join(ROOT, "assets", "explorer", "template.html"), encoding="utf-8").read()
    enterprise = open(os.path.join(ROOT, "assets", "enterprise", "template.html"), encoding="utf-8").read()
    for text in (explorer, enterprise):
        assert "const pbEsc" in text
    for raw in ("'\">' + id + '</option>'", "'\">' + s.id + '</option>'", "'\">' + p.id + '</option>'",
                "<span class=\"value\">${p.product}</span>", "<span class=\"value\">${c.status}</span>",
                "<span class=\"value\">${seg.type}</span>"):
        assert raw not in explorer, "unescaped interpolation in the explorer template: " + raw
    for raw in ("${sid} · ${tool.label}</div>", "<span class=\"tool-name\">${t.label}</span>",
                "data-plasmid=\"${p.id}\"", "data-contig=\"${c.id}\"", "${meta.organism}</span>"):
        assert raw not in enterprise, "unescaped interpolation in the enterprise template: " + raw


def main():
    check_static_templates()
    check_dynamic()
    print("OK")


if __name__ == "__main__":
    main()
