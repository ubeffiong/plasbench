#!/usr/bin/env python3
"""report_evidence.py: every panel says which state it is in and why, only tables the run wrote are shown, hostile text is escaped, a hold-out run gets no per-isolate report, and the script's pure functions (run in node when it is installed) filter, export and keep state without computing anything."""
import json
import re
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import plan_analyses as pa  # noqa: E402
import report_evidence as ev  # noqa: E402
import report_layout  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:400]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def tsv(path, header, rows):
    Path(path).write_text("\t".join(header) + "\n" + "".join("\t".join(str(x) for x in r) + "\n" for r in rows), encoding="utf-8")


PAGE = "<html><head><style></style></head><body><main><section id='recommendations'><h2>R</h2></section></main></body></html>"

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    tsv(tmp / "benchmark.plan_analyses.tsv", ["analysis", "command", "status", "reason", "seconds", "outputs"],
        [["irt-rank", "irt_rank.py", "ran", "", "1", "benchmark.irt_rank.tsv"], ["generalisation-curve", "", "skipped", "no <script>alert(1)</script> here", "", ""],
         ["ladder", "x", "failed", "boom", "1", ""]])
    header = list(__import__("irt_rank").RANK_FIELDS)
    tsv(tmp / "benchmark.irt_rank.tsv", header, [["short_read", "", "f1", "mob"] + ["1"] * (len(header) - 5) + ["too_few_clusters"]])
    tsv(tmp / "benchmark.epi_fidelity.tsv", ["renamed", "columns"], [["a", "b"]])
    tsv(tmp / "scores.tsv", ["sample", "tool", "analysis_track", "f1"], [["s1", "mob", "short_read", "0.9"], ["s2", "mob", "short_read", "0.8"], ["s1", "baseline_all", "short_read", "0.1"]])
    tsv(tmp / "benchmark.truth_provenance.tsv", ["sample", "reference_tier"], [["s1", "1"], ["s2", "3"]])

    status = ev.load_status(tmp)
    state = lambda table, analysis: ev.panel_state(tmp, table, status, analysis)
    check("a table whose every row lacks evidence is underpowered", state("irt_rank", "irt-rank")[0] == "underpowered", state("irt_rank", "irt-rank"))
    check("a skipped analysis is unavailable and keeps its reason", state("generalisation", "generalisation-curve")[0] == "unavailable" and "alert" in state("generalisation", "generalisation-curve")[2])
    check("a failed analysis is failed with its own message", state("ladder", "ladder") == ("failed", [], "boom"))
    check("a table that breaks its column contract is invalid and draws nothing", state("epi_fidelity", "epi-fidelity")[:2] == ("invalid", []), state("epi_fidelity", "epi-fidelity"))
    check("a manual analysis that was not run names its command", "plasbench analysis metamorphic-audit" in state("metamorphic", "metamorphic-audit")[2])
    check("coverage counts isolates by track and tier, without the baselines", ev.coverage(tmp, tmp / "scores.tsv") == {("short_read", "1"): 1, ("short_read", "3"): 1}, ev.coverage(tmp, tmp / "scores.tsv"))

    html = ev.inject(PAGE, str(tmp), None, str(tmp / "scores.tsv"))
    check("the board is added before the recommendations", 0 < html.index("id='evidence-board'") < html.index("id='recommendations'"))
    check("text from a run table is escaped", "<script>alert(1)</script>" not in html and "&lt;script&gt;alert(1)" in html)
    check("no page address is fetched from elsewhere", "http://" not in html.split("<main>")[1] and "https://" not in html.split("<main>")[1])
    check("every analysis of the plan has a row", all(f">{n}</td>" in html for n in pa.WIRING if n != "plan-analyses"), [n for n in pa.WIRING if f">{n}</td>" not in html and n != "plan-analyses"])
    check("every analysis names its tables", not [n for n in pa.WIRING if n not in ev.ANALYSIS_TABLES and pa.WIRING[n][0] == "stage6" and n != "plan-analyses"],
          [n for n in pa.WIRING if n not in ev.ANALYSIS_TABLES and pa.WIRING[n][0] == "stage6" and n != "plan-analyses"])
    check("the same inputs give the same page", html == ev.inject(PAGE, str(tmp), None, str(tmp / "scores.tsv")))
    view = next(v for v in report_layout.VIEWS if v[0] == "evidence")
    check("every evidence section belongs to the evidence view", set(ev.SECTION_IDS) <= set(report_layout._ids(view[6])), view[6])

    # hold-out: the builder writes a notice and nothing about any isolate
    canary = "CANARYSEQUENCEID"
    (tmp / "HOLDOUT").write_text("")
    tsv(tmp / "scores.tsv", ["sample", "tool", "analysis_track", "f1"], [[canary, "mob", "short_read", "0.9"]])
    tsv(tmp / "status.tsv", ["sample", "tool", "status"], [[canary, "mob", "completed"]])
    tsv(tmp / "lb.tsv", ["tool"], [["mob"]])
    out = tmp / "report.html"
    r = subprocess.run([sys.executable, str(ROOT / "python" / "build_html_report.py"), "--project-root", str(ROOT), "--scores", str(tmp / "scores.tsv"), "--tool-status", str(tmp / "status.tsv"),
                        "--leaderboard", str(tmp / "lb.tsv"), "--out", str(out)], capture_output=True, text=True)
    text = out.read_text(encoding="utf-8") if out.is_file() else ""
    check("a hold-out run gets a withheld notice, with no isolate in it", r.returncode == 0 and "Report withheld" in text and canary not in text, r.stderr[-400:])
    (tmp / "HOLDOUT").unlink()
    check("an ordinary run is not withheld", ev.holdout_reason(tmp) == "")

