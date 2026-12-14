# Real runs of add-on tools

One line per add-on tool: what was run, on what, and what came out. A single isolate shows that the add-on works end to end. It is not a measure of the tool.

| Date | Tool | Version | Isolate | Command | Result |
|---|---|---|---|---|---|
| 2026-12-14 | SCAPP (`tools.d/available/scapp`) | scapp 0.1.4, SPAdes 3.15.5 | ng_samn62266361 (public Nigerian isolate, paired Illumina reads, long-read-only truth with one 155,983 bp plasmid) | `plasbench run --samples SHEET --data-dir DATA --tool scapp` with `LOCAL_INPUTS_ONLY=1`, the curated-column check off, and the built-in tools and annotation off | Ran and scored. 4 circular sequences of 3.9 to 5.7 kb; precision 1.0000, recall 0.0283, F1 0.0551. The 156 kb plasmid was not recovered. One isolate. |

Notes
- SCAPP reads only SPAdes's FASTG graph. PlasBench keeps the GFA, and SCAPP fails on it in its read-alignment step, so the add-on assembles again with SPAdes in its own environment.
- The run used a copy of the repository in WSL and the isolate prepared by `cohorts/candidates/nigeria-public-longread/desk-analysis`.
