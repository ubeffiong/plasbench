#!/usr/bin/env python3
"""One definition for each concept the repository used to define in several places.

An audit of 2 December 2026 found the same concept computed in several modules, where the copies had drifted: the plasmid size bands (the figure
facets put a 50,000 bp plasmid in "10-50kb", the registered recovery table in ">50kb"), the species name (ten functions, three different rules for
square brackets and one-word names), the 20-cluster rule (a literal 20 in five places beside config/prereg.tsv) and the comment-skipping TSV reader
(more than thirty copies). Each now lives once in python/plasbench_common.py (or python/resampling.py for the cluster rule). This test checks

  * what each shared definition returns on the cases that used to differ;
  * that every module that had a copy reaches the shared definition (same answers, and no second definition of the same job);
  * that the 20-cluster rule is the registered value everywhere it is a default;
  * that a copy cannot come back: no module outside plasbench_common defines a species or size-band function from scratch, and the number of readers
    that still hand-roll the comment filter and the number of byte-identical helper bodies can only go down (RATCHETS below, lower them when you remove one).
"""
import ast
import collections
import csv
import hashlib
import inspect
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))

import plasbench_common as pc  # noqa: E402

FAILURES = []

# Readers that still carry their own comment filter (they return a tuple, read .gz, or wrap other logic), and identical helper bodies of 5 or more lines
# shared by two modules. Lower these when you fold one; raising one needs a reason in review.
MAX_HAND_ROLLED_COMMENT_READERS = 50
MAX_IDENTICAL_HELPERS_5_LINES = 19


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


def tracked(*folders):
    out = subprocess.run(["git", "ls-files", *folders], cwd=ROOT, capture_output=True, text=True).stdout.split()
    return [p for p in out if p.endswith(".py")] or sorted(
        os.path.join(f, n) for f in folders for n in os.listdir(os.path.join(ROOT, f)) if n.endswith(".py"))


# ---- species ------------------------------------------------------------------------------------------------------------------------------
check("species_name: first two words, brackets removed", pc.species_name("[Clostridium] difficile 630") == "Clostridium difficile")
check("species_name: subspecies and serovar are dropped", pc.species_name("Salmonella enterica subsp. enterica serovar X") == "Salmonella enterica")
check("species_name: a one-word name stays unless single_word=False", pc.species_name("Escherichia") == "Escherichia" and pc.species_name("Escherichia", single_word=False) == "")
check("species_name: blank gives the fallback", pc.species_name(None) == "" and pc.species_name("  ", empty="unknown") == "unknown")
check("species_name: not_recorded is blank only when asked", pc.species_name("not_recorded x") == "not_recorded x" and pc.species_name("not_recorded x", unrecorded=True) == "")
check("species_name: brackets=False keeps the cohort builders' grouping", pc.species_name("[Clostridium] difficile", brackets=False) == "[Clostridium] difficile")

import build_selection_report  # noqa: E402
import evaluate_recommender  # noqa: E402
import headline_design  # noqa: E402
import import_contributed_cohort  # noqa: E402
import panel_cards  # noqa: E402
import performance_drivers  # noqa: E402
import propose_independent_cohort  # noqa: E402
import report_fig_decision  # noqa: E402
import resolve_contributed_cohort  # noqa: E402
import study_groups  # noqa: E402

for name in ("Escherichia coli K-12", "[Ruminococcus] gnavus", "Klebsiella", "", None):
    shared = pc.species_name(name)
    check(f"{name!r}: headline, decision figures, study groups, proposals and panel cards agree with the shared rule",
          headline_design.normalise_species(name) == shared and report_fig_decision.species_of(name) == shared and study_groups.species_of(name) == shared
          and propose_independent_cohort.species_of(name) == shared and (panel_cards.species_of(name) == shared or not shared), (name, shared))
    check(f"{name!r}: cohort builders keep the bracket as written",
          import_contributed_cohort.species_of(name) == resolve_contributed_cohort.species_of(name) == build_selection_report.species_of(name) == performance_drivers.species_of(name)
          == pc.species_name(name, brackets=False))
check("evaluate_recommender: a genus alone and an unrecorded organism have no species", evaluate_recommender.species_of("Escherichia") == "" and evaluate_recommender.species_of("not_recorded") == ""
      and evaluate_recommender.species_of("Escherichia coli") == "Escherichia coli")

