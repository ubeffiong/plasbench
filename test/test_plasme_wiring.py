#!/usr/bin/env python3
"""PLASMe's real interface (checked against v1.1 on 30 Dec 2026): the three faults a real run found must stay fixed.

1. PLASMe.py has no -d/--database option (the option is commented out upstream); it reads "DB" in its WORKING folder.
2. PLASMe_db.py has only --threads and --keep_zip, writes its DB next to its own script, and was not exposed as a command.
3. Zenodo now answers the old /record/ address with a 301 and PLASMe_db.py's curl does not follow it, so the archive is fetched with -L.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    ok = True

    def check(label, condition, detail=""):
        nonlocal ok
        ok &= bool(condition)
        print(f"  {'PASS' if condition else 'FAIL'}: {label}" + (f"  {detail}" if detail and not condition else ""))

    stage4 = (ROOT / "scripts" / "04_run_tools.sh").read_text(encoding="utf-8")
    block = stage4.split("run_plasme() {", 1)[1].split("\n}\n", 1)[0]
    check("stage 4 does not pass -d to PLASMe.py (it has no such option)", not re.search(r'PLASMe\.py[^\n]*\s-d\s', block) and '-d "$PLASME_DB"' not in block)
    check("stage 4 runs PLASMe in its output folder with DB linked to PLASME_DB", 'ln -sfn' in block and '/DB"' in block and 'cd "$OUT"' in block)
    check("stage 4 gives PLASMe an absolute input path (it runs in another folder)", 'cd "$(dirname "$CONTIGS")" && pwd' in block)

    download = (ROOT / "env" / "download_plasme_db.sh").read_text(encoding="utf-8")
    check("the download script does not use a --database option PLASMe_db.py does not have", "--database" not in re.sub(r"#[^\n]*", "", download))
    check("the download script moves the DB PLASMe_db.py builds next to its script", "PLASME_SRC_DIR/DB" in download and "plsdb_Mar30.dmnd" in download)
    check("the download script follows Zenodo's redirect and resumes", "curl -fL" in download and "-C -" in download and "/records/8046934/" in download)
    check("the download script refuses a leftover DB folder instead of overwriting it", "already exists" in download)

    tools = json.loads((ROOT / "config" / "source_tools.json").read_text(encoding="utf-8"))
    commands = tools["profiles"]["plasme"]["commands"]
    check("PLASMe_db.py is an installed command (the download script needs it)", "PLASMe_db.py" in commands, sorted(commands))

    checker = (ROOT / "test" / "real_tools" / "check_real_tool.py").read_text(encoding="utf-8")
    recipe = checker.split('if tool == "plasme":', 1)[1].split("if tool ==", 1)[0] if 'if tool == "plasme":' in checker else ""
    check("the real-binary checker has a PLASMe recipe that links DB and gives no -d", recipe and "-d" not in recipe.replace("-t", "") and "/DB" in recipe)
    check("the checker knows PLASMe's database variable", '"plasme": "PLASME_DB"' in checker)
    print()
    if not ok:
        sys.exit(1)
    print("PLASMe wiring tests passed.")


if __name__ == "__main__":
    main()
