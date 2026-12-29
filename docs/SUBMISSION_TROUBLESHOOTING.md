# Submission troubleshooting

<!-- Written by python/submission_help.py --write-doc. Edit the catalogue there, not this file. -->

`plasbench submission validate` (and the **Submit results** page of the setup window) reports every problem with a stable code. Find the code
below. Fix all the reported problems, then validate again: some checks only run after earlier ones pass.

A bundle that passes is complete and traceable. It is not thereby scored, ranked or scientifically validated.

## SUB_BUNDLE_MISSING

**Problem:** The bundle folder does not exist.

**Fix:** Check the path. The bundle is the folder that holds submission.json; pass --bundle-dir only when it is a different folder.

## SUB_PATH_UNSAFE

**Problem:** A file path leaves the bundle or goes through a link.

**Fix:** Copy the file into the bundle and list it with a relative path written with '/', without '..', a drive letter or a symbolic link.

## SUB_FILE_MISSING

**Problem:** A file the submission names is not there.

**Fix:** Check the spelling and the folder. Create the bundle again with `plasbench submission create` if files were moved.

## SUB_JSON

**Problem:** A JSON file cannot be read.

**Fix:** Fix the line named in the message. Repeated keys, NaN, Infinity and files over 16 MiB are not accepted.

## SUB_FIELD_MISSING

**Problem:** A required field is absent from submission.json.

**Fix:** Add the field. `plasbench submission create` writes all required fields.

## SUB_FIELD_UNKNOWN

**Problem:** submission.json has a field the contract does not define.

**Fix:** Remove or rename the field. Check the spelling against docs/benchmark-submission/submission.schema.json.

## SUB_FIELD_INVALID

**Problem:** A field has the wrong type or format.

**Fix:** Correct the value as the message describes.

## SUB_VERSION

**Problem:** The contract version is not supported by this PlasBench.

**Fix:** Set "schema_version" to "1.0", or upgrade PlasBench if the bundle uses a newer contract.

## SUB_TOOL_SOURCE

**Problem:** The tool source can change over time, so the run could not be repeated.

**Fix:** Use commit:<hex hash of at least 7 characters>, release:<version tag with a digit> or container:<image>@sha256:<64 hex digits>.

## SUB_TOOL_REGISTRY

**Problem:** The tool's task, track or output unit differs from what PlasBench records for this built-in tool.

**Fix:** Choose a panel for the tool's task and track (config/tool_capabilities.tsv), or give your own tool a different tool ID.

## SUB_PANEL_INVALID

**Problem:** The panel release cannot be used.

**Fix:** Run `plasbench panels validate`. A lock mismatch means a locked file changed: restore it from git (on Windows, check the file out again so it has its original line endings).

## SUB_PANEL_MISMATCH

**Problem:** The submission names a different panel, release, task or track than the panel file given.

**Fix:** Pass the panel.json the submission was made for, or create the bundle again for this panel.

## SUB_PANEL_REQUIRED

**Problem:** No panel file was given.

**Fix:** Pass --panel cohorts/panels/<panel>/<release>/panel.json.

## SUB_SAMPLE_UNKNOWN

**Problem:** A sample ID is not part of the panel or of the declared sample list.

**Fix:** Use the sample IDs of the panel's cohort sheet, and list each result's sample in evaluation.sample_ids.

## SUB_SAMPLE_UNACCOUNTED

**Problem:** Some panel samples are not listed.

**Fix:** List every panel sample. For one you did not run, add a result with status "skipped" or "not_applicable" and a reason.

## SUB_RESULT_DUPLICATE

**Problem:** A sample has more than one result.

**Fix:** Keep one result per sample.

## SUB_RESULT_MISSING

**Problem:** A listed sample has no result.

**Fix:** Add a result for it; "failed" and "skipped" are valid statuses when they carry a reason.

## SUB_RESULT_REASON

**Problem:** A result that did not complete has no reason.

**Fix:** Add a short "reason".

## SUB_RESULT_OUTPUT

**Problem:** A completed result lacks its main output.

**Fix:** Attach an output file whose role equals the tool's output unit, or change the status and give a reason.

## SUB_FILE_DUPLICATE

**Problem:** The same file is listed twice.

**Fix:** List each file once; copy it if two samples really need the same content.

## SUB_FILE_UNLISTED

**Problem:** The bundle holds a file that submission.json does not list.

**Fix:** Delete the extra file (check it holds nothing private), or list it as an output.

## SUB_FILE_EMPTY

**Problem:** An output file is empty.

**Fix:** If the tool ran and predicted nothing, set "empty_prediction": true on that output. Otherwise rerun the tool and replace the file.

## SUB_FILE_CONTENT

**Problem:** An output file is not well formed.

**Fix:** Fix the line named in the message: tables need a header and the same number of columns on every row without nan or inf; FASTA needs unique names and nucleotide sequence.

## SUB_OUTPUT_CONTRACT

**Problem:** The main output does not have what its output unit requires.

**Fix:** See config/output_contracts.tsv: bins need the columns bin_id and sequence_id naming sequences in the sample's FASTA; contig labels are a FASTA of the contigs called plasmid, or a table with sequence_id and label.

## SUB_POSTERIOR_GRAPH

**Problem:** A posterior_graph output does not follow the posterior-graph contract, or belongs to another sample.

**Fix:** Write it as plasbench.posterior_graph/1 (docs/POSTERIOR_GRAPH.md) with sample_id equal to the result's sample_id, then check it with plasbench analysis posterior-graph-validate FILE --gfa GRAPH.gfa.

## SUB_CHECKSUM

**Problem:** A file changed after its checksum was written.

**Fix:** Restore the original file, or write the new SHA-256 and size (creating the bundle again does both).

## SUB_SIZE

**Problem:** A file's size differs from size_bytes.

**Fix:** Restore the original file, or write its current size and SHA-256.
