# Remediation tracker: audit of December 2026

Branch `audit/comprehensive-2026-12`, started from `main` at 7bcc209 (release v0.6.3 plus 114 commits). Continue from the first
unticked item. Do not treat an unticked item as done.

## Rules for this audit
* Clear calculation errors are fixed with a test and a list of affected results. Changes to a metric definition or ranking rule are left to the owner.
* Feature freeze exception recorded in `docs/FEATURE_FREEZE.md` (2026-12-16).
* No push, pull request or workflow run without asking. No AI attribution in commits.
* Security details are not written to tracked files (`SECURITY.md`).
* Tests run in a separate clone (WSL `~/pb-audit`).

## Checklist
- [x] Phase 0: baseline on `main`: every registered test (635, 5 failures), demo with hashes of its tables, lint; stage 6 on a copy of real cohort 1 with old and new code
- [x] Phase 1: reconnaissance ([RECONNAISSANCE.md](RECONNAISSANCE.md))
- [x] Phase 2: defect discovery (register: `ISSUE_REGISTER.tsv`; security items are held outside tracked files)
  - [x] Scoring and truth independence
  - [x] Aggregation, statistics, recommendations
  - [x] Workflow and resume
  - [x] Command line
  - [x] Report and window
  - [x] Adapters, imports, validation, repair, security
- [x] Phase 3: P0 and P1 fixes (PB-002 and PB-007 after the owner's decisions)
- [x] Checkpoint with the owner: the owner approved the suggested rules for PB-002, PB-007 and PB-049; they are implemented (scoring version 3.0).
  The planned stop before P2 had been waived ("continue till completion").
- [x] Phase 4: P2 and P3 (PB-049 after the owner's decision)
- [x] Phase 5: final verification and report (results in [AUDIT_REPORT.md](AUDIT_REPORT.md) section E, taken at 237c0be)
