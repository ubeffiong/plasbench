#!/usr/bin/env python3
"""
reference_free_checks.py -- four more things that can be observed about a predicted plasmid with no reference (descriptive; never a score).

Called by reference_free_evidence.py, which writes what is returned here into benchmark.reference_free_evidence.tsv (and one more table). Nothing here opens a truth
file, and no scorer, ranking or recommender reads any of it (test/test_reads_only_wall.py). None of it shows that a prediction is right; whether any of it tracks
accuracy is what python/hidden_reference_validation.py is for.

  read_mapping       The isolate's own reads mapped back onto each predicted FASTA (minimap2 -ax sr). mean_depth_x, uncovered_fraction (bases with no read),
                     window_depth_cv (spread of the depth of 250 bp windows, length-weighted over records), low_depth_window_fraction (windows under a quarter of
                     their record's median: the sharp drops of a chimera) and discordant_pair_fraction (read pairs that map to one record but not as a proper
                     pair). Reads come from the first N pairs of the trimmed reads; a read that maps equally well elsewhere (MAPQ 0) adds no depth.
  kmer_support       Merqury-style, but only for the predicted sequence: how the isolate's reads (k = 21) support the prediction's own k-mers. kmer_unsupported_fraction,
                     kmer_qv (Merqury's -10 log10(1 - (found / total)^(1/k)); a lower bound when every k-mer was found), kmer_collapsed_fraction (k-mers present once
                     in the prediction whose reads show at least 1.5 times the usual multiplicity: a second copy, on the chromosome or another plasmid, that the
                     prediction does not hold) and kmer_excess_fraction (k-mers present more than once in the prediction whose reads do not show 1.5 times the
                     usual multiplicity: copies the reads do not support). Whole-genome completeness is not computed: it would not be about the prediction.
  core_genes         Universal single-copy marker genes (the phylogenetic marker HMMs of CheckM's data) found by prodigal and hmmsearch on the predicted sequence:
                     core_gene_markers (distinct markers), core_gene_hits, core_gene_records. Chromosomal genes on a predicted plasmid point at chromosome.
  consensus          benchmark.reference_free_consensus.tsv: one row per contig that at least one tool put in a plasmid bin, saying how many of the tools that
                     bin the isolate's own contigs agree, and flagging a contig only one tool placed that carries an AMR gene or an insertion sequence.

A blank value is "not measured", never zero, and the status says why. Standard library only; minimap2, prodigal and hmmsearch are used when they are on PATH.
"""
import gzip
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from itertools import accumulate
from math import log10
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

K = 21
WINDOW = 250
MIN_MAPQ = 1
LOW_WINDOW = 0.25            # a window under this share of its record's median depth is a drop
COLLAPSED = 1.5              # read multiplicity over the single-copy median that suggests another copy (halfway between one copy and two)
SUPPORTED_DUPLICATE = 1.5    # read multiplicity over the single-copy median that supports a duplicated k-mer
MIN_SINGLE_KMERS = 100
MIN_MEDIAN_MULTIPLICITY = 3
MAX_PREDICTED_BASES = 20_000_000
CORE_EVALUE = "1e-10"
DEFAULT_MAP_PAIRS = 500_000
DEFAULT_KMER_PAIRS = 200_000

READ_MAPPING = ("mean_depth_x", "uncovered_fraction", "window_depth_cv", "low_depth_window_fraction", "discordant_pair_fraction")
KMER_SUPPORT = ("kmer_unsupported_fraction", "kmer_qv", "kmer_collapsed_fraction", "kmer_excess_fraction")
CORE_GENES = ("core_gene_markers", "core_gene_hits", "core_gene_records")
CONSENSUS_FIELDS = ["sample", "contig", "length", "depth", "tools_assigning", "n_assigning", "n_eligible", "agreement_class", "amr_loci", "is_loci", "flag", "status"]

_COMPLEMENT = str.maketrans("ACGTacgtNn", "TGCAtgcaNN")
_CIGAR = re.compile(r"(\d+)([MIDNSHP=X])")


# ---- reading files --------------------------------------------------------------------------------------------------------------------------------------------

def read_fasta(path):
    """{record name (first word): upper-case sequence}; non-ACGT letters become N."""
    records, name, parts = {}, None, []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith(">"):
                if name is not None:
                    records[name] = _clean("".join(parts))
                head = line[1:].strip().split()
                name, parts = (head[0] if head else f"record{len(records) + 1}"), []
            elif name is not None:
                parts.append(line.strip())
    if name is not None:
        records[name] = _clean("".join(parts))
    return records


