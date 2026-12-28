#!/usr/bin/env python3
"""claims_ledger.py: the shipped ledger is valid and its page is current; bad rows are caught."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "python"))
import claims_ledger as cl  # noqa: E402

HEAD = "id\tclaim\tlevel\tevidence\tnote\n"


def main():
    ok = True

    def check(label, good):
        nonlocal ok
        print(f"  {label}: {'PASS' if good else 'FAIL'}")
        ok &= bool(good)

    done = subprocess.run([sys.executable, str(ROOT / "python" / "claims_ledger.py"), "--check"], capture_output=True, text=True)
    check("the shipped ledger is valid and docs/CLAIMS_LEDGER.md is current", done.returncode == 0)
    rows, errors = cl.read()
    check("the shipped ledger has no errors and every level is allowed", not errors and all(r["level"] in cl.LEVELS for r in rows))
    levels = {r["level"] for r in rows}
    check("the ledger says plainly that tool ranking is not supported", any(r["id"] == "tool_ranking" and r["level"] == "not_supported" for r in rows))
    check("nothing is marked validated yet (no claim has been independently checked on real data)", "validated" not in levels)

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "e.md").write_text("x")
        good = root / "good.tsv"
        good.write_text(HEAD + "a\tClaim A\tprovisional\te.md\tn\nb\tClaim B\tuntested\te.md\tn\n")
        r, e = cl.read(good, root)
        check("a good ledger reads clean", not e and len(r) == 2)
        bad = root / "bad.tsv"
        bad.write_text(HEAD + "a\tC\tgreat\te.md\tn\na\tD\tuntested\tmissing.md\tn\n")
        _, e = cl.read(bad, root)
        text = "\n".join(e)
        check("an unknown level is caught", "level 'great'" in text)
        check("a repeated id is caught", "repeated" in text)
        check("a missing evidence file is caught", "missing.md" in text)
        page = cl.render(r)
        check("the page lists the claims, strongest evidence first", page.index("Claim A") < page.index("Claim B"))
        check("the page carries the counts", "provisional 1" in page and "untested 1" in page)
        check("a docs file links relative to docs", "[docs/x.md](x.md)" in cl.render([{"id": "z", "claim": "Z", "level": "untested", "evidence": "docs/x.md", "note": ""}]))

    print("ALL CLAIMS LEDGER CHECKS PASSED" if ok else "CLAIMS LEDGER CHECKS FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
