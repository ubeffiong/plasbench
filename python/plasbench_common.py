"""Small helpers shared by the python/ scripts.

Most helpers here started as byte-identical duplicates (verified by AST comparison),
so moving a script onto them cannot change its behaviour. The readers in the
"validated readers" section are the exceptions: they carry the scorer's own input
validation, so a script moved onto one now rejects a table the scorer would reject,
instead of silently reading it a different way. Each such move is noted at the call
site. Scripts are run as `python python/<script>.py`, which puts this directory on
sys.path, so a plain `from plasbench_common import ...` works. Standard library only.
"""

import csv
import datetime as dt
import gzip
import hashlib
import math
import os
import shutil
import sys


def subprocess_timeout(default=21600):
    """Seconds a helper subprocess (minimap2, mash, seqtk, a git call ...) may run before it is stopped, so a hung helper cannot hang a stage forever (AU-044).

    The default is generous (6 hours). PLASBENCH_SUBPROCESS_TIMEOUT_SECONDS overrides it; 0 or "off" removes the limit. subprocess raises TimeoutExpired, which names the command."""
    value = os.environ.get("PLASBENCH_SUBPROCESS_TIMEOUT_SECONDS", "").strip().lower()
    if not value:
        return default
    if value in ("0", "off", "none"):
        return None
    try:
        seconds = float(value)
    except ValueError:
        return default
    return seconds if seconds > 0 else None


class watchdog:
    """Context manager: kill a Popen process if the with-block runs longer than `seconds` (default subprocess_timeout()), AU-044.

    Popen pipelines (seqtk | gzip, minimap2 | samtools, a streamed decompressor) cannot use subprocess.run(timeout=); this bounds the
    wait on the producer. `.fired` is True when the process was killed, so the caller can report a timeout instead of a vague failure."""

    def __init__(self, proc, seconds=-1):
        import threading
        self.proc = proc
        self.seconds = subprocess_timeout() if seconds == -1 else seconds
        self.fired = False
        self._timer = None
        self._threading = threading

    def _kill(self):
        self.fired = True
        try:
            self.proc.kill()
        except OSError:
            pass

    def __enter__(self):
        if self.seconds:
            self._timer = self._threading.Timer(self.seconds, self._kill)
            self._timer.daemon = True
            self._timer.start()
        return self

    def __exit__(self, *exc):
        if self._timer:
            self._timer.cancel()
        return False


def reference_expected(row):
    """True when this sample-sheet row is meant to be scored: it names an assembly accession, or its truth is built from its own long and short reads."""
    accession = (row.get("assembly_accession") or "").strip()
    return accession not in ("", "NA") or (row.get("truth_source") or "").strip() == "self_assembled_hybrid"


def reference_free_samples(sheet_rows, scored=()):
    """sample_ids that are reads-only: no reference is expected and no score row exists (a reference placed by hand makes a row scorable).
    They are reconstructed, and must not enter any accuracy, reliability or cost statistic of the scored cohort."""
    found = set()
    for row in sheet_rows:
        sample = (row.get("sample_id") or "").strip()
        if sample and not sample.startswith("#") and sample not in scored and not reference_expected(row):
            found.add(sample)
    return found


# The tool_status.tsv states that mean the tool has a result for the isolate: it ran now, or a finished result was reused.
TOOL_DONE_STATES = ("completed", "reused")


def simulated_to_exclude(sheet_rows):
    """The isolates with simulated reads (truth_source=simulated) to leave out of a table that describes real isolates. Empty when every isolate of the sheet is
    simulated: such a cohort is described as it is, and labelled simulated by whoever shows it."""
    simulated, real = set(), 0
    for row in sheet_rows:
        sample = (row.get("sample_id") or "").strip()
        if not sample or sample.startswith("#"):
            continue
        if (row.get("truth_source") or "").strip() == "simulated":
            simulated.add(sample)
        else:
            real += 1
    return simulated if real else set()


def number(value):
    """float(value), or None when it is missing or not numeric."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None



# --- small helpers that were copied between modules ---------------------------------------------------

def read_json(path, default=None, dict_only=False):
    """The JSON value in a file, or `default` when the file is missing or not JSON; dict_only returns {} for a value that is not an object."""
    import json
    try:
        with open(path, encoding="utf-8") as handle:
            value = json.load(handle)
    except (OSError, ValueError):
        return {} if dict_only else default
    if dict_only and not isinstance(value, dict):
        return {}
    return value


def int_or_zero(value):
    """int(float(value)), or 0 when it is missing or not numeric."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def required_number(value, label):
    """float(value); a value that is not numeric ends the program with a message naming `label`."""
    try:
        return float(value)
    except (TypeError, ValueError):
        raise SystemExit(f"ERROR: invalid numeric {label}: {value!r}")


def event_time(row):
    """The `epoch` of an event row as a float, or None."""
    return number(row.get("epoch"))


def sha256_file(path, block=1 << 20):
    """The SHA-256 of a file's bytes, as hex."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(block), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_asset(name):
    """A fragment of the report viewer from assets/report/."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "report", name), encoding="utf-8", newline="") as handle:
        return handle.read()


