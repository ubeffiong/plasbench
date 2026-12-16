#!/usr/bin/env python3
"""A fasta_dir tool that exits 0 and writes nothing must not be recorded as completed with no plasmids."""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))
import user_tool_adapter as adapter  # noqa: E402

mapping = SimpleNamespace(fasta_glob="*.fa,*.fasta,*.fna", contig_id=lambda name: name.split()[0])
with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp) / "out"
    out.mkdir()
    try:
        adapter.from_fasta_dir(out, mapping, {})
    except adapter.OutputError as exc:
        assert "empty" in str(exc), exc
    else:
        raise AssertionError("an output folder with nothing in it was accepted as 'no plasmids'")
    # Other output without any plasmid FASTA: the tool ran and found none.
    (out / "summary.txt").write_text("0 plasmids\n")
    records, bins, _ = adapter.from_fasta_dir(out, mapping, {})
    assert records == [] and bins == []
    (out / "p1.fasta").write_text(">a\nACGT\n")
    records, bins, _ = adapter.from_fasta_dir(out, mapping, {})
    assert records == [("p1__a", "ACGT")] and bins == [("p1", "p1__a")]
print("PASS: an empty output folder is refused; a run that found no plasmid is accepted")