def _clean(sequence):
    sequence = sequence.upper()
    return sequence if not sequence.strip("ACGT") else re.sub(r"[^ACGT]", "N", sequence)


def _open_text(path):
    return gzip.open(path, "rt", encoding="utf-8", errors="replace") if str(path).endswith(".gz") else open(path, encoding="utf-8", errors="replace")


def find_reads(sample_dir, run=""):
    """(mate 1, mate 2) of the isolate's paired reads, trimmed ones first, or None when they are not on disk (not downloaded, or cleaned up)."""
    sample_dir = Path(sample_dir)
    candidates = []
    if run:
        candidates += [(sample_dir / f"{run}_1.trim.fastq.gz", sample_dir / f"{run}_2.trim.fastq.gz"), (sample_dir / f"{run}_1.fastq.gz", sample_dir / f"{run}_2.fastq.gz")]
    for pattern in ("*_1.trim.fastq.gz", "*_1.fastq.gz", "*_1.fastq"):
        for first in sorted(sample_dir.glob(pattern)):
            candidates.append((first, first.with_name(first.name.replace("_1.", "_2.", 1))))
    for first, second in candidates:
        if first.is_file() and second.is_file() and first.stat().st_size and second.stat().st_size:
            return first, second
    return None


def sample_pairs(first, second, max_pairs, out_dir):
    """Write the first max_pairs read pairs to plain FASTQ files in out_dir; (mate 1 path, mate 2 path, pairs written)."""
    out1, out2 = Path(out_dir) / "sample_1.fastq", Path(out_dir) / "sample_2.fastq"
    pairs = 0
    with _open_text(first) as a, _open_text(second) as b, open(out1, "w", encoding="utf-8") as w1, open(out2, "w", encoding="utf-8") as w2:
        while pairs < max_pairs:
            ra = [a.readline() for _ in range(4)]
            rb = [b.readline() for _ in range(4)]
            if not ra[0] or not rb[0] or not ra[1].strip() or not rb[1].strip():
                break
            w1.writelines(ra)
            w2.writelines(rb)
            pairs += 1
    return out1, out2, pairs


def read_sequences(path, max_reads=None):
    """The sequence lines of a plain FASTQ file."""
    with open(path, encoding="utf-8", errors="replace") as handle:
        for number, line in enumerate(handle):
            if number % 4 == 1:
                if max_reads is not None and number // 4 >= max_reads:
                    return
                yield line.strip().upper()


# ---- read mapping ---------------------------------------------------------------------------------------------------------------------------------------------

def sam_stats(lines, lengths):
    """Depth and pair figures from SAM lines. lengths: {record: length}. Returns {"depth": {record: [depth per base]}, "mapped", "ambiguous", "pairs", "discordant"}.

    Only primary alignments count. A read with MAPQ under MIN_MAPQ is counted as ambiguous and adds no depth. A pair is assessed when both mates map to the same record;
    it is discordant when the aligner did not flag it as a proper pair (flag 0x2)."""
    diff = {name: [0] * (length + 1) for name, length in lengths.items()}
    mapped = ambiguous = pairs = discordant = 0
    for line in lines:
        if not line or line[0] == "@":
            continue
        f = line.split("\t", 9)
        if len(f) < 9:
            continue
        flag = int(f[1])
        if flag & 0x904 or f[2] not in diff:       # unmapped, secondary, supplementary, or a record we do not know
            continue
        mapped += 1
        if flag & 1 and not flag & 8 and (f[6] == "=" or f[6] == f[2]):
            pairs += 1
            if not flag & 2:
                discordant += 1
        if int(f[4]) < MIN_MAPQ:
            ambiguous += 1
            continue
        span = sum(int(n) for n, op in _CIGAR.findall(f[5]) if op in "MDN=X")
        start = int(f[3]) - 1
        end = min(start + span, lengths[f[2]])
        if span and 0 <= start < end:
            diff[f[2]][start] += 1
            diff[f[2]][end] -= 1
    return {"depth": {name: list(accumulate(d))[:-1] for name, d in diff.items()}, "mapped": mapped, "ambiguous": ambiguous, "pairs": pairs, "discordant": discordant}


