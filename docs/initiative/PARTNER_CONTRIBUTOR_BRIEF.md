# Join the Open Plasmid Benchmarking Initiative (OPBI)

*Testing how far plasmid tool comparisons can be trusted. Powered by PlasBench.*

**For tool developers, data holders, laboratories, researchers, students and institutions · Proposed · 4 December 2026**

[Full specification](README.md) · [Software](https://github.com/ubeffiong/plasbench)

We are building a fair, open test of tools that find and reconstruct bacterial plasmids. **It is early.** The software works; no result yet supports saying one tool beats another. A first small run on real data exists ([cohort 1](https://github.com/ubeffiong/plasbench/blob/main/results_real_cohort1/README.md): 10 isolates, exploratory, not a ranking). Joining now means shaping how that is decided.

## Who can take part

**Anyone can take part.** There is no requirement of degree, affiliation, country or career stage. Students, early-career researchers and people without an institution are welcome. Requirements apply to what you contribute.

**Everyone** (proposed): follow the code of conduct; declare any interest in a benchmarked tool (building, maintaining or being paid for it); share no patient-identifying or restricted data. A GitHub account is needed only for some routes.

**To submit tool results** ([submission rules](https://github.com/ubeffiong/plasbench-submissions/blob/main/RULES.md)):

- one tool and version per submission, on a public regression panel;
- a fixed version (commit, version tag or container digest);
- parameters, and every reference database with version and checksum;
- every panel sample accounted for as completed, failed, skipped or not applicable, with reasons for the last three;
- a CC0-1.0 or CC-BY-4.0 licence and the right to publish;
- a public contact or a citation;
- no file over 50 MiB, and no programs, scripts or containers.

Without a GitHub account, send a zip or Zenodo version DOI to the curator with written permission to publish. Accepted means complete and traceable, not correct or ranked. Public panels cover short reads only. Two older panels have five isolates each. After a run, `plasbench submission offer` (or **Submit…** in the window) shows what fits and how to send it; nothing is sent without your confirmation.

**Other roles** (proposed criteria):

| Role | What you need |
|---|---|
| Pilot tester | A computer that can run the demo and willingness to record where you got stuck; no expertise |
| Data contributor | Isolates with a complete reference assembly and matching reads, how the reference was built, and documented rights to share |
| Cohort or domain curator | Microbiology or genomics knowledge of the organisms |
| Metric reviewer | Statistics or bioinformatics skill; not the metric's author |
| Independent assessor | No stake in any entered tool, and not its developer |
| Institution | A named contact and a written collaboration agreement |

## Why participate?

> **Bring your tool or your isolates. We test fairly, show you the result first, credit your work, and say plainly what the evidence cannot support.**

What we can offer today is **a fair, repeatable test and a say in the rules while they are still being set**, not prestige, funding or a proven ranking.

| Participant | Why join | What it costs you | What you do not get |
|---|---|---|---|
| Tool developer | Test on common data, find failure cases, reply before publication | Packaging the tool, a few days (estimate, not yet measured) | A promise of ranking well, or of any ranking yet |
| Data contributor | Your isolates become a cited reference; your settings are represented | Curation and rights paperwork | Control over results |
| Laboratory or user | Know which method suits your data and how sure that is | Compute and staff time | Clinical validation |
| Researcher or student | Authorship where earned, skills, a public record | Hours, unpaid unless funded | Automatic authorship |
| Institution | A research platform, training, a base for grants | Staff, compute, administration | Guaranteed funding |
| Funder | Open, reusable evidence released in stages | Money | Influence over results |

### How we will know it was worth your time

| Value promised | Metric | Month 12 target (proposed) |
|---|---|---|
| Easy to start | New users completing the demo unaided | 80% |
| Cheap to join | Median time from installation to first scored result with your own tool | Under 1 day |
| Responsive | Median time from submission to private result | 15 working days |
| Fair | Developers offered configuration review before publication | 100% |
| Useful | Participants reporting, with an example, that a result changed what they did | At least 3 |
| Reproducible | Outside rebuilds of an archived run | At least 1 |
| Credit delivered | Contributors credited as agreed | 100% |
| Open to all | Participants from under-represented settings | Measure first, then set |
| Worth returning | Contributors active again within 6 months | 40% |

These are commitments we intend to measure and publish, including misses. We start small, because there is one maintainer today.

## Bring a new tool

**Yes, you can.**

| Route | How | Note |
|---|---|---|
| Send predictions | Run your tool yourself and build a submission bundle | Open a pull request on the [submissions repository](https://github.com/ubeffiong/plasbench-submissions), or send a zip or Zenodo DOI. Scored from predicted FASTA; short-read public panels only |
| Plug it in | One manifest file; PlasBench installs, runs and scores it | Works today, locally, for short, long and hybrid reads |
| Make it built-in | Pull request with adapter and tests | After the current feature freeze |

```text
plasbench tools new my_tool
plasbench tools validate my_tool
plasbench install-tools my_tool
plasbench run --cohort public-v1 --tool my_tool
```

Guides: [adding a tool](https://github.com/ubeffiong/plasbench/blob/main/docs/ADDING_TOOLS.md) · [panels and submissions](https://github.com/ubeffiong/plasbench/blob/main/docs/BENCHMARK_PANELS_AND_SUBMISSIONS.md)

**You can** review your tool's configuration, see results first, correct errors on the record and withdraw from named reporting before publication.
**We ask** for an immutable version, database versions and checksums, a licence for your files, every sample accounted for, and your conflicts of interest.

**Tool authors:** we plan to invite the authors of every compared tool to review its configuration before a comparison is published, on equal terms.

## Other ways in

| You are | You can | You get |
|---|---|---|
| A bioinformatics user | Try the demo, join the pilot, report problems | Early access, named credit with consent |
| A microbiologist or AMR researcher | Check isolate identity and truth; shape questions | Curator credit, publications where earned |
| A laboratory with isolates | Contribute data with documented rights | Authorship or citation; terms you agree |
| A statistician or methodologist | Review metrics; assess independently | Reviewer or assessor role |
| A student or early-career researcher | Starter tasks, mentoring, training | Experience and a public record |
| An institution | Host, supply curators or compute, run a driver project | Research platform and training base |

**Laboratories:** you can run PlasBench on your own isolates to check the pipeline you use, and your data stays with you. This is not clinical validation or
accreditation.

**Ideas and data:** open a [feature request](https://github.com/ubeffiong/plasbench/issues/new?template=feature_request.yml). For the experimental metagenomic track, offer public, redistributable data whose plasmid content is
known independently of the scored reads.

**Software papers:** a major release may have an update paper, with authorship under criteria published in advance. One pull request does not by itself qualify.

## Your first week

1. Read this page and the [code of conduct](https://github.com/ubeffiong/plasbench/blob/main/CODE_OF_CONDUCT.md).
2. Install and run the demo ([quick start](https://github.com/ubeffiong/plasbench/blob/main/docs/QUICKSTART.md)); note every point where you needed help.
3. Open an [issue](https://github.com/ubeffiong/plasbench/issues/new/choose) saying who you are, what you want to do and any interest in a benchmarked tool.
4. Take one task: the [external pilot](https://github.com/ubeffiong/plasbench/blob/main/docs/EXTERNAL_PILOT.md), a configuration review, a cohort check, a metric review or an archive rebuild.

## Time and recognition

| Level | Time | Recognition |
|---|---|---|
| Try and report | 1-2 hours | Review log |
| Test | Half a day | Pilot report |
| Contribute | A few days | Release notes |
| Review | 2-4 hours a month | Listed reviewer |
| Maintain or curate | 10% or more | Governance role, authorship |

## Ground rules

- Open source (GPL-3.0-only). See [contributing](https://github.com/ubeffiong/plasbench/blob/main/CONTRIBUTING.md).
- Evidence before features: a feature freeze is in force. You can still bring a tool by the first two routes.
- Never share patient-identifying or restricted data; use accessions.
- Argue with evidence. Credit others.
- No funder or partner controls results.
- Using the PlasBench name for modified or hosted versions follows the [branding policy](https://github.com/ubeffiong/plasbench/blob/main/TRADEMARKS.md).
