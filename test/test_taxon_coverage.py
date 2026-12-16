#!/usr/bin/env python3
"""`plasbench coverage` (python/taxon_coverage.py, config/taxon_lineage.tsv): the gate, the independence and unknown-study rules, ranks, and the command. Offline."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import taxon_coverage as tc  # noqa: E402

fails = []


def check(name, ok, detail=""):
    print(("PASS" if ok else "FAIL"), name, "" if ok else f"-> {str(detail)[:600]}")
    if not ok:
        fails.append(name)


TMP = Path(tempfile.mkdtemp(prefix="pb-coverage-"))


def sheet(name, rows):
    path = TMP / name
    header = "sample_id\torganism\tbioproject\tcluster_key\ttruth_assembly_strategy\ttruth_polish_reads\n"
    path.write_text(header + "".join("\t".join(r) + "\n" for r in rows), encoding="utf-8")
    return path


def rows(n, organism, tag, strategy="long_read_only", polish="none", study=None):
    return [[f"{tag}{i}", organism, study if study is not None else f"P{i}", "", strategy, polish] for i in range(n)]


(TMP / "lineage.tsv").write_text("genus\tfamily\tphylum\nAlpha\tAlphaceae\tPhylumA\nBeta\tAlphaceae\tPhylumA\n", encoding="utf-8")
lin = tc.load_lineage(TMP / "lineage.tsv")
data = (rows(8, "Alpha one", "a") + rows(2, "Beta two", "b") + rows(7, "Gamma three", "g", "short_read_first_hybrid", "same_as_benchmark")
        + rows(6, "Delta four", "d", study=""))
iso = tc.load_isolates([sheet("a.tsv", data)], lin)

genus, unranked = tc.coverage(iso, "genus", 5)
by = {r["taxon"]: r for r in genus}
check("enough independent isolates meet the gate", by["Alpha"]["gate_met"])
check("too few isolates do not", not by["Beta"]["gate_met"])
check("many isolates with dependent truth do not", by["Gamma"]["isolates"] == 7 and by["Gamma"]["independent_isolates"] == 0 and not by["Gamma"]["gate_met"], by["Gamma"])
check("isolates with no study share one unknown study", by["Delta"]["independent_studies"] == 1, by["Delta"])
check("genus has no unranked isolate", unranked == 0)
family, unranked = tc.coverage(iso, "family", 5)
check("a family pools its genera", family[0]["taxon"] == "Alphaceae" and family[0]["isolates"] == 10, family)
check("isolates with no lineage are counted apart", unranked == 13, unranked)
check("the gate moves with the minimum", {r["taxon"]: r["gate_met"] for r in tc.coverage(iso, "genus", 2)[0]}["Beta"])
dup = tc.load_isolates([sheet("d1.tsv", rows(3, "Alpha one", "x")), sheet("d2.tsv", rows(3, "Alpha one", "x"))], lin)
check("a sample repeated across sheets counts once", len(dup) == 3, len(dup))


def run(*args):
    return subprocess.run([sys.executable, "-m", "plasbench", "coverage", *args], cwd=ROOT, capture_output=True, text=True)


p = run("--rank", "family", "--top", "3")
check("plasbench coverage prints a table", p.returncode == 0 and "Cohort coverage by family" in p.stdout, p.stderr or p.stdout[:200])
p = run("--samples", str(TMP / "a.tsv"), "--json")
check("--json reads your own sheet", p.returncode == 0 and json.loads(p.stdout)["isolates"] == 23, p.stderr or p.stdout[:200])
p = run("--cohort", "no-such-cohort")
check("an unknown cohort is refused with a message", p.returncode == 2 and "not found" in p.stderr, p.stderr)

print("FAILED: " + ", ".join(fails) if fails else "ALL PASS")
sys.exit(1 if fails else 0)
