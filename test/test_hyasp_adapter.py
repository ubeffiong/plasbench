#!/usr/bin/env python3
"""The HyAsP manifest and adapter (tools.d/available/hyasp), on a stand-in output shaped like find_plasmids.output_plasmid_contigs writes it."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "tools.d" / "available" / "hyasp"
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def adapt(text, tmp):
    source, out = Path(tmp) / "in.fasta", Path(tmp) / "pred_hyasp.plasmid.fasta"
    source.write_text(text, encoding="utf-8")
    done = subprocess.run([sys.executable, str(FOLDER / "adapt.py"), str(source), "unused", str(out)], capture_output=True, text=True)
    return done, out, Path(tmp) / "pred_hyasp.bins.tsv"


with tempfile.TemporaryDirectory() as tmp:
    done, out, bins = adapt(">12|0_plasmid_1\nACGT\n>NODE_3_length_9|1_plasmid_1\nGGGG\n>12|2_plasmid_1\nACGT\n>12|0_plasmid_2\nTTTT\n", tmp)
    check("the adapter succeeds", done.returncode == 0, done.stderr)
    rows = bins.read_text(encoding="utf-8").splitlines()
    check("one bin per putative plasmid, segment names with underscores kept",
          rows == ["bin_id\tsequence_id", "plasmid_1\t12", "plasmid_1\tNODE_3_length_9", "plasmid_2\t12__plasmid_2"], rows)
    names = [line[1:] for line in out.read_text(encoding="utf-8").splitlines() if line.startswith(">")]
    check("each FASTA record occurs once", names == ["12", "NODE_3_length_9", "12__plasmid_2"], names)
    done, out, bins = adapt("", tmp)
    check("no putative plasmid is a valid empty prediction", done.returncode == 0 and out.read_text() == "", done.stderr)
    done, _, _ = adapt(">contig_1\nACGT\n", tmp)
    check("an unrecognised header fails instead of guessing", done.returncode != 0)

# An empty home folder: a person who has installed the add-on has its manifest in ~/.plasbench/tools, which would otherwise be found as a second definition of the same tool.
EMPTY_HOME = tempfile.mkdtemp()
env = dict(os.environ, PLASBENCH_TOOLS_PATH=str(ROOT / "tools.d" / "available"), HOME=EMPTY_HOME, USERPROFILE=EMPTY_HOME)
done = subprocess.run([sys.executable, str(ROOT / "python" / "user_tools.py"), "validate", "hyasp"], capture_output=True, text=True, env=env)
check("the manifest validates", done.returncode == 0, done.stdout + done.stderr)
listed = subprocess.run([sys.executable, str(ROOT / "python" / "user_tools.py"), "list"], capture_output=True, text=True,
                        env=dict({k: v for k, v in os.environ.items() if k != "PLASBENCH_TOOLS_PATH"}, HOME=EMPTY_HOME, USERPROFILE=EMPTY_HOME))
check("it is not discovered until a person adds it", str(FOLDER) not in listed.stdout, listed.stdout)

if FAILURES:
    print("HYASP ADAPTER TESTS FAILED")
    sys.exit(1)
print("ALL HYASP ADAPTER TESTS PASSED")
