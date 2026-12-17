#!/usr/bin/env python3
"""One record per insertion sequence locus, whichever callers reported it.

annotate_reference.py runs up to two IS callers: ISEScan (a family label such as IS6) and BLAST against a user-supplied ISFinder
FASTA (an element name such as IS26). Several ISFinder entries can also hit the same locus. Removing only exact duplicates counted
one element two or more times. This module groups the calls by position:

  * Two calls on the same sequence are the same locus when they overlap by at least MIN_RECIPROCAL_OVERLAP of EACH call's length
    (reciprocal overlap). Nested and adjacent copies overlap little relative to the longer call, so they stay separate: they are real.
  * Calls that name the SAME family (ISEScan's family against the family in the ISFinder header) are the same locus from a looser
    SAME_FAMILY_OVERLAP: callers disagree on boundaries by a few hundred bases, and on 63 loci found by both callers in a real check the
    overlap ranged from 0.55 to 1.0 where the family agreed. A generic label (`new`, `ISNCY`, unknown) never counts as agreement. Without a
    family on both sides the strict rule stands, and an ISEScan call far longer than the ISFinder hit (an element plus its neighbours) is
    still kept apart: its overlap is below 0.5.
  * Within ISFinder, the best hit names the locus: highest identity x subject coverage, then the alphabetically first name.
  * Across callers, ISEScan's coordinates are kept (it reports the element with its inverted repeats); the ISFinder name becomes the
    label and ISEScan's family is kept in `family`. `source` lists every caller, for example `isescan+isfinder`.

Features of other types pass through unchanged. Standard library only.
"""

MIN_RECIPROCAL_OVERLAP = 0.80
SAME_FAMILY_OVERLAP = 0.50
CONTAINED_FRACTION = 0.90        # the shorter of two calls by different callers lies this far inside the longer: one locus whatever families they name
GENERIC_FAMILIES = {"", "new", "isncy", "unknown"}
IS_TYPE = "insertion_sequence"
CALLER_ORDER = ("isescan", "isfinder")       # the first caller that reported a locus sets its coordinates


def reciprocal_overlap(a, b):
    """Overlap of two (start, end) half-open intervals as a share of the LONGER one (so it is at most the share of either)."""
    overlap = min(a[1], b[1]) - max(a[0], b[0])
    if overlap <= 0:
        return 0.0
    return overlap / max(a[1] - a[0], b[1] - b[0])


def family_key(feature):
    """The family of a call in one vocabulary (ISEScan writes IS200_IS605, ISFinder IS200/IS605); '' when the call names none or only a generic one."""
    family = feature.get("family") or (feature.get("label", "") if feature.get("source") == "isescan" else "")
    family = family.replace("/", "_").strip().lower()
    return "" if family in GENERIC_FAMILIES else family


def same_locus(call, record, min_reciprocal=MIN_RECIPROCAL_OVERLAP):
    overlap = reciprocal_overlap((call["start"], call["end"]), (record["start"], record["end"]))
    if overlap >= min_reciprocal:
        return True
    family = family_key(call)
    if bool(family) and family == family_key(record) and overlap >= min(SAME_FAMILY_OVERLAP, min_reciprocal):
        return True
    # Two different callers that name different families (ISEScan's cluster and ISFinder's family are not always one name) over mostly the
    # same bases: one locus. The smaller call must lie almost wholly inside the larger and the two must be of similar length, so a real nest
    # (a short element inside a long one) and adjacent copies stay separate. One caller never duplicates itself, so same-source pairs are not merged.
    if call.get("source") and record.get("source") and call["source"] != record["source"] and overlap >= SAME_FAMILY_OVERLAP:
        shorter = min(call["end"] - call["start"], record["end"] - record["start"])
        inside = max(0, min(call["end"], record["end"]) - max(call["start"], record["start"]))
        return shorter > 0 and inside / shorter >= CONTAINED_FRACTION
    return False


