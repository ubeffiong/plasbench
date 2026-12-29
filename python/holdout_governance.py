#!/usr/bin/env python3
"""Tools for running a blind hold-out honestly: an access log, a leak check and a blind audit packet.

A hold-out only counts if nobody saw its truth, and anyone can check that. Three subcommands:

  log add / log verify
      An append-only access log (JSON lines). Each entry records who did what to which hold-out
      and why, and carries the SHA-256 of the previous entry, so editing or deleting an earlier
      line breaks every later one. `log verify` names the first broken line. This shows that the
      log was not rewritten; it cannot show that an access was recorded in the first place.
  leak-check
      Before a submission result leaves the steward, scan the files that will be shown for the
      canary tokens (sequence names, or sequences of 40 bases or more, either strand) of
      isolates whose truth must never appear. Exit 1 when any token is found.
  audit-packet
      Build a blind review packet from a table of replicons: a seeded sample with the same number
      from each stratum, blind identifiers, shuffled order, and the key written to a separate file.
      Reviewers get the packet only; the key stays with the steward.

Standard library only; nothing here decides who the steward is or what the first hold-out is.
"""
import argparse
import csv
import hashlib
import json
import os
import random
import sys
from datetime import datetime, timezone

GENESIS = "0" * 64
LOG_FIELDS = ("seq", "utc", "actor", "action", "holdout", "purpose")


def entry_hash(previous, fields):
    body = json.dumps({k: fields[k] for k in LOG_FIELDS}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((previous + body).encode("utf-8")).hexdigest()


def read_log(path):
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def log_add(path, actor, action, holdout, purpose, utc=None):
    entries = read_log(path)
    previous = entries[-1]["hash"] if entries else GENESIS
    fields = {"seq": len(entries) + 1, "utc": utc or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "actor": actor, "action": action, "holdout": holdout, "purpose": purpose}
    fields["prev"] = previous
    fields["hash"] = entry_hash(previous, fields)
    with open(path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(fields, sort_keys=True) + "\n")
    return fields


def verify_chain(path, hash_of):
    """(ok, message): the first line of a hash-chained JSON-lines log whose number, link or hash does not match; `hash_of(previous, entry)` is the log's own hash."""
    previous = GENESIS
    entries = read_log(path)
    for number, entry in enumerate(entries, 1):
        if entry.get("seq") != number:
            return False, f"line {number}: sequence number {entry.get('seq')} (an entry was removed or reordered)"
        if entry.get("prev") != previous:
            return False, f"line {number}: does not link to the line before it"
        if entry.get("hash") != hash_of(previous, entry):
            return False, f"line {number}: content changed after it was written"
        previous = entry["hash"]
    return True, f"{len(entries)} entries, chain intact"


def log_verify(path):
    """(ok, message): the first line whose number, link or hash does not match."""
    return verify_chain(path, entry_hash)


def revcomp(seq):
    return seq.upper().translate(str.maketrans("ACGT", "TGCA"))[::-1]


def leak_tokens(text):
    out = []
    for line in text.splitlines():
        token = line.strip()
        if not token or token.startswith("#"):
            continue
        if len(token) >= 40 and set(token.upper()) <= set("ACGTN"):
            out += [("sequence", token.upper()[:40]), ("sequence", revcomp(token)[:40])]
        else:
            out.append(("name", token))
    return out


def leak_check(canary_text, files):
    tokens = leak_tokens(canary_text)
    hits = []
    for path in files:
        try:
            with open(path, encoding="utf-8", errors="replace") as handle:
                content = handle.read()
        except OSError:
            continue
        upper = content.upper()
        for kind, token in tokens:
            if (token.upper() in upper) if kind == "sequence" else (token in content):
                hits.append((path, kind, token if kind == "name" else token[:12] + "..."))
    return hits


def audit_packet(rows, stratum_column, per_stratum, seed):
    rng = random.Random(seed)
    strata = {}
    for row in rows:
        strata.setdefault(row.get(stratum_column, "") if stratum_column else "", []).append(row)
    chosen = []
    for key in sorted(strata):
        group = sorted(strata[key], key=lambda r: (r.get("sample_id", ""), r.get("replicon_id", "")))
        rng.shuffle(group)
        chosen += group[:per_stratum]
    rng.shuffle(chosen)
    packet, key_rows = [], []
    for i, row in enumerate(chosen, 1):
        blind = "B" + hashlib.sha256(f"{seed}:{row.get('sample_id')}:{row.get('replicon_id')}".encode()).hexdigest()[:8]
        packet.append({"blind_id": blind, "order": i, **{k: v for k, v in row.items() if k not in ("sample_id", "replicon_id", "tool", stratum_column or "")}})
        key_rows.append({"blind_id": blind, "sample_id": row.get("sample_id", ""), "replicon_id": row.get("replicon_id", ""), "stratum": row.get(stratum_column, "") if stratum_column else ""})
    return packet, key_rows


def write_tsv(path, rows, fields=None):
    fields = fields or (list(rows[0]) if rows else [])
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("log-add")
    a.add_argument("--log", required=True)
    for name in ("actor", "action", "holdout", "purpose"):
        a.add_argument(f"--{name}", required=True)
    v = sub.add_parser("log-verify")
    v.add_argument("--log", required=True)
    k = sub.add_parser("leak-check")
    k.add_argument("--canary", required=True, help="file of canary names or sequences, one per line")
    k.add_argument("--files", nargs="+", required=True, help="the files that will be shown to the submitter")
    p = sub.add_parser("audit-packet")
    p.add_argument("--replicons", required=True, help="TSV with sample_id and replicon_id (and evidence columns)")
    p.add_argument("--stratum-column")
    p.add_argument("--per-stratum", type=int, default=5)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--packet-out", required=True)
    p.add_argument("--key-out", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "log-add":
        e = log_add(args.log, args.actor, args.action, args.holdout, args.purpose)
        print(f"logged entry {e['seq']}")
        return 0
    if args.cmd == "log-verify":
        ok, message = log_verify(args.log)
        print(("OK: " if ok else "BROKEN: ") + message)
        return 0 if ok else 1
    if args.cmd == "leak-check":
        with open(args.canary, encoding="utf-8") as handle:
            hits = leak_check(handle.read(), args.files)
        for path, kind, token in hits:
            print(f"LEAK {kind} {token} in {path}")
        print("no canary found" if not hits else f"{len(hits)} leak(s)")
        return 1 if hits else 0
    with open(args.replicons, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle, delimiter="\t"))
    if not rows:
        print("no replicons", file=sys.stderr)
        return 1
    packet, key_rows = audit_packet(rows, args.stratum_column, args.per_stratum, args.seed)
    write_tsv(args.packet_out, packet)
    write_tsv(args.key_out, key_rows)
    print(f"packet of {len(packet)} replicons; keep {args.key_out} with the steward")
    return 0


if __name__ == "__main__":
    sys.exit(main())
