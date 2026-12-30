#!/usr/bin/env python3
"""
pefr_depth.py -- GC-corrected depth and copy-number clusters of an isolate's assembly (a library of PEFR stage 2, run by pefr_evidence.py; docs/PEFR.md).

A plasmid's depth is not one number: GC bias moves the depth of a contig by tens of percent, and one cell holds plasmids of several copy numbers. So the contigs' depth
(from the assembler's header) is first corrected for the isolate's own GC bias and then read as a COPY RATIO to the chromosome, never against a fixed threshold.

  ln(depth_c) = a + b * (gc_c - gc_ref)          weighted least squares over the contigs of at least MIN_FIT_LENGTH bases whose depth is within a factor of
                                                  FIT_BAND of the length-weighted median (the plasmids and repeats are left out of the fit; one refit)
  corrected_c = depth_c * exp(-b * (gc_c - gc_ref))
  chromosome  = length-weighted median of corrected depth over the fit contigs
  ratio_c     = corrected_c / chromosome

The ratios are grouped by a one-dimensional Gaussian mixture on log2(ratio) (equal variance, floor SIGMA_FLOOR, length-weighted EM, 1 to MAX_CLUSTERS components,
chosen by BIC), which gives the copy-number classes of the assembly. For one tool's bin, the evidence is how far apart the corrected depths of its contigs are, and whether its
contigs fall in more than one copy-number class. Both are warnings: a repeat or a collapsed contig also has a different depth, and a bin of one contig has no spread to read.
"""
import math
import statistics

MIN_FIT_LENGTH = 1000
MIN_GC_SPAN = 0.04           # the fit contigs must differ in GC by at least this much, or a slope would be extrapolated from noise
MAX_SLOPE = 6.0              # ln(depth) per unit GC; GC bias of sequencing is a few tenths of a log over the whole GC range
FIT_BAND = 2.0
SIGMA_FLOOR = 0.2            # log2 units: copy numbers closer than about 15 % are one class
MAX_CLUSTERS = 4
MIN_CONTIGS_FOR_MIXTURE = 4


def gc_content(sequence):
    sequence = sequence.upper()
    called = sum(sequence.count(b) for b in "ACGT")
    return (sequence.count("G") + sequence.count("C")) / called if called else None


def weighted_median(values, weights):
    pairs = sorted(zip(values, weights))
    half = sum(weights) / 2
    run = 0.0
    for value, weight in pairs:
        run += weight
        if run >= half:
            return value
    return pairs[-1][0] if pairs else None


def weighted_fit(xs, ys, ws):
    """(intercept, slope) of the weighted least squares line, or None when x does not vary."""
    total = sum(ws)
    mx = sum(w * x for x, w in zip(xs, ws)) / total
    my = sum(w * y for y, w in zip(ys, ws)) / total
    sxx = sum(w * (x - mx) ** 2 for x, w in zip(xs, ws))
    if sxx < 1e-12:
        return None
    slope = sum(w * (x - mx) * (y - my) for x, y, w in zip(xs, ys, ws)) / sxx
    return my - slope * mx, slope


def correct_depth(contigs):
    """contigs: {id: {"length", "gc", "depth"}}. Returns {"table": {id: {"gc","depth","corrected","ratio"}}, "chromosome_depth", "slope", "status"}.

    status: ok, no_depth (no contig has a depth), too_few_long_contigs (no fit possible: the chromosome depth is the median and the slope 0), no_gc_range (the fit contigs differ in GC by less than MIN_GC_SPAN, so no slope is fitted and the depth is left as it is)."""
    usable = {c: v for c, v in contigs.items() if v.get("depth") and math.isfinite(v["depth"]) and v["depth"] > 0 and v.get("gc") is not None and v.get("length")}
    if not usable:
        return {"table": {}, "chromosome_depth": None, "slope": None, "status": "no_depth"}
    long_ids = [c for c, v in usable.items() if v["length"] >= MIN_FIT_LENGTH] or list(usable)
    median = weighted_median([usable[c]["depth"] for c in long_ids], [usable[c]["length"] for c in long_ids])
    fit_ids = [c for c in long_ids if median / FIT_BAND <= usable[c]["depth"] <= median * FIT_BAND]
    status, slope = "ok", 0.0
    gc_ref = sum(usable[c]["gc"] * usable[c]["length"] for c in fit_ids) / sum(usable[c]["length"] for c in fit_ids)
    if len(fit_ids) < 3:
        status = "too_few_long_contigs"
    elif max(usable[c]["gc"] for c in fit_ids) - min(usable[c]["gc"] for c in fit_ids) < MIN_GC_SPAN:
        status = "no_gc_range"
    else:
        for _ in range(2):                          # one refit once the band is centred on the corrected depth
            line = weighted_fit([usable[c]["gc"] - gc_ref for c in fit_ids], [math.log(usable[c]["depth"]) for c in fit_ids], [usable[c]["length"] for c in fit_ids])
            if line is None:
                status = "no_gc_range"
                break
            slope = max(-MAX_SLOPE, min(MAX_SLOPE, line[1]))
            corrected = {c: usable[c]["depth"] * math.exp(-slope * (usable[c]["gc"] - gc_ref)) for c in long_ids}
            centre = weighted_median(list(corrected.values()), [usable[c]["length"] for c in long_ids])
            fit_ids = [c for c in long_ids if centre / FIT_BAND <= corrected[c] <= centre * FIT_BAND] or fit_ids
    table = {c: {"length": v["length"], "gc": v["gc"], "depth": v["depth"], "corrected": v["depth"] * math.exp(-slope * (v["gc"] - gc_ref))} for c, v in usable.items()}
    chromosome = weighted_median([table[c]["corrected"] for c in fit_ids], [usable[c]["length"] for c in fit_ids])
    for entry in table.values():
        entry["ratio"] = entry["corrected"] / chromosome
    return {"table": table, "chromosome_depth": chromosome, "slope": slope, "status": status}


