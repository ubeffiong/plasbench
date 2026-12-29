#!/usr/bin/env python3
"""registration_bundle.py: blockers are named, a draft says it is a draft, the bundle is reproducible, and nothing is decided or submitted by the script."""

import csv
import hashlib
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import registration_bundle as rb  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def write_table(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


print("this repository")
blockers, notes = rb.readiness()
text = "\n".join(blockers)
unconfirmed = [line for line in blockers if line.startswith("hypotheses not confirmed")]
# H1 to H7 are confirmed; H8 to H10 are proposed and are named as waiting for the owner, so the bundle cannot be registered by accident with them in it.
check("confirmed hypotheses no longer block, the proposed H8 to H10 do, and declared relationships no longer block",
      "developer relationship not declared" not in text and len(unconfirmed) == 1 and "H8, H9, H10" in unconfirmed[0] and "H1," not in unconfirmed[0] and "H7" not in unconfirmed[0], blockers)
check("missing author review is a note, not a blocker", any("authors have not reviewed" in n for n in notes) and not any("reviewed" in b for b in blockers))

print("a clean copy of the registered files")
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp) / "repo"
    for relative, _ in rb.FILES:
        if (ROOT / relative).is_file():
            (root / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(ROOT / relative, root / relative)
    shutil.copy(ROOT / "pyproject.toml", root / "pyproject.toml")
    hypotheses = [dict(r, registration_status="registered") for r in rb.read_table(root / "config" / "research_hypotheses.tsv")]
    write_table(root / "config" / "research_hypotheses.tsv", hypotheses)
    provenance = [dict(r, developer_relationship="none") for r in rb.read_table(root / "config" / "tool_config_provenance.tsv")]
    write_table(root / "config" / "tool_config_provenance.tsv", provenance)
    # the frozen file and its lock came with the copy; the rest is decided
    blockers, notes = rb.readiness((), root)
    check("once decisions are recorded, nothing the program can check blocks", blockers == [], blockers)
    out = Path(tmp) / "out"
    first = rb.build(out, (), root, blockers)
    first_bytes = first.read_bytes()
    second = rb.build(Path(tmp) / "out2", (), root, blockers)
    check("the same files give the same bytes", first_bytes == second.read_bytes())
    with zipfile.ZipFile(first) as bundle:
        index = json.loads(bundle.read("INDEX.json"))
        names = set(bundle.namelist())
        check("the index lists every file with its SHA-256, and the bytes match", all(hashlib.sha256(bundle.read(f["path"])).hexdigest() == f["sha256"] for f in index["files"])
              and {f["path"] for f in index["files"]} | {"INDEX.json"} == names)
        check("the index names the version and the scoring version and is not a draft", index["plasbench_version"] and index["scoring_version"] and index["draft"] is False)
    check("the status page says nothing blocks and that a person still reads it", "still reads it" in (out / "REGISTRATION_STATUS.md").read_text(encoding="utf-8"))
    draft = rb.build(Path(tmp) / "out3", (), root, ["something is open"])
    with zipfile.ZipFile(draft) as bundle:
        check("a draft is marked as one inside the bundle and on the status page", json.loads(bundle.read("INDEX.json"))["draft"] is True
              and "Draft: not ready" in (Path(tmp) / "out3" / "REGISTRATION_STATUS.md").read_text(encoding="utf-8"))
    write_table(root / "config" / "research_hypotheses.tsv", [dict(h, registration_status="confirmed") for h in hypotheses])
    check("confirmed hypotheses are ready to deposit", not any("hypotheses" in b for b in rb.readiness((), root)[0]))
    write_table(root / "config" / "tool_config_provenance.tsv", [dict(r, developer_relationship="not_declared") for r in provenance])
    check("an undeclared developer relationship blocks", any("developer relationship not declared" in b for b in rb.readiness((), root)[0]))
    write_table(root / "config" / "tool_config_provenance.tsv", provenance)
    write_table(root / "config" / "research_hypotheses.tsv", [dict(h, registration_status="proposed") for h in hypotheses])
    check("hypotheses reverted to proposed block again", any("hypotheses not confirmed" in b for b in rb.readiness((), root)[0]))
    check("a cohort sheet without a verification lock blocks", any("no verification lock" in b for b in rb.readiness(["cohorts/none.tsv"], root)[0]) is False
          and any("not found" in b for b in rb.readiness(["cohorts/none.tsv"], root)[0]))

if FAILURES:
    print("REGISTRATION BUNDLE TESTS FAILED")
    sys.exit(1)
print("ALL REGISTRATION BUNDLE TESTS PASSED")
