#!/usr/bin/env python3
"""test/validation/validate_collapse.py: the simulation helpers and the summary arithmetic (the full experiment needs SPAdes and is not run here)."""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "validation"))
import validate_collapse as vc  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        failures.append(name)


rng = random.Random(1)
reference, loci, sequences = vc.build_plasmid(rng, 3, 0.0)
check("plasmid has the element count and length", len(loci) == 3 and len(reference) == vc.SEGMENT * 4 + 3 * vc.IS_LENGTH, str(len(reference)))
check("each locus holds its element on its strand",
      all((reference[a:b] if s == "+" else vc.revcomp(reference[a:b])) == sequences[i] for i, (a, b, s) in enumerate(loci)))
check("undiverged copies are identical", len(set(sequences)) == 1)
check("diverged copies differ", len(set(vc.build_plasmid(random.Random(2), 3, 0.02)[2])) == 3)
check("occurrences counts both strands", vc.occurrences([reference], sequences[0]) == 3, str(vc.occurrences([reference], sequences[0])))
check("fewer occurrences than copies means not resolved", vc.truth([reference[:loci[1][0]]], reference, loci, sequences)["resolved"] is False)
check("a full contig resolves and anchors every copy", (lambda t: t["resolved"] and all(t["anchored"]))(vc.truth([reference], reference, loci, sequences)))
first, second = vc.simulate_reads(random.Random(3), reference[:3000] * 1, depth=10)
check("reads are paired, equal length and varied in quality", first.count("\n") == second.count("\n") and len(set(first.split("\n")[3])) > 3)

records = [{"copies": 3, "divergence": 0.0, "assembled": True, "resolved": False, "collapse_called": True, "anchored": [True, False, False],
            "classes": ["fully_recovered", "potentially_collapsed", "potentially_collapsed"]},
           {"copies": 3, "divergence": 0.0, "assembled": True, "resolved": False, "collapse_called": False, "anchored": [False, False, False],
            "classes": ["partially_recovered", "partially_recovered", "missed"]},
           {"copies": 3, "divergence": 0.0, "assembled": True, "resolved": True, "collapse_called": False, "anchored": [True, True, True],
            "classes": ["fully_recovered"] * 3},
           {"copies": 3, "divergence": 0.0, "assembled": True, "resolved": True, "collapse_called": True, "anchored": [True, True, True],
            "classes": ["fully_recovered", "fully_recovered", "potentially_collapsed"]},
           {"copies": 3, "divergence": 0.0, "assembled": False}]
row = vc.summarise(records)[0]
check("confusion counts", (row["true_positive"], row["false_negative"], row["true_negative"], row["false_positive"]) == (1, 1, 1, 1), str(row))
check("sensitivity and specificity", row["sensitivity"] == "0.500" and row["specificity"] == "0.500", str(row))
check("a failed assembly is counted as a replicate, not as a result", row["replicates"] == 5 and row["assembled"] == 4)
check("the missed collapse names its classes", row["classes_of_missed_collapse"] == "missed=1;partially_recovered=2", row["classes_of_missed_collapse"])
check("per-copy agreement is counted", row["copies_total"] == 12 and row["called_fully_recovered"] == 6 and row["copies_anchored_truth"] == 7 and row["recovered_agrees"] == 11, str(row))
check("the broader incomplete signal is scored too", (row["incomplete_true_positive"], row["incomplete_false_positive"], row["incomplete_sensitivity"], row["incomplete_specificity"]) == (2, 1, "1.000", "0.500"), str(row))
check("empty denominators stay blank", vc.summarise([{"copies": 1, "divergence": 0.0, "assembled": True, "resolved": True, "collapse_called": False, "anchored": [True],
                                                  "classes": ["fully_recovered"]}])[0]["sensitivity"] == "")
sys.exit(1 if failures else 0)