# ---- size bands ---------------------------------------------------------------------------------------------------------------------------
import report_fig_facets  # noqa: E402
import stratify_recovery  # noqa: E402
import tool_complementarity  # noqa: E402

edge_cases = (9_999, 10_000, 49_999, 50_000, 50_001)
registered = [pc.size_band(n) for n in edge_cases]
check("registered bands: under 10 kb, 10 to under 50 kb, 50 kb and over", registered == ["<10kb", "10-50kb", "10-50kb", ">50kb", ">50kb"], registered)
check("the recovery table, the complementarity table and the figure facets use the registered bands",
      [stratify_recovery.size_band(n) for n in edge_cases] == registered and [tool_complementarity.size_band(n) for n in edge_cases] == registered
      and [report_fig_facets.size_band(n) for n in edge_cases] == registered)
check("the decision figures split the 10-50 kb band at 20 kb and nowhere else",
      [report_fig_decision.size_band(n) for n in (9_999, 10_000, 19_999, 20_000, 49_999, 50_000)] == ["<10kb", "10-20kb", "10-20kb", "20-50kb", "20-50kb", ">50kb"]
      and [name for name, _, _ in report_fig_decision.SIZE_BANDS] == ["<10kb", "10-20kb", "20-50kb", ">50kb"]
      and [low for _, low, _ in report_fig_decision.SIZE_BANDS][1:] == [10_000, 20_000, 50_000])
check("the figure facets order the same band names", report_fig_facets.SIZE_ORDER == ["<10kb", "10-50kb", ">50kb"])

# ---- the cluster rule -----------------------------------------------------------------------------------------------------------------------
import aggregate_results  # noqa: E402
import resampling  # noqa: E402
import run_inputs  # noqa: E402

with open(os.path.join(ROOT, "config", "prereg.tsv"), encoding="utf-8") as handle:
    prereg = {row["parameter"]: row for row in csv.DictReader((l for l in handle if l.strip() and not l.startswith("#")), delimiter="\t")}
registered_value = int(prereg["min_species_clusters"]["value"])
check("resampling.MIN_SPECIES_CLUSTERS is the value config/prereg.tsv registers", resampling.MIN_SPECIES_CLUSTERS == registered_value, (resampling.MIN_SPECIES_CLUSTERS, registered_value))
design_default = inspect.signature(headline_design.Design.__init__).parameters["min_species_clusters"].default
check("headline_design.Design defaults to it", design_default == registered_value, design_default)
parser = argparse_default = None
source = open(os.path.join(ROOT, "python", "aggregate_results.py"), encoding="utf-8").read()
check("aggregate_results takes it as its --min-species-clusters default (no literal)", '"--min-species-clusters", type=int, default=MIN_SPECIES_CLUSTERS' in source)
check("run_inputs and the cohort proposal take it too", "hd.MIN_SPECIES_CLUSTERS" in open(os.path.join(ROOT, "python", "run_inputs.py"), encoding="utf-8").read()
      and inspect.signature(propose_independent_cohort.propose).parameters["min_studies"].default == registered_value)
stage6 = open(os.path.join(ROOT, "scripts", "06_aggregate.sh"), encoding="utf-8").read()
check("stage 6 passes the registered value as its fallback", stage6.count(f"MIN_SPECIES_CLUSTERS:-{registered_value}") >= 2)

