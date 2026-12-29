#!/usr/bin/env python3
"""
consensus_tiers.py -- per-contig confidence tiers from independent evidence, and diagnostics for bins that look merged or fragmented (descriptive; never a score).

Read by consensus_evidence.py, which supplies each tool's calls on the shared contigs. Every decision carries the rule that made it and the reason, so a row can be
checked by hand. Nothing here runs a tool, changes a bin or touches a score; the thresholds are in config/consensus_rules.tsv and were fixed before any result.

Tiers (T1 strongest). A contig is only given a tier when at least one tool called it plasmid:
  1  plasmid by a strict majority of the independent evidence families that could assess it, with at least two of them, and the agreed core (the contigs that share a bin)
     holding at least one replicon or relaxase hit from MOB-recon; the core without one drops to tier 2 (no_rep_in_core). Bins of two tools that barely overlap drop it to 2.
  2  uncertain, kept plasmid-associated: a single family called it, and it carries an insertion sequence or AMR gene, or is short with repeat-like depth, or nothing says it is
     chromosomal; or a tier 1 downgraded by the rules above.
  -  no tier (rule R0_no_family_majority): a tool called it plasmid but the majority of its family, or of every family, did not
  3  not plasmid-associated or contested: conflict (two or more families call it plasmid but as many or more say not), or likely chromosomal (one family, chromosomal depth, no
     replicon evidence although it was assessed, and not short).
Families, not tools, are counted: a tool that repeats another's evidence (gplas2_mob on MOB-recon, PlasmidEC on RFPlasmid, PlaScope and Platon) adds no family
(config/tool_families.tsv). A tool that cannot say "chromosome" on its own is read as "not plasmid".

Standard library only.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import copy_number  # noqa: E402

CONTIG_FIELDS = ["sample", "contig", "length", "depth", "depth_ratio_to_chromosome", "mob_assignment", "mob_rep_type", "mob_relaxase_type", "tools_plasmid", "tools_not_plasmid",
                 "dependent_tools_plasmid", "families_plasmid", "families_not_plasmid", "n_families_plasmid", "n_families_eligible", "bins", "amr_loci", "is_loci", "truth_label",
                 "tier", "rule_id", "reason", "final_assignment", "status"]
BIN_FIELDS = ["sample", "tool", "bin", "contigs", "bp", "mean_depth", "mob_rep_types", "tier1_contigs", "tier2_contigs", "tier3_contigs", "best_partner", "best_jaccard",
              "diagnostic", "diagnostic_with", "suggested_resolution", "status", "size_family", "size_range_bp", "size_check"]

SIZE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config", "replicon_typical_size.tsv")


def read_sizes(path=None):
    """[(family, [prefix lower-case], min_bp, max_bp, source)] from config/replicon_typical_size.tsv. A bad row is an error: a wrong range would silently change a check."""
    import csv
    out = []
    with open(path or SIZE_PATH, newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader((line for line in handle if line.strip() and not line.lstrip().startswith("#")), delimiter="\t"):
            low, high = int(row["min_bp"]), int(row["max_bp"])
            if not (0 < low < high):
                raise ValueError(f"replicon_typical_size: {row['replicon_family']} has an empty range {low}-{high}")
            if not row["source"].strip():
                raise ValueError(f"replicon_typical_size: {row['replicon_family']} names no source")
            out.append((row["replicon_family"], [x.strip().lower() for x in row["prefixes"].split(";") if x.strip()], low, high, row["source"]))
    return out


def size_family(rep_types, sizes):
    """(family, min_bp, max_bp) when every replicon of a bin is in one family of the table, else (None, reason). A replicon name is matched ignoring case and any text in
    parentheses (IncFIB(AP001918) is FIB); the longest matching prefix wins, so IncHI1 is not read as IncH. Unknown replicons or two families: not checked."""
    import re
    if not sizes:
        return None, "no_size_table"
    if not rep_types:
        return None, "no_replicon"
    found = set()
    for rep in rep_types:
        name = re.sub(r"\(.*?\)", "", rep).strip().lower()
        best = None
        for family, prefixes, low, high, _ in sizes:
            for prefix in prefixes:
                if name.startswith(prefix) and (best is None or len(prefix) > best[0]):
                    best = (len(prefix), family, low, high)
        if best is None:
            return None, "replicon_not_in_table"
        found.add(best[1:])
    if len(found) != 1:
        return None, "several_replicon_families"
    return found.pop(), None


def size_check(total_bp, rep_types, sizes):
    """(family, 'low-high', check): check is in_range, below_range, above_range, or not_assessed:<reason>."""
    hit, reason = size_family(rep_types, sizes)
    if hit is None:
        return "", "", f"not_assessed:{reason}"
    family, low, high = hit
    state = "below_range" if total_bp < low else "above_range" if total_bp > high else "in_range"
    return family, f"{low}-{high}", state


FINAL = {"1": "plasmid", "2": "plasmid_uncertain", "3": "chromosome_likely"}


# ---- MOB-recon's own report --------------------------------------------------------------------------------------------------------------------------------

def read_mob_report(path, contigs, index):
    """contig -> {molecule, cluster, rep, relaxase} from MOB-recon's contig_report.txt, or None when there is no report. A '-' is no hit."""
    import csv
    if not path or not os.path.isfile(path):
        return None
    mob = {}
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle, delimiter="\t"):
            name = (row.get("contig_id") or "").split()[0] if (row.get("contig_id") or "").strip() else ""
            contig = copy_number.lookup(contigs, name, index) if name else None
            if not contig:
                continue
            clean = lambda value: "" if (value or "").strip() in ("", "-") else value.strip()
            mob[contig] = {"molecule": clean(row.get("molecule_type")), "cluster": clean(row.get("primary_cluster_id")),
                           "rep": clean(row.get("rep_type(s)")), "relaxase": clean(row.get("relaxase_type(s)"))}
    return mob


