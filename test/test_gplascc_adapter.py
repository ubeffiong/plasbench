#!/usr/bin/env python3
"""The gplasCC manifest, model choice and adapter (tools.d/available/gplascc), on stand-in output shaped like the package page describes.
The tool itself was not installed or run; this proves the wiring, not the tool."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "tools.d" / "available" / "gplascc"
sys.path.insert(0, str(FOLDER))
import species  # noqa: E402

FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


OPTIONS = ["Acinetobacter_baumannii", "Enterococcus_faecium", "Enterococcus_faecalis", "Escherichia_coli", "Klebsiella_pneumoniae", "Staphylococcus_aureus", "Salmonella_enterica", "General"]
print("model choice")
check("an organism with its own model gets it", species.choose("Escherichia coli K-12", OPTIONS)[0] == "Escherichia_coli")
check("matching ignores case and underscores", species.choose("klebsiella_pneumoniae subsp. pneumoniae", OPTIONS)[0] == "Klebsiella_pneumoniae")
model, reason = species.choose("Serratia marcescens", OPTIONS)
check("another organism gets the General model, and the reason says so", model == "General" and "General model" in reason and "Serratia marcescens" in reason, (model, reason))
check("an organism that is blank gets General, not a guess", species.choose("", OPTIONS)[0] == "General")
check("without a General model nothing is chosen", species.choose("Serratia marcescens", OPTIONS[:-1])[0] is None)

# The listing exactly as `gplas --speciesopts` prints it (gplas 1.0.1): one name per line, a note after General. A first real run failed on this:
# the note's words were read as names, and gplas was handed "general" instead of "General".
REAL_LISTING = ("General (warning: general database requires >47GB of availabe RAM)\nEscherichia_coli\nEnterococcus_faecium\nEnterococcus_faecalis\n"
                "Salmonella_enterica\nStaphylococcus_aureus\nAcinetobacter_baumannii\nKlebsiella_pneumoniae\n")
with tempfile.TemporaryDirectory() as real_tmp:
    real_file = Path(real_tmp) / "speciesopts.txt"
    real_file.write_text(REAL_LISTING, encoding="utf-8")
    real_options = species.read_options(str(real_file))
    check("the real gplas listing gives exactly the eight model names (General and seven species), no words from the note", real_options == ["General", "Escherichia_coli", "Enterococcus_faecium", "Enterococcus_faecalis", "Salmonella_enterica", "Staphylococcus_aureus", "Acinetobacter_baumannii", "Klebsiella_pneumoniae"], real_options)
    check("a Klebsiella isolate gets its own model from the real listing", species.choose("Klebsiella pneumoniae", real_options)[0] == "Klebsiella_pneumoniae")
    check("an unsupported organism gets General spelled as gplas spells it", species.choose("Serratia marcescens", real_options)[0] == "General")

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    sheet = tmp / "sheet.tsv"
    sheet.write_text("sample_id\torganism\ns1\tEscherichia coli\ns2\tSerratia marcescens\n", encoding="utf-8")
    listing = tmp / "speciesopts.txt"
    listing.write_text("Species options: " + ", ".join(OPTIONS) + "\n", encoding="utf-8")
    env = dict(os.environ, SAMPLE_SHEET=str(sheet))

    def run_species(sample):
        out = tmp / f"model_{sample}.txt"
        done = subprocess.run([sys.executable, str(FOLDER / "species.py"), sample, str(out), "--options", str(listing)], capture_output=True, text=True, env=env)
        return done, out

    done, out = run_species("s1")
    check("species.py writes the model for a known organism", done.returncode == 0 and out.read_text().splitlines()[0] == "Escherichia_coli", done.stderr)
    done, out = run_species("s2")
    check("species.py says on stderr and in the file when it falls back to General",
          done.returncode == 0 and out.read_text().splitlines()[0] == "General" and "General model" in done.stderr and "General model" in out.read_text(), done.stderr)
    done, out = run_species("nope")
    check("a sample that is not in the sheet is an error, not a guess", done.returncode == 2 and not out.exists(), done.stderr)

    print("adapter")

    def adapt(files, name="s1"):
        folder = tmp / "results_" / name
        if folder.exists():
            for child in folder.iterdir():
                child.unlink()
        folder.mkdir(parents=True, exist_ok=True)
        for filename, text in files.items():
            (folder / filename).write_text(text, encoding="utf-8")
        out = tmp / f"pred_{name}.plasmid.fasta"
        done = subprocess.run([sys.executable, str(FOLDER / "adapt.py"), str(folder), "unused", str(out)], capture_output=True, text=True)
        return done, out, tmp / f"pred_{name}.bins.tsv"

    done, out, bins = adapt({"s1_results.tab": "x\n", "s1_bins.tab": "x\n", "s1_bin_0.fasta": ">NODE_1_length_9 cov 12\nAC\nGT\n>NODE_2\nTT\n",
                             "s1_bin_10.fasta": ">NODE_3\nGG\n>NODE_2\nTT\n", "s1_bin_2.fasta": ">NODE_4\nCC\n"})
    check("the adapter succeeds", done.returncode == 0, done.stderr)
    rows = bins.read_text(encoding="utf-8").splitlines()
    check("one bin per FASTA, in numeric order, a shared sequence kept in its first bin",
          rows == ["bin_id\tsequence_id", "bin_0\tNODE_1_length_9", "bin_0\tNODE_2", "bin_2\tNODE_4", "bin_10\tNODE_3"], rows)
    names = [line[1:] for line in out.read_text(encoding="utf-8").splitlines() if line.startswith(">")]
    check("each FASTA record occurs once and multi-line sequences are kept", names == ["NODE_1_length_9", "NODE_2", "NODE_4", "NODE_3"] and "ACGT" not in out.read_text() and "AC\nGT" in out.read_text(), names)
    done, out, bins = adapt({"s1_results.tab": "x\n", "s1_bins.tab": "x\n"})
    check("result tables and no bin FASTA is a valid empty prediction", done.returncode == 0 and out.read_text() == "" and bins.read_text().strip() == "bin_id\tsequence_id", done.stderr)
    done, out, bins = adapt({})
    check("no result file at all is a failed run, never an empty prediction", done.returncode == 3, done.stderr)

print("manifest")
# An empty home folder: a person who has installed the add-on has its manifest in ~/.plasbench/tools, which would otherwise be found as a second definition of the same tool.
EMPTY_HOME = tempfile.mkdtemp()
env = dict(os.environ, PLASBENCH_TOOLS_PATH=str(ROOT / "tools.d" / "available"), HOME=EMPTY_HOME, USERPROFILE=EMPTY_HOME)
done = subprocess.run([sys.executable, str(ROOT / "python" / "user_tools.py"), "validate", "gplascc"], capture_output=True, text=True, env=env)
check("the manifest validates", done.returncode == 0, done.stdout + done.stderr)
listed = subprocess.run([sys.executable, str(ROOT / "python" / "user_tools.py"), "list"], capture_output=True, text=True, env=dict({k: v for k, v in os.environ.items() if k != "PLASBENCH_TOOLS_PATH"}, HOME=EMPTY_HOME, USERPROFILE=EMPTY_HOME))
check("it is not discovered until a person adds it", "gplascc" not in listed.stdout, listed.stdout)
manifest = (FOLDER / "plasbench-tool.ini").read_text(encoding="utf-8")
check("it is labelled a pipeline and a short-read binning tool", "method_class = pipeline" in manifest and "task = binning_reconstruction" in manifest and "analysis_track = short_read" in manifest)
check("it needs the assembly graph and pins the package version", "requires = graph" in manifest and "gplas==1.0.1" in manifest)
check("it does not touch the gplas2 entries", all(n in (ROOT / "config" / "tool_capabilities.tsv").read_text(encoding="utf-8") for n in ("gplas2_mob", "gplas2_external")))

if FAILURES:
    print("GPLASCC ADAPTER TESTS FAILED: " + ", ".join(FAILURES))
    sys.exit(1)
print("ALL GPLASCC ADAPTER TESTS PASSED")
