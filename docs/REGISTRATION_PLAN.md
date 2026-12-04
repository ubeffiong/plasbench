# Registration plan: the first independent comparison

**Status on 4 December 2026: not registered.** This page is part of the bundle to be deposited. Condition 4 of [FEATURE_FREEZE.md](FEATURE_FREEZE.md).

## Registered tool set

Tools are compared only within a task, on short reads.

| Task | Tools | Ranked endpoint |
|---|---|---|
| Classification | `platon`, `genomad` | base-level F1 |
| Binning reconstruction | `mob_recon`, `gplas2_mob` | length-weighted binning F1 |
| Sequence reassembly | `plasmidspades`, `plsmd` | isolate-level CPRR |

* `gplas2_mob` is seeded by this run's MOB-recon output, so the two binning tools are **not independent of each other**.
* Reassembly has no strict score, so no reassembly leader is confirmed under strict scoring.
* The baselines run beside them and are not contenders.

## Cohort

[`cohorts/proposed-independent-v1.tsv`](../cohorts/proposed-independent-v1.tsv): 140 isolates from 82 BioProjects, references assembled from long reads alone
and not polished with any reads ([selection](PROPOSED_INDEPENDENT_COHORT.md)). Its verification lock is part of the registration. *Escherichia coli*,
*Klebsiella pneumoniae* and *Salmonella enterica*; *Salmonella* sits exactly at the 20-study minimum.

## Rules fixed

The parameters in `config/prereg.tsv` (frozen), the hypotheses H1 to H7 in `config/research_hypotheses.tsv` (confirmed 2 December 2026, registered
unchanged), and the [decision on repeats and filtered sequence](decisions/2026-12-04-repeat-scoring.md).

## Relationships

Declared in `config/tool_config_provenance.tsv`. PlasBench collaborates with Julian Paganini, first author of gplas2 and PlasmidEC; the IHVN Bioinformatics
Team makes its own assessment of those tools. The maintainer and that team declare no relationship with the authors of the other tools.

## What had been seen before registration

* Cohort 1 (10 isolates, PlasBench 0.2.3) was examined: its results are exploratory.
* An external, expert-led evaluation of about 2,000 isolates is running. **Whether any of its results had been seen is not yet confirmed.** It is not
  confirmatory for anything chosen after its data were seen.
* No result of the registered cohort had been produced.

## Limits

* No tool's authors have reviewed its PlasBench configuration.
* Environments are locked for MOB-recon, Platon and plasmidSPAdes. Those of geNomad, gplas2 and plsMD are locked, and the geNomad database and PLSDB
  sequences identified by checksum, **before the cohort is run**; until then results for them are not rebuildable to the same standard.
* plsMD searches PLSDB, so database leakage must be screened with the release actually used.

## Deposit

OSF Registries (the pre-registration record) and Zenodo (an archived copy with a DOI), by the project owner. The links are recorded in
[PROTOCOL_REGISTRATION.md](PROTOCOL_REGISTRATION.md), and the hypotheses then change from `confirmed` to `registered`.
