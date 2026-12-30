#!/usr/bin/env python3
"""
pefr_audit.py -- the evidence-fusion audit of a predicted plasmid, for an isolate that has no reference (PEFR, docs/PEFR.md).

It does not predict, rebuild or rank anything. It reads the evidence PlasBench has already written (benchmark.reference_free_evidence.tsv, the consensus table, and the
posterior-graph switches when that track ran) and says, for each tool's prediction and for six separate claims, what that evidence supports, contradicts or leaves open:

  sequence_supported   the bases of the prediction exist in the reads
  plasmid_derived      the sequence is plasmid and not chromosome or an artefact (markers; a warning, never a verdict)
  molecule_membership  the pieces of one bin belong to one molecule (depth and agreement)
  structure_order      the order of the pieces is what the reads show
  circular_closure     the ends join
  cargo_context        AMR genes or insertion sequences on it are placed by more than one tool

Each claim is a state, never a number: contradicted, supported, prior_only, shared_only, neutral or not_measured. Observations are grouped in evidence FAMILIES (reads,
graph, annotation, ...) because several observations of one family are not several votes (mapping and k-mer support both come from the same reads). A family supports a
claim only if every threshold row supports it (a marker family if any marker is found), and contradicts it if any row contradicts it. Only a family of observations
(role data) can make a claim `supported`; annotation priors and agreement between tools alone give prior_only and shared_only; contradicting evidence counts whatever its
role. The thresholds are in config/pefr_rules.tsv, are EXPERIMENTAL and UNCALIBRATED, and the file's SHA-256 is recorded with every result.

Two statements about independence are kept apart. `tool_uses_evidence` says whether the tool's own method uses the evidence (yes, no or unknown: unknown is never read as
independent). `independent_support` is yes only when a supporting family comes from data other than the reads the assembly was built from (a spanning technology or a
second library, or reads declared independent with --independent-reads) and the tool does not use it; checking a prediction against the reads that built the assembly is
internal consistency, and is labelled so (caveat `internal_consistency`).

Tables beside the evidence (prefix.pefr_*.tsv) and benchmark.pefr.provenance.json:

  pefr_claims           sample, tool, claim, state, families_*, tool_uses_evidence, independent_support, orthogonal_validation, threshold_stable, basis, caveats, status
  pefr_identifiability  sample, producer, state (resolved, supported_not_unique, not_identifiable, not_assessed), switches, abstained, reason, status
  pefr_alternatives     sample, tool, alternative, because: explanations the evidence leaves open (chromosomal segment, repeat-ambiguous path, fusion, integrated element, novel)
  pefr_next_steps       sample, tool, step, because: the evidence that would settle what is left open
  pefr_ablation         sample, tool, claim, dropped_family, state_full, state_without, changed
  pefr_sensitivity      rule_id, claim, factor, predictions_assessed, predictions_changed, changed: what moving a threshold by 10 % does

Nothing here is calibrated, and no scorer, ranking or recommender reads these tables. hidden_reference_validation.py adds each claim as a metric of its own, so the states
meet the same registered test as every other reference-free metric. A blank value is "not measured", never zero.

  pefr_audit.py --results-dir results --out-prefix results/benchmark
  pefr_audit.py --evidence benchmark.reference_free_evidence.tsv --consensus benchmark.reference_free_consensus.tsv --out-prefix out/benchmark
"""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pefr_guard import guarded, positive_int  # noqa: E402
from plasbench_common import number, read_tsv_rows  # noqa: E402

RULES_FILE = Path(__file__).resolve().parent.parent / "config" / "pefr_rules.tsv"
CLAIMS = ("sequence_supported", "plasmid_derived", "molecule_membership", "structure_order", "circular_closure", "cargo_context")
ROLES = ("data", "prior", "shared")
ORIGINS = ("same_reads", "sequence_only", "tool_outputs", "separate_data")
KINDS = ("low", "high", "presence_support", "presence_contradict", "closed_ratio")
STATES = ("contradicted", "supported", "prior_only", "shared_only", "neutral", "not_measured")
STATE_RANK = {"contradicted": 0, "neutral": 1, "shared_only": 2, "prior_only": 3, "supported": 4}
IDENTIFIABILITY = ("resolved", "supported_not_unique", "not_identifiable", "not_assessed")
REFERENCE_PRODUCER = "plasbench-flow-reference"
GRAPH_PRODUCER = "plasbench-pefr-graph"
EXTRA_SUFFIXES = (".pefr_extra_evidence.tsv", ".pefr_orthogonal_evidence.tsv", ".pefr_encoder_evidence.tsv")      # evidence beside the reference-free table, in its format
GRAPH_IDENT_SUFFIX = ".pefr_graph_identifiability.tsv"
IDENT_ORDER = ("not_identifiable", "supported_not_unique", "resolved")      # the most cautious reading wins
DEFAULT_MAP_PAIRS, DEFAULT_KMER_PAIRS = 500000, 200000
DEFAULT_PERTURB = 0.10

