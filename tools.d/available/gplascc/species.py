#!/usr/bin/env python3
"""Choose gplasCC's plasmidCC model for one sample from the sample sheet's organism.

usage: species.py SAMPLE OUT_FILE [--options FILE]

gplasCC takes `-s SPECIES` (the names printed by `gplas --speciesopts`) and has a species-independent General model. This reads the sample's organism from the
sheet named by $SAMPLE_SHEET, matches it to one of the installed options (genus and species, ignoring case, spaces and underscores), and writes the chosen name to
OUT_FILE. An organism without its own model uses General, and says so on stderr and in OUT_FILE's second line, so the run log shows which model scored it.
Exit 2: the sample or organism cannot be read; exit 3: gplas does not list a usable model. Standard library only.
"""
import csv
import os
import re
import subprocess
import sys


GENERAL_MODEL_RAM_GB = 47    # from `gplas --speciesopts`: "general database requires >47GB of availabe RAM"


def memory_gb():
    """Total memory in GB from /proc/meminfo, or None where that file does not exist (macOS, Windows)."""
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / 1048576
    except (OSError, ValueError, IndexError):
        return None
    return None


def normal(text):
    return re.sub(r"[^a-z]", "", (text or "").lower())


def genus_species(organism):
    words = re.findall(r"[A-Za-z]+", organism or "")
    return "".join(words[:2]).lower()


def choose(organism, options):
    """(model name, reason). `options` are the names gplas lists; an organism with no model of its own gets the General one."""
    wanted = genus_species(organism)
    by_key = {normal(option): option for option in options}
    if wanted and wanted in by_key:
        return by_key[wanted], "organism-specific model"
    general = by_key.get("general")
    if general:
        return general, "General model: no organism-specific model for " + (organism or "an unknown organism")
    return None, "no General model is listed"


def read_options(path=None):
    if path:
        text = open(path, encoding="utf-8").read()
    else:
        done = subprocess.run(["gplas", "--speciesopts"], capture_output=True, text=True, timeout=120)
        if done.returncode != 0:
            raise RuntimeError("`gplas --speciesopts` failed: " + (done.stderr or done.stdout).strip()[:200])
        text = done.stdout + "\n" + done.stderr
    names = []
    for line in text.splitlines():
        line = line.split("(")[0].strip()          # the real listing puts a note after a name: "General (warning: ... needs >47GB of RAM)"
        if not line:
            continue
        if ":" in line or "," in line:                # a one-line listing: "Species options: A, B, C"
            candidates = [part.strip() for part in line.split(":", 1)[-1].split(",")]
        else:
            candidates = line.split()[:1]             # one model name per line
        for token in candidates:
            if re.fullmatch(r"[A-Za-z][A-Za-z_]*", token) and token not in names:
                names.append(token)
    return names


def organism_of(sample, sheet):
    with open(sheet, encoding="utf-8-sig", newline="") as handle:
        lines = [line for line in handle if line.strip() and not line.startswith("#")]
    for row in csv.DictReader(lines, delimiter="\t"):
        if (row.get("sample_id") or row.get("sample") or "").strip() == sample:
            return (row.get("organism") or "").strip()
    return None


def main(argv):
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    sample, out = argv[0], argv[1]
    options_file = argv[argv.index("--options") + 1] if "--options" in argv else None
    sheet = os.environ.get("SAMPLE_SHEET", "")
    organism = organism_of(sample, sheet) if sheet and os.path.isfile(sheet) else None
    if organism is None:
        print(f"species.py: sample {sample} not found in the sample sheet ({sheet or 'SAMPLE_SHEET is not set'})", file=sys.stderr)
        return 2
    try:
        options = read_options(options_file)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"species.py: cannot list gplasCC's models: {exc}", file=sys.stderr)
        return 3
    model, reason = choose(organism, options)
    if model is None:
        print(f"species.py: {reason}; the models gplas lists: {', '.join(options)}", file=sys.stderr)
        return 3
    print(f"gplasCC model for {sample} ({organism or 'organism not recorded'}): {model} ({reason})", file=sys.stderr)
    if normal(model) == "general":
        have = memory_gb()
        if have is not None and have < GENERAL_MODEL_RAM_GB:
            print(f"species.py: warning: gplas says the General database needs more than {GENERAL_MODEL_RAM_GB} GB of RAM and this computer reports {have:.0f} GB; "
                  "the run may be killed. Give the sample an organism that has its own model, or run on a larger computer.", file=sys.stderr)
    with open(out, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(model + "\n" + reason + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
