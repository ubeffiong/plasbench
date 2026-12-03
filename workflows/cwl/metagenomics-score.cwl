#!/usr/bin/env cwl-runner
cwlVersion: v1.2
class: CommandLineTool
label: PlasBench metagenomic score
doc: |
  Score normalized community bins and classification tables against contig truth (docs/METAGENOMICS.md). Experimental.
  The scorer is taken from the `source` directory (a PlasBench checkout or release), not from the container image, which only supplies Python:
  images older than v0.6.1 do not contain this scorer. Every file the sheet names must be inside `community` and written as a relative path.
requirements:
  InlineJavascriptRequirement: {}
  InitialWorkDirRequirement:
    listing:
      - entry: $(inputs.community)
        entryname: community
      - entry: $(inputs.predictions)
        entryname: predictions
hints:
  DockerRequirement:
    dockerPull: ghcr.io/ubeffiong/plasbench:v0.6.1
baseCommand: python3
arguments:
  - $(inputs.source.path)/python/metagenomics.py
  - score
  - --manifest
  - community/$(inputs.sheet_name)
  - --predictions-dir
  - predictions
  - --out-dir
  - results
inputs:
  source:
    type: Directory
    doc: PlasBench source or release folder.
  community:
    type: Directory
    doc: The community sheet and the truth, assembly and other files it names.
  sheet_name:
    type: string
    default: meta_samples.tsv
  predictions:
    type: Directory
    doc: <tool>/<community>.bins.tsv or .classification.tsv
outputs:
  results:
    type: Directory
    outputBinding: {glob: results}
s:license: https://spdx.org/licenses/GPL-3.0-only
$namespaces:
  s: https://schema.org/