def chromosome_depth(contigs, mob, calls_by_tool, families):
    """(depth, source): the length-weighted median depth of the contigs MOB-recon calls chromosome; if there is no such report, of the contigs no voting tool called plasmid.
    (None, 'not_assessed') when no contig has a depth."""
    def pairs(chosen):
        return [(contigs[c]["depth"], contigs[c]["length"]) for c in chosen if contigs[c].get("depth") is not None]
    if mob:
        chosen = [c for c, v in mob.items() if v["molecule"] == "chromosome" and c in contigs]
        value = copy_number.weighted_median(pairs(chosen))
        if value:
            return value, "mob_chromosome"
    voting = [t for t in calls_by_tool if vote_family(t, families, set(calls_by_tool)) is not None]
    chosen = [c for c in contigs if voting and all(calls_by_tool[t].get(c) == "not_plasmid" for t in voting)]
    value = copy_number.weighted_median(pairs(chosen))
    return (value, "no_tool_called_plasmid") if value else (None, "not_assessed")


# ---- one contig --------------------------------------------------------------------------------------------------------------------------------------------

def vote_family(tool, families, eligible):
    """The evidence family a tool's call counts for in this isolate, or None when it adds none. An independent tool counts for its family. A dependent tool repeats the tools it
    depends on, so it adds nothing when any of them could assess the isolate; when none could (PlasmidEC run without RFPlasmid, PlaScope and Platon), it counts as one
    family of its own. A dependent tool with no recorded parents (gplas2_external, whose seed is not recorded yet) never counts."""
    info = families.get(tool)
    if info is None:
        return None
    if info["vote"] == "independent":
        return info["family"]
    if info["vote"] == "dependent" and info["depends_on"] and not any(p in eligible for p in info["depends_on"]):
        return info["family"]
    return None


def family_calls(contig, calls_by_tool, families):
    """({family: 'plasmid' | 'not_plasmid'}, {dependent tools that called it plasmid}). A family's call is the strict majority of its independent tools that assessed the contig
    (a tie is 'not_plasmid'). A dependent tool counts only when none of its parents assessed the contig (vote_family); a reference or excluded tool is not a vote."""
    per_family = defaultdict(list)
    dependent = set()
    eligible = set(calls_by_tool)
    for tool, calls in calls_by_tool.items():
        call = calls.get(contig)
        info = families.get(tool)
        if info is None or call in (None, "filtered_out", "not_assessed"):
            continue
        family = vote_family(tool, families, eligible)
        if family is not None:
            per_family[family].append(call == "plasmid")
        elif info["vote"] == "dependent" and call == "plasmid":
            dependent.add(tool)
    return {fam: ("plasmid" if sum(v) * 2 > len(v) else "not_plasmid") for fam, v in per_family.items()}, dependent


