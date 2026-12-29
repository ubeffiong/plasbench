# Running a blind hold-out

Status: **the tooling exists; no hold-out is operating.** `config/prereg.tsv` and `docs/EXTERNAL_BENCHMARK_PROTOCOL.md` section 6 still say `holdout_operational = no`, and nothing here changes that. It changes when the owner names a steward and a first hold-out set.

A hold-out counts only if nobody outside the steward has seen its truth and anyone can check that. This page says who does what, and which command supports each step.

## Roles

- **Steward.** A named person who holds the truth of the hold-out, runs the scoring and keeps the access log. The steward is not a tool developer whose tool is being scored. Not yet named.
- **Submitter.** Anyone running a tool on the hold-out reads. Receives aggregate metrics only.
- **Reviewer.** Judges truth replicons for the truth audit (below). Never sees which tool produced what.

## Steps

1. **Freeze before sequencing.** Tool version, database release date and settings are recorded in the run manifest (and attested with `plasbench attest create`) *before* the new isolates are sequenced. A tool changed afterwards is a new entry, not an update.
2. **Log every access.** `plasbench analysis holdout log-add --log access.jsonl --actor NAME --action read --holdout ID --purpose WHY` writes one JSON line carrying the hash of the line before it. `log-verify` names the first line that was edited, removed or reordered. This shows the log was not rewritten; it cannot show that an access was logged in the first place, so the steward logs each one at the time.
3. **Score blind.** The steward scores a submission against the truth with the normal pipeline, then `plasbench analysis blind-release --scores scores.tsv --log access.jsonl --round R1 --holdout ID --tool T --tool-version V --submitter NAME --freeze freeze.tsv --canary canary.txt --out release.tsv` checks the log chain, that the version is the frozen one, that the tool is within its submission cap and that enough isolates were scored, and writes only per-metric aggregates; every refusal and release is logged. Separately, before anything leaves, `plasbench analysis holdout leak-check --canary canary.txt --files FILE...` scans the files to be shown for the canary names and sequences (either strand, 40 bases or more) of isolates whose truth must never appear; it exits 1 on any hit. A canary isolate (a real or decoy isolate whose truth is never released) is included in every round so a leak of truth shows up.
4. **Guard against tuning to the hold-out.** One frozen tool version per round, a cap on submissions per tool and round and aggregate-only feedback are enforced by `blind-release`. The private re-test on a fresh slice before any claim is made is not automated: the steward does it and records it in the access log.
5. **Exposure audit.** After each round the steward lists who accessed what from the log and states any exposure; an exposed hold-out set is retired, not reused.
6. **Truth audit by blinded reviewers.** `plasbench analysis holdout audit-packet --replicons table.tsv --stratum-column difficulty --per-stratum 5 --seed N --packet-out packet.tsv --key-out key.tsv` writes a seeded packet with equal numbers from each stratum, blind identifiers and shuffled order; the key stays with the steward. Reviewers record decisions in the truth ledger (`plasbench analysis truth-ledger`), whose agreement table gives Cohen's kappa per question, and `rank-stability`-style reruns under alternate truth show how much disagreement matters. The reviews themselves need people; this only builds the packet.

## Biosecurity and data sharing

Truth tables for resistance and virulence cargo are shared at the level the cohort already publishes (replicon identity, size, resistance-gene presence). Sequences of a hold-out are access-controlled until the round closes, then released with the data. Anything that would identify a patient or a site is never part of a cohort. The steward decides case by case and records the decision in the access log.

## What this does not do

It does not name the steward, choose the first hold-out, obtain non-public datasets or run the reviews. Those are owner decisions and people's time.