def _log_likelihood(xs, ws, centres, sigma, mix):
    total = 0.0
    for x, w in zip(xs, ws):
        density = sum(m * math.exp(-0.5 * ((x - mu) / sigma) ** 2) / (sigma * math.sqrt(2 * math.pi)) for mu, m in zip(centres, mix))
        total += w * math.log(max(density, 1e-300))
    return total


def _em(xs, ws, k, rounds=60):
    lo, hi = min(xs), max(xs)
    centres = [sum(w * x for x, w in zip(xs, ws)) / sum(ws)] if k == 1 else [lo + i * (hi - lo) / (k - 1) for i in range(k)]      # spread over the range, so a lone high copy number is reached
    mix, sigma = [1.0 / k] * k, 0.5
    for _ in range(rounds):
        resp = []
        for x in xs:
            dens = [m * math.exp(-0.5 * ((x - mu) / sigma) ** 2) for mu, m in zip(centres, mix)]
            norm = sum(dens) or 1e-300
            resp.append([d / norm for d in dens])
        weight = [sum(w * r[j] for w, r in zip(ws, resp)) for j in range(k)]
        total = sum(ws)
        mix = [max(wj / total, 1e-6) for wj in weight]
        centres = [sum(w * r[j] * x for x, w, r in zip(xs, ws, resp)) / max(weight[j], 1e-12) for j in range(k)]
        var = sum(w * r[j] * (x - centres[j]) ** 2 for x, w, r in zip(xs, ws, resp) for j in range(k)) / total
        sigma = max(SIGMA_FLOOR, math.sqrt(var))
    return centres, mix, sigma


def copy_classes(table):
    """{"k", "centres" (copy ratios), "labels": {id: class index, 0 = lowest ratio}, "status"} from correct_depth()'s table. Length-weighted EM; the class count by BIC."""
    ids = sorted(table)
    if len(ids) < MIN_CONTIGS_FOR_MIXTURE:
        return {"k": 1 if ids else 0, "centres": [], "labels": {c: 0 for c in ids}, "status": "too_few_contigs"}
    xs = [math.log2(table[c]["ratio"]) for c in ids]
    lengths = [table[c].get("length") or 1 for c in ids]
    ws = [w / sum(lengths) * len(ids) for w in lengths]          # weights average one, so BIC counts contigs, not bases
    best = None
    for k in range(1, min(MAX_CLUSTERS, len(ids) // 2) + 1):
        centres, mix, sigma = _em(xs, ws, k)
        bic = -2 * _log_likelihood(xs, ws, centres, sigma, mix) + (3 * k) * math.log(len(ids))
        if best is None or bic < best[0] - 1e-9:
            best = (bic, k, centres, mix, sigma)
    _, k, centres, mix, sigma = best
    order = sorted(range(k), key=lambda j: centres[j])
    rank = {j: i for i, j in enumerate(order)}
    labels = {}
    for c, x in zip(ids, xs):
        post = [m * math.exp(-0.5 * ((x - mu) / sigma) ** 2) for mu, m in zip(centres, mix)]
        labels[c] = rank[post.index(max(post))]
    return {"k": k, "centres": [2 ** centres[j] for j in order], "labels": labels, "status": "ok"}


def bin_metrics(members, table, labels):
    """{metric: (value, status)} for one tool's bin: members = contig ids in the bin. Contigs without a depth are left out and said so."""
    present = [c for c in members if c in table]
    if len(present) < 2:
        status = "single_contig" if len(present) == 1 else "no_depth"
        return {"bin_corrected_depth_cv": ("", status), "bin_copy_class_count": ("", status), "bin_median_copy_ratio": (table[present[0]]["ratio"] if present else "", "ok" if present else status)}
    weights = [table[c].get("length") or 1 for c in present]
    values = [table[c]["corrected"] for c in present]
    mean = sum(v * w for v, w in zip(values, weights)) / sum(weights)
    sd = math.sqrt(sum(w * (v - mean) ** 2 for v, w in zip(values, weights)) / sum(weights))
    return {"bin_corrected_depth_cv": (sd / mean if mean else "", "ok"),
            "bin_copy_class_count": (len({labels[c] for c in present if c in labels}), "ok"),
            "bin_median_copy_ratio": (statistics.median(table[c]["ratio"] for c in present), "ok")}
