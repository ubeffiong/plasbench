#!/usr/bin/env python3
"""`plasbench reconstruct` runs where the configured runtime says, like `plasbench run`."""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plasbench import cli  # noqa: E402

calls = []
cli.run_in_runtime = lambda runtime, host, container, root, env=None, *a: calls.append((runtime, host, container)) or 0
cli.run = lambda *a, **k: (_ for _ in ()).throw(AssertionError("reconstruct must go through the runtime"))
cli.chosen_runtime = lambda args, root: "docker"
base = ["--project-root", str(ROOT), "reconstruct", "--sample", "s", "--sra", "SRR1", "--organism", "E", "--gram-group", "negative", "--tool", "mob_recon"]
try:
    cli.main(base)
except SystemExit as exc:
    assert not exc.code, exc.code
assert calls and calls[0][0] == "docker" and calls[0][2][:2] == ["bash", "scripts/08_operational_reconstruct.sh"], calls
command = ["bash.exe", "scripts/08_operational_reconstruct.sh", "--recommendations", str(ROOT / "results" / "r.tsv")]
assert cli.command_in_container(command, ROOT)[-1] == "results/r.tsv"
with tempfile.TemporaryDirectory() as tmp:
    assert cli.command_in_container(command[:-1] + [str(Path(tmp) / "r.tsv")], ROOT) is None, "a file the container cannot see is refused"
print("PASS: reconstruct honours the runtime")
