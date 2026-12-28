#!/usr/bin/env python3
"""What does a tool cost to run, and does it fit on a laptop?

Takes the thread-hours per isolate that `benchmark.cost_accuracy.tsv` already measures and prices
them with stated assumptions (`config/cost_assumptions.tsv`: dollars and kilograms of CO2-equivalent
per thread-hour, and a laptop's memory and threads). Output per tool: thread-hours per isolate,
estimated dollars and kg CO2e per isolate, the peak memory, and `fits_laptop` (peak memory within
the laptop's, yes/no; `unknown` when no memory was measured).

The rates are assumptions, not measurements, and say so in the output (`assumption: yes`): the
figure is only as good as the rate you put in. Descriptive; no score or rank changes. Standard
library only.
"""
import argparse
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ASSUMPTIONS = os.path.join(os.path.dirname(HERE), "config", "cost_assumptions.tsv")
FIELDS = ("analysis_track", "task", "tool", "profile", "thread_hours_per_isolate", "usd_per_isolate", "kg_co2e_per_isolate",
          "peak_memory_gb", "fits_laptop", "assumption")


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def read_profiles(path):
    with open(path, newline="", encoding="utf-8") as handle:
        lines = (line for line in handle if line.strip() and not line.lstrip().startswith("#"))
        return {r["profile"]: r for r in csv.DictReader(lines, delimiter="\t")}


def estimate(rows, profile):
    usd, co2 = num(profile["usd_per_thread_hour"]), num(profile["kg_co2e_per_thread_hour"])
    laptop = num(profile["laptop_memory_gb"])
    out = []
    for r in rows:
        hours, memory = num(r.get("thread_hours_per_isolate")), num(r.get("peak_memory_gb"))
        out.append({"analysis_track": r.get("analysis_track", ""), "task": r.get("task", ""), "tool": r.get("tool", ""), "profile": profile["profile"],
                    "thread_hours_per_isolate": "" if hours is None else f"{hours:.4f}",
                    "usd_per_isolate": "" if hours is None or usd is None else f"{hours * usd:.4f}",
                    "kg_co2e_per_isolate": "" if hours is None or co2 is None else f"{hours * co2:.4f}",
                    "peak_memory_gb": "" if memory is None else f"{memory:.3f}",
                    "fits_laptop": "unknown" if memory is None or laptop is None else ("yes" if memory <= laptop else "no"),
                    "assumption": "yes"})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cost-accuracy", required=True, help="benchmark.cost_accuracy.tsv")
    ap.add_argument("--assumptions", default=DEFAULT_ASSUMPTIONS)
    ap.add_argument("--profile", default="cloud_general")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    profiles = read_profiles(args.assumptions)
    if args.profile not in profiles:
        print(f"unknown profile {args.profile!r}; choose from {', '.join(sorted(profiles))}", file=sys.stderr)
        return 2
    with open(args.cost_accuracy, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    out = estimate(rows, profiles[args.profile])
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(out)
    print(f"wrote {args.out}: {len(out)} tools, profile {args.profile} (rates are assumptions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