CLAIM_FIELDS = ["sample", "tool", "claim", "state", "families_supporting", "families_contradicting", "families_neutral", "tool_uses_evidence", "independent_support",
                "orthogonal_validation", "threshold_stable", "basis", "caveats", "status"]
IDENTIFIABILITY_FIELDS = ["sample", "producer", "state", "switches", "abstained", "reason", "status"]
ALTERNATIVE_FIELDS = ["sample", "tool", "alternative", "because"]
STEP_FIELDS = ["sample", "tool", "step", "because"]
ABLATION_FIELDS = ["sample", "tool", "claim", "dropped_family", "state_full", "state_without", "changed"]
SENSITIVITY_FIELDS = ["rule_id", "claim", "factor", "predictions_assessed", "predictions_changed", "changed"]


class RuleError(ValueError):
    pass


def load_rules(path=RULES_FILE):
    """[rule dict] from the rules file, every row checked; raises RuleError that names the row."""
    rules, seen = [], set()
    for row in read_tsv_rows(path):
        rid = (row.get("rule_id") or "").strip()
        where = f"{path}: rule {rid or '?'}"
        if not rid or rid in seen:
            raise RuleError(f"{where}: the id is empty or repeated")
        seen.add(rid)
        for key, allowed in (("claim", CLAIMS), ("role", ROLES), ("origin", ORIGINS), ("kind", KINDS)):
            if row.get(key) not in allowed:
                raise RuleError(f"{where}: unknown {key} {row.get(key)!r}")
        if not row["family"] or not row["category"] or not row["metric"]:
            raise RuleError(f"{where}: family, category and metric are all required")
        thresholds = {}
        for key in ("support", "contradict"):
            text = (row.get(key) or "").strip()
            thresholds[key] = None if text == "" else number(text)
            if text != "" and (thresholds[key] is None or thresholds[key] != thresholds[key] or thresholds[key] in (float("inf"), float("-inf"))):
                raise RuleError(f"{where}: {key} {text!r} is not a finite number")
        if row["kind"] in ("low", "high", "closed_ratio") and thresholds["support"] is None and thresholds["contradict"] is None:
            raise RuleError(f"{where}: a {row['kind']} rule needs at least one threshold")
        s, c = thresholds["support"], thresholds["contradict"]
        if s is not None and c is not None:
            # contradiction is tested first, so a support threshold on the wrong side of it can never fire: refuse the row instead of letting it be silently dead
            if row["kind"] == "low" and not s < c or row["kind"] in ("high", "closed_ratio") and not s > c:
                raise RuleError(f"{where}: support {s} must be {'below' if row['kind'] == 'low' else 'above'} contradict {c} for a {row['kind']} rule")
        rules.append({**row, "support_at": thresholds["support"], "contradict_at": thresholds["contradict"]})
    families = {}
    for rule in rules:
        mine = (rule["role"], rule["origin"])
        if families.setdefault((rule["claim"], rule["family"]), mine) != mine:
            raise RuleError(f"{path}: family {rule['family']} has two roles or origins under claim {rule['claim']}")
    return rules


def signal(rule, value):
    """+1 supports, 0 neutral, -1 contradicts; None when value is not a number."""
    if value is None:
        return None
    kind, sup, con = rule["kind"], rule["support_at"], rule["contradict_at"]
    if kind == "presence_support":
        return 1 if value > 0 else 0
    if kind == "presence_contradict":
        return -1 if value > 0 else 0
    if kind == "low":
        if con is not None and value >= con:
            return -1
        return 1 if sup is not None and value <= sup else 0
    if con is not None and value <= con:     # high and closed_ratio: bigger is better
        return -1
    return 1 if sup is not None and value >= sup else 0


def movable_threshold(value):
    """A threshold that can be moved: a share or a measure, not a whole number. 0, 1, 2 ... are boundaries of counts and shares (none, at least one, all) and stay put."""
    return value is not None and not float(value).is_integer()


def perturbed(rules, factor, only=None):
    """A copy of the rules with every movable threshold multiplied by factor; only: rule ids to change, or None for all."""
    out = []
    for rule in rules:
        copy = dict(rule)
        if only is None or rule["rule_id"] in only:
            for key in ("support_at", "contradict_at"):
                if movable_threshold(copy[key]):
                    copy[key] = copy[key] * factor
        out.append(copy)
    return out


# ---- reading the evidence -------------------------------------------------------------------------------------------------------------------------------------

def index_evidence(rows):
    """{(sample, tool): {(category, metric): row}}; tool is "" for a property of the isolate."""
    out = {}
    for row in rows:
        out.setdefault((row.get("sample", ""), row.get("tool", "")), {})[(row.get("category", ""), row.get("metric", ""))] = row
    return out


