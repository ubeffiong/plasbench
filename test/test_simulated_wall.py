#!/usr/bin/env python3
"""Isolates with simulated reads (truth_source=simulated, which includes every stress-test isolate) never enter the primary headline, however good their reference."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import headline_design as hd  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({str(detail)[:300]})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "sheet.tsv").write_text("sample_id\torganism\tbioproject\ttruth_source\nreal1\tEscherichia coli\tPRJ1\tncbi_deposited\nsim1\tEscherichia coli\tPRJ2\tsimulated\nreal2\tEscherichia coli\tPRJ3\t\n", encoding="utf-8")
        head = "sample\treference_tier\ttruth_assembly_strategy\ttruth_polish_reads\tevaluation_independence\n"
        (tmp / "prov.tsv").write_text(head + "".join(f"{s}\t1\tlong_read_first\tindependent\tindependent\n" for s in ("real1", "sim1", "real2")), encoding="utf-8")
        design = hd.Design(sample_sheet=str(tmp / "sheet.tsv"), provenance=str(tmp / "prov.tsv"))
        check("a real isolate with a tier 1 independent reference is eligible", design.eligible("real1") and design.eligible("real2"))
        check("a simulated isolate with the same reference is not", not design.eligible("sim1"))
        check("not even under the sensitivity requirement", not design.eligible("sim1", hd.SENSITIVITY_INDEPENDENCE))
        rows = [{"sample": s, "tool": "t"} for s in ("real1", "sim1", "real2")]
        selection = design.headline_selection(rows)
        check("the headline population is the real isolates only", {r["sample"] for r in selection.rows} == {"real1", "real2"} and selection.status == hd.PRIMARY_AVAILABLE, selection.status)
        design = hd.Design(sample_sheet=str(tmp / "sheet.tsv"), provenance=str(tmp / "prov.tsv"))
        check("a sheet with no simulated isolate behaves as before", hd.Design(sample_sheet=None).simulated == set())


main()
if FAILURES:
    print("SIMULATED WALL TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL SIMULATED WALL TESTS PASSED")
