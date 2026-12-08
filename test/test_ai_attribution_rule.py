#!/usr/bin/env python3
"""The repository rule "no AI assistant is listed as a co-author": the hook removes such lines, CI finds them, people are left alone."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / ".githooks" / "ai_attribution.py"
sys.path.insert(0, str(ROOT / ".githooks"))
import ai_attribution as rule  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


AI = ["Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>", "co-authored-by: Claude <noreply@anthropic.com>", "Co-authored-by: GitHub Copilot <copilot@github.com>",
      "Co-authored-by: Copilot <198982749+Copilot@users.noreply.github.com>", "Co-Authored-By: ChatGPT <x@openai.com>", "Co-authored-by: Cursor Agent <agent@cursor.com>",
      "Signed-off-by: Gemini CLI <a@b.c>", "Assisted-by: aider (gpt-5) <aider@aider.chat>", "\U0001F916 Generated with [Claude Code](https://claude.com/claude-code)"]
PEOPLE = ["Co-Authored-By: Claude Martin <cmartin@uni.example>", "Co-Authored-By: Jean-Claude Doe <jc@lab.example>", "Co-authored-by: dependabot[bot] <49699333+dependabot[bot]@users.noreply.github.com>",
          "Co-authored-by: Gemini Okafor <g.okafor@lab.example>", "Signed-off-by: Ada Obi <ada@lab.example>", "Fix the Claude provider in the AI help", "docs: generated with plasbench commands"]
for line in AI:
    check(f"AI line found: {ascii(line[:60])}", rule.is_ai_line(line))
for line in PEOPLE:
    check(f"left alone: {line[:60]}", not rule.is_ai_line(line))
kept = rule.strip("Subject\n\nBody.\n\nCo-Authored-By: Claude <noreply@anthropic.com>\nCo-Authored-By: Ada Obi <ada@lab.example>\n")
check("stripping removes only the AI line", kept == "Subject\n\nBody.\n\nCo-Authored-By: Ada Obi <ada@lab.example>\n", repr(kept))

if shutil.which("git"):
    tmp = Path(tempfile.mkdtemp())
    env = dict(os.environ, GIT_AUTHOR_NAME="Ada", GIT_AUTHOR_EMAIL="ada@lab.example", GIT_COMMITTER_NAME="Ada", GIT_COMMITTER_EMAIL="ada@lab.example",
               GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)

    def git(*args):
        return subprocess.run(["git", "-c", "core.hooksPath=" + os.devnull, "-c", "commit.gpgsign=false", *args], cwd=tmp, env=env, capture_output=True, text=True, check=True).stdout.strip()

    def verdict(base):
        return subprocess.run([sys.executable, str(SCRIPT), "check", base, "HEAD"], cwd=tmp, env=env, capture_output=True, text=True)

    try:
        git("init", "-q")
        git("commit", "-q", "--allow-empty", "-m", "base")
        base = git("rev-parse", "HEAD")
        git("commit", "-q", "--allow-empty", "-m", "clean\n\nCo-Authored-By: Claude Martin <cmartin@uni.example>")
        check("clean history passes", verdict(base).returncode == 0, verdict(base).stdout)
        git("commit", "-q", "--allow-empty", "-m", "bad\n\nCo-Authored-By: Claude <noreply@anthropic.com>")
        done = verdict(base)
        check("a commit crediting an AI fails and is named", done.returncode == 1 and "noreply@anthropic.com" in done.stdout, done.stdout)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
else:
    print("SKIP: git is not installed")

hook = (ROOT / ".githooks" / "commit-msg").read_text(encoding="utf-8")
check("the commit-msg hook uses the shared rule", "ai_attribution.py" in hook and "strip" in hook)
workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
check("CI checks the commits of a pull request", "ai_attribution.py check" in workflow)
for name in ("AGENTS.md", "CLAUDE.md"):  # the public CONTRIBUTING.md does not repeat the rule; CI and the hook still enforce it
    path = ROOT / name
    check(f"{name} states the rule", path.is_file() and "co-author" in path.read_text(encoding="utf-8").lower())

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("AI ATTRIBUTION RULE TESTS PASSED")