def cargo_rows(consensus):
    """{(sample, tool): {"cargo_contigs": n, "cargo_single_tool_contigs": n, "annotated": bool}} from the consensus table."""
    out = {}
    for row in consensus:
        sample = row.get("sample", "")
        amr, isn = number(row.get("amr_loci")), number(row.get("is_loci"))
        for tool in (row.get("tools_assigning") or "").split(";"):
            if not tool:
                continue
            entry = out.setdefault((sample, tool), {"cargo_contigs": 0, "cargo_single_tool_contigs": 0, "annotated": False})
            if amr is None and isn is None:
                continue
            entry["annotated"] = True
            if (amr or 0) > 0 or (isn or 0) > 0:
                entry["cargo_contigs"] += 1
                if row.get("agreement_class") == "single_tool":
                    entry["cargo_single_tool_contigs"] += 1
    return out


SHARE_WORDS = ("fraction", "share", "completeness", "dissimilarity")


def in_domain(metric, value):
    """Can this number be a measurement of this metric? Finite and not negative always; a fraction, share, completeness or dissimilarity also not above 1. A NaN or infinity (1e999 parses as one),
    a negative depth or a completeness of 5 is a fault in a table, not evidence: left in, an infinity on a "high is good" metric would clear its support threshold."""
    if value is None or value != value or value in (float("inf"), float("-inf")) or value < 0:
        return False
    if any(w in metric for w in SHARE_WORDS) and value > 1 + 1e-9:
        return False
    return True


def observed(rule, evidence, cargo):
    """(value or None, evidence row or None, status text) for one rule."""
    category, metric = rule["category"], rule["metric"]
    if category == "cargo":
        if cargo is None or not cargo["annotated"] or cargo["cargo_contigs"] == 0:
            return None, None, "no_cargo_on_placed_contigs" if cargo and cargo["annotated"] else "no_annotation"
        return float(cargo[metric]), {"tool_uses_same_evidence": "yes"}, "ok"      # agreement between tools is circular for every tool
    if metric == "bins_closed/bins_assessed":
        assessed, closed = evidence.get((category, "bins_assessed")), evidence.get((category, "bins_closed"))
        if not assessed or not closed:
            return None, assessed or closed, "not_measured"
        a, c = number(assessed.get("value")), number(closed.get("value"))
        if a is None or c is None or a <= 0:
            return None, assessed, assessed.get("status") or "not_measured"
        if not (in_domain("count", a) and in_domain("count", c)) or c > a:
            return None, assessed, "invalid_value"
        return c / a, assessed, "ok"
    row = evidence.get((category, metric))
    if row is None:
        return None, None, "not_measured"
    value = number(row.get("value"))
    if value is not None and not in_domain(metric, value):
        return None, row, "invalid_value"
    return value, row, "ok" if value is not None else (row.get("status") or "not_measured")


def evaluate(rules, evidence, cargo):
    """({(claim, family): {"role", "origin", "signal", "uses", "rows": [(rule_id, value, signal)]}}, {(claim, rule_id): status})."""
    families, statuses = {}, {}
    for rule in rules:
        value, row, status = observed(rule, evidence, cargo)
        statuses[(rule["claim"], rule["rule_id"])] = status
        sig = signal(rule, value)
        if sig is None:
            continue
        entry = families.setdefault((rule["claim"], rule["family"]), {"role": rule["role"], "origin": rule["origin"], "rows": [], "flags": [], "kinds": []})
        entry["rows"].append((rule["rule_id"], value, sig))
        entry["kinds"].append("presence" if rule["kind"] == "presence_support" else ("threshold" if rule["support_at"] is not None else "guard"))
        entry["flags"].append((row or {}).get("tool_uses_same_evidence") or "unknown")
    for entry in families.values():
        sigs = [s for _, _, s in entry["rows"]]
        by_kind = {k: [s for s, kind in zip(sigs, entry["kinds"]) if kind == k] for k in ("threshold", "presence", "guard")}
        # A guard row (no support threshold, or a marker whose presence contradicts) can only contradict: being fine never supports and never blocks support.
        # A threshold row must all support; a presence row (a marker) supports if any is found, because the absence of one marker proves nothing.
        capable = by_kind["threshold"] + by_kind["presence"]
        supports = bool(capable) and all(x == 1 for x in by_kind["threshold"]) and (not by_kind["presence"] or any(x == 1 for x in by_kind["presence"]))
        entry["signal"] = -1 if -1 in sigs else (1 if supports else 0)
        flags = entry["flags"]
        entry["uses"] = "no" if all(f == "no" for f in flags) else ("yes" if "yes" in flags else "unknown")
    return families, statuses


