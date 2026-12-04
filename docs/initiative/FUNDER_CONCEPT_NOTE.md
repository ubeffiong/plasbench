# Open Plasmid Benchmarking Initiative (OPBI): concept note

*Testing how far plasmid tool comparisons can be trusted. Powered by PlasBench.*

**Trustworthy comparison of bacterial plasmid reconstruction methods · Proposed · 4 December 2026**

[Full specification](README.md) · [Partner and contributor brief](PARTNER_CONTRIBUTOR_BRIEF.md) · [Software](https://github.com/ubeffiong/plasbench)

## The problem

Plasmids move antimicrobial resistance between bacteria. Researchers and laboratories rely on software to find and reconstruct them from sequencing data, yet published comparisons differ in datasets, reference quality, metrics and how failures are counted. Method choices, and conclusions built on them, can rest on differences that would not survive a stricter test.

## The proposition

An open, neutral programme that answers: **how much of the apparent difference between tools survives independent truth, honest failure accounting, non-independent isolates, species balance and stricter scoring?** It publishes what the evidence supports, and says so when it supports nothing. New tools can join.

## Where we are, plainly

| In place | Not yet in place |
|---|---|
| Open-source framework (v0.6.1, GPL-3.0) with 20 tool integrations and 3 baselines | Any result that supports comparing tools |
| Short-read, long-read and hybrid tracks; three tasks scored separately | External registration of the protocol |
| Public cohorts and three locked regression panels (two have only 5 of 250 source isolates) | Independent assessment and a blind holdout |
| Scoring decisions and seven hypotheses fixed in advance in the repository | External users and a second maintainer |
| Submission contract, intake and rescoring | Any external submission (the repository is set up) |

A larger external evaluation (about 2,000 isolates) is under way separately; no outcome is assumed. The project is in a self-imposed **feature freeze** until its evidence catches up with its software. Participants can still bring tools.

## Objectives

| By month | Objective | Proof |
|---|---|---|
| 6 | Outsiders can use it | 3-5 pilot users, at least 80% unaided |
| 9 | Results are trustworthy | Registration, passing release gate, archive with DOI, outside rebuild |
| 12 | New tools can join | Two external tools submitted and scored |
| 15 | First independent comparison | At least five tools, negative controls, rebuildable |
| 18 | Not dependent on one person | Co-maintainer, domain curator |
| 24 | Governed datasets | Locked releases with rights, curator and reviewers |
| 36 | One independently assessed challenge round | Holdout, assessor report, joint paper |

## Why people will take part

Participants get a fair, repeatable test and a say in the rules while they are being set; developers see results first; data contributors and others are credited. No ranking, funding or authorship is promised in advance.

| Proposed month 12 value measure | Target |
|---|---|
| New users completing the demo unaided | 80% |
| Installation to first scored result with a participant's own tool | Under 1 day (median) |
| Submission to private result | 15 working days (median) |
| Participants reporting a result changed what they did | At least 3 |
| Contributors active again within 6 months | 40% |

## Theory of change

If datasets carry their evidence, protocols are fixed before results are seen, failures are counted, outsiders can reproduce and take part, and capacity is built where the data come from, then method choice will follow evidence, developers will improve tools against a fair test, and plasmid findings in AMR research will be more dependable. The main assumptions (enough independent truth; willing developers and assessors; a committed host) are tested at stage gates.

## Work and gates

| Package | Months | Result |
|---|---|---|
| WP0 Foundations | 1-9 | Freeze exit conditions met |
| WP1 Datasets | 2-24 | Toy, core, control, complex and diversity releases |
| WP2 Participation | 3-18 | Pilot, submission route, external tools |
| WP3 Evaluation and holdout | 6-30 | First comparison; blind capability |
| WP4 Community and capacity | 1-36 | Trained contributors, shared maintenance |
| WP5 Catalogue and access | 12-30 | Static catalogue; service only if justified |
| WP6 Challenge | 24-36 | One assessed round |

Funding can be released at gates (months 9, 12, 18, 24, 30). Each gate has a stated fallback, so a missed target narrows scope instead of lowering the standard.

## What is distinctive

Evidence grading of every reference; independence from the reads under test; failures and skipped samples counted; uncertainty that respects related isolates; refusal to name a leader without support; local, open execution. It builds on, and does not duplicate, strong prior studies and community efforts such as CAMI.

## Resources requested

Planning assumptions over 36 months; to be costed with a host after a pilot measures compute and storage.

| Scenario | Covers | Person-months | You get |
|---|---|--:|---|
| Minimum | WP0, WP2 | 18 | Trustworthy foundations and external testing |
| Core | WP0-WP4 | 72 | Plus datasets, first comparison, holdout work, community |
| Expanded | All | 110 | Plus catalogue and a challenge round |

Also: compute, storage, **new long-read sequencing for independent truth**, archiving, training, contributor stipends, open access, ethics, legal and security review, overheads.

## Main risks

| Risk | Response |
|---|---|
| Single maintainer | Recruit and document early; gate at month 18 |
| Too little independent truth | Fund sequencing; report "not assessable" |
| Low participation | Pilot, driver projects, developer rights |
| Perceived bias | Independent assessors; steering majority without tool interests |
| Results over-read | Claim limits in every output; no clinical claims |

## Open science and responsibility

Open-source code, openly licensed datasets and results where source terms allow, DOIs and checksums, managed access for holdout truth, no patient-identifying data, credit for data contributors, and capacity building with priority for under-represented settings. Sponsorship gives no control over tasks, metrics or results.

## The ask

1. Funding for at least the minimum scenario, preferably core.
2. A host institution willing to agree custody, administration and publication freedom (none is committed today).
3. Introductions to independent assessors, data contributors and compute providers.