def mapping_metrics(stats):
    """{metric: (value, status)} for READ_MAPPING from sam_stats()."""
    depth = stats["depth"]
    total = sum(len(d) for d in depth.values())
    if not total:
        return {m: ("", "no_prediction") for m in READ_MAPPING}
    if not stats["mapped"]:
        return {m: ("", "no_reads_mapped") for m in READ_MAPPING}
    zero = sum(d.count(0) for d in depth.values())
    cvs, low, windows = [], 0, 0
    for d in depth.values():
        count = len(d) // WINDOW
        if count < 2:
            continue
        means = []
        for i in range(count):
            end = len(d) if i == count - 1 else (i + 1) * WINDOW
            means.append(sum(d[i * WINDOW:end]) / (end - i * WINDOW))
        mean = sum(means) / count
        if mean > 0:
            cvs.append((statistics.pstdev(means) / mean, len(d)))
        median = statistics.median(means)
        if median >= 2:
            windows += count
            low += sum(1 for m in means if m < LOW_WINDOW * median)
    out = {"mean_depth_x": (sum(sum(d) for d in depth.values()) / total, "ok"), "uncovered_fraction": (zero / total, "ok")}
    out["window_depth_cv"] = (sum(c * w for c, w in cvs) / sum(w for _, w in cvs), "ok") if cvs else ("", "too_short_or_uncovered")
    out["low_depth_window_fraction"] = (low / windows, "ok") if windows else ("", "depth_too_low")
    out["discordant_pair_fraction"] = (stats["discordant"] / stats["pairs"], "ok") if stats["pairs"] else ("", "no_pairs_within_prediction")
    return out