def claim_state(families, claim, drop=()):
    """(state, supporting, contradicting, neutral) for one claim, leaving out the families named in drop."""
    present = {fam: e for (c, fam), e in families.items() if c == claim and fam not in drop}
    if not present:
        return "not_measured", [], [], []
    supporting = sorted(f for f, e in present.items() if e["signal"] == 1)
    contradicting = sorted(f for f, e in present.items() if e["signal"] == -1)
    neutral = sorted(f for f, e in present.items() if e["signal"] == 0)
    if contradicting:
        return "contradicted", supporting, contradicting, neutral
    for role, state in (("data", "supported"), ("prior", "prior_only"), ("shared", "shared_only")):
        if any(present[f]["role"] == role for f in supporting):
            return state, supporting, contradicting, neutral
    return "neutral", supporting, contradicting, neutral


def basis_text(families, claim):
    parts = []
    for (c, fam), entry in sorted(families.items()):
        if c != claim:
            continue
        mark = {1: "+", 0: "=", -1: "-"}[entry["signal"]]
        parts.append(f"{fam}{mark}(" + ",".join(f"{rid}={v:.4g}" for rid, v, _ in entry["rows"]) + ")")
    return " ".join(parts)


def read_cap_caveat(isolate, caps):
    """reads_capped(...) only when a check stopped at its cap; reads_cap_unknown when the table does not say (an older table); nothing when every read was used."""
    capped = [number((isolate.get(("isolate", k)) or {}).get("value")) for k in ("map_pairs_capped", "kmer_pairs_capped")]
    if capped[0] is None and capped[1] is None:
        return f"reads_cap_unknown(at most map={caps[0]},kmer={caps[1]} pairs)"
    if any(capped):
        return f"reads_capped(map={caps[0]},kmer={caps[1]})"
    return ""


def caveats_for(claim, evidence, isolate, families, caps, independent_reads):
    out = []
    statuses = {(r.get("category"), r.get("status")) for r in evidence.values()}
    if claim in ("structure_order", "circular_closure"):
        if ("graph_closure", "no_graph") in statuses:
            out.append("no_graph")
        if ("graph_closure", "not_applicable_not_assembly_contigs") in statuses or ("agreement", "not_applicable_not_assembly_contigs") in statuses:
            out.append("not_assembly_contigs")
    if ("read_mapping", "no_prediction") in statuses or ("kmer_support", "no_prediction") in statuses:
        out.append("no_prediction")
    mine = {f: e for (c, f), e in families.items() if c == claim}
    if any(e["origin"] == "same_reads" for e in mine.values()) and not independent_reads:
        out.append("internal_consistency")
    if (claim, "reads") in families:
        cap = read_cap_caveat(isolate, caps)
        if cap:
            out.append(cap)
    if any(e["uses"] == "yes" for e in mine.values()):
        out.append("tool_uses_this_evidence")
    return out


def independence(families, claim, supporting, independent_reads):
    """(tool_uses_evidence, independent_support) for a claim: yes, no or unknown. Unknown is never read as independent, and the reads that built the assembly are not independent of it."""
    mine = [families[(claim, f)] for f in supporting if families[(claim, f)]["role"] == "data"]
    if not mine:
        return "", ""
    uses = "no" if all(e["uses"] == "no" for e in mine) else ("yes" if all(e["uses"] == "yes" for e in mine) else "unknown")
    verdicts = []
    for e in mine:
        separate = e["origin"] == "separate_data" or (e["origin"] == "same_reads" and independent_reads)
        verdicts.append("no" if not separate or e["uses"] == "yes" else ("yes" if e["uses"] == "no" else "unknown"))
    return uses, ("yes" if "yes" in verdicts else ("unknown" if "unknown" in verdicts else "no"))


def states_of(rules, evidence, cargo):
    families, _ = evaluate(rules, evidence, cargo)
    return {claim: claim_state(families, claim)[0] for claim in CLAIMS}


def stability(rules, evidence, cargo, base, delta):
    """{claim: "yes" | "no"}: does the state stay the same when the claim's thresholds are moved by delta, jointly and one rule at a time? {} when delta is 0."""
    if not delta:
        return {}
    stable = {c: "yes" for c in CLAIMS}
    movable = [r for r in rules if movable_threshold(r["support_at"]) or movable_threshold(r["contradict_at"])]
    for factor in (1 - delta, 1 + delta):
        for claim in CLAIMS:
            groups = [{r["rule_id"] for r in movable if r["claim"] == claim}] + [{r["rule_id"]} for r in movable if r["claim"] == claim]
            for only in groups:
                if only and states_of(perturbed(rules, factor, only), evidence, cargo)[claim] != base[claim]:
                    stable[claim] = "no"
    return stable