def _rank(feature):
    """Sort key: callers in CALLER_ORDER, then best ISFinder score, then name, then position (deterministic)."""
    source = feature.get("source", "")
    order = CALLER_ORDER.index(source) if source in CALLER_ORDER else len(CALLER_ORDER)
    return (order, -float(feature.get("score") or 0.0), feature.get("label", ""), feature["start"], feature["end"])


def feature_id(isolate, plasmid, kind, name, start, end):
    """The stable identifier of one reference locus: the same isolate, sequence, type, name and coordinates give the same id in every run."""
    import hashlib
    text = "|".join(map(str, (isolate, plasmid, kind, name, start, end)))
    return "MGE_" + hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def family(locus):
    return locus.get("family") or (locus.get("label", "") if locus.get("source") == "isescan" else "")


def join_at_origin(loci, lengths, circular):
    """One element that a caller reported as two pieces at both ends of a circular sequence, as one locus with a NEGATIVE start
    (start + sequence length is where it begins). Its completeness is split_at_origin."""
    out = list(loci)
    for sequence_id in sorted(circular):
        length = lengths.get(sequence_id, 0)
        mine = [f for f in out if f["sequence_id"] == sequence_id]
        first = next((f for f in mine if f["start"] <= 0), None)
        last = next((f for f in mine if f is not first and length and f["end"] >= length), None)
        if first is None or last is None:
            continue
        same_name = first.get("label") and first.get("label") == last.get("label")
        if not same_name and not (family(first) and family(first) == family(last)):
            continue
        joined = dict(first, start=last["start"] - length, end=first["end"], completeness="split_at_origin")
        out = [joined if f is first else f for f in out if f is not last]
    return out


def confidence(callers, completeness, start, end, length, circular):
    """high (curated, or both callers), moderate (one caller) or uncertain (partial, or at the end of a sequence that is not circular)."""
    if completeness == "partial" or (not circular and (start <= 0 or end >= length)):
        return "uncertain"
    return "high" if callers == "curated" or "+" in callers else "moderate"


def resolve(features, min_reciprocal=MIN_RECIPROCAL_OVERLAP):
    """(features with IS calls grouped into loci, summary dict). Input dicts are not modified."""
    others = [f for f in features if f.get("feature_type") != IS_TYPE]
    calls = [f for f in features if f.get("feature_type") == IS_TYPE]
    loci = {}                     # sequence_id -> [{"record": dict, "calls": [dict]}]
    for call in sorted(calls, key=_rank):
        group = None
        for locus in loci.get(call["sequence_id"], []):
            if same_locus(call, locus["record"], min_reciprocal):
                group = locus
                break
        if group is None:
            record = dict(call)
            # A row that was already grouped (source "isescan+isfinder") keeps the family it carries.
            record["family"] = call.get("family") or (call["label"] if call.get("source") == "isescan" else "")
            loci.setdefault(call["sequence_id"], []).append({"record": record, "calls": [call]})
        else:
            group["calls"].append(call)
    merged_across = merged_within = 0
    out = []
    for groups in loci.values():
        for locus in groups:
            record, members = locus["record"], locus["calls"]
            sources = [s for s in CALLER_ORDER if any(c.get("source") == s for c in members)]
            sources += sorted({c.get("source", "") for c in members} - set(sources))
            named = [c for c in members if c.get("source") == "isfinder"]      # already in rank order: the best first
            if named:
                record["label"] = named[0]["label"]
            if len(sources) > 1:
                merged_across += 1
            merged_within += max(0, len(named) - 1)
            record["source"] = "+".join(sources)
            record["version"] = "; ".join(dict.fromkeys(c.get("version", "") for c in members if c.get("version")))
            record["n_calls"] = sum(int(c.get("n_calls") or 1) for c in members)
            record.pop("score", None)
            out.append(record)
    summary = {"calls": len(calls), "loci": len(out), "loci_found_by_both_callers": merged_across,
               "extra_isfinder_hits_merged": merged_within, "min_reciprocal_overlap": min_reciprocal}
    return others + sorted(out, key=lambda f: (f["sequence_id"], f["start"], f["end"])), summary
