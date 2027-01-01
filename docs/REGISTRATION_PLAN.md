# Registration plan: the first independent comparison

**Status on 4 December 2026: not registered.** This page is part of the bundle to be deposited. Condition 4 of [FEATURE_FREEZE.md](FEATURE_FREEZE.md).

## Registered tool set

Tools are compared only within a task, on short reads.

| Task | Tools | Ranked endpoint |
|---|---|---|
| Classification | `platon`, `genomad` | base-level F1 |
| Binning reconstruction | `mob_recon`, `gplas2_mob` | length-weighted binning F1 |
| Sequence reassembly | `plasmidspades` | isolate-level CPRR |

* `gplas2_mob` is seeded by MOB-recon applied to the assembly-graph segments of the same isolate (a second MOB-recon run, not the one scored as its own tool), so the two binning tools are
  **not independent of each other**. Decision record: [gplas2 seed](decisions/2026-12-06-gplas2-seed.md); to be confirmed with the gplas2 author before registration.
* Reassembly has **one** registered tool: it is reported alone, with no comparison, ranking claim or leader. Reassembly also has no strict score.
* `plsmd` was considered and left out before registration: it cannot be installed reproducibly (unpinned Dockerfile upstream, no licence file).
* The baselines run beside them and are not contenders.

## Cohort

[`cohorts/proposed-independent-v1.tsv`](../cohorts/proposed-independent-v1.tsv): 140 isolates from 82 BioProjects, references assembled from long reads alone
and not polished with any reads ([selection](PROPOSED_INDEPENDENT_COHORT.md)). Its verification lock is part of the registration. *Escherichia coli*,
*Klebsiella pneumoniae* and *Salmonella enterica*; *Salmonella* sits exactly at the 20-study minimum.

### Negative controls

