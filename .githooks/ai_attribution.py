#!/usr/bin/env python3
"""Repository rule: no AI assistant is listed as an author or co-author of a commit (CONTRIBUTING.md).

    ai_attribution.py strip MESSAGE_FILE     remove such lines from a commit message (the commit-msg hook)
    ai_attribution.py check BASE HEAD        exit 1 when a commit in BASE..HEAD names an AI as author, committer or co-author (CI)

A person may of course use an assistant; this is about who the history credits. Bots that are not AI assistants (dependabot, github-actions) are not matched.
Standard library only.
"""
from __future__ import annotations

import re
import subprocess
import sys

# the product or company behind an assistant, in an e-mail address
AI_EMAIL = r"@(?:anthropic\.com|openai\.com|cursor\.(?:com|sh)|codeium\.com|windsurf\.com|aider\.chat|devin\.ai|cognition\.ai|sourcegraph\.com|kilocode\.ai|tabnine\.com)\b"
# an assistant's name at the start of a trailer: "Claude", "Claude Sonnet 5", "GPT-5", "GitHub Copilot"; a person such as "Claude Martin" is not matched
AI_NAME = (r"(?:claude(?=\s*(?:<|$|code\b|sonnet|opus|haiku|fable|instant|ai\b|\d))|chatgpt|gpt-?\d|openai|(?:openai\s+)?codex|(?:github\s+)?copilot|"
           r"gemini(?:\s+(?:code|cli|pro|flash|\d)|(?=\s*(?:<|$)))|google\s+jules|cursor(?:\s+agent|(?=\s*<))|devin(?:\s+ai|-ai)|aider(?=\s*(?:<|\(|$))|windsurf|codeium|"
           r"amazon\s+q\b|kilo\s*code|tabnine|ai\s+assistant)")
TRAILER = re.compile(r"^\s*(?:co-?authored-by|signed-off-by|assisted-by|generated-by|co-developed-by)\s*:\s*(.*)$", re.I)
FOOTER = re.compile(r"^\W*(?:generated|created|written)\s+(?:with|by)\s+\[?(?:claude|chatgpt|codex|(?:github\s+)?copilot|gemini|cursor|aider)\b", re.I)
IDENTITY = re.compile(rf"^\s*{AI_NAME}|{AI_EMAIL}", re.I)


def is_ai_line(line: str) -> bool:
    trailer = TRAILER.match(line)
    if trailer:
        return bool(IDENTITY.search(trailer.group(1).strip()))
    return bool(FOOTER.match(line))


def strip(message: str) -> str:
    kept = [line for line in message.split("\n") if not is_ai_line(line.rstrip("\r"))]
    return "\n".join(kept).rstrip("\r\n") + "\n"


def check(base: str, head: str) -> list:
    log = subprocess.run(["git", "log", "--format=%H%x1f%an <%ae>%x1f%cn <%ce>%x1f%B%x1e", f"{base}..{head}"], capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    problems = []
    for record in filter(None, (r.strip("\n") for r in log.split("\x1e"))):
        commit, author, committer, message = record.split("\x1f", 3)
        for role, who in (("author", author), ("committer", committer)):
            if IDENTITY.search(who):
                problems.append(f"{commit[:12]}: {role} is {who}")
        problems += [f"{commit[:12]}: {line.strip()}" for line in message.split("\n") if is_ai_line(line)]
    return problems


def main(argv) -> int:
    if len(argv) == 2 and argv[0] == "strip":
        with open(argv[1], "r", encoding="utf-8", errors="surrogateescape", newline="") as handle:
            message = handle.read()
        with open(argv[1], "w", encoding="utf-8", errors="surrogateescape", newline="") as handle:
            handle.write(strip(message))
        return 0
    if len(argv) == 3 and argv[0] == "check":
        problems = check(argv[1], argv[2])
        if problems:
            print("Repository rule: no AI assistant is listed as an author or co-author (CONTRIBUTING.md). Rewrite these commits:")
            print("\n".join("  " + p for p in problems))
            return 1
        print("no AI attribution in the commits checked")
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