NODE = shutil.which("node")


def panel_checks():
    """The ranking and truth panels: a thin row shows no rank, interval or verdict, tracks are never mixed, and a blank is not drawn as zero."""
    import report_evidence_charts as ch
    import report_evidence_panels as panels
    with tempfile.TemporaryDirectory() as raw:
        tmp = Path(raw)
        tsv(tmp / "benchmark.irt_rank.tsv", ["analysis_track", "task", "metric", "tool", "isolates", "clusters", "ability_mean", "ability_lo", "ability_hi",
                                             "p_best", "expected_rank", "rank_lo", "rank_hi", "draws", "status"],
            [["short_read", "", "f1", "A", "6", "3", "0.1", "0", "0.2", "0.9876", "1.234", "1", "2", "10", "too_few_clusters"],
             ["long_read", "", "f1", "B", "9", "9", "0.1", "0", "0.2", "0.5555", "1.500", "1", "2", "10", "exploratory"]])
        out = dict((i, h) for i, _l, h in panels.sections(str(tmp), {}, ev.claim_tiers()))
        ranking = out["ev-ranking"]
        check("a thin group shows no rank or probability", "0.9876" not in ranking and "1.234" not in ranking and "withheld: too few clusters" in ranking)
        check("an adequately sized group does", "0.5555" in ranking and "1.500" in ranking)
        check("each analysis track has its own card", "data-ev-track='short_read'" in ranking and "data-ev-track='long_read'" in ranking)
        check("a panel with no table says why and draws nothing", "was not written" in out["ev-truth"] and "<svg" not in out["ev-truth"])
    check("a blank value is written as not available, never drawn as an empty bar",
          "not available" in ch.bar_chart("t", [{"label": "a", "value": ch.number(""), "tool": ""}], "x") and "<rect" not in
          ch.bar_chart("t", [{"label": "a", "value": None}], "x").split("</pattern></defs>")[1])
    check("the status of a boundary group with too few replicons counts as thin", "too_few" in ev.THIN_STATUSES)


