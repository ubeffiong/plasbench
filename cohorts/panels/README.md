# Versioned benchmark panels

Each release is stored as `cohorts/panels/<panel-id>/<release>/panel.json` plus
`panel.lock.json`. The manifest points at the existing sample cohort TSV using
a path relative to the repository root. It records the evaluation task and
track, source population, intended use, citation, strata columns, known
limitations, and the evidence files behind the release (`source_files`). The
lock covers the manifest, the sample sheet, and those evidence files.

List and validate releases with:

```text
plasbench panels list
plasbench panels validate
```

Current releases:

| Panel | Release | Cohort sheet | Status |
|---|---:|---|---|
| `teixeira2025-detection` | 1.0.1 | `cohorts/pub-teixeira2025.tsv` | Public regression; classification; five evaluable rows from a 250-isolate paper population |
| `teixeira2025-reconstruction` | 1.0.1 | `cohorts/pub-teixeira2025.tsv` | Public regression; sequence reassembly; same evaluable subset and limitations |
| `plaseval-ecoli53-binning` | 1.0.1 | `cohorts/plaseval-ecoli53.tsv` | Public replication; 53 E. coli isolates, same-read truth limitation |

Each panel's 1.0.0 release stays locked and valid (without `source_files`).

All public panel IDs represent public regression data. There is no operational
blind holdout in the repository. `private_holdout` manifests are rejected in
this checkout; use access-controlled infrastructure with an exposure audit
before making an independent-performance claim.
