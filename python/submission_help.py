#!/usr/bin/env python3
"""What each submission validation code means and how to fix it.

One catalogue, used by the validator (python/benchmark_submission.py: every problem carries its fix), by the command line summary, by the setup
window, and by docs/SUBMISSION_TROUBLESHOOTING.md (written from here: `python python/submission_help.py --write-doc`).
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "SUBMISSION_TROUBLESHOOTING.md"

# code -> (what is wrong, how to fix it)
HELP = {
    "SUB_BUNDLE_MISSING": ("The bundle folder does not exist.",
                           "Check the path. The bundle is the folder that holds submission.json; pass --bundle-dir only when it is a different folder."),
    "SUB_PATH_UNSAFE": ("A file path leaves the bundle or goes through a link.",
                        "Copy the file into the bundle and list it with a relative path written with '/', without '..', a drive letter or a symbolic link."),
    "SUB_FILE_MISSING": ("A file the submission names is not there.",
                         "Check the spelling and the folder. Create the bundle again with `plasbench submission create` if files were moved."),
    "SUB_JSON": ("A JSON file cannot be read.",
                 "Fix the line named in the message. Repeated keys, NaN, Infinity and files over 16 MiB are not accepted."),
    "SUB_FIELD_MISSING": ("A required field is absent from submission.json.",
                          "Add the field. `plasbench submission create` writes all required fields."),
    "SUB_FIELD_UNKNOWN": ("submission.json has a field the contract does not define.",
                          "Remove or rename the field. Check the spelling against docs/benchmark-submission/submission.schema.json."),
    "SUB_FIELD_INVALID": ("A field has the wrong type or format.",
                          "Correct the value as the message describes."),
    "SUB_VERSION": ("The contract version is not supported by this PlasBench.",
                    'Set "schema_version" to "1.0", or upgrade PlasBench if the bundle uses a newer contract.'),
    "SUB_TOOL_SOURCE": ("The tool source can change over time, so the run could not be repeated.",
                        "Use commit:<hex hash of at least 7 characters>, release:<version tag with a digit> or container:<image>@sha256:<64 hex digits>."),
    "SUB_TOOL_REGISTRY": ("The tool's task, track or output unit differs from what PlasBench records for this built-in tool.",
                          "Choose a panel for the tool's task and track (config/tool_capabilities.tsv), or give your own tool a different tool ID."),
    "SUB_PANEL_INVALID": ("The panel release cannot be used.",
                          "Run `plasbench panels validate`. A lock mismatch means a locked file changed: restore it from git (on Windows, check the file out again "
                          "so it has its original line endings)."),
    "SUB_PANEL_MISMATCH": ("The submission names a different panel, release, task or track than the panel file given.",
                           "Pass the panel.json the submission was made for, or create the bundle again for this panel."),
    "SUB_PANEL_REQUIRED": ("No panel file was given.",
                           "Pass --panel cohorts/panels/<panel>/<release>/panel.json."),
    "SUB_SAMPLE_UNKNOWN": ("A sample ID is not part of the panel or of the declared sample list.",
                           "Use the sample IDs of the panel's cohort sheet, and list each result's sample in evaluation.sample_ids."),
    "SUB_SAMPLE_UNACCOUNTED": ("Some panel samples are not listed.",
                               'List every panel sample. For one you did not run, add a result with status "skipped" or "not_applicable" and a reason.'),
    "SUB_RESULT_DUPLICATE": ("A sample has more than one result.",
                             "Keep one result per sample."),
    "SUB_RESULT_MISSING": ("A listed sample has no result.",
                           'Add a result for it; "failed" and "skipped" are valid statuses when they carry a reason.'),
    "SUB_RESULT_REASON": ("A result that did not complete has no reason.",
                          'Add a short "reason".'),
    "SUB_RESULT_OUTPUT": ("A completed result lacks its main output.",
                          "Attach an output file whose role equals the tool's output unit, or change the status and give a reason."),
    "SUB_FILE_DUPLICATE": ("The same file is listed twice.",
                           "List each file once; copy it if two samples really need the same content."),
    "SUB_FILE_UNLISTED": ("The bundle holds a file that submission.json does not list.",
                          "Delete the extra file (check it holds nothing private), or list it as an output."),
    "SUB_FILE_EMPTY": ("An output file is empty.",
                       'If the tool ran and predicted nothing, set "empty_prediction": true on that output. Otherwise rerun the tool and replace the file.'),
    "SUB_FILE_CONTENT": ("An output file is not well formed.",
                         "Fix the line named in the message: tables need a header and the same number of columns on every row without nan or inf; "
                         "FASTA needs unique names and nucleotide sequence."),
    "SUB_OUTPUT_CONTRACT": ("The main output does not have what its output unit requires.",
                            "See config/output_contracts.tsv: bins need the columns bin_id and sequence_id naming sequences in the sample's FASTA; contig labels "
                            "are a FASTA of the contigs called plasmid, or a table with sequence_id and label."),
    "SUB_POSTERIOR_GRAPH": ("A posterior_graph output does not follow the posterior-graph contract, or belongs to another sample.",
                           "Write it as plasbench.posterior_graph/1 (docs/POSTERIOR_GRAPH.md) with sample_id equal to the result's sample_id, then check it with "
                           "plasbench analysis posterior-graph-validate FILE --gfa GRAPH.gfa."),
    "SUB_CHECKSUM": ("A file changed after its checksum was written.",
                     "Restore the original file, or write the new SHA-256 and size (creating the bundle again does both)."),
    "SUB_SIZE": ("A file's size differs from size_bytes.",
                 "Restore the original file, or write its current size and SHA-256."),
}


def fix_for(code):
    return HELP.get(code, ("", "See docs/SUBMISSION_TROUBLESHOOTING.md."))[1]


def render_doc():
    lines = ["# Submission troubleshooting", "",
             "<!-- Written by python/submission_help.py --write-doc. Edit the catalogue there, not this file. -->", "",
             "`plasbench submission validate` (and the **Submit results** page of the setup window) reports every problem with a stable code. Find the code",
             "below. Fix all the reported problems, then validate again: some checks only run after earlier ones pass.", "",
             "A bundle that passes is complete and traceable. It is not thereby scored, ranked or scientifically validated.", ""]
    for code, (meaning, fix) in HELP.items():
        lines += [f"## {code}", "", f"**Problem:** {meaning}", "", f"**Fix:** {fix}", ""]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write-doc", action="store_true", help="Write docs/SUBMISSION_TROUBLESHOOTING.md from the catalogue.")
    args = parser.parse_args(argv)
    if args.write_doc:
        DOC.write_bytes((render_doc()).encode("utf-8"))
        print(f"wrote {DOC}")
        return 0
    print(render_doc())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
