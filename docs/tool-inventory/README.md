# Master tool registry

[master_tool_registry.tsv](master_tool_registry.tsv) lists every plasmid reconstruction, detection and assembly tool that has been named for PlasBench, 53 rows, with what each does, whether PlasBench has it today, and what the next step would be. It is a planning inventory, not a list of supported tools: the tools PlasBench actually runs are in `config/tool_capabilities.tsv`, and their validation level is in `docs/COMPATIBILITY.md`.

**Written 14 December 2026.** The starting list was compiled outside this repository and not verified against its sources. What was checked here:

- every GitHub repository was looked up on 14 December 2026 (found or not, date of the last push, licence as GitHub detects it). Repositories marked "not checked" are tools that PlasBench already has; their sources are in `config/tool_installers.tsv`;
- three paths in the starting list do not exist (FishingForPlasmids under gbouras13, mlplasmids on GitHub, Deeplasmid under wandrewlab); the correct ones are in the file;
- the publication column is empty ("not recorded"). No DOI was filled in without being opened.

The same tools, grouped by what they do and with their validation level, are in [../TOOL_COVERAGE.md](../TOOL_COVERAGE.md).

**Columns.** `group`: reconstruction/binning, detection/classification or assembler. `plasbench_status`: built in, metagenomics track only, optional add-on (`tools.d/available`), used only as a baseline, not in PlasBench. `plasbench_validation`: the registry's own level (`real_binary_checked`, `adapter_tested`, `untested`).

**Reading it.** "Built in" does not mean validated: only MOB-recon, Platon and plasmidSPAdes have a real-binary check. A repository with no push for years may no longer install; check before adding. A tool with no licence file should not be added without reading its terms.

**Feature freeze.** Tool integrations are barred by `docs/FEATURE_FREEZE.md` except where it records an exception. The exception dated 2026-12-14 allows optional add-ons under `tools.d/available/<tool>/` only; built-in tools, scores, ranks and registered cohorts are unchanged. Tools that could not be built, and why, are in the `next_step` column; real runs are in [RUNS.md](RUNS.md).