def find_sample_file(name, sample, *roots):
    """<root>/<sample>/<name> for the first root that has it, or None."""
    for root in roots:
        if root:
            path = os.path.join(root, sample, name)
            if os.path.isfile(path):
                return path
    return None


def write_table(path, fields, rows, fmt=None):
    """Write rows (dicts) as a TSV with the given columns and LF line ends; `fmt` formats each cell."""
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fields), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        if fmt is None:
            writer.writerows(rows)
        else:
            for row in rows:
                writer.writerow({k: fmt(row.get(k)) for k in fields})


def read_truth_lengths(path):
    """{sequence_id: {"molecule_type": UPPER, "length": int}} from a truth.tsv."""
    records = {}
    with open(path, encoding="utf-8") as handle:
        header = handle.readline().rstrip("\n").split("\t")
        index = {name: header.index(name) for name in ("sequence_id", "molecule_type", "length")}
        for line in handle:
            fields = line.rstrip("\n").split("\t")
            records[fields[index["sequence_id"]]] = {"molecule_type": fields[index["molecule_type"]].upper(), "length": int(fields[index["length"]])}
    return records


def union_find_root(parent, item):
    """The root of `item` in a union-find forest held as a dict or list `parent`, compressing the path as it goes."""
    while parent[item] != item:
        parent[item] = parent[parent[item]]
        item = parent[item]
    return item

def finite_number(value):
    """float(value), or None when it is missing, not numeric, NaN or infinite."""
    result = number(value)
    return result if result is not None and math.isfinite(result) else None


def non_nan_number(value):
    """float(value), or None when it is missing, not numeric or NaN (an infinity is kept)."""
    result = number(value)
    return result if result is not None and result == result else None


# The version of the scoring rules, separate from the software version. Raise the major number when a change can alter a registered score or rank;
# raise the minor number when columns are added. docs/SCORING_CHANGES.md records each step.
SCORING_VERSION = "3.0"