def audit_one(sample, tool, rules, evidence, isolate, cargo, caps, independent_reads=False, delta=DEFAULT_PERTURB):
    families, statuses = evaluate(rules, evidence, cargo)
    base = {claim: claim_state(families, claim)[0] for claim in CLAIMS}
    stable = stability(rules, evidence, cargo, base, delta)
    claim_rows, ablation_rows = [], []
    for claim in CLAIMS:
        state, sup, con, neu = claim_state(families, claim)
        uses, independent = independence(families, claim, sup, independent_reads) if state == "supported" else ("", "")
        orth = ""
        if claim == "circular_closure":
            orth = "yes" if (claim, "orthogonal") in families and families[(claim, "orthogonal")]["signal"] == 1 else "not_supplied"
        if state == "not_measured":
            reason = sorted({v for (c, _), v in statuses.items() if c == claim and v != "ok"})
            status = reason[0] if reason else "not_measured"
        else:
            status = "ok"
        claim_rows.append({"sample": sample, "tool": tool, "claim": claim, "state": state, "families_supporting": ";".join(sup), "families_contradicting": ";".join(con),
                           "families_neutral": ";".join(neu), "tool_uses_evidence": uses, "independent_support": independent, "orthogonal_validation": orth,
                           "threshold_stable": stable.get(claim, "") if state != "not_measured" else "", "basis": basis_text(families, claim),
                           "caveats": ";".join(caveats_for(claim, evidence, isolate, families, caps, independent_reads)), "status": status})
        for fam in sorted({f for (c, f) in families if c == claim}):
            without = claim_state(families, claim, drop=(fam,))[0]
            ablation_rows.append({"sample": sample, "tool": tool, "claim": claim, "dropped_family": fam, "state_full": state, "state_without": without,
                                  "changed": "yes" if without != state else "no"})
    return claim_rows, ablation_rows, base, families


# ---- identifiability --------------------------------------------------------------------------------------------------------------------------------------------

def identifiability(status_rows, switch_rows, samples):
    """One row per (sample, producer): resolved, supported_not_unique, not_identifiable or not_assessed, from the posterior-graph track's own tables."""
    out, by_key, seen = [], {}, set()
    for row in switch_rows:
        by_key.setdefault((row.get("sample", ""), row.get("producer", "")), []).append(row)
    for row in status_rows:
        key = (row.get("sample", ""), row.get("producer", ""))
        if key in seen:
            continue
        seen.add(key)
        switches = by_key.get(key, [])
        n, abstained = len(switches), sum(1 for s in switches if (s.get("abstain") or "").lower() in ("true", "yes", "1"))
        status = row.get("status", "")
        if status not in ("written", "scored"):
            state, reason = "not_assessed", status or "no_status"
        elif any(s.get("quality") == "unreliable" for s in switches) or row.get("quality") == "unreliable":
            state, reason = "not_assessed", "sampler_unreliable: enumeration truncated or chains disagree; the abstentions are not evidence of identifiability"
        elif n == 0 or abstained == 0:
            state, reason = "resolved", "no switch the data leave open" if n else "the graph has no switch"
        elif abstained == n:
            state, reason = "not_identifiable", "every switch is one the data cannot settle"
        else:
            state, reason = "supported_not_unique", f"{abstained} of {n} switches the data cannot settle"
        out.append({"sample": key[0], "producer": key[1], "state": state, "switches": n, "abstained": abstained, "reason": reason, "status": status})
    for sample in sorted(samples):
        if not any(r["sample"] == sample for r in out):
            out.append({"sample": sample, "producer": REFERENCE_PRODUCER, "state": "not_assessed", "switches": "", "abstained": "",
                        "reason": "the posterior-graph track did not run for this sample (RUN_POSTERIOR_GRAPH=1 and an assembly_graph.gfa are needed)", "status": "not_run"})
    return sorted(out, key=lambda r: (r["sample"], r["producer"]))


# ---- alternatives and next steps --------------------------------------------------------------------------------------------------------------------------------

def rule_signals(families):
    return {rid: (value, sig) for entry in families.values() for rid, value, sig in entry["rows"]}


