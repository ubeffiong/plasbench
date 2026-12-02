#!/usr/bin/env python3
"""What a release carries: a reproducible bill of materials, a signed provenance step, withdrawable and candidate releases, and the project files a scientific package needs."""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import make_sbom  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


print("the bill of materials")
document = make_sbom.build()
check("it is CycloneDX 1.5 and names this version", document["bomFormat"] == "CycloneDX" and document["specVersion"] == "1.5"
      and document["metadata"]["component"]["version"] == make_sbom.project_version())
check("it holds every locked package, each with a checksum", not make_sbom.problems(document)
      and len([c for c in document["components"] if c["type"] == "library"]) == len(make_sbom.read_lock()))
check("it names the pinned base image by digest", any(c["type"] == "container" and c["version"].startswith("sha256:") for c in document["components"]))
check("two builds are identical (no timestamp, serial derived from the content)", json.dumps(document, sort_keys=True) == json.dumps(make_sbom.build(), sort_keys=True))
with tempfile.TemporaryDirectory() as tmp:
    lock = Path(tmp) / "lock.yml"
    lock.write_text("@EXPLICIT\nhttps://conda.anaconda.org/conda-forge/linux-64/zlib-1.3.1-h4ab18f5_1.conda#aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\nhttps://conda.anaconda.org/conda-forge/noarch/tzdata-2025a-h78e105d_0.conda\n", encoding="utf-8")
    parsed = make_sbom.read_lock(str(lock))
    check("a lock line is split into name, version, build, channel and checksum", parsed[0]["name"] == "zlib" and parsed[0]["version"] == "1.3.1" and parsed[0]["build"] == "h4ab18f5_1"
          and parsed[0]["channel"] == "conda-forge" and parsed[0]["md5"] == "a" * 32, parsed[0])
    items = [make_sbom.component(p) for p in parsed]
    check("a package without a checksum is reported", any("no checksum" in m for m in make_sbom.problems({"components": items})), make_sbom.problems({"components": items}))
    bad = Path(tmp) / "bad.yml"
    bad.write_text("not a url\n", encoding="utf-8")
    try:
        make_sbom.read_lock(str(bad))
        refused = False
    except SystemExit as error:
        refused = "cannot read" in str(error)
    check("an unreadable lock line stops the build", refused)
done = subprocess.run([sys.executable, str(ROOT / "python" / "make_sbom.py"), "--check"], capture_output=True, text=True)
check("`make_sbom.py --check` passes on this repository", done.returncode == 0, done.stderr[-200:])

print("the release workflow")
release = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
check("it builds the bill of materials before publishing", "python python/make_sbom.py" in release)
check("it signs a provenance attestation with an action pinned to a commit", re.search(r"uses: actions/attest-build-provenance@[0-9a-f]{40}\s+# v\d", release) is not None)
check("the publish job may write attestations and nothing more than it needs", "id-token: write" in release and "attestations: write" in release)
check("the bill of materials is attached to the release", "sbom.cdx.json" in release.split("softprops/action-gh-release")[1])

print("project files and procedures")
check("a code of conduct names how to report and a conflict-of-interest rule", "Conflicts of interest" in (ROOT / "CODE_OF_CONDUCT.md").read_text(encoding="utf-8")
      and "SECURITY.md" in (ROOT / "CODE_OF_CONDUCT.md").read_text(encoding="utf-8"))
codemeta = json.loads((ROOT / "codemeta.json").read_text(encoding="utf-8"))
check("codemeta.json carries the licence, the repository and the DOI of CITATION.cff", codemeta["license"].endswith("GPL-3.0-only") and codemeta["codeRepository"].endswith("ubeffiong/plasbench")
      and codemeta["identifier"].endswith("10.5281/zenodo.22549345") and "10.5281/zenodo.22549345" in (ROOT / "CITATION.cff").read_text(encoding="utf-8"))
releasing = (ROOT / "docs" / "RELEASING.md").read_text(encoding="utf-8")
check("RELEASING.md describes release candidates, what a release carries and how to withdraw one", all(h in releasing for h in ("release candidates", "What each release carries", "Withdrawing a release")))
check("a withdrawn release is never deleted", "Never delete the tag" in releasing)

if FAILURES:
    print("RELEASE SUPPLY CHAIN TESTS FAILED")
    sys.exit(1)
print("ALL RELEASE SUPPLY CHAIN TESTS PASSED")