def assign_tier(facts, rules):
    """(tier, rule_id, reason) from the facts of one contig. A pure function of its inputs.
    facts: fams_plasmid (set), fams_eligible (set), length, depth_ratio (float or None), rep_state ('present'|'absent'|'not_assessed'), cargo (loci on it, or None),
    incompatible_bins (bool)."""
    plasmid, eligible = facts["fams_plasmid"], facts["fams_eligible"]
    n_p, n_e = len(plasmid), len(eligible)
    n_not = n_e - n_p
    if n_p == 0:
        return "", "R0_no_family_majority", "a tool called it plasmid, but no independent family's majority did (a tie inside a family is read as not plasmid)"
    if n_p >= 2 and n_p <= n_not:
        return "3", "R3_conflict", f"{n_p} of {n_e} independent families call it plasmid, {n_not} do not"
    if n_p >= 2:
        if facts["incompatible_bins"]:
            return "2", "R1_incompatible_bins", "the bins of the tools that placed it barely overlap"
        return "1", "R1_agreement", f"{n_p} of {n_e} independent families call it plasmid"
    ratio, length, rules_low, rules_high = facts["depth_ratio"], facts["length"], rules["chromosomal_depth_low"], rules["chromosomal_depth_high"]
    if facts["cargo"]:
        return "2", "R2_single_family_cargo", "one family called it and it carries an insertion sequence or AMR gene"
    if length < rules["short_repeat_max_length"] and ratio is not None and ratio >= rules["repeat_depth_ratio"]:
        return "2", "R2_short_repeat_like", "one family called it; it is short and deeper than the chromosome, as a repeat is"
    if ratio is None:
        return "2", "R2_single_family", "one family called it; depth not assessed, so a chromosomal outlier cannot be told"
    if rules_low <= ratio <= rules_high and facts["rep_state"] == "absent":
        return "3", "R3_likely_chromosomal", "one family called it at chromosomal depth and MOB-recon found no replicon or relaxase on it" + ("" if facts["cargo"] == 0 else "; insertion sequences and AMR genes not assessed")
    why = "replicon evidence not assessed" if facts["rep_state"] == "not_assessed" else "depth is not chromosomal" if not rules_low <= ratio <= rules_high else "it carries a replicon or relaxase hit"
    return "2", "R2_single_family", f"one family called it; {why}"


def _rep_state(contig, mob):
    if mob is None or contig not in mob:
        return "not_assessed"
    return "present" if (mob[contig]["rep"] or mob[contig]["relaxase"]) else "absent"


def _components(contigs_in, bins_by_tool):
    """Union-find over the contigs that share a bin of any tool: the agreed core a rule is judged on."""
    parent = {c: c for c in contigs_in}

    def find(c):
        while parent[c] != c:
            parent[c] = parent[parent[c]]
            c = parent[c]
        return c
    for bins in bins_by_tool.values():
        for members in bins.values():
            inside = [c for c in members if c in parent]
            for other in inside[1:]:
                parent[find(other)] = find(inside[0])
    groups = defaultdict(list)
    for c in contigs_in:
        groups[find(c)].append(c)
    return list(groups.values())


def _incompatible(contig, memberships, jaccard, floor):
    """True when two tools placed the contig in bins that overlap by less than `floor` (length-weighted Jaccard)."""
    placed = memberships.get(contig, [])
    for i, a in enumerate(placed):
        for b in placed[i + 1:]:
            if a[0] == b[0]:
                continue
            value = jaccard.get(frozenset((a, b)))
            if value is not None and value < floor:
                return True
    return False


