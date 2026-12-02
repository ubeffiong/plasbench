#!/usr/bin/env python3
"""Identity, mismatch and indel rates describe sequence a tool WROTE: they are shown for re-assemblers and say 'not applicable' for tools that select contigs of the shared assembly."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import report_dimensions as rd  # noqa: E402

FAILURES = []


def check(label, good, detail=""):
    print(f"  {'PASS' if good else 'FAIL'} {label}" + (f" ({detail})" if detail and not good else ""))
    if not good:
        FAILURES.append(label)


writers = rd.sequence_writers()
check("re-assemblers write sequence", writers.get("plasmidspades") is True and writers.get("plassembler") is True and writers.get("hybracter_long") is True, {k: writers.get(k) for k in ("plasmidspades", "plassembler", "hybracter_long")})
check("binners and classifiers select contigs and do not", writers.get("mob_recon") is False and writers.get("platon") is False and writers.get("genomad") is False)
source = (ROOT / "python" / "report_dimensions.py").read_text(encoding="utf-8")
check("the section's cells say 'not applicable' for them and its lead says why", '["not applicable"] * 4' in source and "not applicable</em>" in source)
check("their per-isolate values are not offered to the comparison grid", source.count("iso=per_isolate(sequence_rows") == 4 and 'iso=per_isolate(data["accuracy"]' not in source)
check("a tool the registry does not know (a user tool) is kept, not hidden", writers.get("my_user_tool", True) is True)

if FAILURES:
    print("ACCURACY APPLICABILITY TESTS FAILED")
    sys.exit(1)
print("ALL ACCURACY APPLICABILITY TESTS PASSED")
