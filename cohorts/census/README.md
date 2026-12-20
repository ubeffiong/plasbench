# Insertion sequence census, publication-v1: the small result files

For each of the 151 isolates of the census, this folder keeps the files that record what was called, so the counts can be re-derived without annotating again:

| File | What it is |
| --- | --- |
| `truth_features.tsv` | The insertion sequences (ISEScan, 3,410 loci) and resistance genes (AMRFinderPlus, 1,871 calls) found on the 151 references. |
| `annotation_provenance.json` | Which callers ran, their versions, and the calls; the ISEScan and AMRFinderPlus runs, with their versions and run times. |
| `truth.tsv`, `sequence_report.jsonl` | The reference's sequences and their NCBI sequence report. |

`publication-v1.not-registered.tsv` lists the isolates that were checked against the registered cohorts and are not in them.

**What is not here:** the reference FASTA files (download them again from the accession in `truth.tsv`), ISEScan's working folders (about 390 MB), and the ISfinder sequence file, which is not redistributed. The annotation is re-run with `data/is_census/run_census.sh`.

The files are copied from `data/is_census/publication-v1/`, which is ignored by git. Absolute paths in the provenance files were made relative to the repository folder.
