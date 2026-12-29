#!/usr/bin/env python3
"""Every analysis of the gold-standard plan meets bad input with a message, never a raw Python traceback.

Each command is run three times with every required input replaced by (a) an empty file, (b) a file of garbage bytes, (c) a path that does not
exist. The exit code may be zero (an empty table is a valid answer) or non-zero (the input cannot be used), but the program must say what is wrong
in a line of its own: a "Traceback (most recent call last)" in the error output, or a failure with no message at all, is a bug, because a person running it on a half-written run sees
the program's internals instead of the cause. Commands with sub-commands and the ones that execute tools or need the network are not run here.
"""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "python"))
sys.path.insert(0, ROOT)

# Modules of the plan's analyses that take files and write a table. (Not run: right_of_reply and holdout_governance have sub-commands;
# defect_injection, metamorphic_audit, simulate_stress and digital_twin execute tools or simulators; cite and claim_tiers read the repository.)
MODULES = ["adaptive_design", "arm_gap", "baseline_skill", "boundary_classes", "boundary_stratum", "class_agreement", "cluster_sensitivity", "cost_estimate",
           "deposition_split", "difficulty_model", "epi_fidelity", "failure_causes", "generalisation_curve", "graph_eval", "hypothesis_tests", "irt_calibration",
           "irt_rank", "ledger_readings", "metric_axioms", "outbreak_linkage", "plasmid_lineage", "plasmid_transport", "rank_equivalence", "reconstruction_ladder",
           "selective_prediction", "tool_cards", "truth_ledger", "truth_region", "truth_uncertainty"]


def required_options(module):
    done = subprocess.run([sys.executable, os.path.join(ROOT, "python", module + ".py"), "--help"], capture_output=True, text=True, timeout=60)
    usage = done.stdout.split("\n\n", 1)[0]
    flat = " ".join(usage.split())
    flat = flat.split("usage:", 1)[-1]
    depth, kept = 0, []
    for ch in flat:                       # drop every [optional ...] group, nested or not
        if ch == "[":
            depth += 1
        elif ch == "]":
            depth = max(0, depth - 1)
        elif depth == 0:
            kept.append(ch)
    tokens = "".join(kept).split()[1:]
    out, i = [], 0
    while i < len(tokens):
        if tokens[i].startswith("--"):
            takes = i + 1 < len(tokens) and not tokens[i + 1].startswith("--")
            out.append((tokens[i], tokens[i + 1] if takes else None))
            i += 2 if takes else 1
        else:
            i += 1
    return out


def command(module, options, value_for, out_dir):
    args = [sys.executable, os.path.join(ROOT, "python", module + ".py")]
    for flag, metavar in options:
        if metavar is None:
            args.append(flag)
        elif flag in ("--out", "--paths-out", "--summary", "--plasmids-out", "--sample-out") or flag.endswith("-out"):
            args += [flag, os.path.join(out_dir, flag.strip("-") + ".tsv")]
        elif metavar.upper() in ("PRED", "TOOL"):
            args += [flag, "t=" + value_for]
        else:
            args += [flag, value_for]
    return args


bad = []
checked = 0
with tempfile.TemporaryDirectory() as tmp:
    kinds = {"empty": b"", "garbage": bytes(range(256)) * 4 + b"\xff\xfe\x00\x01 not a table", "missing": None}
    for module in MODULES:
        options = required_options(module)
        for kind, content in kinds.items():
            path = os.path.join(tmp, f"{module}.{kind}.in")
            if content is not None:
                open(path, "wb").write(content)
            out_dir = os.path.join(tmp, f"{module}.{kind}.out")
            os.makedirs(out_dir, exist_ok=True)
            done = subprocess.run(command(module, options, path, out_dir), capture_output=True, text=True, timeout=120)
            checked += 1
            if "Traceback (most recent call last)" in done.stderr:
                last = [l for l in done.stderr.strip().splitlines() if l.strip()][-1]
                bad.append(f"{module} [{kind}]: {last[:150]}")
            elif done.returncode != 0 and not done.stderr.strip():
                bad.append(f"{module} [{kind}]: exit {done.returncode} with no message")
for line in bad:
    print("  TRACEBACK", line)
print(f"{checked} runs of {len(MODULES)} commands" + (f", {len(bad)} ended in a raw traceback" if bad else ""))
print("ALL INPUT ROBUSTNESS TESTS PASSED" if not bad else "INPUT ROBUSTNESS TESTS FAILED")
sys.exit(1 if bad else 0)
