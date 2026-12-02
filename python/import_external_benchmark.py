#!/usr/bin/env python3
"""Archive external benchmark evidence without merging it into PlasBench scores.

This importer accepts TSV/CSV or a basic .xlsx worksheet, copies source files,
records SHA-256 digests, and writes a source-labelled evidence manifest. It
does not pretend that published, heterogeneous metrics are native PlasBench
scores; explicit metric harmonisation is a separate reviewed step.
"""
import argparse
import csv
import hashlib
import json
import shutil
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path


def column_index(reference):
    """Return a zero-based XLSX column index from an A1 cell reference."""
    value = 0
    for char in reference:
        if char.isalpha(): value = value * 26 + ord(char.upper()) - 64
        else: break
    return max(0, value - 1)


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""): h.update(block)
    return h.hexdigest()


def read_delimited(path):
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle, delimiter="\t" if path.suffix.lower() == ".tsv" else ","))


MAX_ENTRY_BYTES = 64 * 1024 * 1024      # no single XML part of a workbook may inflate beyond this (a zip bomb inside an .xlsx)
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG_REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"


def read_part(book, name, limit=None):
    """One zip entry's bytes, refusing one whose declared OR actual size is over `limit` (the declared size can lie, so the read itself is bounded too)."""
    limit = MAX_ENTRY_BYTES if limit is None else limit
    if book.getinfo(name).file_size > limit:
        raise ValueError(f"{name} inflates to more than {limit} bytes; refusing to read it")
    with book.open(name) as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"{name} inflates to more than {limit} bytes; refusing to read it")
    return data


def first_sheet_part(book):
    """The part holding the FIRST worksheet in the workbook's own order (xl/workbook.xml + its relationships), not the first sheetN.xml by file name
    (a workbook whose first tab is sheet2.xml, or one with sheet10.xml, is read in the order its author sees)."""
    names = set(book.namelist())
    try:
        workbook = ET.fromstring(read_part(book, "xl/workbook.xml"))
        rels = {rel.get("Id"): rel.get("Target") for rel in ET.fromstring(read_part(book, "xl/_rels/workbook.xml.rels")).iter(f"{PKG_REL_NS}Relationship")}
        for sheet in workbook.iter(f"{NS}sheet"):
            target = rels.get(sheet.get(f"{REL_NS}id"))
            if target:
                part = target.lstrip("/") if target.startswith("/") else "xl/" + target
                if part in names:
                    return part
    except (KeyError, ET.ParseError):
        pass
    numbered = [n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")]
    if not numbered:
        raise ValueError("workbook has no worksheet")
    digits = lambda n: int("".join(c for c in n.rsplit("/", 1)[1] if c.isdigit()) or 0)   # sheet2 before sheet10
    return sorted(numbered, key=digits)[0]


def cell_text(cell, shared):
    """A cell's text: a shared string (t="s"), an inline string (t="inlineStr", <is><t>...), or the plain value."""
    kind = cell.get("t")
    if kind == "inlineStr":
        inline = cell.find(f"{NS}is")
        return "".join(inline.itertext()) if inline is not None else ""
    value = cell.findtext(f"{NS}v", default="")
    if kind == "s" and value:
        index = int(value)
        return shared[index] if 0 <= index < len(shared) else ""
    return value


def read_xlsx(path):
    ns = NS
    with zipfile.ZipFile(path) as book:
        shared = []
        if "xl/sharedStrings.xml" in book.namelist():
            root = ET.fromstring(read_part(book, "xl/sharedStrings.xml"))
            shared = ["".join(node.itertext()) for node in root.findall(f"{ns}si")]
        grid = []
        for row in ET.fromstring(read_part(book, first_sheet_part(book))).iter(f"{ns}row"):
            values = []
            for cell in row.findall(f"{ns}c"):
                index = column_index(cell.get("r", "A1"))
                while len(values) <= index: values.append("")
                values[index] = cell_text(cell, shared)
            grid.append(values)
    if not grid: return []
    headers = [value.strip() or f"column_{i + 1}" for i, value in enumerate(grid[0])]
    return [dict(zip(headers, row + [""] * (len(headers) - len(row)))) for row in grid[1:] if any(row)]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--predictions", required=True, type=Path, help="Published TSV, CSV, or XLSX predictions/metrics table.")
    ap.add_argument("--ani", type=Path, help="Optional ANI table retained as provenance evidence.")
    ap.add_argument("--out-dir", required=True, type=Path)
    ap.add_argument("--source-repository", required=True)
    ap.add_argument("--source-revision", required=True, help="Immutable tag or commit, never a floating branch name.")
    ap.add_argument("--citation", required=True)
    args = ap.parse_args()
    if not args.predictions.is_file(): raise SystemExit(f"ERROR: missing predictions file: {args.predictions}")
    out = args.out_dir; raw = out / "raw"; raw.mkdir(parents=True, exist_ok=True)
    copied = []
    for source in (args.predictions, args.ani):
        if source:
            if not source.is_file(): raise SystemExit(f"ERROR: missing evidence file: {source}")
            destination = raw / source.name; shutil.copy2(source, destination)
            copied.append({"path": str(destination.relative_to(out)), "sha256": digest(destination)})
    parsed = read_xlsx(args.predictions) if args.predictions.suffix.lower() == ".xlsx" else read_delimited(args.predictions)
    if not parsed: raise SystemExit("ERROR: predictions table has no data rows")
    normalized = out / "external_predictions.source_schema.tsv"
    fields = sorted({key for row in parsed for key in row})
    with open(normalized, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t"); writer.writeheader(); writer.writerows(parsed)
    manifest = {"schema_version": "1.0", "source_repository": args.source_repository, "source_revision": args.source_revision,
                "citation": args.citation, "metric_status": "external_source_schema_only",
                "interpretation": "These rows are preserved for historical comparison and data-quality review. They are not merged into native PlasBench leaderboards or recommendation-model training until a reviewed metric mapping and compatible truth definition are supplied.",
                "records": len(parsed), "files": copied}
    (out / "external_benchmark.manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Imported {len(parsed)} external records into {out}; native leaderboard unchanged.")


if __name__ == "__main__":
    main()
