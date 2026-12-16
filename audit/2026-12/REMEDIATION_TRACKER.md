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
- [ ] Phase 0: baseline (suite, demo, lint, hashes of results)
- [ ] Phase 1: reconnaissance (architecture, CLI, stages, tests)
- [x] Phase 2: defect discovery (register: `ISSUE_REGISTER.tsv`; security items are held outside tracked files)
  - [x] Scoring and truth independence
  - [x] Aggregation, statistics, recommendations
  - [x] Workflow and resume
  - [x] Command line
  - [x] Report and window
  - [x] Adapters, imports, validation, repair, security
- [ ] Phase 3: P0 and P1 fixes
- [ ] Checkpoint with the owner
- [ ] Phase 4: P2 and P3
- [ ] Phase 5: final verification and report
