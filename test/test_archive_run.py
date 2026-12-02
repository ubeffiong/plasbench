#!/usr/bin/env python3
"""archive_run.py: a run is archived, verified and re-scored; tampering and changed scores are detected."""

import csv
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FAILURES = []


def check(label, condition, detail=""):
    print(f"  {'PASS' if condition else 'FAIL'} {label}" + (f" ({detail})" if detail and not condition else ""))
    if not condition:
        FAILURES.append(label)


def tool(script, *args):
    return subprocess.run([sys.executable, str(ROOT / "python" / script), *map(str, args)], capture_output=True, text=True)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((text).encode("utf-8"))


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    results, data, archive = tmp / "results", tmp / "data", tmp / "archive"
    write(data / "s1" / "truth.tsv", "sequence_id\tmolecule_type\tlength\nchr\tCHROMOSOME\t5000\np1\tPLASMID\t1000\n")
    write(results / "s1" / "pred_mob_recon.plasmid.fasta", ">a\n" + "A" * 800 + "\n>b\n" + "C" * 400 + "\n")
    write(results / "s1" / "pred_mob_recon.bins.tsv", "bin_id\tsequence_id\nx\ta\nx\tb\n")
    write(results / "s1" / "mob_recon.pred_vs_ref.paf",
          "a\t800\t0\t800\t+\tp1\t1000\t0\t800\t800\t800\t60\ttp:A:P\nb\t400\t0\t400\t+\tchr\t5000\t100\t500\t400\t400\t60\ttp:A:P\n")
    # The archived scores are produced by the scorers themselves, with the registered filters.
    common = ["--truth", data / "s1" / "truth.tsv", "--paf", results / "s1" / "mob_recon.pred_vs_ref.paf",
              "--pred-fasta", results / "s1" / "pred_mob_recon.plasmid.fasta", "--min-alignment-length", "200",
              "--min-alignment-identity", "0.90", "--min-alignment-mapq", "20", "--min-alignment-query-coverage", "0.20"]
    check("fixture base score", tool("score_plasmids.py", *common, "--sample", "s1", "--tool", "mob_recon", "--out", results / "scores.tsv").returncode == 0)
    done = tool("score_bins.py", *common, "--bins", results / "s1" / "pred_mob_recon.bins.tsv", "--out", tmp / "m.tsv", "--summary", tmp / "sum.tsv")
    check("fixture bin score", done.returncode == 0, done.stderr)
    scores = list(csv.DictReader(open(results / "scores.tsv", encoding="utf-8"), delimiter="\t"))
    binned = next(csv.DictReader(open(tmp / "sum.tsv", encoding="utf-8"), delimiter="\t"))
    scores[0].update({k: binned[k] for k in ("bin_f1", "lw_bin_f1", "lw_bin_precision", "lw_bin_recall")})
    with open(results / "scores.tsv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(scores[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(scores)

    done = tool("archive_run.py", "create", "--results-dir", results, "--data-dir", data, "--out", archive)
    check("a complete run is archived", done.returncode == 0, done.stdout + done.stderr)
    check("it refuses to overwrite", tool("archive_run.py", "create", "--results-dir", results, "--data-dir", data, "--out", archive).returncode != 0)
    done = tool("archive_run.py", "verify", archive)
    check("the archive verifies", done.returncode == 0, done.stdout)
    done = tool("archive_run.py", "rebuild", archive, "--report", tmp / "report.tsv")
    check("the scores are reproduced from the archive alone", done.returncode == 0 and "reproduced=1" in done.stdout,
          done.stdout + (tmp / "report.tsv").read_text(encoding="utf-8"))

    paf = archive / "samples" / "s1" / "mob_recon.pred_vs_ref.paf"
    original = paf.read_text(encoding="utf-8")
    write(paf, original.replace("\t800\t800\t60", "\t700\t800\t60"))
    check("a changed file fails verification", tool("archive_run.py", "verify", archive).returncode == 3)
    check("and is not re-scored", tool("archive_run.py", "rebuild", archive).returncode == 3)
    write(paf, original)

    write(results / "scores.tsv", (results / "scores.tsv").read_text(encoding="utf-8").replace("\t800\t400\t200\t", "\t999\t400\t200\t"))
    other = tmp / "archive2"
    tool("archive_run.py", "create", "--results-dir", results, "--data-dir", data, "--out", other)
    done = tool("archive_run.py", "rebuild", other)
    check("an edited score is reported as different", done.returncode == 3 and "different=1" in done.stdout, done.stdout)

    # ---- the manifest digest, extra and removed files, and a rebuild that must see every score row
    import hashlib
    import json
    import shutil
    for name in ("pred_mob_recon.plasmid.fasta", "pred_mob_recon.bins.tsv", "mob_recon.pred_vs_ref.paf"):
        shutil.copyfile(results / "s1" / name, results / "s1" / name.replace("mob_recon", "platon"))
    rows = list(csv.DictReader(open(results / "scores.tsv", encoding="utf-8"), delimiter="\t"))
    rows[0]["TP_bp"] = "800"
    with open(results / "scores.tsv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows([rows[0], dict(rows[0], tool="platon")])
    two = tmp / "two"
    done = tool("archive_run.py", "create", "--results-dir", results, "--data-dir", data, "--out", two)
    check("a two-run archive is made", done.returncode == 0, done.stdout)
    anchor = next(line.split()[-1] for line in done.stdout.splitlines() if "manifest SHA-256" in line)
    side = tmp / "two.manifest.sha256"
    check("the digest is written beside the archive", side.is_file() and anchor in side.read_text(encoding="utf-8"))
    manifest = json.loads((two / "ARCHIVE_MANIFEST.json").read_text(encoding="utf-8"))
    check("the filters and environment are recorded in the archive manifest", "alignment_filters" in manifest and "environment_lock_sha256" in manifest.get("environment", {}))
    done = tool("archive_run.py", "rebuild", two, "--manifest-sha256", anchor)
    check("an intact two-run archive rebuilds and says anchored", done.returncode == 0 and "reproduced=2" in done.stdout and "manifest anchored" in done.stdout, done.stdout)
    done = tool("archive_run.py", "verify", two)
    check("verify without a digest says self-consistent only", done.returncode == 0 and "self-consistent only" in done.stdout, done.stdout)
    check("a wrong digest fails", tool("archive_run.py", "verify", two, "--manifest-sha256", "0" * 64).returncode == 3)

    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def rewrite(folder, change):
        """Edit the manifest the way someone who controls the folder would."""
        loaded = json.loads((folder / "ARCHIVE_MANIFEST.json").read_text(encoding="utf-8"))
        change(loaded)
        (folder / "ARCHIVE_MANIFEST.json").write_bytes((json.dumps(loaded, indent=1, sort_keys=True) + "\n").encode("utf-8"))

    def copy(name):
        target = tmp / name
        shutil.copytree(two, target)
        return target

    folder = copy("extra")
    shutil.copyfile(folder / "samples" / "s1" / "truth.tsv", folder / "samples" / "s1" / "extra.tsv")
    done = tool("archive_run.py", "verify", folder, "--manifest-sha256", anchor)
    check("a file the manifest does not list fails", done.returncode == 3 and "not listed" in done.stdout, done.stdout)

    folder = copy("removed")
    rewrite(folder, lambda m: m["files"].pop("samples/s1/pred_platon.bins.tsv"))
    check("a removed manifest entry fails against the external digest", tool("archive_run.py", "verify", folder, "--manifest-sha256", anchor).returncode == 3)
    done = tool("archive_run.py", "verify", folder)
    check("and is still seen without it (the file is now unlisted)", done.returncode == 3 and "not listed" in done.stdout, done.stdout)

    folder = copy("edited")
    truth = folder / "samples" / "s1" / "truth.tsv"
    truth.write_bytes(truth.read_bytes().replace(b"1000", b"2000"))
    rewrite(folder, lambda m: m["files"].__setitem__("samples/s1/truth.tsv", {"bytes": truth.stat().st_size, "sha256": sha(truth)}))
    done = tool("archive_run.py", "verify", folder, "--manifest-sha256", anchor)
    check("an edited file with its manifest hash re-written fails against the external digest", done.returncode == 3 and "differs from the one given" in done.stdout, done.stdout)
    check("the same edit passes without the digest (a copied folder has no sidecar), which is why it is only self-consistent", tool("archive_run.py", "verify", folder).returncode == 0)

    folder = copy("rows")
    scores_file = folder / "results" / "scores.tsv"
    scores_file.write_bytes("".join(scores_file.read_text(encoding="utf-8").splitlines(True)[:2]).encode("utf-8"))
    rewrite(folder, lambda m: m["files"].__setitem__("results/scores.tsv", {"bytes": scores_file.stat().st_size, "sha256": sha(scores_file)}))
    done = tool("archive_run.py", "rebuild", folder)
    check("a rebuild with all but one score row deleted fails", done.returncode == 3 and "not rebuilt" in done.stdout, done.stdout)

    (results / "s1" / "mob_recon.pred_vs_ref.paf").unlink()
    done = tool("archive_run.py", "create", "--results-dir", results, "--data-dir", data, "--out", tmp / "archive3")
    check("a missing alignment makes the archive incomplete", done.returncode == 3 and "INCOMPLETE" in done.stdout, done.stdout)

if FAILURES:
    print("ARCHIVE RUN TESTS FAILED")
    sys.exit(1)
print("ALL ARCHIVE RUN TESTS PASSED")