def contig_rows(sample, contigs, calls_by_tool, bins_by_tool, families, rules, mob, loci, labels, overlap):
    """(rows, tiers {contig: tier}, chromosome depth info). One row per contig that at least one tool called plasmid. loci: {contig: (amr, is)} or None."""
    depth_value, depth_source = chromosome_depth(contigs, mob, calls_by_tool, families)
    jaccard = {frozenset(((r["tool_a"], r["bin_a"]), (r["tool_b"], r["bin_b"]))): float(r["jaccard_bp"]) for r in overlap if r["bin_a"] and r["bin_b"]}
    memberships = defaultdict(list)
    for tool, bins in bins_by_tool.items():
        for bin_id, members in bins.items():
            for c in members:
                memberships[c].append((tool, bin_id))
    work = {}
    for contig, info in contigs.items():
        if info["length"] < rules["min_contig_length"]:
            continue
        calls = {t: v.get(contig) for t, v in calls_by_tool.items()}
        if not any(v == "plasmid" for v in calls.values()):
            continue
        by_family, dependent = family_calls(contig, calls_by_tool, families)
        plasmid_f = {f for f, v in by_family.items() if v == "plasmid"}
        ratio = (info["depth"] / depth_value) if (depth_value and info.get("depth") is not None) else None
        found = (loci or {}).get(contig)
        cargo = None if found is None else sum(v for v in found if isinstance(v, int))
        facts = {"fams_plasmid": plasmid_f, "fams_eligible": set(by_family), "length": info["length"], "depth_ratio": ratio, "rep_state": _rep_state(contig, mob),
                 "cargo": cargo, "incompatible_bins": _incompatible(contig, memberships, jaccard, rules["bin_incompatible_jaccard"])}
        work[contig] = (facts, by_family, dependent, calls, ratio, found)
    tiers = {c: assign_tier(w[0], rules) for c, w in work.items()}
    # rule 1, second half: the agreed core must hold a replicon or relaxase hit from MOB-recon
    candidates = [c for c, t in tiers.items() if t[1] == "R1_agreement"]
    for group in _components(candidates, bins_by_tool):
        states = {_rep_state(c, mob) for c in group}
        if "present" in states:
            continue
        if states == {"not_assessed"}:
            for c in group:
                tiers[c] = ("1", "R1_agreement", tiers[c][2] + "; replicon evidence not assessed (no MOB-recon report for it)")
            continue
        for c in group:
            tiers[c] = ("2", "R1_no_rep_in_core", "agreed by independent families, but no contig of the agreed core holds a replicon or relaxase hit")
    rows = []
    for contig in sorted(work):
        facts, by_family, dependent, calls, ratio, found = work[contig]
        tier, rule_id, reason = tiers[contig]
        info = mob.get(contig) if mob else None
        rows.append({"sample": sample, "contig": contig, "length": contigs[contig]["length"],
                     "depth": "" if contigs[contig].get("depth") is None else f"{contigs[contig]['depth']:.4f}",
                     "depth_ratio_to_chromosome": "" if ratio is None else f"{ratio:.4f}",
                     "mob_assignment": ("" if info is None else (info["cluster"] or info["molecule"] or "unassigned")),
                     "mob_rep_type": "" if info is None else info["rep"], "mob_relaxase_type": "" if info is None else info["relaxase"],
                     "tools_plasmid": ";".join(sorted(t for t, v in calls.items() if v == "plasmid")),
                     "tools_not_plasmid": ";".join(sorted(t for t, v in calls.items() if v == "not_plasmid")),
                     "dependent_tools_plasmid": ";".join(sorted(dependent)),
                     "families_plasmid": ";".join(sorted(facts["fams_plasmid"])), "families_not_plasmid": ";".join(sorted(set(by_family) - facts["fams_plasmid"])),
                     "n_families_plasmid": len(facts["fams_plasmid"]), "n_families_eligible": len(facts["fams_eligible"]),
                     "bins": ";".join(f"{t}:{b}" for t, b in memberships.get(contig, [])),
                     "amr_loci": "" if found is None else found[0], "is_loci": "" if found is None else found[1],
                     "truth_label": (labels or {}).get(contig, {}).get("label", ""),
                     "tier": tier, "rule_id": rule_id, "reason": reason,
                     "final_assignment": "conflict" if rule_id == "R3_conflict" else FINAL.get(tier, ""), "status": "ok"})
    return rows, {c: t[0] for c, t in tiers.items()}, {"chromosome_depth": depth_value, "chromosome_depth_source": depth_source}


# ---- bins: how the tools' bins compare, and what looks merged or fragmented -----------------------------------------------------------------------------

def _mean_depth(members, contigs):
    pairs = [(contigs[c]["depth"], contigs[c]["length"]) for c in members if contigs[c].get("depth") is not None]
    total = sum(w for _, w in pairs)
    return sum(v * w for v, w in pairs) / total if total else None


