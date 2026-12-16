#!/usr/bin/env python3
"""IntegronFinder's integrons and gene cassettes as `truth_mobile_elements.tsv` rows (docs/INSERTION_SEQUENCE_PLAN.md, phase 5).

is_context.py measures whether each tool keeps a mobile element whole, broken or lost, and for an integron whether its cassettes keep their
order. No one has curated these for the cohorts; IntegronFinder (GPL-3, your own install, a separate conda environment) calls them, so this turns
its `<name>.integrons` file into that table:

  python python/import_integronfinder.py --integrons out/Results_Integron_Finder_X/X.integrons --out data/SAMPLE/truth_mobile_elements.tsv

One integron row per IntegronFinder element of a kept type (default: complete, an integrase with attC sites; `--types` adds `In0`, an integrase
without attC sites, and `CALIN`, attC sites without an integrase), spanning its first to last feature. One gene_cassette row per protein inside a
complete integron that is not the integrase, named INTEGRON:cassetteN in genome order and carrying the integron's name as `parent`. Rows are a
CALLER'S PREDICTIONS, not curated truth: the `source` column says so. Standard library only.
"""

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import is_census as census  # noqa: E402

FIELDS = ("sequence_id", "start", "end", "element_type", "name", "parent", "source")
KINDS = ("complete", "In0", "CALIN")


def read_integrons(path):
    """(rows, version) of an IntegronFinder `.integrons` file: '#' comment lines, then a tab-separated table."""
    version, lines = "", []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            if line.startswith("# integron_finder"):
                version = line[1:].split(None, 1)[1].strip() if len(line.split(None, 2)) > 2 else line[1:].strip()
        elif line.strip():
            lines.append(line)
    return list(csv.DictReader(lines, delimiter="\t")), version


def convert(path, types=("complete",)):
    """(rows, counts of what was left out, version)."""
    records, version = read_integrons(path)
    for needed in ("ID_integron", "ID_replicon", "pos_beg", "pos_end", "type_elt", "annotation", "type"):
        if records and needed not in records[0]:
            raise SystemExit("ERROR: %s has no column %s: not an IntegronFinder .integrons file" % (path, needed))
    groups = defaultdict(list)
    for r in records:
        groups[(r["ID_replicon"], r["ID_integron"])].append(r)
    label = "integron_finder %s (a caller's prediction, not curated)" % (version or "unreported")
    rows, left_out = [], Counter()
    for (replicon, integron), members in sorted(groups.items()):
        kind = members[0]["type"]
        if kind not in types:
            left_out[kind or "(no type)"] += 1
            continue
        start = min(int(m["pos_beg"]) for m in members)
        end = max(int(m["pos_end"]) for m in members)
        name = "%s_%s" % (replicon, integron)                      # integron_01 is only unique inside one replicon
        rows.append({"sequence_id": replicon, "start": start - 1, "end": end, "element_type": "integron", "name": name, "parent": "",
                     "source": "%s, %s" % (label, kind)})
        if kind == "complete":
            proteins = sorted((m for m in members if m["type_elt"] == "protein" and m["annotation"] != "intI"), key=lambda m: int(m["pos_beg"]))
            for index, protein in enumerate(proteins, start=1):
                rows.append({"sequence_id": replicon, "start": int(protein["pos_beg"]) - 1, "end": int(protein["pos_end"]), "element_type": "gene_cassette",
                             "name": "%s:cassette%d" % (name, index), "parent": name, "source": "%s, a protein inside a complete integron" % label})
    return rows, left_out, version


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--integrons", required=True, help="IntegronFinder's <name>.integrons file")
    parser.add_argument("--out", required=True, help="data/<sample>/truth_mobile_elements.tsv")
    parser.add_argument("--types", default="complete", help="comma separated: complete, In0, CALIN (default complete)")
    args = parser.parse_args(argv)
    types = tuple(t.strip() for t in args.types.split(",") if t.strip())
    if not types or any(t not in KINDS for t in types):
        raise SystemExit("ERROR: --types takes %s" % ", ".join(KINDS))
    if not Path(args.integrons).is_file():
        raise SystemExit("ERROR: not a file: %s" % args.integrons)
    if Path(args.out).exists():
        raise SystemExit("ERROR: %s exists; it may hold curated rows. Move it or choose another --out." % args.out)
    rows, left_out, _ = convert(args.integrons, types)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    census.write_tsv(args.out, FIELDS, rows)
    print("Wrote %d element(s) to %s; left out %s." % (len(rows), args.out, ", ".join("%d %s" % (n, k) for k, n in sorted(left_out.items())) or "nothing"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