def alternatives(families, ident_state, ident_note):
    """[(alternative, because)]: the explanations the evidence leaves open, each with the observations behind it. Hypotheses, not findings."""
    sig, out = rule_signals(families), []
    show = lambda ids: ", ".join(f"{i}={sig[i][0]:.4g}" for i in ids if i in sig)
    against = lambda ids: [i for i in ids if i in sig and sig[i][1] == -1]
    open_graph = ident_state in ("supported_not_unique", "not_identifiable")
    marker, uneven = against(("mem_rrna", "mem_core")), against(("mem_depth_spread",))
    if marker or uneven:
        out.append(("chromosomal_segment", "a universal marker or ribosomal RNA, or a very uneven depth across the bin's contigs: " + show(marker + uneven)))
    repeat = against(("str_collapsed", "str_excess"))
    if repeat or open_graph:
        parts = ([f"k-mers held more or fewer times than the reads show: {show(repeat)}"] if repeat else []) + (
            [f"the assembly graph has switches the data cannot settle ({ident_note})"] if open_graph else [])
        out.append(("repeat_ambiguous_path", "; ".join(parts)))
    joins = against(("str_discordant", "str_low_windows", "str_depth_spread"))
    if joins or uneven:
        out.append(("fusion_of_replicons_or_chimeric_join", "discordant pairs, a drop in depth or an uneven depth along the prediction: " + show(joins + uneven)))
    if any(sig.get(i, (0, 0))[1] == 1 for i in ("mem_replicon", "mem_relaxase")) and marker:
        out.append(("integrated_element", "a replicon or relaxase marker beside a chromosomal marker: " + show(["mem_replicon", "mem_relaxase"] + marker)))
    if all(sig.get(i, (0, 0))[1] == 1 for i in ("seq_uncovered", "seq_kmer_unsupported")) and not marker and not any(
            sig.get(i, (0, 0))[1] == 1 for i in ("mem_replicon", "mem_relaxase")):
        out.append(("novel_or_unplaced_sequence", "the reads support the sequence but no replicon, relaxase or chromosomal marker places it"))
    return out


def next_steps(states, ident_state, ident_switches):
    """[(step, because)] in a fixed order: the evidence that would settle what is left open."""
    steps = []
    if states["sequence_supported"] == "contradicted":
        steps.append(("deeper_short_reads_or_an_independent_library", "bases or k-mers of the prediction are not supported by the reads"))
    if states["structure_order"] == "contradicted":
        steps.append(("inspect_the_junctions_then_span_them_with_long_reads", "the reads disagree with the order of the pieces (discordant pairs, depth drops, collapsed or duplicated k-mers)"))
    if states["plasmid_derived"] == "contradicted":
        steps.append(("check_for_chromosomal_sequence_in_the_prediction", "ribosomal RNA or a universal marker points away from a plasmid"))
    if states["molecule_membership"] == "contradicted":
        steps.append(("check_whether_the_bin_merges_molecules_of_different_depth", "the contigs of the bin differ a lot in depth"))
    if not any(states[c] == "contradicted" for c in ("plasmid_derived", "molecule_membership")) and any(
            states[c] in ("prior_only", "shared_only", "neutral") for c in ("plasmid_derived", "molecule_membership")):
        steps.append(("add_read_level_evidence_of_membership", "no read-level evidence shows the sequence is one plasmid molecule: it rests on annotation or on agreement between tools, or on nothing"))
    if ident_state in ("supported_not_unique", "not_identifiable"):
        steps.append(("long_reads_or_hi_c_or_junction_pcr_to_bridge_the_repeats", f"{ident_switches} of the assembly graph's switches cannot be settled by short reads"))
    if states["circular_closure"] == "supported":
        steps.append(("independent_spanning_evidence_before_calling_the_circle_closed", "closure rests on the assembly graph alone; a circle is topology, not identity"))
    if states["cargo_context"] == "contradicted":
        steps.append(("do_not_assign_AMR_or_insertion_sequences_to_this_plasmid_without_linkage", "only one tool placed a contig that carries them"))
    if not steps and any(s != "not_measured" for s in states.values()):
        steps.append(("none_needed_for_the_claims_assessed", "no claim is contradicted or open on the evidence measured"))
    return steps


# ---- sensitivity of the rules -----------------------------------------------------------------------------------------------------------------------------------

def sensitivity(rules, units, delta):
    """Rows saying how many predictions change state when one rule's thresholds (and then every threshold of a claim) move by delta. units: [(label, evidence, cargo)]."""
    if not delta:
        return []
    base = {label: states_of(rules, evidence, cargo) for label, evidence, cargo in units}
    rows = []
    movable = [r for r in rules if movable_threshold(r["support_at"]) or movable_threshold(r["contradict_at"])]
    cases = [(r["rule_id"], r["claim"], {r["rule_id"]}) for r in movable] + [(f"ALL:{c}", c, {r["rule_id"] for r in movable if r["claim"] == c}) for c in CLAIMS]
    for rid, claim, only in cases:
        if not only:
            continue
        for factor in (1 - delta, 1 + delta):
            alt = perturbed(rules, factor, only)
            changed, assessed = [], 0
            for label, evidence, cargo in units:
                if base[label][claim] == "not_measured":
                    continue
                assessed += 1
                now = states_of(alt, evidence, cargo)[claim]
                if now != base[label][claim]:
                    changed.append(f"{label}: {base[label][claim]}>{now}")
            rows.append({"rule_id": rid, "claim": claim, "factor": f"{factor:.2f}", "predictions_assessed": assessed, "predictions_changed": len(changed),
                         "changed": "; ".join(changed[:12]) + (f"; ... {len(changed) - 12} more" if len(changed) > 12 else "")})
    return rows


