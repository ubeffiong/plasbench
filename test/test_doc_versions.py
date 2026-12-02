#!/usr/bin/env python3
"""One authoritative version (second review, section 13A).

pyproject.toml is the source. The package, the citation file and the Scientific Guide must carry the same version, and the
changelog must have an entry for it, so a guide that still says 0.1.5 while describing a later implementation cannot ship again.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAILED = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}: {name}" + (f" ({detail})" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def main():
    version = re.search(r'^version\s*=\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M).group(1)
    print(f"pyproject.toml says {version}")
    init = re.search(r'__version__\s*=\s*"([^"]+)"', (ROOT / "plasbench" / "__init__.py").read_text(encoding="utf-8")).group(1)
    check("plasbench/__init__.py", init == version, init)
    citation = re.search(r'^version:\s*"?([^"\n]+)"?', (ROOT / "CITATION.cff").read_text(encoding="utf-8"), re.M).group(1)
    check("CITATION.cff", citation == version, citation)
    codemeta = __import__("json").loads((ROOT / "codemeta.json").read_text(encoding="utf-8"))["version"]
    check("codemeta.json", codemeta == version, codemeta)
    guide = re.search(r"describes PlasBench at version ([0-9][0-9.]*[0-9])", (ROOT / "docs" / "SCIENTIFIC_GUIDE.md").read_text(encoding="utf-8"))
    check("the Scientific Guide names the same version", guide is not None and guide.group(1) == version, guide.group(1) if guide else "no version sentence")
    galaxy = re.search(r'name="@TOOL_VERSION@">([^<]+)<', (ROOT / "galaxy" / "macros.xml").read_text(encoding="utf-8"))
    check("the Galaxy wrapper pins the same version (it pinned 0.2.4 while the package was 0.4.1)", galaxy is not None and galaxy.group(1) == version, galaxy.group(1) if galaxy else "no TOOL_VERSION token")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    check("the changelog has an entry for it", f"## [{version}]" in changelog)
    print("ALL DOC VERSION TESTS PASSED" if not FAILED else f"DOC VERSION TESTS FAILED: {FAILED}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