GUARD_PROBE = r"""
const vm = require('vm'), fs = require('fs');
const code = fs.readFileSync(process.argv[1], 'utf8').replace(/^\s*<script>/, '').replace(/<\/script>\s*$/, '');
const written = [], listeners = {};
const maps = { contains: t => t === 'in-maps' };
const location = { hash: '#view-evidence' };
const history = { replaceState: (s, t, u) => { written.push(u); location.hash = u; } };
const document = { addEventListener: (t, f) => { listeners[t] = f; }, getElementById: id => id === 'plasmid-maps' ? maps : null };
vm.runInNewContext(code, { window: { history }, history, location, document });
const write = u => history.replaceState(null, '', u);
write('#plasmid-maps?a=1');                                   // drawn on load: must not move the reader
listeners.pointerdown({ isTrusted: false, target: 'in-maps' }); write('#plasmid-maps?a=2');   // a scripted click is not the reader
listeners.pointerdown({ isTrusted: true, target: 'rail' }); write('#plasmid-maps?a=3');       // the reader is elsewhere
listeners.pointerdown({ isTrusted: true, target: 'in-maps' }); write('#plasmid-maps?a=4');    // the reader is in the figure
listeners.pointerdown({ isTrusted: true, target: 'rail' }); write('#plasmid-maps?a=5');       // the address already names the figure
console.log(JSON.stringify(written));
"""
if NODE:
    script = (ROOT / "assets" / "report" / "evidence_script.html").read_text(encoding="utf-8")
    script = script[script.index(">") + 1:script.rindex("</script>")]
    probe = """
const e = globalThis.pbEvidence;
console.log(JSON.stringify({
  match: [e.matches({state: 'failed'}, {state: 'failed'}), e.matches({state: 'failed'}, {state: 'exploratory'}), e.matches({}, {state: ''})],
  csv: e.toCSV(['a'], [['=1+1'], ['-0.5'], ['x,"y"']]),
  state: e.parseState('#evidence-board?msample=s1&ev-state=failed'),
  hash: e.formatState('#evidence-board?msample=s1&ev-state=old', {state: 'failed', tier: ''}),
  record: e.figureRecord('ev-x', 'T', 'a.tsv;b.tsv', '', {}, 1, 2)}));
"""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "probe.js"
        path.write_text(script + probe, encoding="utf-8")
        r = subprocess.run([NODE, str(path)], capture_output=True, text=True, encoding="utf-8")
    got = json.loads(r.stdout) if r.returncode == 0 else {}
    check("the script runs without a document", r.returncode == 0, r.stderr[-400:])
    check("filters match exactly and an empty filter keeps everything", got.get("match") == [True, False, True], got.get("match"))
    check("CSV export quotes, and a formula-like cell cannot run in a spreadsheet, while a negative number stays a number", got.get("csv") == "a\n'=1+1\n-0.5\n\"x,\"\"y\"\"\"\n", got.get("csv"))
    check("filter state is read from and written to the address without losing the viewer's own", got.get("state") == {"state": "failed"} and got.get("hash") == "#evidence-board?msample=s1&ev-state=failed", got)
    check("a figure record names its source tables and row counts", got.get("record", {}).get("source_tables") == ["a.tsv", "b.tsv"] and got["record"]["rows_shown"] == 1)
    r = subprocess.run([NODE, "-e", GUARD_PROBE, str(ROOT / "assets" / "report" / "hash_guard.html")], capture_output=True, text=True, encoding="utf-8")
    got = json.loads(r.stdout) if r.returncode == 0 else None
    check("a figure cannot move the reader by rewriting the address, but keeps its own link current once used",
          got == ["#plasmid-maps?a=4", "#plasmid-maps?a=5"], got if got is not None else r.stderr[-400:])
else:
    print("  SKIP the script functions: node is not installed")

panel_checks()


def wiring_checks():
    """Every table the plan analyses write has a panel, or is named with the reason it has none."""
    import report_evidence_panels as panels
    source = "".join((ROOT / "python" / f"report_evidence{x}.py").read_text(encoding="utf-8") for x in ("_panels", "_plasmid", "_rest"))
    drawn = set(re.findall(r'panel\(ctx, "[a-z-]+", "[^"]*", "([a-z_]+)"', source))
    tables = {t for names in ev.ANALYSIS_TABLES.values() for t in names}
    listed = set(panels.DRAWN_ELSEWHERE) | set(panels.BOARD_ONLY)
    check("every plan table is drawn or has a written exclusion", not tables - drawn - listed, sorted(tables - drawn - listed))
    check("no exclusion is left over for a table that now has a panel", not drawn & listed, sorted(drawn & listed))
    check("a plasmid links to the map viewer, with its characters escaped", panels.map_link("s 1/p#2") == "#plasmid-maps?msample=s%201&mplasmid=p%232", panels.map_link("s 1/p#2"))
    check("an isolate name cannot make the drawer link outside the run", panels.evidence_files(str(ROOT), "../x", "t") == [])


wiring_checks()

