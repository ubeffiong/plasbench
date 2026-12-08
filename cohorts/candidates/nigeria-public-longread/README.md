# Nigerian public long-read isolates (candidate list, not a cohort)

198 public Nigerian isolates (*E. coli*, *K. pneumoniae*, *Salmonella enterica*) found in NCBI SRA on 7 December 2026 and checked for library type, read layout, depth, duplicates and declared country. Tier A: public paired Illumina and long reads (54); tier B: same, environment or animal source (22); tier C: long reads only, human source (122; short reads would be simulated).

This is a list of candidates. It is **not a cohort sheet and PlasBench cannot run it yet**: the truth would be a reference built from the isolate's long reads alone (no short-read polishing), which needs a truth type that does not exist in PlasBench, and the feature freeze bars adding one. The existing `self_assembled_hybrid` mode builds a Unicycler hybrid from the benchmark's own short reads and is therefore not independent.

Nothing here has been reviewed by a second person. `geo_loc_name` is submitter-declared. Accessions and credits: [DATA_SOURCES.md](DATA_SOURCES.md). The scripts that build the references and run the analysis outside PlasBench are kept with the grant planning material, not in this repository.

## Get only these files (any PC with git: Windows, macOS, Linux)

```
git clone --depth 1 --filter=blob:none --sparse --branch data/nigeria-public-candidates https://github.com/ubeffiong/plasbench.git plasbench-nigeria
cd plasbench-nigeria
git sparse-checkout set cohorts/candidates/nigeria-public-longread
```

The three files are then in `cohorts/candidates/nigeria-public-longread/`. Once this branch is merged, replace `data/nigeria-public-candidates` with `main`. To add them to an existing PlasBench clone instead, run `git fetch origin <branch>` and `git checkout origin/<branch> -- cohorts/candidates/nigeria-public-longread` inside it.
