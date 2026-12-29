#!/usr/bin/env python3
"""A right-of-reply round: tool developers see their results, and may answer, before anything is published.

A benchmark that ranks other people's tools should let them check the numbers first. This is the record of
such a round, kept as an append-only log whose entries are chained by SHA-256 (the same idea as the hold-out
access log): editing or deleting an earlier line breaks every later one. It shows the log was not rewritten;
it cannot show that a reply was recorded in the first place. The round is PROPOSED, not adopted policy
(docs/GOVERNANCE.md): nothing in a release waits for it unless the owners adopt it.

  open     fix the results file by its SHA-256, write one packet per tool (that tool's rows, the hash, the
           deadline, how to reply) and log `opened` for each tool
  record   log a reply: accepted, disputed, corrected (a corrected output was supplied and the tool is to be
           rerun), withdrawn (the developers ask not to be listed) or resolved (a dispute was settled)
  status   per tool: opened, deadline, latest reply, and awaiting / overdue / replied
  check    exit 1 unless publication is allowed: the chain is intact, the results file is the one that was
           opened, no tool is awaiting before its deadline and none has an unresolved dispute or correction. A
           tool that never answered by the deadline does not block: it is published as "no reply".

Standard library only. It does not decide who answers for a tool or what counts as a valid dispute.
"""
import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import date, datetime, timedelta, timezone

from holdout_governance import GENESIS

LOG_FIELDS = ("seq", "utc", "actor", "action", "round", "tool", "detail")
REPLIES = ("accepted", "disputed", "corrected", "withdrawn", "resolved")
BLOCKING = ("disputed", "corrected")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 16), b""):
            digest.update(block)
    return digest.hexdigest()