def run_minimap2(fasta, mate1, mate2, threads):
    """The SAM lines of the reads mapped onto the FASTA. Raises OSError when minimap2 is missing and RuntimeError when it fails. Replaced by the tests."""
    process = subprocess.Popen(["minimap2", "-ax", "sr", "--secondary=no", "-t", str(max(1, int(threads))), str(fasta), str(mate1), str(mate2)],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
    for line in process.stdout:
        yield line
    if process.wait():
        raise RuntimeError(f"minimap2 exited {process.returncode}")


# ---- k-mer support --------------------------------------------------------------------------------------------------------------------------------------------

def canonical_kmers(sequence, k=K):
    """The canonical k-mers (the smaller of a k-mer and its reverse complement) of a sequence; those with an N are left out."""
    length = len(sequence)
    if length < k:
        return
    rc = sequence.translate(_COMPLEMENT)[::-1]
    for i in range(length - k + 1):
        a = sequence[i:i + k]
        b = rc[length - i - k:length - i]
        key = a if a < b else b
        if "N" not in key:
            yield key


def prediction_kmers(records, k=K):
    """{canonical k-mer: how many times the prediction holds it}."""
    counts = {}
    for sequence in records.values():
        for key in canonical_kmers(sequence, k):
            counts[key] = counts.get(key, 0) + 1
    return counts


def count_reads(reads, universe, k=K):
    """{k-mer of `universe`: reads holding it}. Only k-mers of the universe are kept, so memory follows the predictions, not the reads."""
    counts = dict.fromkeys(universe, 0)
    for read in reads:
        for key in canonical_kmers(read, k):
            value = counts.get(key)
            if value is not None:
                counts[key] = value + 1
    return counts


def kmer_metrics(predicted, read_counts, k=K):
    """{metric: (value, status)} for KMER_SUPPORT. predicted: {k-mer: count in the prediction}; read_counts: {k-mer: count in the reads}."""
    total = len(predicted)
    if not total:
        return {m: ("", "no_kmers") for m in KMER_SUPPORT}
    found = sum(1 for key in predicted if read_counts.get(key, 0) > 0)
    out = {"kmer_unsupported_fraction": (1 - found / total, "ok")}
    if not found:
        out["kmer_qv"] = ("", "no_supported_kmers")
    else:
        capped = found == total
        value = (total - 1) / total if capped else found / total
        out["kmer_qv"] = (-10 * log10(1 - value ** (1 / k)), "lower_bound" if capped else "ok")
    single = [read_counts.get(key, 0) for key, n in predicted.items() if n == 1 and read_counts.get(key, 0) > 0]
    if len(single) < MIN_SINGLE_KMERS:
        out.update({m: ("", "too_few_kmers") for m in ("kmer_collapsed_fraction", "kmer_excess_fraction")})
        return out
    usual = statistics.median(single)
    if usual < MIN_MEDIAN_MULTIPLICITY:
        out.update({m: ("", "depth_too_low") for m in ("kmer_collapsed_fraction", "kmer_excess_fraction")})
        return out
    singles = [key for key, n in predicted.items() if n == 1]
    out["kmer_collapsed_fraction"] = (sum(1 for key in singles if read_counts.get(key, 0) >= COLLAPSED * usual) / len(singles), "ok")
    repeated = [key for key, n in predicted.items() if n >= 2]
    out["kmer_excess_fraction"] = (sum(1 for key in repeated if read_counts.get(key, 0) < SUPPORTED_DUPLICATE * usual) / len(repeated), "ok") if repeated \
        else ("", "no_repeated_kmers")
    return out


# ---- core genes -----------------------------------------------------------------------------------------------------------------------------------------------

def default_core_hmm():
    """The phylogenetic marker HMMs of CheckM's data: REFERENCE_FREE_CORE_HMM, else <PLASBENCH_DB_DIR>/checkm/hmms/phylo.hmm; None when absent."""
    given = os.environ.get("REFERENCE_FREE_CORE_HMM", "").strip()
    path = Path(given) if given else Path(os.environ.get("PLASBENCH_DB_DIR", str(Path.home() / ".plasbench" / "databases"))) / "checkm" / "hmms" / "phylo.hmm"
    return path if path.is_file() else None


def parse_tblout(text, evalue=float(CORE_EVALUE)):
    """[(protein, marker)] of the hmmsearch --tblout lines whose full-sequence E-value is at most `evalue`."""
    hits = []
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split()
        try:
            if len(parts) >= 5 and float(parts[4]) <= evalue:
                hits.append((parts[0], parts[2]))
        except ValueError:
            continue
    return hits


def core_gene_metrics(hits):
    """{metric: (value, status)} for CORE_GENES from [(protein, marker)]. A prodigal protein is named <record>_<n>."""
    return {"core_gene_markers": (len({m for _, m in hits}), "ok"), "core_gene_hits": (len({p for p, _ in hits}), "ok"),
            "core_gene_records": (len({p.rsplit("_", 1)[0] for p, _ in hits}), "ok")}


def run_core_genes(fasta, hmm, workdir, threads):
    """[(protein, marker)] from prodigal and hmmsearch. Raises OSError when a program is missing and RuntimeError when one fails. Replaced by the tests."""
    proteins, tbl = Path(workdir) / "proteins.faa", Path(workdir) / "markers.tbl"
    for command in (["prodigal", "-q", "-p", "meta", "-i", str(fasta), "-a", str(proteins), "-o", os.devnull],
                    ["hmmsearch", "--noali", "--cpu", str(max(1, int(threads))), "-E", CORE_EVALUE, "--tblout", str(tbl), str(hmm), str(proteins)]):
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(f"{command[0]} exited {done.returncode}: {(done.stderr or done.stdout)[-200:]}")
    return parse_tblout(tbl.read_text(encoding="utf-8")) if tbl.is_file() else []


# ---- per isolate ----------------------------------------------------------------------------------------------------------------------------------------------

def _blank(metrics, status):
    return {m: ("", status) for m in metrics}


def observe(fastas, sample_dir, run, track, threads=4, map_pairs=None, kmer_pairs=None, hmm=None, info=None):
    """Observations for every tool of one isolate. fastas: {tool: predicted FASTA path or None}.

    Returns {tool: [(category, metric, value, evidence_source, status)]}. Anything that cannot be measured is blank with the reason.
    info: an optional dict that receives {"pairs": read pairs written, "map_pairs": cap, "kmer_pairs": cap}, so a caller can say whether a cap was reached."""
    map_pairs = int(map_pairs if map_pairs is not None else os.environ.get("REFERENCE_FREE_MAP_MAX_PAIRS", DEFAULT_MAP_PAIRS))
    kmer_pairs = int(kmer_pairs if kmer_pairs is not None else os.environ.get("REFERENCE_FREE_KMER_MAX_PAIRS", DEFAULT_KMER_PAIRS))
    hmm = hmm if hmm is not None else default_core_hmm()
    out = {tool: [] for tool in fastas}
    records = {}
    for tool, path in fastas.items():
        if path and Path(path).is_file() and Path(path).stat().st_size:
            records[tool] = read_fasta(path)
        else:
            for category, metrics in (("read_mapping", READ_MAPPING), ("kmer_support", KMER_SUPPORT), ("core_genes", CORE_GENES)):
                out[tool] += [(category, m, "", "", "no_prediction") for m in metrics]
    if not records:
        return out
    with tempfile.TemporaryDirectory(prefix="rfc_") as work:
        mate1 = mate2 = None
        reads = find_reads(sample_dir, run) if track == "short_read" else None
        status = "not_applicable_long_reads" if track != "short_read" else "no_reads"
        if reads:
            mate1, mate2, pairs = sample_pairs(reads[0], reads[1], max(map_pairs, kmer_pairs), work)
            if info is not None:
                info.update(pairs=pairs, map_pairs=max(map_pairs, kmer_pairs), kmer_pairs=kmer_pairs)
            status = "no_reads" if not pairs else ""
        for tool, recs in records.items():
            lengths = {n: len(s) for n, s in recs.items()}
            if status:
                out[tool] += [("read_mapping", m, "", "reads", status) for m in READ_MAPPING]
                continue
            try:
                stats = sam_stats(run_minimap2(fastas[tool], mate1, mate2, threads), lengths)
                metrics = mapping_metrics(stats)
            except OSError:
                metrics = _blank(READ_MAPPING, "minimap2_not_installed")
            except RuntimeError:
                metrics = _blank(READ_MAPPING, "mapping_failed")
            out[tool] += [("read_mapping", m, v, "reads mapped with minimap2", s) for m, (v, s) in metrics.items()]
        _kmers(out, records, mate1, kmer_pairs, status)
        for tool in records:
            out[tool] += _core(fastas[tool], hmm, work, threads)
    return out


def _kmers(out, records, mate1, kmer_pairs, status):
    sources = {}
    for tool, recs in records.items():
        if sum(len(s) for s in recs.values()) > MAX_PREDICTED_BASES:
            out[tool] += [("kmer_support", m, "", "reads", "prediction_too_large") for m in KMER_SUPPORT]
        elif status:
            out[tool] += [("kmer_support", m, "", "reads", status) for m in KMER_SUPPORT]
        else:
            sources[tool] = prediction_kmers(recs)
    if not sources:
        return
    universe = {}
    for kmers in sources.values():
        universe.update(dict.fromkeys(kmers, 0))
    counts = count_reads(read_sequences(mate1, kmer_pairs), universe)
    for tool, predicted in sources.items():
        out[tool] += [("kmer_support", m, v, "reads (k=21) against the predicted sequence", s) for m, (v, s) in kmer_metrics(predicted, counts).items()]


def _core(fasta, hmm, work, threads):
    source = "prodigal + hmmsearch (CheckM phylogenetic markers)"
    if hmm is None:
        return [("core_genes", m, "", source, "marker_hmm_not_found") for m in CORE_GENES]
    folder = tempfile.mkdtemp(dir=work)
    try:
        metrics = core_gene_metrics(run_core_genes(fasta, hmm, folder, threads))
    except OSError:
        metrics = _blank(CORE_GENES, "prodigal_or_hmmsearch_not_installed")
    except RuntimeError:
        metrics = _blank(CORE_GENES, "core_gene_search_failed")
    shutil.rmtree(folder, ignore_errors=True)
    return [("core_genes", m, v, source, s) for m, (v, s) in metrics.items()]


# ---- consensus between tools ----------------------------------------------------------------------------------------------------------------------------------

def agreement_class(assigning, eligible):
    """all | majority | minority | single_tool, or not_assessed when fewer than two tools bin the isolate's own contigs."""
    if eligible < 2:
        return "not_assessed"
    if assigning == eligible:
        return "all"
    if assigning == 1:
        return "single_tool"
    return "majority" if assigning * 2 > eligible else "minority"


def consensus_rows(sample, bins_by_tool, contigs, loci=None):
    """One row per contig that at least one tool put in a bin. bins_by_tool: {tool: {bin: [contig ids]}} for the tools that bin the isolate's own contigs.

    loci: {contig: {"amr_loci": n, "is_loci": n}} for the contigs that were annotated, or None when no annotation ran (the two columns stay blank). A contig that
    only one tool placed, and that carries an AMR gene or an insertion sequence, is flagged `uncertain`: short reads cannot say which molecule owns it."""
    assigned = {}
    for tool, bins in bins_by_tool.items():
        for members in bins.values():
            for contig in members:
                assigned.setdefault(contig, set()).add(tool)
    eligible = len(bins_by_tool)
    rows = []
    for contig in sorted(assigned):
        tools = sorted(assigned[contig])
        klass = agreement_class(len(tools), eligible)
        found = (loci or {}).get(contig)
        amr, isn = (found.get("amr_loci", ""), found.get("is_loci", "")) if found is not None else ("", "")
        flag = "uncertain" if klass == "single_tool" and any(isinstance(v, int) and v > 0 for v in (amr, isn)) else ""
        info = contigs.get(contig, {})
        rows.append({"sample": sample, "contig": contig, "length": info.get("length", ""),
                     "depth": "" if info.get("depth") is None else f"{info['depth']:.4f}", "tools_assigning": ";".join(tools), "n_assigning": len(tools),
                     "n_eligible": eligible, "agreement_class": klass, "amr_loci": amr, "is_loci": isn, "flag": flag,
                     "status": "ok" if klass != "not_assessed" else "insufficient_tools"})
    return rows
