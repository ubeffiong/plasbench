#!/usr/bin/env python3
"""Every environment variable the code reads is documented: a setting of config/config.sh (docs/SETTINGS.md) or a row of docs/ENVIRONMENT_VARIABLES.md.

A variable read through os.environ.get("NAME"), os.environ["NAME"] or os.getenv("NAME") in python/ or plasbench/ that is in neither place fails this test, and so does a
variable the page lists that no code reads any more (a page that names a retired variable sends people to a switch that does nothing)."""
import glob
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAILURES = []


def check(name, ok, detail=""):
    print(("  PASS " if ok else "  FAIL ") + name + ("" if ok else f"  {detail}"))
    if not ok:
        FAILURES.append(name)


READ = re.compile(r'(?:\benviron(?:\.get|\[)\(?|\benv(?:\.get|\[)\(?|getenv\()\s*["\']([A-Z][A-Z0-9_]{3,})["\']')
# Variables the code reads only to pass on or test (not a user's switch), or built from a prefix.
DYNAMIC_PREFIXES = ("PLASBENCH_SOURCE_URL_",)


def read_by_code():
    found = {}
    for path in sorted(glob.glob(str(ROOT / "python" / "*.py")) + glob.glob(str(ROOT / "plasbench" / "**" / "*.py"), recursive=True)):
        for number, line in enumerate(Path(path).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for match in READ.finditer(line):
                if re.match(r"\s*\]\s*=(?!=)", line[match.end():]):      # env["NAME"] = value: the code sets it for a child, it does not read it
                    continue
                found.setdefault(match.group(1), f"{Path(path).relative_to(ROOT).as_posix()}:{number}")
    return found


def main():
    config = (ROOT / "config" / "config.sh").read_text(encoding="utf-8")
    settings = (ROOT / "docs" / "SETTINGS.md").read_text(encoding="utf-8")
    page = (ROOT / "docs" / "ENVIRONMENT_VARIABLES.md").read_text(encoding="utf-8")
    defined = set(re.findall(r"export ([A-Z][A-Z0-9_]+)=", config)) | set(re.findall(r"^\s*([A-Z][A-Z0-9_]+)=", config, re.M))
    documented = set(re.findall(r"`([A-Z][A-Z0-9_]{3,}(?:<NAME>)?)`", page))
    read = read_by_code()
    print("every variable the code reads is documented")
    missing = sorted(k for k in read if k not in defined and k not in settings and k not in documented and not k.startswith(DYNAMIC_PREFIXES))
    check("no variable is read but undocumented", not missing, [f"{k} ({read[k]})" for k in missing])
    print("the page names no retired variable")
    known = set(read) | defined | {"PLASBENCH_SOURCE_URL_<NAME>", "USER", "SLURM_TMPDIR", "TMPDIR", "FORCE_RERUN_TOOLS", "PLASBENCH_RUNTIME", "PLASBENCH_SOURCE_URL_",
                                    "ANNOTATE_WITH_ISESCAN", "PLASBENCH_SOURCE_TEST_OVERRIDES", "RELEASE_COMMIT", "PLASBENCH_RUNTIME_EFFECTIVE", "PLASBENCH_RUNTIME_MOUNTS", "HOLDOUT"}
    stale = sorted(k for k in documented if k not in known and k not in settings)
    check("every variable on the page is read by the code or set in config.sh", not stale, stale)
    check("the page is linked from the README", "docs/ENVIRONMENT_VARIABLES.md" in (ROOT / "README.md").read_text(encoding="utf-8"))
    check("the settings page points to it", "ENVIRONMENT_VARIABLES.md" in settings)
    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILED: {FAILURES}")
        sys.exit(1)
    print("ALL PASS")


main()
