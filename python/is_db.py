#!/usr/bin/env python3
"""Record a user-downloaded insertion sequence FASTA (ISFinder and/or your own), so a result can name what it was searched with.

  plasbench analysis is-db --version "ISFinder 2026-12" --out is_db ISfinder.fna [my_elements.fna ...]

Writes <out>/elements.fna (the inputs joined) and <out>/is_db.json: version, each file's SHA-256 and record count, and the
combined checksum. Point ISFINDER_FASTA at <out>/elements.fna. PlasBench ships no sequences; download ISFinder under its terms.
Standard library only.
"""

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from is_screen import read_fasta  # noqa: E402
from plasbench_common import sha256  # noqa: E402

DNA = set("ACGTNRYSWKMBDHVacgtnryswkmbdhv")


def build(files, out_dir, version, today=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names, records, sources = set(), [], []
    for path in files:
        found = list(read_fasta(path))
        if not found:
            raise SystemExit("ERROR: no FASTA record in %s" % path)
        for name, sequence in found:
            if name in names:
                raise SystemExit("ERROR: the element name %r appears twice (%s); a hit could not be named" % (name, path))
            if not sequence or set(sequence) - DNA:
                raise SystemExit("ERROR: %s: %r is not a DNA sequence" % (path, name))
            names.add(name)
            records.append((name, sequence))
        sources.append({"file": Path(path).name, "records": len(found), "sha256": sha256(str(path))})
    fasta = out_dir / "elements.fna"
    with open(fasta, "w", encoding="utf-8", newline="\n") as handle:
        for name, sequence in records:
            handle.write(">%s\n%s\n" % (name, sequence))
    record = {"version": version, "recorded": (today or dt.date.today()).isoformat(), "records": len(records), "sources": sources,
              "combined_sha256": sha256(str(fasta))}
    (out_dir / "is_db.json").write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("fasta", nargs="+")
    parser.add_argument("--version", required=True, help="the release or download date you took the sequences from")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    record = build(args.fasta, args.out, args.version)
    print("Recorded %d element(s) from %d file(s). ISFINDER_FASTA=%s" % (record["records"], len(args.fasta), Path(args.out) / "elements.fna"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