def rest_checks():
    """The panels the demo cannot fill, drawn from handmade tables; a withheld model shows no prediction; one value makes no negative axis."""
    import tempfile
    import report_evidence_rest as rest
    with tempfile.TemporaryDirectory() as tmp:
        def table(name, header, *rows):
            (Path(tmp) / f"benchmark.{name}.tsv").write_text("".join("\t".join(r) + "\n" for r in (header, *rows)), encoding="utf-8")
        table("metamorphic", ("tool", "transform", "status", "base_overlap", "contigs_changed", "partition_agreement", "detail"),
              ("a", "reorder", "identical", "1.0000", "0", "", ""), ("a", "rename", "differs_in_calls", "0.5000", "3", "", ""))
        table("metric_axioms", ("axiom", "metric", "trials", "result", "counterexample"), ("rag_bag", "nmi", "5", "violated", "x"), ("rag_bag", "ari", "5", "satisfied", ""))
        table("difficulty_model", ("tool", "plasmids", "recovered", "cv_auc", "status", "coef_log_length", "coef_gc_offset", "coef_repeat_density", "coef_shared_with_others"),
              ("a", "4", "2", "", "withheld", "0", "0", "0", "0"))
        table("difficulty_plasmids", ("tool", "sample_id", "replicon_id", "log_length", "gc_offset", "repeat_density", "shared_with_others", "observed", "predicted"),
              ("a", "s", "p", "9", "0", "0", "0", "1", "0.7654"))
        html = {i: section for i, _l, section in rest.sections(tmp, {}, ev.claim_tiers())}
        check("disk use that was not recorded is not measured, never 0", "Not measured in this run" in html["ev-cost"])
        (Path(tmp) / "tool_run_resources.tsv").write_text("sample\ttool\tdisk_read_mb\tdisk_written_mb\trun_folder_kb\ns\ta\t12.5\t\t\n", encoding="utf-8")
        shown = {i: section for i, _l, section in rest.sections(tmp, {}, ev.claim_tiers())}["ev-cost"]
        check("recorded disk use is shown and the blanks stay not measured", "12.5" in shown and "not measured" in shown)
    check("a stability grid draws each outcome", ">same<" in html["ev-robustness"] and "calls differ" in html["ev-robustness"])
    check("the metric grid is one card, not one per metric", html["ev-design"].count("id='ev-axioms") == 1, html["ev-design"].count("id='ev-axioms"))
    check("a withheld model shows no prediction", "0.7654" not in html["ev-difficulty"])


rest_checks()


def graph_checks():
    """The graph view: unavailable without a graph; with one, segments are labelled only through contigs of the same sequence, and the layout is stable."""
    import tempfile
    import report_evidence_graph as graph
    with tempfile.TemporaryDirectory() as tmp:
        sdir = Path(tmp) / "s1"
        sdir.mkdir()
        none = graph.sections(tmp, {}, {})[0][2]
        check("without a graph the view says so", "Unavailable" in none and "<svg" not in none)
        a, b, c = "ACGTTGCAAG" * 3, "GGGATCCATA" * 4, "TTTTCACCCA" * 2
        (sdir / "assembly_graph.gfa").write_text(f"S\t1\t{a}\tdp:f:30\nS\t2\t{b}\nS\t3\t{c}\nL\t1\t+\t2\t+\t0M\n", encoding="utf-8")
        rc_a = a.translate(str.maketrans("ACGT", "TGCA"))[::-1]
        (sdir / "contigs.fasta").write_text(f">c1\n{rc_a}\n>c2\n{b}\n", encoding="utf-8")
        (sdir / "contigs_vs_ref.paf").write_text(f"c1\t30\t0\t30\t-\tp\t500\t0\t30\t30\t30\t60\nc2\t40\t0\t40\t+\tchr\t9000\t0\t40\t40\t40\t60\n", encoding="utf-8")
        (sdir / "truth.tsv").write_text("sequence_id\tmolecule_type\tlength\np\tPLASMID\t500\nchr\tCHROMOSOME\t9000\n", encoding="utf-8")
        (sdir / "pred_x.plasmid.fasta").write_text(f">r\n{a}\n", encoding="utf-8")
        data = graph.load_sample(tmp, "s1")
        check("a contig on the other strand labels its segment", data["truth"] == {"1": "p", "2": "chr"}, data["truth"])
        check("a tool is named on the segment its record matches", data["tools"] == {"1": {"x"}}, data["tools"])
        kept, left = graph.neighbourhood(data, "p")
        check("the neighbourhood holds the plasmid and its links, not the unlinked segment", sorted(kept) == ["1", "2"] and left == 0, kept)
        first, second = graph.sections(tmp, {}, {})[0][2], graph.sections(tmp, {}, {})[0][2]
        check("the same graph draws the same way", first == second and "<svg" in first and "data-ev-graph='s1/p'" in first)


graph_checks()

import report_evidence_charts as charts
low, _high = charts._span([0.0281])
check("one non-negative value makes no negative axis", low >= 0, low)
check("neighbouring ticks of a narrow range differ", len({charts.tick(0.9998 + k * 0.00005, 0.00005) for k in range(5)}) == 5)

if FAILURES:
    print(f"\n{len(FAILURES)} FAILED")
    sys.exit(1)
print("ALL REPORT EVIDENCE TESTS PASSED")