# ---- the run ------------------------------------------------------------------------------------------------------------------------------------------------------

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def validation_values(evidence_rows, rules=None):
    """{claim: {tool: (rank, tool_uses_evidence)}} for one isolate's evidence rows (no consensus), for hidden_reference_validation: the state as an ordered score
    (contradicted < neutral < shared_only < prior_only < supported). A claim that is not measured for a tool is left out, never scored as zero."""
    rules = rules if rules is not None else load_rules()
    out = {}
    for (sample, tool), evidence in index_evidence(evidence_rows).items():
        if not tool:
            continue
        families, _ = evaluate(rules, evidence, None)
        for claim in CLAIMS:
            state, sup, _, _ = claim_state(families, claim)
            if state in STATE_RANK:
                uses = (independence(families, claim, sup, False)[0] or "unknown") if state == "supported" else "unknown"
                out.setdefault(claim, {})[tool] = (float(STATE_RANK[state]), uses)
    return out


def run(evidence_rows, consensus_rows, status_rows, switch_rows, rules, caps=(DEFAULT_MAP_PAIRS, DEFAULT_KMER_PAIRS), independent_reads=False, delta=DEFAULT_PERTURB, graph_ident_rows=()):
    """(claims, identifiability, alternatives, next steps, ablation, sensitivity, samples)."""
    index, cargo = index_evidence(evidence_rows), cargo_rows(consensus_rows)
    samples = sorted({s for s, _ in index})
    ident = identifiability(status_rows, switch_rows, samples)
    sample_state = {}
    for row in ident:
        if row["producer"] == REFERENCE_PRODUCER or row["sample"] not in sample_state:
            sample_state[row["sample"]] = (row["state"], row["reason"], f"{row['abstained']}" if row["abstained"] != "" else "some")
    # The graph-level cycle model (pefr_graph.py) is a second reading of the same question. The more cautious of the two readings is the isolate's: a sampler's entropy
    # cannot make a repeat's pairing known when no read spans it.
    ident = list(ident) + [r for r in graph_ident_rows if r.get("sample") in samples]
    for row in graph_ident_rows:
        sample = row.get("sample")
        if sample not in samples or row.get("state") not in IDENT_ORDER:
            continue
        current = sample_state.get(sample)
        if current is None or current[0] not in IDENT_ORDER or IDENT_ORDER.index(row["state"]) < IDENT_ORDER.index(current[0]):
            sample_state[sample] = (row["state"], row["reason"], f"{row['abstained']}" if row.get("abstained", "") != "" else "some")
    claims, ablation, steps, alts, units = [], [], [], [], []
    for (sample, tool), evidence in sorted(index.items()):
        if not tool:
            continue
        isolate = index.get((sample, ""), {})
        c, a, states, families = audit_one(sample, tool, rules, evidence, isolate, cargo.get((sample, tool)), caps, independent_reads, delta)
        claims += c
        ablation += a
        units.append((f"{sample}/{tool}", evidence, cargo.get((sample, tool))))
        state, note, count = sample_state.get(sample, ("not_assessed", "", ""))
        steps += [{"sample": sample, "tool": tool, "step": s, "because": b} for s, b in next_steps(states, state, count)]
        alts += [{"sample": sample, "tool": tool, "alternative": x, "because": b} for x, b in alternatives(families, state, note)]
    return claims, ident, alts, steps, ablation, sensitivity(rules, units, delta), samples


def write_tsv(path, fields, rows):
    from evidence_coverage import write_tsv as write
    write(path, fields, rows)


