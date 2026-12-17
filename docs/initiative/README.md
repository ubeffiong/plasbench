# Open Plasmid Benchmarking Initiative (OPBI)

*Testing how far plasmid tool comparisons can be trusted. Powered by PlasBench.*

**Programme specification v1.0 · Proposed, for scientific, technical and institutional review · 4 December 2026**

An open programme to establish **how far a comparison between plasmid reconstruction tools can be trusted**, built on the open-source [PlasBench](https://github.com/ubeffiong/plasbench) framework (v0.6.1, GPL-3.0-only).

> **Status in one line.** The software exists. The evidence does not yet: **no result in the repository supports saying that one tool is better than another** ([research question](https://github.com/ubeffiong/plasbench/blob/main/docs/RESEARCH_QUESTION.md)). This programme is the plan to produce that evidence openly, with others.

Companion document: [Partner and contributor brief](PARTNER_CONTRIBUTOR_BRIEF.md)

## Contents

1. [Summary](#1-summary)
2. [Positioning](#2-positioning)
3. [Evidence baseline](#3-evidence-baseline)
4. [Theory of change and results framework](#4-theory-of-change-and-results-framework)
5. [Objectives](#5-objectives)
6. [Scope](#6-scope)
   - [6.6 Planned expansion: independent long-read and hybrid benchmark panels](#66-planned-opbi-expansion-independent-long-read-and-hybrid-benchmark-panels)
7. [Approach and workflows](#7-approach-and-workflows)
8. [Bring your own tool](#8-bring-your-own-tool)
9. [Work packages](#9-work-packages)
10. [Timeline and stage gates](#10-timeline-and-stage-gates)
11. [Governance and institutional approach](#11-governance-and-institutional-approach)
12. [Partnership model](#12-partnership-model)
13. [Open-source participation](#13-open-source-participation)
14. [Equity and capacity strengthening](#14-equity-and-capacity-strengthening)
15. [Resources](#15-resources)
16. [Sustainability, risks, monitoring and publication](#16-sustainability-risks-monitoring-and-publication)
17. [First 90 days and open decisions](#17-first-90-days-and-open-decisions)
18. [Appendices](#18-appendices)

---

## 1. Summary

**Problem.** Plasmids carry resistance and virulence genes between bacteria. Many tools claim to find or reconstruct them from sequencing data, but published comparisons differ in datasets, reference quality, metrics and handling of failures. A user cannot easily tell whether a reported difference is real.

**Question the programme answers** (from the repository):

> When tools that reconstruct or classify plasmids are compared, how much of the apparent difference between them survives independent truth, accounting for failed runs, non-independent isolates, species balance and stricter scoring, and which conclusions can the evidence support?

**Proposition.** A neutral, reproducible, openly governed programme in which datasets carry their evidence, every sample is accounted for, claims are limited to what the data support, and anyone can bring a tool.

**What exists.** A working framework: 20 tool integrations, three trivial baselines, short-read, long-read and hybrid tracks, cohort and panel management, pre-registered scoring decisions, reports, and a submission contract with intake and rescoring.

**What is missing.** Independent evidence, external users, external registration, a second maintainer, filled governance roles, a first external submission, a blind holdout.

**What is asked.** Time, compute, curators, independent assessors and a host institution, released in stages against published go/no-go gates.

**What changes if it succeeds.** Researchers can choose a method knowing the strength of the evidence; developers get a fair, repeatable test of new tools; laboratories in under-represented settings can run, audit and contribute to that test.

---

## 2. Positioning

### 2.1 What OPBI is and is not

| OPBI is | OPBI is not |
|---|---|
| A benchmarking **instrument and community** for plasmid identification, reassembly and binning | An AMR surveillance, outbreak or transmission platform |
| A way to state how strong a comparison is | A promise of one "best tool" |
| Open source, runnable on a user's own computer or cluster | A hosted service that participants must depend on |
| A place to test **new** tools, not only established ones | A new reconstruction algorithm |

---

## 3. Evidence baseline

Four levels, so that no statement runs ahead of its support.

**What exists on real data.** **Cohort 1**, the first real-data run: 10 public isolates, run by the IHVN Bioinformatics Team with PlasBench 0.2.3 on 14 November 2026 (MOB-recon, Platon, plasmidSPAdes and a coverage baseline); [results](https://github.com/ubeffiong/plasbench/blob/main/results_real_cohort1/README.md). It shows that the pipeline runs end to end on real reads and gives a descriptive comparison. It is **not a
ranking**: 9 of its 10 references are provisional. It is exploratory, and none of its isolates is in the planned registered study.

| Capability | Built | Demonstrated on real data | Independently validated | Notes |
|---|:-:|:-:|:-:|---|
| End-to-end isolate pipeline | ✔ | Once, 10 isolates, v0.2.3 | ✘ | Not rebuildable from the repository as it stands |
| 20 tool integrations | ✔ | Partly | ✘ | Real-binary checks cover three: MOB-recon, Platon, plasmidSPAdes |
| Short, long and hybrid tracks | ✔ | Short-read only to any extent | ✘ | No public long-read or hybrid panel |
| Scoring on simulated truth | ✔ | Simulated | ✘ | Inversions and depth variation still to add |
| Bin metrics | ✔ | Partly | ✘ | Length-weighted binning F1 is **provisional**; all audited bin metrics await review |
| Pre-specified scoring decisions and hypotheses H1 to H7 | ✔ | n/a | ✘ | Locked in the repository; **not externally registered** |
| Panels | ✔ | Public regression (7 panels) | ✘ | See 7.1 |
| Submission contract, intake, rescoring | ✔ | Tests and fixtures | ✘ | [submissions repository](https://github.com/ubeffiong/plasbench-submissions) set up; no submissions yet |
| Blind holdout | Audit tool only | ✘ | ✘ | Not operational |
| External users | n/a | ✘ | ✘ | External pilot not started |
| Metagenomic track | ✔ | Limited | ✘ | Experimental |

**Progress on the conditions** ([record](https://github.com/ubeffiong/plasbench/blob/main/docs/FEATURE_FREEZE.md)): three of the six are met. **Met:** the repeat-scoring decision is recorded (4 December 2026); the release gate passes for the core tools without a waiver (real-binary records with named reviewers, 5 December 2026; the plasmidSPAdes check shows only that the tool runs); every environment used for the core tools is locked and database checksums are pinned. **Open:** the protocol is not yet registered externally (the [registration plan](https://github.com/ubeffiong/plasbench/blob/main/docs/REGISTRATION_PLAN.md) and the files are ready; geNomad and gplas2 are optional tools, outside the gate; the registration is held until they also run cleanly on a second isolate outside the registered set, and until the gplas2 author has confirmed how gplas2 is seeded); an independent-truth cohort has not yet been run and archived with a DOI ([cohort run](https://github.com/ubeffiong/plasbench/blob/main/docs/COHORT_RUN.md)); and nobody outside the project has rebuilt it yet ([outside rebuild](https://github.com/ubeffiong/plasbench/blob/main/docs/OUTSIDE_REBUILD.md)). Also open: an external pilot, curated AMR truth, a co-maintainer and domain curator.

**Planned, not started:** a larger external evaluation (about 2,000 isolates), run separately from the repository on a recreated cohort (`evaluation-study-v1`, prepared 5 December 2026) that holds none of the registered isolates. This document anticipates nothing from it. Whether it is exploratory or preregistered is decided before it starts; no result from it exists.

**Feature freeze in force** ([details](https://github.com/ubeffiong/plasbench/blob/main/docs/FEATURE_FREEZE.md)): fixes, evidence, tests and documentation only, until the exit conditions are met (one dated exception for the metagenomic track). **This programme respects it.** No portal, new metric or new integration is scheduled before the freeze lifts. Bringing your own tool by routes A and B needs no change to PlasBench.

---

## 4. Theory of change and results framework

```mermaid
flowchart LR
  subgraph I["Inputs"]
    a["Open framework"]
    b["Curators, assessors, maintainers"]
    c["Public data and compute"]
  end
  subgraph A["Activities"]
    d["Evidence-graded datasets"]
    e["Pre-registered evaluation"]
    f["Open participation"]
  end
  subgraph O["Outputs"]
    g["Versioned panels"]
    h["Archived, rebuildable results"]
    i["Trained contributors"]
  end
  subgraph C["Outcomes"]
    j["Method choice follows evidence"]
    k["New tools tested fairly"]
    l["Wider capacity to run and audit"]
  end
  m["Impact: more trustworthy plasmid genomics for AMR research"]
  I --> A --> O --> C --> m
```

**Assumptions, each to be tested:** (1) independent truth can be assembled for enough species and studies; (2) tool developers and independent assessors will take part; (3) users change method choice when shown evidence strength; (4) a host provides administration and compute.
**What could do harm:** a leaderboard read as clinical advice; a weak result damaging a developer; extraction of data from under-resourced settings without credit. Sections 11 and 14 address these.

### Results framework (targets are proposals)

| Level | Indicator | Baseline (Dec 2026) | Month 12 | Month 36 | Verified by |
|---|---|---|---|---|---|
| Outcome: evidence | Pre-registered comparisons published with archive | 0 | 0 | 2 | DOI, rebuild report |
| Outcome: reproducibility | Outside rebuilds of an archived run | 0 | 1 | 3 | External review log |
| Outcome: participation | Tools brought by external developers | 0 | 2 | 8 | Submission archive |
| Output: datasets | Dataset releases with rights, curator and selection report | 0 under the new rules | 1 | 4 | Release register |
| Output: people | External people completing the pilot or training | 0 | 5 | 40 | Pilot and training records |
| Output: maintainers | People able to review and release | 1 | 2 | 4 | Governance file |

---

## 5. Objectives

| # | Objective (by month) | Measure | Accountable role | Depends on |
|---|---|---|---|---|
| O1 | **Meet all six freeze exit conditions** (M9) | Each condition checked off with a record | Maintainer | Compute, outside rebuilder |
| O2 | **Publish the first independent comparison** of at least five tools with negative controls (M15) | Registered protocol, archive DOI, outside rebuild | Scientific lead | O1, assessor |
| O3 | **Show that outsiders can use it** (M6, repeated M18) | 3 to 5 pilot participants, at least 80% finish unaided | Community lead | Participants |
| O4 | **Open a route for new tools** (M12) | Two external tools submitted and scored | Intake curator | Rules ratified |
| O5 | **Release governed datasets** (M24) | Toy, core, complex and diversity releases, each locked with curator and rights | Dataset curator | Rights review |
| O6 | **Run one independently assessed challenge round** (M36) | Protocol, holdout, assessor report, joint paper | Steering committee | O2, O4, funding |
| O7 | **Remove single-person dependence** (M18) | Co-maintainer and domain curator named; second repository administrator | Host and maintainer | Recruitment |

---

## 6. Scope

### 6.1 Three tasks, never merged into one ranking

| Task | Question | Ranked endpoint today | Does not tell you |
|---|---|---|---|
| Classification | Which sequence is plasmid? | Base-level F1 | Which contigs belong to the same plasmid |
| Sequence reassembly | How much of each plasmid is rebuilt? | Isolate-level CPRR | That structure is correct in every respect |
| Binning reconstruction | Which contigs form each plasmid? | Length-weighted binning F1 (provisional) | Closed, circular plasmids |

Completeness, accuracy, matching, structure and feature preservation are **measures within a task**, shown beside the endpoint. Robustness is examined through strata and ladders (species, depth, plasmid size, complexity). Runtime and memory are reported, not mixed into accuracy.

### 6.2 Tracks

Short-read, long-read and hybrid results are ranked separately. Long-read and hybrid evaluation requires truth independent of the reads under test, otherwise the sample is skipped with the reason. The released panels are short-read only; the planned expansion to long-read and hybrid panels is in [6.6](#66-planned-opbi-expansion-independent-long-read-and-hybrid-benchmark-panels).

### 6.3 Metagenomics

A separate, **experimental** track with its own truth, scoring and report. It names no overall winner and is never combined with isolate results. Its expansion needs mock or independently characterised communities and its own validation.

### 6.4 Outside scope

Transmission and outbreak inference; general AMR surveillance; clinical treatment advice; drug discovery; taxonomic profiling; building a new reconstruction algorithm as a condition of the programme.

### 6.5 Later options, only with evidence and funding

Characterisation tasks (AMR genes, replicon and mobility types) once two curators have established truth; relatedness between plasmids; further bacterial groups.

### 6.6 Planned OPBI expansion: independent long-read and hybrid benchmark panels

*Planned. Proposed for review; no panel of this kind has been released.*

**The gap.** PlasBench can run long-read and hybrid tools locally, but the released OPBI benchmark panels are short-read only, and a fair test of a long-read tool needs references that do not come from its own input reads. So long-read and hybrid tools are not yet assessed on a public panel.

**What is planned.** An OPBI Multi-Technology Benchmark Expansion, inside OPBI and not as a separate initiative or new software. It adds two tracks beside the existing short-read track: long-read (nanopore or PacBio reads to long-read tools) and hybrid (paired short and long reads to hybrid tools). The tracks are scored separately; a hybrid tool is not ranked directly against a long-read-only tool without accounting for their different inputs.

**Reference-independence policy.** A reference built from the same reads a tool is given favours the tool's own input. So references are built from independently prepared libraries and data that are not supplied to the tool being evaluated, with an orthogonal technology where possible (for example, high-accuracy PacBio references against nanopore test reads). The same isolate is used for test and reference, but the reads that built the reference are excluded from the tool's input. Each reference records its method, software versions and read provenance, and is validated for circularity, completeness, structural rearrangements, repeat regions, small plasmids and chromosomal integration, then given a quality tier, not treated as unquestionable truth. Independent sequencing does not by itself make a reference correct: plasmids can be lost or rearranged, and cultures can be mixed, between preparations. Those risks are controlled and documented.

**Pilot panel.** A feasibility pilot of about 20 to 30 isolates, starting with *E. coli* and *K. pneumoniae*, chosen for plasmid diversity (small, large, multi-replicon and repeat-rich) and clinically relevant resistance content. Raw reads, references, metadata, truth labels and validation reports are released. The size is a planning choice, not a statistically justified final panel; expansion depends on plasmid diversity, reference quality, tool coverage and the number of informative cases.

**Scoring and reporting.** The existing scoring is kept (base-level and plasmid-level recovery, complete-plasmid reconstruction, false positives, binning and assignment, fragmentation, time and memory, failures). Results are also stratified by what makes a plasmid hard (small plasmids, homopolymers, repeats, rearrangements) and are not collapsed into one ranking score.

**Stages.** (1) Define the protocol: independence rules, sequencing requirements, eligibility, quality tiers, metrics and submission requirements. (2) Build the pilot panel: find isolates with paired data, generate and validate independent references. (3) Integrate with PlasBench: configure the long-read and hybrid tracks and test end to end. (4) Release the panels, protocols and reproducible results, and open a process for outside tool submissions and updates.

**Limits and gates.** The expansion starts after the short-read evaluation and only if the independent-reference pilot passes pre-set criteria; if it cannot be built at acceptable cost, the gap is reported and not hidden. It adds no new metrics or architecture. It benchmarks tools given specified inputs and does not claim to determine which sequencing platform is best, which would need a different experimental design controlling for extraction, library preparation, coverage and chemistry. First question to settle: whether paired short- and long-read data with independently validated references already exist in public data (allowing a public-data pilot) or must be generated **[CHECK before costing]**. New tool integrations also wait for any development freeze to lift.

---

## 7. Approach and workflows

### 7.1 Datasets: extend what exists

The "OPBI-" names are **programme labels over versioned releases**, not new copies of data.

| Series | Purpose | Built from | State |
|---|---|---|---|
| **OPBI-Toy** | Learn formats, test installs and new tools | The offline `plasbench demo` (synthetic) and `public-v1` (10 isolates) | Inputs exist; packaged release to be made |
| **OPBI-Core** | Public comparison and regression | `public-v2`, `public-v3`, `public-v4`, publication cohorts, panels | Sheets exist; task-specific releases to be curated |
| **OPBI-Controls** | False-positive behaviour | `negative-controls-v1` (136 isolates) | Exists; to be released as a panel |
| **OPBI-Independent** | First fair comparison | `proposed-independent-v1`: 140 isolates, 82 BioProjects, long-read-only truth without polishing | Proposed, not run |
| **OPBI-Complex** | Repeats, many or large and small plasmids, shared regions such as insertion sequences, high-copy plasmids, AMR-carrying plasmids | Strata drawn from the above, plus curated additions. High copy needs a stated definition; the AMR stratum needs curated AMR truth | Proposed |
| **OPBI-Diversity** | Human, animal, food, environmental and under-represented settings | Contributed data with rights | Proposed |
| **OPBI-Holdout** | Blind evaluation | Unpublished data held outside the repository | Not operational |

<details>
<summary>Cohort sheets and panels in the repository today</summary>

| Cohort sheet | Rows | | Cohort sheet | Rows |
|---|--:|---|---|--:|
| public-v1 | 10 | | publication-v1 | 168 |
| public-v2 | 32 | | pub-mobsuite | 95 |
| public-v3 | 98 | | pub-plsmd-filtered | 63 |
| public-v4 | 7,227 | | pub-plsmd-novel | 68 |
| plaseval-ecoli53 | 53 | | pub-connor2025 | 487 |
| negative-controls-v1 | 136 | | pub-teixeira2025 | 5 |
| proposed-independent-v1 | 140 | | pub-teixeira2025-selfbuild | 232 |

| Panel (public regression) | Task | Evaluable / source | Reading |
|---|---|--:|---|
| `teixeira2025-detection` | Classification | 5 / 250 | Availability-selected subset, not representative |
| `teixeira2025-reconstruction` | Sequence reassembly | 5 / 250 | Same five isolates |
| `plaseval-ecoli53-binning` | Binning | 53 / 53 | One species |
| `opbi-independent-classification` | Classification | 140 / 140 | Truth independent of the reads; three species |
| `opbi-independent-binning` | Binning | 140 / 140 | Same isolates |
| `opbi-independent-reassembly` | Sequence reassembly | 140 / 140 | Same isolates |
| `opbi-negative-controls` | Classification | 136 / 136 | Single-replicon controls; one deposited replicon does not prove a strain has no plasmid |

Row counts are not counts of eligible or independent samples. `plasbench cohorts info NAME` gives the evidence for each.
</details>

**Release lifecycle**

```mermaid
flowchart LR
  a["Candidate sheet"] --> b["Online verification"] --> c["Curation: rights, selection report, limitations"] --> d["Two reviewers"] --> e["Locked release with digests"] --> f["Use"]
  f --> g["Correction: new version"]
  f --> h["Retired, shown openly"]
```

```text
plasbench curate-cohort --candidates candidates.tsv --out-dir curation --email <your NCBI contact>
plasbench validate-cohort --samples curation/accepted.tsv --online --write-lock curation/accepted.lock.json
plasbench panels draft <panel.json> 1.1.0
plasbench panels lock <panel.json>
plasbench panels validate
```

**Release package (proposed):** manifest; sample sheet and lock; per-sample metadata; accessions and download instructions rather than copies of large public files; truth tables with evidence; expected outputs; example report; checksums; licence; citation; DOI; and a statement that reference-based tools whose databases contain these genomes will look better than they are.

**Specification process:** problem statement → draft → at least two independent implementations or users → public comment of at least one month → ethics and security review → approved version.

### 7.2 Truth, independence and eligibility

- Reference **quality tier** and **independence from the reads under test** are separate properties. A complete accession alone is not independent truth.
- Primary analysis uses the pre-specified tiers and independence classes. Everything else is labelled exploratory.
- Unknown stays unknown and forms its own stratum. Nothing is inferred to fill a gap.
- Disclose database leakage: truth plasmids public before a tool's database date are flagged.
- Positive and negative controls run with each release. A score outside the control range stops publication until explained.

### 7.3 Evaluation

```mermaid
flowchart LR
  p["Register protocol"] --> r["Freeze versions, databases, budget"] --> x["Run all tools on all samples"] --> s["Score; account for every failure"] --> u["Study and clone aware uncertainty"] --> g{"Evidence enough?"}
  g -- yes --> y["Claim, with limits"]
  g -- no --> n["Report, but name no leader"]
  y --> a["Archive with DOI; outside rebuild"]
  n --> a
```

Every report states dataset release, task, track, denominators, tool and database versions, parameters, environment, per-sample outcomes, failures, evidence tiers, uncertainty and limits. **Not run, failed, skipped, not applicable and not assessable are different from zero.** Means over strata smaller than the policy minimum (proposed: 5) are withheld.

An underpowered comparison is not evidence of equivalence. A new or changed primary metric needs a metric card, an independently written oracle, edge-case tests, review by someone who did not write it, and a new identifier.

```text
plasbench run --cohort public-v1 --threads 8
plasbench run --cohort pub-teixeira2025 --panel-manifest cohorts/panels/teixeira2025-detection/1.0.1/panel.json
plasbench analysis archive-run create --results-dir results --data-dir data --sample-sheet samples.tsv --out run-archive
```

### 7.4 Submissions

```mermaid
stateDiagram-v2
  [*] --> received
  received --> schema_valid
  received --> provenance_incomplete
  schema_valid --> scored_private: curator, with name and reason
  provenance_incomplete --> scored_private: curator
  scored_private --> published: complete provenance only
  published --> [*]
```

A refused intake is recorded under a rejected folder without its content. Withdrawal follows the repository rules. **Accepted means complete and traceable, not correct and not ranked.** Submitted software is never executed at intake. Details: [panels and submissions](https://github.com/ubeffiong/plasbench/blob/main/docs/BENCHMARK_PANELS_AND_SUBMISSIONS.md).

### 7.5 Challenge rounds (later stage)

| Phase | What happens |
|---|---|
| Familiarisation | Toy and public data; at least 3 months before opening |
| Open | Rules, metrics and evaluation code frozen; database cut-off date declared; blind inputs released |
| Close | Dated per task; predictions with versions, parameters and databases |
| Assessment | Independent assessor reproduces and scores |
| Reporting | Developers see their results first; may withdraw from named reporting; joint paper |

Rounds are spaced at least two years apart. A round is not called "blind" until the holdout, steward and access controls are real.

**Between rounds (proposed):** the public panels stay open, so a new tool or version can be submitted and scored under the same rules. Such results are listed
apart from a round's results, with the date and versions, and are never merged into its ranking. Holdout data is never used between rounds. A change to a panel,
metric or rule makes a new version, and results of different versions are not compared as one.

### 7.6 Portal (later, gated)

Start with static, versioned web pages generated from repository files: dataset catalogue, submission guide, published listing. A hosted service is considered only after submission volume shows the need. Any service must keep the engine independent, keep local use fully supported, isolate workers and never run submitted code on upload. Technology is chosen then, not now.

---

## 8. Bring your own tool

**Yes. Participants can bring a new tool**, in any of the routes below.

| Route | You do | Available today | Limits |
|---|---|---|---|
| **A. Submit predictions** | Run your tool yourself; send a bundle | Contract, validation, intake, scoring, and a public [submissions repository](https://github.com/ubeffiong/plasbench-submissions) (none received yet); Zenodo DOI or zip for people without GitHub | Scored from predicted FASTA (plus bins). A table-only classification needs its contigs attached. Scores do not prove which tool made the files. Public panels are short-read only. Nothing is ranked |
| **B. Plug the tool in** | Write one manifest; PlasBench installs, runs and scores it like a built-in | Yes, locally, for short, long and hybrid tracks ([guide](https://github.com/ubeffiong/plasbench/blob/main/docs/ADDING_TOOLS.md)) | Lives on your installation until shared |
| **C. Contribute a built-in** | Pull request with adapter, registry rows, tests, real-binary check | After the feature freeze lifts | Review capacity |
| **D. Controlled execution of your container** | Hand over an image for an isolated worker | Not available (proposed) | Needs security and compute work first |

```mermaid
flowchart LR
  a["Try OPBI-Toy"] --> b["Write manifest (B) or produce predictions (A)"] --> c["Check on public panels"] --> d["Declare version, databases, interests"] --> e["Submit"] --> f["Intake and rescoring"] --> g["Private result and right of reply"] --> h["Public listing, or withdraw"]
```

```text
# Route B
plasbench tools new my_tool
plasbench tools validate my_tool
plasbench install-tools my_tool
plasbench run --cohort public-v1 --tool my_tool

# Route A (or to share a Route B result)
# <unit> is what your tool outputs, for example plasmid_bins or contig_labels
plasbench submission create --panel <panel.json> --results-dir results --tool my_tool \
  --tool-source release:v1.0 --output-unit <unit> --license CC-BY-4.0
plasbench submission package submissions/<bundle>/submission.json --panel <panel.json>
```

**Eligibility:** an immutable version (commit, release tag or image digest); a licence for the submitted files (proposed: CC0-1.0 or CC-BY-4.0); databases with version and checksum; every panel sample accounted for; no patient-identifying data.
**Developer rights:** review how the tool is configured, see results before publication, correct errors on the record, withdraw from named reporting before a round's publication freeze.
**Developer duties:** declare conflicts of interest and any training or database overlap with benchmark data.
**Reaching tool authors (proposed):** before a comparison is published, invite the authors of every compared tool to review its configuration, with the same
material and the same deadline for all. For the first registered comparison these are the authors of MOB-suite, Platon, geNomad, gplas2 and plasmidSPAdes.
Authors of long-read tools such as Plassembler follow once a long-read panel exists. Each invitation and reply, or the lack of one, is recorded. An invitation
is not a partnership or an endorsement.

---

## 9. Work packages

| WP | Purpose | Main activities | Deliverables | Exit gate |
|---|---|---|---|---|
| **WP0 Foundations** (M1-9) | Make results trustworthy | Decide repeat handling; pin and lock; pass release gate; register; independent cohort; archive | D0.1 registration; D0.2 gate record; D0.3 archive DOI; D0.4 outside rebuild | All six freeze conditions met |
| **WP1 Datasets** (M2-24) | Governed releases | Specification; OPBI-Toy; Controls; Core; Complex; Diversity; design and pilot of an independent-reference method for long-read and hybrid panels ([6.6](#66-planned-opbi-expansion-independent-long-read-and-hybrid-benchmark-panels)) | D1.1 specification; D1.2 OPBI-Toy 1.0; D1.3 Core and Controls; D1.4 Complex and Diversity | Each release: curator, rights, selection report, two reviewers, lock |
| **WP2 Participation** (M3-18) | Outsiders can take part | External pilot (first run: the [PEAP charter](PEAP_CHARTER.md)); tool-author review; ratify the remaining submission policy values; announce the submissions repository | D2.1 pilot report; D2.2 first accepted submission; D2.3 two external tools | 80% unaided; intake check running |
| **WP3 Evaluation and holdout** (M6-30) | Independent assessment | First comparison; separate long-read and hybrid evaluation only after the independent-reference pilot passes; appoint assessor and steward; holdout custody; exposure audit | D3.1 comparison paper; D3.2 holdout plan; D3.3 operational holdout | Steward, storage, access log, audit with dispositions |
| **WP4 Community and capacity** (M1-36) | Grow people | Working groups; training; mentoring; documentation; co-maintainer | D4.1 governance file; D4.2 training pack; D4.3 contributor report | Second administrator and co-maintainer named |
| **WP5 Catalogue and access** (M12-30) | Find and use outputs | Static catalogue and listings; review need for a hosted service | D5.1 catalogue; D5.2 build-or-not decision paper | Evidence of demand and funded operation |
| **WP6 Challenge** (M24-36) | One assessed round | Protocol, familiarisation, round, report | D6.1 protocol; D6.2 results and paper | Holdout operational; assessor independent |

**Key risks by package:** WP0 compute and decisions delayed; WP1 rights unclear or truth scarce; WP2 no participants; WP3 no independent assessor; WP4 no recruit; WP5 premature service building; WP6 low entry.

**WP0 comes first.** If funding is small, fund WP0 and WP2 only.

---

## 10. Timeline and stage gates

```mermaid
gantt
  title Proposed schedule in months from start
  dateFormat YYYY-MM-DD
  axisFormat %m
  section Foundations
  WP0 foundations            :a, 2027-01-01, 270d
  section Datasets
  WP1 datasets               :b, 2027-02-01, 690d
  section Participation
  WP2 pilot and submissions  :c, 2027-03-01, 480d
  section Evaluation
  WP3 evaluation and holdout :d, 2027-06-01, 750d
  section Community
  WP4 community              :e, 2027-01-01, 1080d
  section Later
  WP5 catalogue              :f, 2027-12-01, 570d
  WP6 challenge              :g, 2028-12-01, 360d
```

*Calendar dates only let the chart draw: month 1 is whenever funding and a host are agreed.*

| Gate | When | Go if | If not |
|---|---|---|---|
| G1 | M9 | Freeze conditions met | Extend WP0; start no new feature |
| G2 | M12 | Pilot passed; at least one external developer engaged | Fix usability before inviting more |
| G3 | M18 | First comparison published; second maintainer in place | Narrow scope to maintenance and datasets |
| G4 | M24 | Holdout operational; round participants confirmed | Run an open (not blind) exercise and say so |
| G5 | M30 | Demand and operating funds for a service | Keep static pages |

---

## 11. Governance and institutional approach

### 11.1 Bodies

```mermaid
flowchart TB
  sc["Steering committee: majority with no stake in any benchmarked tool"]
  sc --> sci["Scientific working group"]
  sc --> data["Datasets and ethics working group"]
  sc --> soft["Software and infrastructure"]
  sc --> com["Community and training"]
  ass["Independent assessors"] -.reports to.-> sc
  sec["Secretariat at host institution"] --- sc
```

### 11.2 Roles

| Role | Responsibility | Filled? |
|---|---|---|
| Programme lead | Direction, delivery, reporting | To be agreed |
| Maintainer | Releases, protocol changes | One person today |
| Scientific lead | Question, methods, claims | Open |
| Dataset (panel) curator | Selection, provenance, rights | Open |
| Domain curator | Isolate identity and truth suitability | Open |
| Intake curator | Accepts, rejects, withdraws submissions | Open |
| Metric reviewer | Signs off metric cards; not the metric's author | Open |
| Independent assessor | Scores rounds; neither developer nor entrant | Open |
| Holdout steward | Custody, access log, incidents | Open |
| Community lead | Onboarding, training, conduct reports | Open |

**Conflict to manage openly:** the maintainer builds the instrument, so must not be the sole assessor of any comparison, and any relationship with a benchmarked tool is declared and recorded.

### 11.3 Decisions

| Decision | Who | How |
|---|---|---|
| Code fixes and documentation | Maintainers | Pull request review |
| Scoring change | Scientific group | Public request for comment (14 days), changelog, test, affected results, dated amendment |
| Dataset release | Curator plus second reviewer | Release checklist |
| Policy values | Steering committee | Ratified with name and date; all are "proposed" today |
| Sponsorship | Steering committee | **Funding buys no say over tasks, metrics, tools or results** |

### 11.4 Host institution: agreement checklist

A host is **not yet agreed**. The project lead's professional context is the Institute of Human Virology Nigeria; this does not imply its ownership, funding or endorsement ([acknowledgements](https://github.com/ubeffiong/plasbench/blob/main/ACKNOWLEDGMENTS.md)). A written agreement should cover: authorisation to name the institution; intellectual property and the continued GPL-3.0 licence; [name and branding](https://github.com/ubeffiong/plasbench/blob/main/TRADEMARKS.md); data custody; ethics and biosafety review; protected staff time; compute and storage; financial administration; publication freedom, including unfavourable results; exit and continuity.

**What a host gains:** a visible research platform, methods papers and datasets, training and student projects, a base for grant consortia. None is guaranteed.

### 11.5 Ethics, law and security

- Public benchmark data must carry no patient-identifying information; data about people follows the law and approvals of the place of collection.
- Contributed data needs documented permission, licence and any benefit-sharing condition, and respects national genetic-resource rules.
- Misuse risk is low but not zero: do not present rankings as clinical validation.
- Security: no execution of submitted code at intake; archive and path checks; least-privilege access; a published route to report vulnerabilities ([security policy](https://github.com/ubeffiong/plasbench/blob/main/SECURITY.md)); security review before any hosted worker.

---

## 12. Partnership model

| Partner type | Gives | Gets | Entry |
|---|---|---|---|
| Tool developers | A tool, configuration review | Fair test, right of reply, credit | Section 8 |
| Data contributors | Isolates with truth and rights | Authorship or citation, control over terms | Data agreement |
| Public health and reference laboratories | Realistic questions, isolates, users | Method evidence, training | Project agreement |
| Universities and research institutes | Students, curators, assessors, compute | Projects, publications | Letter of collaboration |
| Compute providers | Cluster or cloud time | Acknowledgement, a real workload | Written offer |
| Standards and community networks | Alignment, review, reach | A plasmid test resource | Working group membership |
| Funders | Resources, strategic advice | Open outputs, staged reporting | Grant; no control of results |

**Offer to laboratories (proposed):** run PlasBench on your own isolates and truth to check the pipeline you use. The run is local, so your data stays with you
unless you choose to submit something. It is a method check, not clinical validation, accreditation or surveillance.

**Driver projects:** two or three partners who use the specifications on real work and shape them.
**Onboarding:** read the brief → state interest and conflicts → join one working group call → take a first task. Individuals join freely; institutions join through a named project.
**Credit:** contributor roles recorded per release; authorship agreed **before** work starts using standard contributor-role statements; data providers and assessors are credited as well as developers; accession-only reuse of public data is cited.

---

### Who can take part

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

### Why participate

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

### Value metrics

All are unmeasured today. They are reported with the indicators in [section 4](#4-theory-of-change-and-results-framework), misses as well as hits.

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

Usage comes first: if people cannot complete the demo, the other targets do not matter. The turnaround and review commitments depend on maintainer time, which today is one person, so they begin with two or three invited participants and are reset from measured effort.

## 13. Open-source participation

| Step | You can | Typical time | Recognition |
|---|---|---|---|
| 1 User | Run the demo, report what confused you | 1-2 hours | Review log, with consent |
| 2 Tester | Pilot tasks, test on a new computer or cluster | Half a day | Named in pilot report |
| 3 Contributor | Fix, document, verify a cohort entry, review your tool's configuration | A few days | Release notes |
| 4 Reviewer | Paired review first, then own reviews | 2-4 hours a month | Listed reviewer |
| 5 Maintainer or curator | Own an area, release | 10% of time or more | Governance file, authorship |

**Ask for a feature:** open a [feature request](https://github.com/ubeffiong/plasbench/issues/new?template=feature_request.yml), for example for support for a tool or a kind of dataset. The feature freeze still decides when it
can be built.

**Metagenomic data (experimental track):** useful offers are public, redistributable metagenomes, mock communities or simulations whose plasmid content is
known independently of the reads being scored. Describe the data and its rights in an issue first. These results are kept separate and are not ranked with
isolate results.

**Good first tasks**

- Complete the [external pilot](https://github.com/ubeffiong/plasbench/blob/main/docs/EXTERNAL_PILOT.md).
- Check that your tool is configured fairly.
- Verify isolates and truth evidence for one species.
- Review one metric card with hand-worked examples.
- Rebuild an archived run on another machine.
- Add curated AMR truth with a second curator.

**Rules.** GPL-3.0-only; [contributing guide](https://github.com/ubeffiong/plasbench/blob/main/CONTRIBUTING.md); [code of conduct](https://github.com/ubeffiong/plasbench/blob/main/CODE_OF_CONDUCT.md); feature freeze; people, not AI assistants, are credited in commits.
**Proposed service standards:** acknowledge a contribution within 5 working days; first review within 3 weeks; stale submissions closed with an explanation and an invitation to return.
**To add:** a `GOVERNANCE` path from contributor to maintainer, labelled starter issues, a discussion space, regular open calls, and a second repository administrator.

---

## 14. Equity and capacity strengthening

African and other under-represented settings are a **priority, not a current claim of coverage**.

- Local installation, offline demo and resumable runs matter where bandwidth and compute are limited; measure and publish what a standard laptop can do.
- Training in pairs: run → interpret → audit → contribute.
- Contributors keep authorship, credit and say over their data's terms.
- Report results by source and setting, with unknowns visible; geography is not proof of independence.
- Budget for stipends, connectivity and compute for contributors, not only for central staff.
- Seek alignment with continental and national genomics strategies through their own processes.

---

## 15. Resources

Effort figures are **planning assumptions for discussion**, in person-months (PM) over 36 months. No currency figures are given until a pilot measures real compute and storage.

| Role | Minimum (WP0, WP2) | Core (WP0-WP4) | Expanded (all) |
|---|--:|--:|--:|
| Lead maintainer / research software engineer | 9 | 24 | 30 |
| Bioinformatician (evaluation) | 4 | 18 | 24 |
| Dataset and domain curator | 2 | 12 | 18 |
| Statistician / assessor | 1 | 4 | 8 |
| Community and training | 1 | 8 | 12 |
| Programme management | 1 | 6 | 10 |
| Web and infrastructure | 0 | 0 | 8 |
| **Total PM** | **18** | **72** | **110** |

**Other cost categories:** compute; sequencing-data storage and transfer; new long-read sequencing for independent truth (often the largest scientific cost); archiving; training and travel; contributor stipends; open-access publication; ethics and legal review; security review; institutional overheads.

**Compute note:** plan from measured runs. PlasBench plans parallel work from available memory and CPUs ([resources guide](https://github.com/ubeffiong/plasbench/blob/main/docs/RESOURCES_AND_PARALLEL.md)), but most tool memory figures are still assumptions.

---

## 16. Sustainability, risks, monitoring and publication

### 16.1 Sustainability

Keep the engine usable without any service; automate gates; archive releases with DOIs; share maintenance; mix sources (research grants, institutional time, in-kind compute, training income where allowed); readiness checklist for fiscal sponsorship (more than one contributor, public governance and roadmap). **If funding ends:** publish final releases and archives, mark the project's maintenance state honestly.

### 16.2 Risks

| Risk | Early sign | Response | Owner |
|---|---|---|---|
| One maintainer | Reviews stall | Recruit early; second administrator | Host |
| Little independent truth | Species fall below minimum studies | Fund sequencing; report not assessable | Scientific lead |
| No participants | No enquiries by M9 | Developer-led pilot, driver projects | Community lead |
| Perceived bias | Disputed configurations | Independent assessor; author review; public record | Steering |
| Data leakage | Truth in tool databases | Cut-off dates, flags, exposure audit | Assessor |
| Results misread as clinical | Out-of-context citation | Claim limits in every report | Scientific lead |
| Unclear rights | Missing licence | No release without rights statement | Curator |
| Scope creep | Features before evidence | Feature freeze and gates | Steering |
| Compute shortfall | Queues, partial runs | Batching, partners, smaller declared panels | Programme lead |
| Poor result harms a developer | Complaint | Right of reply and withdrawal | Intake curator |

### 16.3 Monitoring and evaluation

Quarterly review of indicators (Section 4) and gates; yearly public report including failures; external review at M18. Questions: Did conclusions change under the safeguards (H1 to H7)? Could outsiders reproduce them? Did participants change how they choose or build methods? What did the programme cost per usable result?

### 16.4 Publications (directions, not promises)

In the order they depend on each other. Titles are working titles; months are proposed.

| # | Working title | Content | Needs first | Stage, month |
|---|---|---|---|---|
| R | *Do evaluation safeguards change the conclusions of a plasmid reconstruction benchmark? An independent-truth comparison with PlasBench* (preregistration on OSF; not a paper) | Questions, hypotheses H1 to H7, the 140 isolates and 136 negative controls, scoring and analysis rules | Contributors have read and agreed the text | WP0, month 0: before any registered isolate is run. **Not yet registered**; the link is added when it exists |
| 0 | *PlasBench: software for benchmarking plasmid reconstruction tools* (preprint, software note) | Design, dataset and submission contracts, safeguards; **no result from the registered isolates**; not peer reviewed as a preprint | The OSF registration of the study (row R) is public; it follows the contributors' agreement | WP0, proposed; released only after the OSF registration |
| 1 | *PlasBench: an evidence-calibrated framework for benchmarking plasmid reconstruction tools* | The registered study on 140 isolates and 136 negative controls (tool results by task, and which conclusions the safeguards change, H1 to H7), with motivation, architecture, dataset standard, reference evidence, metrics and submission contract | Registration; the registered run complete; outside rebuild | WP0, M9-12; preprint first. Later if computing is limited (the registration allows up to 36 months) |
| E | *Expert-led evaluation of plasmid reconstruction tools on about 2,000 bacterial isolates* (working title) | `evaluation-study-v1`: 2,000 isolates, none in the registered set; exploratory or preregistered, decided before it starts | Its run complete; publication 1 public as a preprint; title, authorship, venue and timing agreed with the expert lead; tool authors on the team do not assess their own tools | Proposed M12-18, after publication 1 |
| 2 | *Comparative evaluation of bacterial plasmid reconstruction methods across diverse genomic datasets* | A wider independent comparison, not repeating publication 1: tools, reference quality, sequencing technologies, complexity, statistical robustness, and what could not be concluded | Paper 1; five or more tools; negative controls | WP3, M15 |
| 3 | *Versioned benchmark datasets for bacterial plasmid reconstruction* (dataset descriptors) | Selection, provenance, truth evidence, independence, rights and limits of each governed release | Locked releases with curator, rights and two reviewers | WP1, M24 |
| 4 | *Dataset-dependent performance and generalisability of bacterial plasmid reconstruction tools* | How performance changes with species, source, depth, plasmid size and complexity | Papers 2 and 3; enough independent studies per stratum; pre-specified strata | WP1 and WP3, M24-30 |
| 5 | *An international community benchmark of computational methods for bacterial plasmid reconstruction* | Challenge design, participating methods, datasets, independent evaluation, results and lessons | Operational holdout; independent assessor | WP6, M36 |
| 6 | *Predictive, evidence-based selection of plasmid reconstruction tools for AMR genomic investigations* | Whether the best tool for a new dataset can be predicted from its characteristics | Papers 4 and 5; curated AMR truth; validation on data not used to build the prediction | After M36 |

**Software update papers (proposed).** At a major release, a short paper may describe what changed since the last one, co-authored with contributors. Authorship
criteria are published before the work for that release starts: a substantial contribution to design, code, data or validation, plus review and approval of
the manuscript and accountability for it. A single merged pull request does not by itself qualify; every contribution is still recorded in the release notes.

**Order.** The registration comes first. Publication 1 reports the registered study and is public before the expert-led evaluation (E), so that exploratory results
cannot shape the registered analysis or be read as confirming it. Months are proposals, counted from the start of the programme.

Titles are claims to be earned. "Evidence-calibrated" and "predictive" are not yet demonstrated properties, and paper 6 would not give clinical or treatment advice. If the evidence does not support a title, the title changes.

**No separate protocol paper is planned.** Row R is a time-stamped preregistration, not an article. A *Registered Report* is a possible alternative to it: the protocol is peer reviewed and accepted by a journal before the data are seen, and the results paper is then published whatever they show. Nature Methods, for one, describes a Registered Report as a comprehensive comparison of established methods, which fits the registered study (rows R and 1) but not the software and framework description (row 0). It is a decision for the scientific lead, with the IHVN Bioinformatics Team, **before** the registered run starts and before registering on OSF, because it cannot be added afterwards and journal review would move the run's start. Until it is decided, the plan stays as above. A journal that accepts the format for a plasmid-tool comparison has not been confirmed.

### 16.5 Where PlasBench is published

| Place | What it gives you | Status on 6 December 2026 |
|---|---|---|
| [GitHub Releases](https://github.com/ubeffiong/plasbench/releases) | Source archive with checksum and component list; the primary download | Current release |
| [Container image (GHCR)](https://github.com/ubeffiong/plasbench/pkgs/container/plasbench) | The same environment on any machine with Docker | Current release |
| [Zenodo (software)](https://doi.org/10.5281/zenodo.22549345) | A permanent DOI to cite; each version has its own | Current release |
| Zenodo (cohort data) | A DOI for the benchmark cohort files | Current release |
| [bio.tools](https://bio.tools/plasbench) | A searchable, standard description | Current release |
| [WorkflowHub](https://workflowhub.eu/workflows/2418) | The scoring workflow as a citable package | Current release |
| Bioconda | One-command installation | Not yet available: [awaiting review](https://github.com/bioconda/bioconda-recipes/pull/72811) |
| BioContainers | Containers built from the Bioconda package, for Nextflow, Snakemake and HPC | Follows Bioconda |
| Galaxy Tool Shed | Align, score and aggregate steps in a web interface | Lists an earlier version; the tools need the Bioconda package |
| OSF Registries | Time-stamped preregistration of the study protocol (not a software download) | **Not yet registered** |

Being listed is not evidence of use, quality or endorsement by these services.

---

## 17. First 90 days and open decisions

**Actions**

1. Review this document with two or three outside readers.
2. Decide the headline treatment of repeated and filtered sequence.
3. Register the protocol externally.
4. Run the release-gate real-tool records and pin remaining versions.
5. Confirm the proposed independent cohort and its compute.
6. Invite three pilot users and two tool developers.
7. Draft the OPBI-Toy specification and package.
8. Approach a host institution with the checklist in 11.4.
9. Name at least a domain curator and a metric reviewer.
10. Publish a governance file and starter issues.

**Decisions only the owner (or a future steering committee) can make:** host; steering membership; submission policy values; authorship rules; which funding scenario to pursue; whether and when to name collaborators.

---

## 18. Appendices

### A. Tool integrations today

| Group | Registry names |
|---|---|
| Binning | `mob_recon`, `gplas2_mob`, `gplas2_external`, `plasbin_flow`, `flye_mob_recon`, `trycycler_mob_recon` |
| Reassembly | `plasmidspades`, `plsmd`, `plassembler`, `hybracter_long`, `hybracter_hybrid` |
| Classification | `platon`, `plascope`, `plasmidec`, `genomad`, `plasme`, `rfplasmid`, `plasmidhunter`, `plasmer`, `plasgraph2` |
| Baselines | `baseline_coverage`, `baseline_reference`, `baseline_replicon` |

Registration means an integration exists, not that it has been validated with the real tool. Check each tool's recorded `validation_status` in [tool_capabilities.tsv](https://github.com/ubeffiong/plasbench/blob/main/config/tool_capabilities.tsv); `adapter_tested` does not mean validated on real data.

### B. Outputs management

| Output | Licence (proposed) | Where | Findable and reusable by |
|---|---|---|---|
| Software | GPL-3.0-only | GitHub, release archives | Versioned releases, citation file |
| Dataset releases (manifests, truth, labels) | CC-BY-4.0 where source terms allow | Public repository with DOI | Identifiers, metadata, checksums |
| Raw reads and assemblies | Source terms | Public sequence archives | Accessions |
| Results and archives | CC-BY-4.0 | DOI repository | Manifest and rebuild command |
| Documentation and training | CC-BY-4.0 | Repository | Plain, versioned |
| Holdout truth | Restricted | Steward's storage | Metadata public, release after retirement |

Self-check against the [Digital Public Goods](https://www.digitalpublicgoods.net/standard) indicators (relevance, open licence, ownership, platform independence, documentation, data extraction, privacy, standards, do-no-harm) is a Month 12 task; **no certification is claimed**.

### C. Glossary

| Term | Meaning |
|---|---|
| Panel | A locked, versioned dataset and task definition |
| Public regression | Reproducible comparison on public data; not independent evaluation |
| Blind evaluation | Against truth participants cannot access |
| Truth independence | The reference was not built from the reads being tested |
| Track | Short-read, long-read or hybrid |
| Feature freeze | Only fixes, evidence, tests and documentation |

### D. Sources and limits of this document

Repository facts were read from the `main` branch on 4 December 2026 (commit `97198af`). External programme pages were read the same day; several could not be read (including H3ABioNet, the Fleming Fund, the CARE principles page, the NIH sharing policy, OpenEBench, precisionFDA, Quest for Orthologs and the published Teixeira article), so nothing here relies on them beyond what is cited. Effort, targets, timings and governance arrangements are proposals.
