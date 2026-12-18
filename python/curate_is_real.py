#!/usr/bin/env python3
"""A small set of real insertion sequences checked by evidence the callers do not use (docs/INSERTION_SEQUENCE_PLAN.md, phase 4).

Detection cannot be scored against a caller's own output. This picks, from annotated real plasmids, the loci that carry three independent signs
of a real, correctly bounded insertion, and writes them as a truth folder `is_detection.py score` reads (sequences.fna + truth.tsv):

  1. full-length match   the locus, cut out of the plasmid, aligns to ONE reference element (a FASTA you supply, such as ISFinder) over at least
                         --min-coverage of that element at at least --min-identity (BLAST, run here; the callers' own scores are not used);
  2. terminal inverted repeats   the first and last bases are reverse complements of each other over at least --min-ir bases, allowing mismatches
                         up to one in eight (checked here from the sequence);
  3. target site duplication     the bases just outside the locus on the left equal the bases just outside on the right over at least --min-tsd
                         bases (an insertion duplicates its target site). The boundary is the one that makes the duplication longest.

The chance that two random 4-base sites match is 1 in 256 per locus; at the default of 4 that is a screen, not a proof, and the three signs
together are what count. A locus that fails any sign is left out and counted by reason in curation.summary.json: it is "not curated", not "not a
real element". Families that make none (IS110, IS1111, IS200/IS605, IS91) are judged by sign 1 alone at a stricter match and marked "match_only" in the evidence; the others need all three signs.

LIMITS, written into the summary: the candidates come from the callers, so an element neither caller found is not in the set; recall on this set
is therefore a ceiling on sensitivity and says nothing about missed elements. What the set does test is boundary accuracy, family and element
assignment, and false calls beside curated loci, on real sequence. The evidence is computed by this script, not read by a person; the person
(or assistant) who ran it is named in the summary and should be checked.

  python python/curate_is_real.py --data-dir DIR --reference-elements IS.fna --out-dir curated_set [--curator NAME]

DIR holds one folder per isolate with reference.fna, truth.tsv and truth_features.tsv (what stage 2 or is_census_annotate.sh writes). Needs blastn.
"""

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import is_census as census  # noqa: E402
import is_loci  # noqa: E402
from is_screen import read_fasta  # noqa: E402
from stratify_recovery import read_feature_rows  # noqa: E402

MIN_COVERAGE, MIN_IDENTITY, MIN_IR, MIN_TSD, MAX_TSD = 0.95, 95.0, 10, 4, 12
# Families whose transposition makes no target site duplication and, for most, no terminal inverted repeat (IS110 and IS1111 by a circular
# intermediate, IS200/IS605 and IS91 by single strand transfer). They cannot show signs 2 and 3, so they are accepted on sign 1 alone, held to a
# stricter match, and marked as such in the evidence (tier "match_only") so a reader can leave them out.
NO_TSD_FAMILIES = frozenset({"IS110", "IS1111", "IS200", "IS605", "IS200_IS605", "IS91"})
STRICT_COVERAGE, STRICT_IDENTITY = 0.99, 98.0
TRUTH_FIELDS = ("sequence_id", "start", "end", "element", "family", "orientation", "variant", "divergence", "complete")
EVIDENCE_FIELDS = ("sample", "sequence_id", "start", "end", "element", "family", "orientation", "identity", "coverage", "ir_bp", "tsd_bp", "tsd", "tier", "verdict", "reason")
_COMP = str.maketrans("ACGTacgt", "TGCAtgca")


def revcomp(sequence):
    return sequence.translate(_COMP)[::-1]


