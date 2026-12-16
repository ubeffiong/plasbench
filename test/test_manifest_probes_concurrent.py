#!/usr/bin/env python3
"""The run manifest asks tools for their versions several at a time and records the same answers in the same order."""
import os
import sys
import threading

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "python"))
import write_manifest  # noqa: E402

barrier = threading.Barrier(4, timeout=20)


def probe(name):
    barrier.wait()          # only returns if four probes are running at once
    return {"available": True, "version": name}


write_manifest.command_version = probe
names = ["d", "a", "c", "b"]
answers = write_manifest.command_versions(names)
if list(answers) != names or any(answers[n]["version"] != n for n in names):
    sys.exit(f"FAIL: {answers}")
print("PASS: version probes run together and keep their order")