@guarded
def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--results-dir", default="results", help="folder holding benchmark.* tables (default: results)")
    parser.add_argument("--in-prefix", help="prefix of the input tables (default: <results-dir>/benchmark)")
    parser.add_argument("--evidence", help="benchmark.reference_free_evidence.tsv (default: from the prefix)")
    parser.add_argument("--extra-evidence", help="one more evidence table in the evidence format (default: benchmark.pefr_extra_evidence.tsv, pefr_orthogonal_evidence.tsv and pefr_encoder_evidence.tsv when they exist)")
    parser.add_argument("--consensus", help="benchmark.reference_free_consensus.tsv (default: from the prefix; optional)")
    parser.add_argument("--posterior-status", help="benchmark.posterior_graph_status.tsv (optional)")
    parser.add_argument("--posterior-switches", help="benchmark.posterior_switches.tsv (optional)")
    parser.add_argument("--rules", default=str(RULES_FILE), help="the rules file (default: config/pefr_rules.tsv)")
    parser.add_argument("--out-prefix", help="prefix of the output tables (default: the input prefix)")
    parser.add_argument("--map-pairs", type=int, help="read pairs the mapping check may use (default: REFERENCE_FREE_MAP_MAX_PAIRS or 500000)")
    parser.add_argument("--kmer-pairs", type=int, help="read pairs the k-mer check may use (default: REFERENCE_FREE_KMER_MAX_PAIRS or 200000)")
    parser.add_argument("--independent-reads", action="store_true",
                        help="the reads behind the evidence were NOT used to build the assembly (a second library, or long reads against a short-read assembly): read-based claims may then count as independent")
    parser.add_argument("--perturb", type=float, default=DEFAULT_PERTURB, help="move every threshold by this share (0.10 = 10 %%) to find states that flip; 0 turns the sensitivity off")
    args = parser.parse_args(argv)
    if not 0 <= args.perturb < 1:
        print("pefr_audit: --perturb must be at least 0 and below 1", file=sys.stderr)
        return 2
    prefix = args.in_prefix or str(Path(args.results_dir) / "benchmark")
    out_prefix = args.out_prefix or prefix
    evidence_path = args.evidence or prefix + ".reference_free_evidence.tsv"
    consensus_path = args.consensus or prefix + ".reference_free_consensus.tsv"
    extra_paths = [args.extra_evidence] if args.extra_evidence else [prefix + suffix for suffix in EXTRA_SUFFIXES]
    extra_path = next((p for p in extra_paths if Path(p).is_file()), extra_paths[0])
    status_path = args.posterior_status or prefix + ".posterior_graph_status.tsv"
    switch_path = args.posterior_switches or prefix + ".posterior_switches.tsv"
    try:
        rules = load_rules(args.rules)
    except (RuleError, OSError, KeyError) as error:
        print(f"pefr_audit: the rules cannot be read: {error}", file=sys.stderr)
        return 2
    if not Path(evidence_path).is_file():
        print(f"pefr_audit: {evidence_path} does not exist; run stage 6 first (the audit reads what the reference-free evidence step wrote)", file=sys.stderr)
        return 2
    caps = (positive_int(args.map_pairs, None) or positive_int(os.environ.get("REFERENCE_FREE_MAP_MAX_PAIRS"), DEFAULT_MAP_PAIRS),
            positive_int(args.kmer_pairs, None) or positive_int(os.environ.get("REFERENCE_FREE_KMER_MAX_PAIRS"), DEFAULT_KMER_PAIRS))
    load = lambda p: read_tsv_rows(p, missing=list, empty_is_missing=True)
    evidence_rows = load(evidence_path) + [row for p in extra_paths for row in load(p)]
    graph_ident = load(prefix + GRAPH_IDENT_SUFFIX)
    claims, ident, alts, steps, ablation, sens, samples = run(evidence_rows, load(consensus_path), load(status_path), load(switch_path), rules, caps,
                                                              args.independent_reads, args.perturb, graph_ident)
    Path(out_prefix).parent.mkdir(parents=True, exist_ok=True)
    for name, fields, rows in (("pefr_claims", CLAIM_FIELDS, claims), ("pefr_identifiability", IDENTIFIABILITY_FIELDS, ident), ("pefr_alternatives", ALTERNATIVE_FIELDS, alts),
                               ("pefr_next_steps", STEP_FIELDS, steps), ("pefr_ablation", ABLATION_FIELDS, ablation), ("pefr_sensitivity", SENSITIVITY_FIELDS, sens)):
        write_tsv(f"{out_prefix}.{name}.tsv", fields, rows)
    inputs = {"evidence": evidence_path, "extra_evidence": extra_path if Path(extra_path).is_file() else None, "consensus": consensus_path if Path(consensus_path).is_file() else None,
              "posterior_status": status_path if Path(status_path).is_file() else None, "posterior_switches": switch_path if Path(switch_path).is_file() else None}
    record = {"generated_at": datetime.now(timezone.utc).isoformat(), "samples": samples, "claims_rows": len(claims), "rules_file": str(args.rules),
              "rules_sha256": sha256(args.rules), "rules": len(rules), "read_cap_pairs": {"mapping": caps[0], "kmer": caps[1]}, "independent_reads_declared": bool(args.independent_reads),
              "threshold_perturbation": args.perturb,
              "inputs": {k: ({"path": v, "sha256": sha256(v)} if v else None) for k, v in inputs.items()},
              "calibration": "none: the thresholds are the maintainer's starting values; states are not probabilities",
              "meaning": "A description of what the evidence supports, contradicts or leaves open, claim by claim. Not a score, not accuracy, not a ranking; read by no scorer, "
                         "ranking or recommender. hidden_reference_validation.py tests each claim against accuracy on scored isolates; until a claim is `validated` there it stays a description."}
    Path(out_prefix + ".pefr.provenance.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    brittle = sum(1 for r in claims if r["threshold_stable"] == "no")
    print(f"pefr_audit: {len(claims)} claim rows for {len({(c['sample'], c['tool']) for c in claims})} predictions in {len(samples)} sample(s); "
          f"{sum(1 for r in ident if r['state'] == 'not_assessed')} identifiability row(s) not assessed; {brittle} state(s) flip when thresholds move by {args.perturb:.0%}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