def entry_hash(previous, fields):
    body = json.dumps({k: fields[k] for k in LOG_FIELDS}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((previous + body).encode("utf-8")).hexdigest()


def read_log(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def add(path, actor, action, round_id, tool, detail, utc=None):
    entries = read_log(path)
    previous = entries[-1]["hash"] if entries else GENESIS
    fields = {"seq": len(entries) + 1, "utc": utc or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "actor": actor, "action": action,
              "round": round_id, "tool": tool, "detail": json.dumps(detail, sort_keys=True)}
    fields["prev"] = previous
    fields["hash"] = entry_hash(previous, fields)
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(fields, sort_keys=True) + "\n")
    return fields


def verify(path):
    previous = GENESIS
    entries = read_log(path)
    for number, entry in enumerate(entries, 1):
        if entry.get("seq") != number:
            return False, f"line {number}: sequence number {entry.get('seq')} (an entry was removed or reordered)"
        if entry.get("prev") != previous:
            return False, f"line {number}: does not link to the line before it"
        if entry.get("hash") != entry_hash(previous, entry):
            return False, f"line {number}: content changed after it was written"
        previous = entry["hash"]
    return True, f"{len(entries)} entries, chain intact"


def state(entries, round_id, today):
    """{tool: dict(opened, deadline, results_sha256, reply, state)} for one round."""
    tools = {}
    for entry in entries:
        if entry["round"] != round_id:
            continue
        detail = json.loads(entry["detail"])
        if entry["action"] == "opened":
            tools[entry["tool"]] = {"opened": entry["utc"][:10], "deadline": detail["deadline"], "results_sha256": detail["results_sha256"], "reply": "", "note": ""}
        elif entry["action"] in REPLIES and entry["tool"] in tools:
            tools[entry["tool"]]["reply"], tools[entry["tool"]]["note"] = entry["action"], detail.get("note", "")
    for info in tools.values():
        past = today > date.fromisoformat(info["deadline"])
        info["state"] = ("blocked" if info["reply"] in BLOCKING else "replied" if info["reply"] else "overdue" if past else "awaiting")
    return tools


def cmd_open(args):
    if not os.path.isfile(args.results):
        print(f"no results file {args.results}", file=sys.stderr)
        return 2
    opened = date.fromisoformat(args.opened) if args.opened else date.today()
    deadline = (opened + timedelta(days=args.days)).isoformat()
    digest = sha256_file(args.results)
    with open(args.results, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    os.makedirs(args.packet_dir, exist_ok=True)
    for tool in args.tools:
        mine = [r for r in rows if r.get("tool") == tool]
        if not mine:
            print(f"warning: {tool} has no rows in {args.results}", file=sys.stderr)
        path = os.path.join(args.packet_dir, f"{tool}.packet.md")
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(f"# Right of reply: {tool} (round {args.round})\n\nResults file SHA-256: `{digest}`\nReply by: {deadline}\n\n"
                         f"These are the rows about {tool} that will be published. You may accept them, dispute them with evidence, supply a corrected output "
                         f"to be rerun, or ask not to be listed. Replies are recorded in an append-only log. No reply by the deadline is published as \"no reply\".\n\n")
            if mine:
                handle.write("| " + " | ".join(mine[0].keys()) + " |\n| " + " | ".join("---" for _ in mine[0]) + " |\n")
                for row in mine:
                    handle.write("| " + " | ".join(str(v) for v in row.values()) + " |\n")
        add(args.log, args.actor, "opened", args.round, tool, {"deadline": deadline, "results_sha256": digest, "packet": os.path.basename(path)}, args.at)
    print(f"opened round {args.round} for {len(args.tools)} tool(s); reply by {deadline}")
    return 0


def cmd_record(args):
    entries = read_log(args.log)
    if not any(e["action"] == "opened" and e["round"] == args.round and e["tool"] == args.tool for e in entries):
        print(f"round {args.round} was not opened for {args.tool}", file=sys.stderr)
        return 2
    add(args.log, args.by, args.reply, args.round, args.tool, {"note": args.note or "", "evidence": args.evidence or ""}, args.at)
    print(f"recorded: {args.tool} {args.reply}")
    return 0


def cmd_status(args):
    ok, message = verify(args.log)
    today = date.fromisoformat(args.today) if args.today else date.today()
    tools = state(read_log(args.log), args.round, today)
    print(f"log: {message}" + ("" if ok else " (BROKEN)"))
    for tool, info in sorted(tools.items()):
        print(f"{tool}\topened {info['opened']}\tdeadline {info['deadline']}\t{info['reply'] or 'no reply'}\t{info['state']}")
    return 0 if ok else 1


def cmd_check(args):
    ok, message = verify(args.log)
    today = date.fromisoformat(args.today) if args.today else date.today()
    tools = state(read_log(args.log), args.round, today)
    problems = [] if ok else [f"log: {message}"]
    if not tools:
        problems.append(f"round {args.round} has no opened tools")
    if args.results:
        digest = sha256_file(args.results)
        for tool, info in sorted(tools.items()):
            if info["results_sha256"] != digest:
                problems.append(f"{tool}: the results file changed after the round opened")
    for tool, info in sorted(tools.items()):
        if info["state"] == "awaiting":
            problems.append(f"{tool}: still inside its reply window (until {info['deadline']})")
        if info["state"] == "blocked":
            problems.append(f"{tool}: {info['reply']} and not resolved")
    for problem in problems:
        print(problem)
    print("publication allowed" if not problems else "publication NOT allowed")
    return 0 if not problems else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    o = sub.add_parser("open")
    o.add_argument("--results", required=True)
    o.add_argument("--tools", required=True, type=lambda s: [x for x in s.split(",") if x])
    o.add_argument("--round", required=True)
    o.add_argument("--days", type=int, default=14)
    o.add_argument("--opened", help="YYYY-MM-DD (default today)")
    o.add_argument("--actor", default="steward")
    o.add_argument("--log", required=True)
    o.add_argument("--packet-dir", required=True)
    o.add_argument("--at", help="log timestamp, for tests")
    o.set_defaults(fn=cmd_open)
    r = sub.add_parser("record")
    r.add_argument("--round", required=True)
    r.add_argument("--tool", required=True)
    r.add_argument("--reply", required=True, choices=REPLIES)
    r.add_argument("--by", required=True)
    r.add_argument("--note")
    r.add_argument("--evidence")
    r.add_argument("--log", required=True)
    r.add_argument("--at")
    r.set_defaults(fn=cmd_record)
    for name, fn in (("status", cmd_status), ("check", cmd_check)):
        s = sub.add_parser(name)
        s.add_argument("--round", required=True)
        s.add_argument("--log", required=True)
        s.add_argument("--today", help="YYYY-MM-DD (default today)")
        if name == "check":
            s.add_argument("--results", help="the results file about to be published; its SHA-256 must be the one the round opened with")
        s.set_defaults(fn=fn)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
