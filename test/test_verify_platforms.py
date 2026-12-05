#!/usr/bin/env python3
"""The release platform check: states, and that nothing unreadable counts as published. No network."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import verify_platforms as vp  # noqa: E402


def check(label, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}: {label}" + ("" if ok else f"  {detail}"))
    assert ok, label


def fixed(result):
    return lambda v, get: (result, "x")


def broken(v, get):
    raise OSError("down")


rows = vp.check("1.0.0", None, (("A", fixed(True), False), ("B", broken, False), ("Bioconda", fixed(False), True), ("Galaxy Tool Shed", fixed(False), True)))
check("ok, unreadable is missing, Bioconda and what follows it wait", [r[1] for r in rows] == ["ok", "missing", "waiting", "waiting"], rows)
rows = vp.check("1.0.0", None, (("Bioconda", fixed(True), True), ("Galaxy Tool Shed", fixed(False), True)))
check("once Bioconda has it, a platform behind is missing", rows[1][1] == "missing", rows)

pages = {"https://workflowhub.eu/workflows/2418": {"data": {"attributes": {"latest_version": 3}}},
         "https://workflowhub.eu/workflows/2418/git/3/raw/ro-crate-metadata.json": {"@graph": [{"@id": "./", "version": "1.0.0"}]},
         "https://bio.tools/api/tool/plasbench?format=json": {"version": ["0.9.0"]}}
get = lambda url, headers=None: (json.dumps(pages[url]), {})
check("WorkflowHub is judged by the version inside the latest crate", vp.workflowhub("1.0.0", get)[0])
check("an older listing is not the release", not vp.biotools("1.0.0", get)[0])

workflow = (ROOT / ".github" / "workflows" / "verify-platforms.yml").read_text(encoding="utf-8")
release = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
check("every release runs the check", "uses: ./.github/workflows/verify-platforms.yml" in release)
check("it also runs daily", "schedule:" in workflow)
upload = (ROOT / ".github" / "workflows" / "zenodo-upload.yml").read_text(encoding="utf-8")
check("the data record is the one the deposit writes to", f"CONCEPT: '{vp.DATA_RECORD}'" in upload)
print("VERIFY PLATFORMS TESTS PASSED")