def bin_rows(sample, contigs, bins_by_tool, families, rules, mob, tiers, overlap, sizes=None):
    """One row per bin of each tool that groups contigs. sizes (config/replicon_typical_size.tsv): when given, a MOB-style bin that spans several graph bins is checked against the
    typical size of its replicon family, which can confirm or withhold the suggestion. diagnostic: database_over_merge (one MOB-style bin spans two or more graph bins of different depth) or
    graph_fragmentation (it spans two or more graph bins of similar depth and one replicon type). Diagnostics only: nothing is split or merged."""
    rows = {}
    for tool, bins in bins_by_tool.items():
        for bin_id, members in bins.items():
            counts = defaultdict(int)
            for c in members:
                counts[tiers.get(c, "")] += 1
            reps = sorted({mob[c]["rep"] for c in members if mob and c in mob and mob[c]["rep"]})
            depth = _mean_depth(members, contigs)
            rows[(tool, bin_id)] = {"sample": sample, "tool": tool, "bin": bin_id, "contigs": len(members), "bp": sum(contigs[c]["length"] for c in members),
                                    "mean_depth": "" if depth is None else f"{depth:.4f}", "mob_rep_types": ";".join(reps), "tier1_contigs": counts["1"], "tier2_contigs": counts["2"],
                                    "tier3_contigs": counts["3"], "best_partner": "", "best_jaccard": "", "diagnostic": "", "diagnostic_with": "", "suggested_resolution": "",
                                    "size_family": "", "size_range_bp": "", "size_check": "", "status": "ok", "_depth": depth, "_reps": reps}
    best = {}
    edges = defaultdict(list)
    for r in overlap:
        if not (r["bin_a"] and r["bin_b"]):
            continue
        a, b, j = (r["tool_a"], r["bin_a"]), (r["tool_b"], r["bin_b"]), float(r["jaccard_bp"])
        for x, y in ((a, b), (b, a)):
            edges[x].append((y, j, int(r["shared_bp"])))
            if j > best.get(x, (None, -1))[1]:
                best[x] = (y, j)
    for key, (partner, j) in best.items():
        if key in rows:
            rows[key]["best_partner"] = f"{partner[0]}:{partner[1]}"
            rows[key]["best_jaccard"] = f"{j:.6f}"
    for key, row in rows.items():
        if families.get(key[0], {}).get("family") != "mob_database":
            continue
        by_tool = defaultdict(list)
        for partner, _, shared in edges.get(key, []):
            if shared >= rules["fragment_min_share"] * row["bp"]:
                by_tool[partner[0]].append(partner)
        for other, partners in sorted(by_tool.items()):
            if len(partners) < 2:
                continue
            depths = [rows[p]["_depth"] for p in partners if rows[p]["_depth"]]
            ratio = (max(depths) / min(depths)) if len(depths) == len(partners) and min(depths) > 0 else None
            row["size_family"], row["size_range_bp"], row["size_check"] = size_check(row["bp"], row["_reps"], sizes)
            if ratio is not None and ratio >= rules["split_depth_ratio"]:
                row["diagnostic"], row["suggested_resolution"] = "database_over_merge", "split_per_graph_bin"
                if row["size_check"] == "above_range":
                    row["suggested_resolution"] += " (size above the replicon's range supports it)"
            elif ratio is not None and len(row["_reps"]) <= 1:
                row["diagnostic"], row["suggested_resolution"] = "graph_fragmentation", "merge_graph_bins"
                if row["size_check"] in ("below_range", "above_range"):
                    row["suggested_resolution"] = f"none: the merged size is {row['size_check'].replace('_', ' ')} of {row['size_family']} plasmids"
                elif row["size_check"] == "in_range":
                    row["suggested_resolution"] += " (merged size is inside the replicon's range)"
            else:
                row["diagnostic"], row["suggested_resolution"] = "spans_several_graph_bins", "none: depth or replicon evidence cannot say"
            row["diagnostic_with"] = ";".join(f"{p[0]}:{p[1]}" for p in partners)
            break
    out = []
    for row in rows.values():
        out.append({k: v for k, v in row.items() if not k.startswith("_")})
    return sorted(out, key=lambda r: (r["tool"], r["bin"]))