def inverted_repeat(sequence, minimum=MIN_IR, longest=40):
    """Length of the longest k (up to `longest`) for which the first k bases are the reverse complement of the last k, with at most k//8 mismatches; 0 if none reaches `minimum`."""
    best = 0
    for k in range(minimum, min(longest, len(sequence) // 2) + 1):
        tail = revcomp(sequence[-k:])
        mismatches = sum(1 for a, b in zip(sequence[:k].upper(), tail.upper()) if a != b)
        if mismatches <= k // 8:
            best = k
    return best


def target_site_duplication(reference, start, end, longest=MAX_TSD):
    """(length, sequence) of the longest duplication between the bases just left of `start` and just right of `end` (0-based half open); (0, '')."""
    best = (0, "")
    for k in range(1, longest + 1):
        if start - k < 0 or end + k > len(reference):
            break
        left, right = reference[start - k:start].upper(), reference[end:end + k].upper()
        if left == right and "N" not in left:
            best = (k, left)
    return best


def best_hit(locus_sequence, reference_fasta, blastn):
    """(element name, family, orientation, identity %, share of the element covered) of the best BLAST hit of the locus, or None."""
    process = subprocess.run([blastn, "-query", "-", "-subject", str(reference_fasta), "-task", "blastn", "-evalue", "1e-10", "-max_target_seqs", "5",
                              "-outfmt", "6 sseqid pident length sstart send slen bitscore"], input=">q\n%s\n" % locus_sequence,
                             capture_output=True, text=True, check=True, timeout=300)
    best = None
    for line in process.stdout.splitlines():
        f = line.split("\t")
        if len(f) < 7:
            continue
        hit = (float(f[6]), f[0], float(f[1]), int(f[2]) / int(f[5]), "+" if int(f[3]) <= int(f[4]) else "-")
        if best is None or hit[0] > best[0]:
            best = hit
    if best is None:
        return None
    _, name, identity, coverage, orientation = best
    element, family = split_name(name)
    return element, family, orientation, identity, coverage


def split_name(header):
    """ISFinder style NAME_FAMILY_GROUP -> (NAME, FAMILY); anything else is a bare name."""
    parts = header.split("_")
    if len(parts) < 3:
        return header, ""
    return "_".join(parts[:-2]), "" if parts[-2].lower() == "unknown" else parts[-2]


def family_key(family):
    """IS200/IS605, IS200_IS605 and is200 are one family here."""
    return (family or "").strip().upper().replace("/", "_")


def judge(sample, locus, reference, hit, min_coverage=MIN_COVERAGE, min_identity=MIN_IDENTITY, min_ir=MIN_IR, min_tsd=MIN_TSD):
    start, end = locus["start"], locus["end"]
    sequence = reference[start:end]
    ir = inverted_repeat(sequence, min_ir)
    tsd_len, tsd = target_site_duplication(reference, start, end)
    row = {"sample": sample, "sequence_id": locus["sequence_id"], "start": start, "end": end, "element": "", "family": "", "orientation": "",
           "identity": "", "coverage": "", "ir_bp": ir, "tsd_bp": tsd_len, "tsd": tsd, "tier": "full", "verdict": "not_curated", "reason": ""}
    if hit is None:
        row["reason"] = "no full-length match to the reference elements"
        return row
    element, family, orientation, identity, coverage = hit
    row.update(element=element, family=family, orientation=orientation, identity="%.1f" % identity, coverage="%.3f" % coverage)
    reasons = []
    if coverage < min_coverage or identity < min_identity:
        reasons.append("match to %s covers %.0f%% of it at %.1f%% identity" % (element, coverage * 100, identity))
    elif family_key(family) in NO_TSD_FAMILIES:
        row["tier"] = "match_only"                       # a family that makes neither signs 2 nor 3: judged by sign 1, held to a stricter match
        if coverage < STRICT_COVERAGE or identity < STRICT_IDENTITY:
            reasons.append("family %s makes no target site duplication; the match covers %.0f%% at %.1f%% identity, below the stricter %.0f%% and %.0f%% it needs"
                           % (family, coverage * 100, identity, STRICT_COVERAGE * 100, STRICT_IDENTITY))
        row["reason"] = "; ".join(reasons)
        row["verdict"] = "curated" if not reasons else "not_curated"
        return row
    if ir < min_ir:
        reasons.append("no terminal inverted repeat of %d bases" % min_ir)
    if tsd_len < min_tsd:
        reasons.append("no target site duplication of %d bases" % min_tsd)
    row["reason"] = "; ".join(reasons)
    row["verdict"] = "curated" if not reasons else "not_curated"
    return row


def curate(data_dir, reference_elements, out_dir, curator="not stated", blastn=None, hit_function=None):
    blastn = blastn or shutil.which("blastn")
    if hit_function is None and not blastn:
        raise SystemExit("ERROR: blastn is not installed")
    hit_function = hit_function or (lambda seq: best_hit(seq, reference_elements, blastn))
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    evidence, truth, sequences, skipped = [], [], {}, []
    for sample_dir in sorted(p for p in Path(data_dir).iterdir() if p.is_dir()):
        sample = sample_dir.name
        if not all((sample_dir / n).is_file() for n in ("reference.fna", "truth.tsv", "truth_features.tsv")):
            skipped.append({"sample": sample, "reason": "missing reference.fna, truth.tsv or truth_features.tsv"})
            continue
        reference = dict(read_fasta(sample_dir / "reference.fna"))
        plasmids = {r["sequence_id"] for r in census.read_tsv(sample_dir / "truth.tsv") if (r.get("molecule_type") or "").upper() == "PLASMID"}
        loci = is_loci.resolve([r for r in read_feature_rows(str(sample_dir / "truth_features.tsv")) if r.get("feature_type") == "insertion_sequence"])[0]
        for locus in loci:
            if locus["sequence_id"] not in plasmids:
                continue
            sequence = reference[locus["sequence_id"]]
            row = judge(sample, locus, sequence, hit_function(sequence[locus["start"]:locus["end"]]))
            evidence.append(row)
            if row["verdict"] == "curated":
                name = locus["sequence_id"]            # an accession: unique across isolates and safe in file names
                sequences[name] = sequence
                truth.append({"sequence_id": name, "start": locus["start"], "end": locus["end"], "element": row["element"], "family": row["family"],
                              "orientation": row["orientation"], "variant": "full", "divergence": round(100 - float(row["identity"]), 1), "complete": "yes"})
    with open(out_dir / "sequences.fna", "w", encoding="utf-8", newline="\n") as handle:
        for name, sequence in sequences.items():
            handle.write(">%s\n%s\n" % (name, sequence))
    census.write_tsv(out_dir / "truth.tsv", TRUTH_FIELDS, truth)
    (out_dir / "truth.meta.json").write_text(json.dumps({"kind": "curated_real", "curator": curator}) + "\n", encoding="utf-8")   # is_detection score reads it: no precision on a partly curated sequence
    census.write_tsv(out_dir / "curation.evidence.tsv", EVIDENCE_FIELDS, evidence)
    reasons = {}
    for row in evidence:
        if row["verdict"] != "curated":
            for part in row["reason"].split("; "):
                key = part.split(" covers ")[0] if " covers " in part else part
                reasons[key] = reasons.get(key, 0) + 1
    summary = {"curator": curator, "loci_examined": len(evidence), "curated": len(truth), "sequences": len(sequences), "isolates_skipped": skipped,
               "not_curated_by_reason": reasons, "curated_match_only": sum(1 for r in evidence if r["tier"] == "match_only" and r["verdict"] == "curated"),
               "criteria": {"min_coverage": MIN_COVERAGE, "min_identity": MIN_IDENTITY, "min_inverted_repeat_bp": MIN_IR, "min_target_site_duplication_bp": MIN_TSD},
               "limits": ["Candidates came from ISEScan and ISFinder BLAST: an element neither found is not here, so recall on this set is a ceiling on sensitivity.",
                          "Evidence is computed by this script, not read by a person; the curator named above should check a sample.",
                          "A locus that fails a sign is not curated; that does not make it a false call.",
                          "Loci of families that make no target site duplication (IS110, IS1111, IS200/IS605, IS91) are accepted on the full-length match alone (tier match_only in the evidence, 99% coverage and 98% identity); they carry less evidence than the rest."]}
    (out_dir / "curation.summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--reference-elements", required=True, help="FASTA of reference insertion sequences (for example ISFinder), NAME_FAMILY_GROUP headers or bare names")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--curator", default="not stated")
    args = parser.parse_args(argv)
    summary = curate(args.data_dir, args.reference_elements, args.out_dir, args.curator)
    print("Curated %d of %d plasmid loci on %d sequence(s) into %s. Not curated: %s." % (
        summary["curated"], summary["loci_examined"], summary["sequences"], args.out_dir,
        "; ".join("%d %s" % (n, k) for k, n in sorted(summary["not_curated_by_reason"].items(), key=lambda x: -x[1])) or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