def sha256(path):
    """Hex SHA-256 of a file, read in 1 MiB blocks."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def link_or_copy(source, destination):
    """Symlink destination -> source (pathlib.Path args); copy when links are not allowed."""
    try:
        destination.symlink_to(source.resolve())
    except OSError:
        shutil.copy2(source, destination)


def read_tsv(path):
    """Rows of a TSV as dicts; [] when path is empty or not a file."""
    if not path or not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


RAISE = object()   # read_tsv_rows(missing=RAISE): a missing file is an error, not an empty table


def tsv_data_lines(handle, comments=True):
    """The lines of an open TSV without blank lines and, when comments, without lines whose first non-blank character is '#'."""
    if comments:
        return (line for line in handle if line.strip() and not line.lstrip().startswith("#"))
    return (line for line in handle if line.strip())


def open_tsv_text(path, encoding="utf-8-sig", errors="strict"):
    """An open text handle on a TSV, or on a .gz one (the cohort tables may be gzipped)."""
    if str(path).endswith(".gz"):
        import gzip
        return gzip.open(path, "rt", encoding=encoding, errors=errors, newline="")
    return open(path, newline="", encoding=encoding, errors=errors)


def read_tsv_table(path, comments=True, missing=RAISE, empty_is_missing=False, encoding="utf-8-sig", quoting=csv.QUOTE_MINIMAL, errors="strict"):
    """(rows, header) of a TSV: the rows as read_tsv_rows gives them and the column names in file order ([] for an empty file).

    The same options as read_tsv_rows. A missing file gives `missing` for the rows and [] for the header, so `rows, header = read_tsv_table(p, missing=list)` works for both.
    """
    if missing is not RAISE and (not path or not os.path.isfile(path) or (empty_is_missing and os.path.getsize(path) == 0)):
        return (missing() if callable(missing) else missing), []
    with open_tsv_text(path, encoding, errors) as handle:
        reader = csv.DictReader(tsv_data_lines(handle, comments), delimiter="\t", quoting=quoting)
        return list(reader), list(reader.fieldnames or [])


def parse_tsv_text(text, comments=True, quoting=csv.QUOTE_MINIMAL):
    """(rows, header) of TSV text held in memory (a sheet not yet written to disk), with the same comment and blank-line rule as read_tsv_rows."""
    import io
    reader = csv.DictReader(tsv_data_lines(io.StringIO(text), comments), delimiter="\t", quoting=quoting)
    return list(reader), list(reader.fieldnames or [])


def read_tsv_rows(path, comments=True, missing=RAISE, empty_is_missing=False, encoding="utf-8-sig", quoting=csv.QUOTE_MINIMAL, errors="strict"):
    """Rows of a TSV as dicts. The one reader of comment-bearing config and sheet tables.

    comments          skip blank lines and '#' comment lines (the rule every config table and cohort sheet follows).
    missing           what to return when the path is empty or not a file: RAISE (default) lets open() raise; a callable (list) is called, anything else is returned as is.
    empty_is_missing  a zero-byte file counts as missing too.
    encoding          utf-8-sig, so a byte-order mark never becomes part of the first column name.
    quoting           csv.QUOTE_NONE for the tables whose cells hold quote characters that are not quoting.
    errors            "replace" for a sheet that may hold bytes that are not UTF-8; a path ending in .gz is read through gzip.
    """
    if missing is not RAISE and (not path or not os.path.isfile(path) or (empty_is_missing and os.path.getsize(path) == 0)):
        return missing() if callable(missing) else missing
    with open_tsv_text(path, encoding, errors) as handle:
        return list(csv.DictReader(tsv_data_lines(handle, comments), delimiter="\t", quoting=quoting))


def tsv_reader(**options):
    """A one-argument reader bound to read_tsv_rows options: read_tsv = tsv_reader(missing=None)."""
    def reader(path):
        return read_tsv_rows(path, **options)
    return reader


# --- organism names ----------------------------------------------------------

def species_name(organism, single_word=True, empty="", unrecorded=False, brackets=True):
    """'[Clostridium] difficile 630' -> 'Clostridium difficile': the first two words with square brackets removed.

    The one species normalisation of the repository (headline design, panel cards, study groups, decision figures, cohort builders).
    single_word=False gives `empty` for a one-word name (a genus alone is not a species); a blank name gives `empty`, and so does 'not_recorded...' when unrecorded=True.
    brackets=False keeps '[Genus]' as written: the cohort builders (import, resolve, balanced_order) use it so a panel rebuilt from a locked sheet selects the same rows as before.
    """
    text = organism or ""
    words = (text.replace("[", "").replace("]", "") if brackets else text).split()
    if not words or (unrecorded and words[0] == "not_recorded") or (not single_word and len(words) < 2):
        return empty
    return " ".join(words[:2])


# --- size bands --------------------------------------------------------------
# The registered plasmid size bands (upper bounds in bp; the rest is the last band). The stratified recovery table and the complementarity table use these;
# the decision figures split the middle band at 20 kb (FINE_SIZE_BAND_EDGES) so "small" can mean under 20 kb without changing the registered table.
SIZE_BAND_EDGES = ((10_000, "<10kb"), (50_000, "10-50kb"))
SIZE_BAND_LAST = ">50kb"
FINE_SIZE_BAND_EDGES = ((10_000, "<10kb"), (20_000, "10-20kb"), (50_000, "20-50kb"))


def size_band(length, edges=SIZE_BAND_EDGES, last=SIZE_BAND_LAST):
    """The band name of a length in bp: the first band whose upper bound it is below."""
    for upper, name in edges:
        if length < upper:
            return name
    return last


# --- small numeric and table helpers -----------------------------------------

def fmt_cell(value):
    """A table cell: blank for None, six decimals for a float, str() otherwise."""
    return "" if value is None else (f"{value:.6f}" if isinstance(value, float) else str(value))


def append_tsv_rows(path, fields, rows, fmt=fmt_cell):
    """Append dict rows to a TSV (LF line ends), writing the header first when the file is new or empty."""
    new = not os.path.exists(path) or os.path.getsize(path) == 0
    with open(path, "a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        if new:
            writer.writeheader()
        for row in rows:
            writer.writerow({k: fmt(row.get(k)) for k in fields})


def linear_quantile(values, fraction):
    """Linear-interpolated quantile of a non-empty list."""
    ordered = sorted(values)
    position = fraction * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


WILSON_Z = 1.959963984540054


def wilson_interval(successes, n, z=WILSON_Z):
    """The Wilson score interval [low, high] of a proportion, or None for n = 0."""
    if not n:
        return None
    p = successes / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0.0, centre - half), min(1.0, centre + half)]


# --- intervals ---------------------------------------------------------------
# One definition of "bases covered", used by every scorer. Intervals are
# half-open [start, end); intervals that overlap OR touch (start <= previous end)
# are merged. A boundary-semantics difference between scorers would silently
# change TP/FP, so test/test_plasbench_common.py pins these against the originals.

def merge_intervals(intervals):
    """Sorted, merged list of [start, end] (new lists; the input is not modified)."""
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def interval_overlap_bp(left, right):
    """Bases shared by two already-merged (sorted, disjoint) interval lists."""
    i = j = total = 0
    while i < len(left) and j < len(right):
        total += max(0, min(left[i][1], right[j][1]) - max(left[i][0], right[j][0]))
        if left[i][1] <= right[j][1]:
            i += 1
        else:
            j += 1
    return total


# --- single-linkage clustering ----------------------------------------------

class UnionFind:
    """Union-find whose root is always the smallest member, so a cluster id is
    deterministic and stable (no counter or ordering concern). Unknown items are
    added on first use."""

    def __init__(self, items=()):
        self.parent = {item: item for item in items}

    def find(self, item):
        parent = self.parent
        parent.setdefault(item, item)
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def union(self, a, b):
        root_a, root_b = self.find(a), self.find(b)
        if root_a != root_b:
            self.parent[max(root_a, root_b)] = min(root_a, root_b)


# --- CPRR threshold robustness -------------------------------------------------
# One shared grid, so score_bins.py (which counts correct plasmids at each value)
# and aggregate_results.py (which reads those counts back) cannot drift apart.
# At each value t the coverage and bin-share criteria both require >= t; the
# identification, not-split and identity criteria stay at their configured values.
CPRR_SWEEP_THRESHOLDS = tuple(round(0.80 + 0.01 * i, 2) for i in range(20))   # 0.80 .. 0.99


def cprr_sweep_auc(rates, thresholds=CPRR_SWEEP_THRESHOLDS):
    """Normalised area under CPRR(t) over the sweep (trapezoid rule), in [0, 1].

    None when any rate is undefined, so a partial curve is never summarised.
    """
    if len(rates) != len(thresholds) or len(rates) < 2 or any(r is None for r in rates):
        return None
    area = sum((rates[i] + rates[i + 1]) / 2 * (thresholds[i + 1] - thresholds[i])
               for i in range(len(rates) - 1))
    return area / (thresholds[-1] - thresholds[0])


# --- Mash ----------------------------------------------------------------------
# The sketch size is a scientific parameter: a query sketched at a different size
# than the reference silently lowers sensitivity, so every Mash user shares this.
MASH_SKETCH_SIZE = 10000


def mash_dist_limit(threshold):
    """Value for `mash dist -d` that never drops a pair a caller keeps at `<= threshold`.

    mash filters on the full-precision distance but prints a rounded one, and callers
    compare the printed value to the threshold; the small margin keeps pairs that
    round down onto the threshold. Callers must still apply their own exact filter.
    """
    return threshold * 1.001 + 1e-9


# --- display names ---------------------------------------------------------------
TOOL_DISPLAY_NAMES = {
    "mob_recon": "MOB-recon", "plasmidspades": "plasmidSPAdes",
    "gplas2_mob": "gplas2-MOB", "gplas2_external": "gplas2 external",
    "mob_like": "MOB-like", "platon_like": "Platon-like",
    "spades_like": "SPAdes-like", "gplas_like": "gplas-like",
    "weak_like": "Weak-like", "genomad": "geNomad", "plasme": "PLASMe",
    "plasgraph2": "plASgraph2", "rfplasmid": "RFPlasmid", "plascope": "PlaScope",
    "plasmidhunter": "PlasmidHunter", "plasmer": "Plasmer", "plasmidec": "PlasmidEC",
}


def with_user_tools(path, rows):
    """Add user-declared tools (python/user_tools.py) to rows read from one of PlasBench's own registry files
    (config/tool_capabilities.tsv, tool_installers.tsv, tool_database_releases.tsv). Any other file, or a
    PlasBench without user tools, is returned unchanged."""
    try:
        import user_tools
    except ImportError:
        return rows
    return user_tools.merge_rows(path, rows)


def display_tool_name(tool):
    """Reader-facing label for a stable adapter ID; the ID itself never changes. A user tool's manifest
    display_name is honoured."""
    if tool in TOOL_DISPLAY_NAMES:
        return TOOL_DISPLAY_NAMES[tool]
    try:
        import user_tools
        declared = user_tools.display_name(tool)
    except ImportError:
        declared = None
    return declared or str(tool).replace("_", " ").replace("-", " ").capitalize()


# --- FASTA / truth ---------------------------------------------------------------

def fasta_lengths(path):
    """Record id (first header token) -> sequence length, lenient.

    A repeated id keeps the last length and a bare '>' gets id ''. The strict
    scorer (score_plasmids.read_fasta_lengths) rejects both on purpose and stays
    separate; make_truth / build_hybrid_truth / init_local_sample / baseline_predictors
    return other shapes (ordered lists, descriptions, gzip, sequences) and are
    deliberately not folded in here.
    """
    lengths, seq_id, total = {}, None, 0
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith(">"):
                if seq_id is not None:
                    lengths[seq_id] = total
                parts = line[1:].strip().split(None, 1)
                seq_id = parts[0] if parts else ""
                total = 0
            else:
                total += len(line.strip())
    if seq_id is not None:
        lengths[seq_id] = total
    return lengths


def read_plasmid_lengths(path):
    """sequence_id -> length for the PLASMID rows of a truth.tsv."""
    plasmids = {}
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            if row["molecule_type"].upper() == "PLASMID":
                plasmids[row["sequence_id"]] = int(row["length"])
    return plasmids


# --- validated readers and shared parsing ----------------------------------------

def open_maybe_gz(path, mode="rt"):
    """open(), or gzip.open() for a path ending in .gz."""
    return gzip.open(path, mode) if str(path).endswith(".gz") else open(path, mode)


def iter_fasta(path, wanted=None):
    """Yield (name, header, sequence) per FASTA record, streaming; gzip-aware.

    header is the text after '>' with surrounding whitespace removed; name is its
    first token ("" for an empty header). Blank lines and any sequence before the
    first header are ignored, as every earlier per-script reader did.

    wanted: an optional set of names. Other records are skipped as they stream past,
    without their sequence lines ever being joined, so a caller that needs a few
    records out of a genome never holds the rest in memory.
    """
    name = header = None
    keep = False
    chunks = []
    with open_maybe_gz(path, "rt") as handle:
        for raw in handle:
            line = raw.strip()
            if not line:
                continue
            if line.startswith(">"):
                if keep:
                    yield name, header, "".join(chunks)
                header = line[1:].strip()
                tokens = header.split()
                name, chunks = (tokens[0] if tokens else ""), []
                keep = wanted is None or name in wanted
            elif keep:
                chunks.append(line)
    if keep:
        yield name, header, "".join(chunks)


def read_fasta_records(path, duplicates="error", empty_header="error"):
    """The one validated FASTA length reader: ordered list of (record id, length); gzip-aware.

    Policy, applied the same way for every caller (audit AU-021):
      duplicates   "error" (default) raises ValueError on a repeated id; "last" keeps the
                   later length at the first position. A repeated id is never resolved
                   silently by default, because the same file would then score differently
                   by script.
      empty_header "error" (default) raises ValueError on a bare '>'; "skip" drops that
                   record and its sequence.
    Sequence lines before the first header are an error. Blank lines are ignored.
    """
    if duplicates not in ("error", "last") or empty_header not in ("error", "skip"):
        raise ValueError("duplicates must be 'error' or 'last'; empty_header 'error' or 'skip'")
    order, lengths = [], {}
    name, total, skipping = None, 0, False

    def close():
        if name is None or skipping:
            return
        if name in lengths and duplicates == "error":
            raise ValueError(f"duplicate FASTA record id: {name}")
        if name not in lengths:
            order.append(name)
        lengths[name] = total

    with open_maybe_gz(path, "rt") as handle:
        for raw in handle:
            line = raw.strip()
            if not line:
                continue
            if line.startswith(">"):
                close()
                fields = line[1:].split()
                total = 0
                if fields:
                    name, skipping = fields[0], False
                elif empty_header == "skip":
                    name, skipping = "", True
                else:
                    raise ValueError("FASTA header without a record id")
            elif name is None:
                raise ValueError("FASTA sequence encountered before a header")
            else:
                total += len(line)
    close()
    return [(key, lengths[key]) for key in order]


def read_fasta_length_map(path, duplicates="error", empty_header="error"):
    """read_fasta_records as a dict, id -> length."""
    return dict(read_fasta_records(path, duplicates, empty_header))


PAF_FIELDS = ("qname", "qlen", "qstart", "qend", "strand", "tname", "tlen", "tstart", "tend",
              "matches", "block_length", "mapq")


def paf_identity(matches, block_length):
    """Residue identity of one PAF row. A zero-length block has no identity: 0.0 everywhere
    (it fails every identity floor), never 1.0 and never an exception."""
    return matches / block_length if block_length else 0.0


def query_coverage_filter(rows, min_query_coverage):
    """The PAF rows whose record has at least min_query_coverage of itself aligned to that row's target.

    Coverage is the union of the query intervals of all the given rows for one (query, target) pair, so a record that one molecule
    holds in two pieces (a circular plasmid the assembly starts elsewhere than the reference) is judged as a whole. Pass only rows
    that already meet the other filters: a rejected alignment must not help another one over the threshold. Order is kept."""
    if min_query_coverage <= 0:
        return list(rows)
    rows = list(rows)
    spans, lengths = {}, {}
    for row in rows:
        key = (row["qname"], row["tname"])
        spans.setdefault(key, []).append(tuple(sorted((row["qstart"], row["qend"]))))
        lengths[key] = row["qlen"]
    kept = set()
    for key, intervals in spans.items():
        length = lengths[key]
        aligned = sum(end - start for start, end in merge_intervals(intervals))
        if length and min(aligned, length) / length >= min_query_coverage:
            kept.add(key)
    return [row for row in rows if (row["qname"], row["tname"]) in kept]


def iter_paf(path, strict=False, stats=None, label="PAF"):
    """Yield one dict per PAF row (the 12 mandatory columns as PAF_FIELDS, integers parsed,
    plus "tags": the optional columns, and "line": the 1-based line number).

    strict=True raises ValueError on a row with fewer than 12 columns or a non-integer
    numeric column (the point-estimate scorer's rule). strict=False drops such a row,
    counts it in stats["dropped"] (when a dict is given) and writes ONE warning with the
    total to stderr when the file ends, so a damaged PAF is visible instead of silently
    scoring as if the rows never existed.
    """
    dropped = 0
    first_bad = None
    with open(path, encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            fields = line.rstrip("\n").rstrip("\r").split("\t")
            problem = None
            if len(fields) < 12:
                problem = f"{label} line {line_number} has {len(fields)} columns; expected at least 12"
            else:
                try:
                    row = {"qname": fields[0], "qlen": int(fields[1]), "qstart": int(fields[2]),
                           "qend": int(fields[3]), "strand": fields[4], "tname": fields[5],
                           "tlen": int(fields[6]), "tstart": int(fields[7]), "tend": int(fields[8]),
                           "matches": int(fields[9]), "block_length": int(fields[10]),
                           "mapq": int(fields[11]), "tags": fields[12:], "line": line_number}
                except ValueError:
                    problem = f"{label} line {line_number} has invalid integer coordinates"
            if problem:
                if strict:
                    raise ValueError(problem)
                dropped += 1
                first_bad = first_bad or problem
                continue
            yield row
    if stats is not None:
        stats["dropped"] = stats.get("dropped", 0) + dropped
    if dropped:
        print(f"WARNING: {dropped} malformed {label} row(s) dropped from {path} (first: {first_bad})",
              file=sys.stderr)


def read_table(path, required=(), allow_missing=False):
    """Rows of a TSV as dicts, validated: every name in required must be a header column.

    Raises ValueError for a missing column (naming it) and FileNotFoundError for a missing
    file unless allow_missing, which returns [] (read_tsv's lenient behaviour).
    """
    if allow_missing and (not path or not os.path.isfile(path)):
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        missing = [c for c in required if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path}: missing required column(s): {', '.join(missing)}")
        return list(reader)


def read_truth_table(path):
    """The scorer's validated truth reader: (sequence_id -> (molecule_type, length),
    total plasmid bp, total chromosome bp).

    Exits with an error for a missing column, a molecule type other than
    PLASMID/CHROMOSOME, a non-positive length or a duplicate id, so every script
    reading truth.tsv agrees with score_plasmids.py about what the table means.
    """
    truth = {}
    total_plasmid = 0
    total_chromosome = 0
    with open(path) as fh:
        header = fh.readline().rstrip("\n").split("\t")
        # Be tolerant of column order as long as names are present.
        try:
            i_id = header.index("sequence_id")
            i_type = header.index("molecule_type")
            i_len = header.index("length")
        except ValueError:
            sys.exit(
                "ERROR: truth file must have a header row with columns "
                "'sequence_id', 'molecule_type', 'length'."
            )
        for line in fh:
            if not line.strip():
                continue
            f = line.rstrip("\n").split("\t")
            seq_id = f[i_id]
            mol = f[i_type].strip().upper()
            length = int(f[i_len])
            if mol not in ("PLASMID", "CHROMOSOME"):
                sys.exit(f"ERROR: molecule_type must be PLASMID/CHROMOSOME, got '{mol}'")
            if length <= 0:
                sys.exit(f"ERROR: truth sequence '{seq_id}' has non-positive length {length}.")
            if seq_id in truth:
                sys.exit(f"ERROR: duplicate sequence_id '{seq_id}' in truth file.")
            truth[seq_id] = (mol, length)
            if mol == "PLASMID":
                total_plasmid += length
            else:
                total_chromosome += length
    return truth, total_plasmid, total_chromosome


def read_truth_split(path):
    """Validated truth as (plasmid id -> length, chromosome id -> length)."""
    truth, _, _ = read_truth_table(path)
    plasmids = {k: n for k, (mol, n) in truth.items() if mol == "PLASMID"}
    chromosomes = {k: n for k, (mol, n) in truth.items() if mol == "CHROMOSOME"}
    return plasmids, chromosomes


def read_bin_membership(path):
    """sequence_id -> bin_id from a bins TSV; every row needs both, and each sequence one bin.

    The bin scorer's rule: a contig in two bins, or a row missing an id, is an
    invalid bins table (ValueError), not something to resolve silently.
    """
    membership = {}
    with open(path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            if not row.get("bin_id") or not row.get("sequence_id") or row["sequence_id"] in membership:
                raise ValueError("bins TSV requires unique sequence_id and nonempty bin_id")
            membership[row["sequence_id"]] = row["bin_id"]
    return membership


def union_length(intervals):
    """Covered length of the union of [start, stop) intervals; empty or reversed ones count 0."""
    total, end = 0, -1
    for start, stop in sorted((start, stop) for start, stop in intervals if stop > start):
        total += max(0, stop - max(end, start))
        end = max(end, stop)
    return total


# --- leakage dates --------------------------------------------------------------------------------
# One definition of "when did this genome become public", shared by the cohort importer
# (--released-after) and python/flag_database_overlap.py, so the two cannot disagree. The
# contributed pool records the assembly release as a full date but the first read release only as a
# YEAR, so a read year is read as 1 January of that year: the earliest the reads can have been public,
# which is the conservative direction for a leakage screen.
LEAKAGE_DATE_BASES = ("earliest_public", "assembly", "read")


def parse_iso_date(text):
    """YYYY-MM-DD (optionally followed by a time, as NCBI writes it; '/' accepted), else None."""
    text = (text or "").strip().replace("/", "-")
    try:
        return dt.date.fromisoformat(text[:10])
    except ValueError:
        return None


def leakage_release_date(assembly_date, read_year, basis="earliest_public"):
    """ISO date text for the chosen basis, or '' when that basis has no usable value.

    assembly | read | earliest_public (the earlier of the two, so a genome whose reads were public long
    before the assembly counts as old). A basis that is missing one input falls back to the other only
    for earliest_public, never silently for assembly or read.
    """
    if basis not in LEAKAGE_DATE_BASES:
        raise ValueError(f"unknown leakage date basis {basis!r}; expected one of {LEAKAGE_DATE_BASES}")
    assembled = parse_iso_date(assembly_date)
    year = str(read_year or "").strip()
    read = parse_iso_date(f"{year}-01-01") if year.isdigit() and len(year) == 4 else None
    if basis == "assembly":
        chosen = assembled
    elif basis == "read":
        chosen = read
    else:
        known = [date for date in (assembled, read) if date]
        chosen = min(known) if known else None
    return chosen.isoformat() if chosen else ""


# --- balanced isolate order -------------------------------------------------------------------------
# A cohort sheet is read top to bottom, so `plasbench run --max-isolates N` (the first N) is only a fair
# miniature of the cohort when every prefix is spread across species, studies and the recent / older arms.
# balanced_order() gives that order. It depends only on the rows' own values (never on file order), so
# the same cohort always gives the same order, and an already-ordered sheet is unchanged by it.
BALANCE_MAIN_MIN = 10     # a species with at least this many isolates is a "main" species: it takes part in the rotation first


def balanced_order(rows, seed=20260916, main_min=BALANCE_MAIN_MIN):
    """Indices of `rows` (dicts) in balanced order.

    Species rotate (main species, those with at least main_min isolates, largest first; then the small ones); inside a species the rows alternate
    between the `selection_arm` values (recent first), prefer long-read-first truths, and take one isolate per
    study (cluster_key / bioproject) before taking a second from any study.
    """
    def species_of(row):
        return " ".join((row.get("organism") or "").split()[:2]) or "unknown"

    def study_of(row):
        return row.get("cluster_key") or row.get("bioproject") or row.get("sample_id") or ""

    def tie(row):
        return hashlib.sha256(f"{seed}:{row.get('assembly_accession') or row.get('sample_id') or ''}".encode()).hexdigest()

    by_species = {}
    for index, row in enumerate(rows):
        by_species.setdefault(species_of(row), []).append(index)

    def species_queue(indices):
        seen = {}
        keyed = []
        for index in sorted(indices, key=lambda i: tie(rows[i])):
            row = rows[index]
            study = study_of(row)
            seen[study] = seen.get(study, -1) + 1
            long_first = row.get("truth_assembly_strategy") in ("long_read_first_hybrid", "long_read_only")
            keyed.append(((0 if long_first else 1, seen[study]), index))
        keyed.sort(key=lambda item: item[0])
        arms = {}
        for _, index in keyed:
            arms.setdefault(rows[index].get("selection_arm") or "", []).append(index)
        names = sorted(arms, key=lambda name: (name != "recent", name))
        merged, cursors = [], {name: 0 for name in names}
        while len(merged) < len(indices):
            for name in names:
                if cursors[name] < len(arms[name]):
                    merged.append(arms[name][cursors[name]])
                    cursors[name] += 1
        return merged

    queues = {species: species_queue(indices) for species, indices in by_species.items()}
    main = sorted((s for s in queues if len(queues[s]) >= main_min), key=lambda s: (-len(queues[s]), s))
    minor = sorted((s for s in queues if s not in main), key=lambda s: (-len(queues[s]), s))
    order = []
    for group in (main, minor):
        position = 0
        while any(position < len(queues[s]) for s in group):
            for species in group:
                if position < len(queues[species]):
                    order.append(queues[species][position])
            position += 1
    return order


# --- internet checks (plasbench/netcheck.py, loaded by path so a script run as `python python/x.py` needs no package install) -------------------------
_NETCHECK: list = []


def netcheck_module():
    """plasbench/netcheck.py as a module, or None when it cannot be found (a stripped-down copy of the scripts).

    Imported as part of its package, not by file path: it asks plasbench.roots where the folder is, and a by-path load broke that import and
    silently switched every script's offline check off."""
    if not _NETCHECK:
        module = None
        try:
            import importlib
            root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if root not in sys.path:
                sys.path.insert(0, root)
            module = importlib.import_module("plasbench.netcheck")
        except Exception:  # noqa: BLE001 - the check is a courtesy; a script still runs without it
            module = None
        _NETCHECK.append(module)
    return _NETCHECK[0]


def net_require(services, action="", code=1, any_of=False, hint="", probe=True):
    """Pre-flight for a script that needs the internet: when a service is unreachable, print one plain sentence on stderr and exit with `code`.

    Call it before any work, and only on the paths that really fetch (an action that can be done from files on disk must not demand the internet).
    probe=False only honours PLASBENCH_OFFLINE (no connection test): for a helper that runs once per sample and explains a real failure afterwards."""
    module = netcheck_module()
    if module is None or (not probe and not module.forced_offline()):
        return
    try:
        module.require(services, action=action, any_of=any_of, hint=hint)
    except module.NoInternet as exc:
        sys.stderr.write(f"ERROR: {exc.message}\n")
        raise SystemExit(code)


def net_explain(exc, service="internet", action="", quiet_if_up=False):
    """One plain sentence for a network call that failed (replaces a library traceback); falls back to the exception text."""
    module = netcheck_module()
    if module is None:
        return "" if quiet_if_up else f"{action or 'The request'} failed: {exc}"
    return module.explain(exc, service, action, quiet_if_up)


def percentile(values, fraction):
    """The value at `fraction` (0 to 1) of the sorted values, by linear interpolation between neighbours; None when there are no values.

    One implementation for every module that needs a percentile (the copies in evaluate_recommender, performance_drivers and
    performance_summary were equivalent except on empty input, where one raised IndexError)."""
    ordered = sorted(values)
    if not ordered:
        return None
    position = fraction * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def run_cli(main, argv=None):
    """Run a command's main(); turn an unusable input file into one clear line and exit code 2, not a Python traceback.

    Only the failures a person causes by pointing at the wrong file are caught: a path that is missing, not a file or not readable (OSError), bytes
    that are not text (UnicodeDecodeError) and a table the csv module cannot parse (csv.Error). Any other exception is a bug in the program and keeps
    its traceback. Set PLASBENCH_DEBUG=1 to see the traceback for these too.
    """
    try:
        return main() if argv is None else main(argv)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        if os.environ.get("PLASBENCH_DEBUG"):
            raise
        if isinstance(exc, FileNotFoundError):
            what = "file not found: %s" % (exc.filename or exc)
        elif isinstance(exc, UnicodeDecodeError):
            what = "a file is not readable text (it may be binary or compressed): %s" % exc.reason
        elif isinstance(exc, csv.Error):
            what = "a table could not be parsed: %s" % exc
        else:
            what = "%s: %s" % (exc.strerror or type(exc).__name__, exc.filename or "")
        prog = os.path.splitext(os.path.basename(sys.argv[0]))[0]
        sys.stderr.write("error (%s): %s\n" % (prog, what))
        return 2


# --- input checks shared by the structural-evidence scripts -------------------------------------------------------------------------------
# These scripts read tables written by other stages and by people. A malformed table ends a script with one `ERROR:` line that names the file
# and the row, never with a traceback, and never by quietly reading a wrong number (a zero length, a reversed interval, a duplicated id).

def read_guarded(label, function, *args, **kwargs):
    """Call a reader of an input file; a malformed file ends the script with one ERROR line naming it, not a traceback."""
    try:
        return function(*args, **kwargs)
    except (ValueError, IndexError, KeyError, TypeError) as exc:
        sys.exit(f"ERROR: {label} is malformed ({type(exc).__name__}: {exc})")


def require_columns(rows, columns, label):
    """`rows` unchanged, after checking the first row has every column in `columns` (an empty table is left to the caller)."""
    if rows:
        absent = [c for c in columns if c not in rows[0]]
        if absent:
            sys.exit(f"ERROR: {label} lacks the column(s) {', '.join(absent)}; is it tab-separated, with its header row?")
    return rows


def valid_intervals(rows, label="", start="start", end="end"):
    """(rows whose `start` and `end` are integers with 0 <= start < end, both made int, and without an exact repeat; the number of rows dropped). A warning on stderr names the count."""
    kept, dropped, seen = [], 0, set()
    for row in rows or []:
        try:
            s, e = int(str(row.get(start)).strip()), int(str(row.get(end)).strip())
        except (TypeError, ValueError):
            dropped += 1
            continue
        if s < 0 or e <= s or not row.get("sequence_id"):
            dropped += 1
            continue
        key = (row.get("sequence_id"), s, e, row.get("feature_type"), row.get("label"))
        if key in seen:      # the same call twice (two annotators, a table appended to itself) would count one gene as two
            dropped += 1
            continue
        seen.add(key)
        kept.append(dict(row, **{start: s, end: e}))
    if dropped:
        sys.stderr.write(f"WARNING: {dropped} row(s) of {label or 'a table'} dropped: coordinates that are not integers, are negative or are reversed, a repeat of an "
                         f"earlier row, or no sequence_id\n")
    return kept, dropped


def read_truth_rows(path, extra_types=()):
    """truth.tsv as a list of {sequence_id, molecule_type (upper case), length (int)}; exits with an ERROR naming the row for a missing file or column, a
    molecule type other than PLASMID/CHROMOSOME (plus `extra_types`), a length that is not a positive integer, or a duplicated sequence_id."""
    rows = read_tsv_rows(path, missing=None)
    if rows is None:
        sys.exit(f"ERROR: truth table not found: {path}")
    if not rows:
        sys.exit(f"ERROR: truth table has no rows: {path}")
    require_columns(rows, ("sequence_id", "molecule_type", "length"), f"truth table {path}")
    allowed = {"PLASMID", "CHROMOSOME", *(t.upper() for t in extra_types)}
    seen, out = set(), []
    for number, row in enumerate(rows, start=2):
        sid, mol = (row.get("sequence_id") or "").strip(), (row.get("molecule_type") or "").strip().upper()
        try:
            length = int(str(row.get("length")).strip())
        except (TypeError, ValueError):
            sys.exit(f"ERROR: truth table {path}, row {number} ({sid or 'no id'}): length {row.get('length')!r} is not an integer")
        if not sid:
            sys.exit(f"ERROR: truth table {path}, row {number}: no sequence_id")
        if mol not in allowed:
            sys.exit(f"ERROR: truth table {path}, row {number} ({sid}): molecule_type {mol!r} is not one of {', '.join(sorted(allowed))}")
        if length <= 0:
            sys.exit(f"ERROR: truth table {path}, row {number} ({sid}): length {length} is not positive")
        if sid in seen:
            sys.exit(f"ERROR: truth table {path}, row {number}: duplicate sequence_id {sid}")
        seen.add(sid)
        out.append({"sequence_id": sid, "molecule_type": mol, "length": length})
    return out