# ---- the TSV reader ----------------------------------------------------------------------------------------------------------------------
import assembly_adequacy  # noqa: E402
import compare_published  # noqa: E402
import report_common  # noqa: E402
import report_reviewers  # noqa: E402
import truth_provenance  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    sheet = os.path.join(tmp, "sheet.tsv")
    with open(sheet, "w", encoding="utf-8-sig", newline="") as handle:
        handle.write("# a comment\n\nsample\torganism\n  # an indented comment\ns1\tEscherichia coli\n\ns2\tKlebsiella pneumoniae\n")
    empty = os.path.join(tmp, "empty.tsv")
    open(empty, "w").close()
    absent = os.path.join(tmp, "absent.tsv")
    want = [{"sample": "s1", "organism": "Escherichia coli"}, {"sample": "s2", "organism": "Klebsiella pneumoniae"}]
    check("read_tsv_rows skips blank, comment and indented comment lines and a byte-order mark", pc.read_tsv_rows(sheet) == want, pc.read_tsv_rows(sheet))
    check("comments=False keeps '#' lines as data", len(pc.read_tsv_rows(sheet, comments=False)) == 4)
    check("a missing file raises by default and returns the given value when asked",
          pc.read_tsv_rows(absent, missing=None) is None and pc.read_tsv_rows(absent, missing=list) == [] and pc.read_tsv_rows(None, missing=list) == [])
    try:
        pc.read_tsv_rows(absent)
        raised = False
    except OSError:
        raised = True
    check("a missing file is an error unless the caller said otherwise", raised)
    check("empty_is_missing treats a zero-byte file as missing", pc.read_tsv_rows(empty, missing=None, empty_is_missing=True) is None and pc.read_tsv_rows(empty, missing=None) == [])
    first = pc.read_tsv_rows(sheet, missing=list)
    again = pc.read_tsv_rows(absent, missing=list)
    again.append("x")
    check("a list default is a new list for each call", pc.read_tsv_rows(absent, missing=list) == [] and first == want)
    for label, reader in (("truth_provenance.read_rows", truth_provenance.read_rows), ("run_inputs.read_table", run_inputs.read_table),
                          ("report_common.read_tsv", report_common.read_tsv), ("compare_published.read_tsv", compare_published.read_tsv),
                          ("report_reviewers.read_tsv", report_reviewers.read_tsv), ("evaluate_recommender.read_tsv", evaluate_recommender.read_tsv),
                          ("headline_design.read_rows", lambda path: headline_design.read_rows(path))):
        check(f"{label} reads a sheet the way the shared reader does", reader(sheet) == want, reader(sheet))
    check("the readers that return nothing for a missing file say so as they did before",
          report_common.read_tsv(absent) is None and report_reviewers.read_tsv(empty) is None and run_inputs.read_table(absent) == []
          and evaluate_recommender.read_tsv(absent) == [] and assembly_adequacy._read_tsv(empty) == [])

# ---- no copy comes back --------------------------------------------------------------------------------------------------------------------
files = tracked("python", "plasbench")
hand_rolled = []
identical = collections.defaultdict(set)
species_copies, band_copies = [], []
for relative in files:
    base = os.path.basename(relative)
    if base == "select_operational_method.py":
        continue                      # a separate, frozen scorer script (see docs/REVIEW_STATUS.md)
    tree = ast.parse(open(os.path.join(ROOT, relative), encoding="utf-8").read())
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue
        dump = ast.dump(node)
        if base != "plasbench_common.py":
            if "DictReader" in dump and "'#'" in dump:
                hand_rolled.append((base, node.name))
            if node.name in ("species_of", "normalise_species", "normalize_species") and "'split'" in dump and "Slice" in dump and "species_name" not in dump:
                species_copies.append((base, node.name))
            if node.name == "size_band" and "species_name" not in dump and "shared_size_band" not in dump and "Compare" in dump and base != "build_html_report.py":
                band_copies.append((base, node.name))
        body = [b for b in node.body if not (isinstance(b, ast.Expr) and isinstance(getattr(b, "value", None), ast.Constant))]
        if body and node.end_lineno - node.lineno + 1 >= 5:
            digest = hashlib.md5(ast.dump(ast.Module(body=[ast.FunctionDef(name="f", args=node.args, body=body, decorator_list=[], returns=None)], type_ignores=[])).encode()).hexdigest()
            identical[digest].add((base, node.name))
check("no module defines its own species function from the first two words", not species_copies, species_copies)
check("no module defines its own comparison-based size_band (build_html_report's small/medium/large is a different, content band)", not band_copies, band_copies)
check(f"readers with a hand-rolled comment filter do not grow (now {len(hand_rolled)}, allowed {MAX_HAND_ROLLED_COMMENT_READERS})", len(hand_rolled) <= MAX_HAND_ROLLED_COMMENT_READERS, hand_rolled)
copied = sorted(sorted(group) for group in identical.values() if len({m for m, _ in group}) > 1)
check(f"helper bodies of 5 or more lines copied between modules do not grow (now {len(copied)}, allowed {MAX_IDENTICAL_HELPERS_5_LINES})", len(copied) <= MAX_IDENTICAL_HELPERS_5_LINES, copied)

if FAILURES:
    print("SHARED DEFINITION TESTS FAILED")
    sys.exit(1)
print("ALL SHARED DEFINITION TESTS PASSED")