All 136 isolates of [`cohorts/negative-controls-v1.tsv`](../cohorts/negative-controls-v1.tsv) (single-replicon complete genomes, 12 species) with its
verification lock, run and reported as a separate study for false-positive plasmid calling. Only **26** have truth assembled from long reads alone and
not polished with any reads: they carry the **primary** false-positive result. The other 110 (91 polished with the benchmark's reads, 19 unknown) are a
sensitivity analysis. A single deposited replicon does not prove that a strain has no plasmid. The two sheets share no isolate but share 12 BioProjects.

## Rules fixed

The parameters in `config/prereg.tsv` (frozen), the hypotheses H1 to H7 in `config/research_hypotheses.tsv` (confirmed 2 December 2026, registered
unchanged), and the [decision on repeats and filtered sequence](decisions/2026-12-04-repeat-scoring.md).

## Relationships

Declared in `config/tool_config_provenance.tsv`. PlasBench collaborates with Julian Paganini, first author of gplas2 and PlasmidEC; the IHVN Bioinformatics
Team makes its own assessment of those tools. The maintainer and that team declare no relationship with the authors of the other tools.

## What had been seen before registration

* Cohort 1 (10 isolates, PlasBench 0.2.3, run by the IHVN Bioinformatics Team on 14 November 2026; [results](../results_real_cohort1/README.md)) was examined,
  including before the 4 December decision on repeats and filtered sequence: its results are exploratory. None of its isolates or their studies is in the
  registered cohort or the negative controls.
* An external, expert-led evaluation of about 2,000 isolates is planned. It **has not started** (project lead, 6 December 2026): its cohort, `evaluation-study-v1`, was
  recreated on 5 December 2026 so that it holds none of the registered isolates ([sheet](EVALUATION_STUDY_COHORT.md)), and an earlier selection of `public-v4` was dropped before any run. **Results from two of its isolates have been seen** (see the bullets below: `escherichia_coli_samn50713113` and
  `klebsiella_pneumoniae_samn61880625`); no others. Whether it will be
  exploratory or itself preregistered is to be decided before it starts: it can be confirmatory only if its cohort, tools and analysis are registered before any of its data are seen.
* Other small real-data runs on four `public-v4` isolates (MOB-recon, Platon, plasmidSPAdes, baseline) were seen: [tables](seen_before_registration/README.md).
  None is registered; one shares a BioProject with registered isolates and negative controls.
* On 6 December 2026 every installed tool, including the registered gplas2 and geNomad, was run on one of those isolates (`escherichia_coli_samn50713113`) to find failures on real
  data, and base-level F1 values were seen. The configurations of gplas2, geNomad and other tools were then changed to fix those failures
  ([tables and findings](seen_before_registration/README.md)). The isolate is in neither registered set.
* On 17 December 2026 the mobile element tables, maps and a hand check were run on that same *E. coli* isolate with 12 tools, and on 20 December 2026 11 tools, the same tables and the hand check were run on a second isolate
  of `evaluation-study-v1`, `klebsiella_pneumoniae_samn61880625` (scores and status: [tables](seen_before_registration/README.md)). Both are in neither registered set. The mobile element results are descriptive and sit
  beside the registered score; the checks on these two isolates are not part of any registered analysis. The check's rules were adjusted after the first isolate and not after the second ([hand-check notes](MGE_HANDCHECK.md)).
* From 14 to 16 December 2026, optional add-on tools were run on one further isolate (`samn62266361`, from a candidate sheet) to show that they work
  ([records](tool-inventory/RUNS.md)). It is in neither registered set.
* In December 2026 a census of insertion sequences was started on the reference sequences of 151 other isolates (not registered). None of them is a registered
  isolate, but they share 8 BioProjects with the main set and 4 with the negative controls. No plasmid tool was run or scored. The census is finished (all 151 annotated) and its small result files are in
  [`cohorts/census/`](../cohorts/census/README.md). On 21 December 2026 geNomad, a registered tool, was run on three census reference replicons that are labelled REVIEW
  ([note](../cohorts/census/REVIEW_REPLICONS.md)); it was run on reference sequences only and nothing was scored.
* Scoring version 3.0 (16 December 2026, [SCORING_CHANGES.md](SCORING_CHANGES.md)) changed how query coverage is judged. The registration is to be made against it, with the commit named.
  Before registering, settle the note in `config/tool_config_provenance.tsv` that the registry and checksum tables name different MOB-suite database records.
* The reference plasmid sequences of the `evaluation-study-v1` sheet were typed with MOB-typer on 8 December 2026 (descriptive; sequences only, no tool scored): [replicon typing](evaluation_study_replicon_types/README.md).
* No result of the registered cohort or negative controls had been produced. Four negative-control isolates had been downloaded and pre-processed on
  21 November 2026; no tool was run on them.
* The analyses added under [GOLD_STANDARD_PLAN.md](GOLD_STANDARD_PLAN.md) have been run only on synthetic test fixtures and the bundled demo. None has been run on the registered
  cohort or the negative controls, and any result they give on an evaluation-study isolate is exploratory.
* Before registration, a **trial run** of four isolates ([`registration/trial-isolates.tsv`](registration/trial-isolates.tsv), picked from `public-v4` by a fixed
  hash) checks the setup and measures time and disk. They are in neither sheet nor their BioProjects, and their truth is short-read-first, so they could
  never enter the headline. Their scores are not part of any registered analysis. Status: run three times, not yet clean ([run 1](registration/trial-run-1-2026-12-28.md), [runs 2 and 3](registration/trial-run-2-2026-12-29.md)); the registered run waits for a clean trial on rebuilt environments with the Platon and MOB-suite databases checked; the text for the OSF form is [osf-trial-paragraph.md](registration/osf-trial-paragraph.md).

## What cannot be assessed, and missing data

* H2 (restricting to independent, headline-tier references) is **not assessable** on the registered cohort: every one of its references already qualifies
  (confirmed with the statistician, 5 December 2026). The software reports it as not assessable.
* An isolate whose public data cannot be obtained after repeated attempts is reported with the reason, left out for all tools and not replaced.

## Limits

* No tool's authors have reviewed its PlasBench configuration.
* Environments are locked (linux-64) for all five tools: `env/environment.lock.yml` (Platon, plasmidSPAdes), `env/mobsuite.lock.yml`,
  `env/environment.genomad.lock.yml` and `env/gplas2.lock.yml` with `env/gplas2.pip.txt`. The geNomad database (1.9) is identified file by file in
  `env/genomad_db.files.sha256`; the MOB-suite and Platon databases are pinned in `config/download_checksums.tsv`.
* geNomad runs from the main environment and cannot be added to the locked one without changing libraries. The cohort run therefore builds its main
  environment from `env/environment.genomad.lock.yml` (same core tool versions, different libraries), for Platon and plasmidSPAdes too.
* gplas2's environment draws some packages from Anaconda's default channels, whose terms of use an institution should check.
* The real-tool checks behind the release gate (MOB-suite, Platon, plasmidSPAdes) ran inside these locks on 5 December 2026; geNomad and gplas2 have no such check.

## Deposit

OSF Registries (the pre-registration record) and Zenodo (an archived copy with a DOI), by the project owner. The links are recorded in
[PROTOCOL_REGISTRATION.md](PROTOCOL_REGISTRATION.md), and the hypotheses then change from `confirmed` to `registered`.
