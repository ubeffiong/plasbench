#!/usr/bin/env python3
"""
tool_configuration.py -- which configuration produced a tool's results: a short identifier to print beside the tool's name.

The leaderboard ranks tool names, but a result belongs to a configuration: the tool's version, executable, adapter, database record and settings. Stage 4 writes a
fingerprint of exactly that beside every finished run (results/<sample>/.<tool>.complete). This reads those fingerprints, leaves out what describes an isolate's
inputs (contigs, reads, upstream files), and hashes the rest: one configuration used on every isolate gives one short id, so two runs of "mob_recon" with different
databases are told apart on the page.

  an id          every isolate that has a fingerprint was run with the same configuration
  mixed (n)      n different configurations were used for this tool's isolates (a result that mixes them should be read with care)
  not recorded   no fingerprint was kept

Standard library only.
"""

import hashlib
import os
from pathlib import Path

# The fingerprint lines that describe an isolate's inputs rather than the tool's configuration (scripts/04_run_tools.sh tool_fingerprint).
INPUT_LINES = ("contigs=", "outfile=", "reads=", "classifier=", "upstream_pred=", "upstream_dir=")
NOT_RECORDED = "not recorded"


def configuration_id(results, tool, samples):
    """A short digest of what configured `tool` on `samples`, from the stage-4 fingerprints under `results`."""
    seen = set()
    for sample in samples:
        marker = Path(results) / sample / f".{tool}.complete"
        try:
            lines = marker.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        kept = [line for line in lines if line.strip() and not line.startswith(INPUT_LINES)]
        if kept:
            seen.add(hashlib.sha256("\n".join(kept).encode()).hexdigest()[:10])
    if not seen:
        return NOT_RECORDED
    return seen.pop() if len(seen) == 1 else f"mixed ({len(seen)})"


def label(tool, identifier):
    """The tool's name with its configuration, for tables: 'mob_recon [3fa91c02b7]', or the bare name when nothing is recorded."""
    return tool if not identifier or identifier == NOT_RECORDED else f"{tool} [{identifier}]"


if __name__ == "__main__":      # a small probe: python tool_configuration.py RESULTS_DIR TOOL
    import sys
    if len(sys.argv) != 3:
        raise SystemExit("usage: tool_configuration.py RESULTS_DIR TOOL")
    folders = [e.name for e in os.scandir(sys.argv[1]) if e.is_dir()]
    print(configuration_id(sys.argv[1], sys.argv[2], folders))
