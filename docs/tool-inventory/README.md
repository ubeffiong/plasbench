# Master tool registry

[master_tool_registry.tsv](master_tool_registry.tsv) lists every plasmid reconstruction, detection and assembly tool that has been named for PlasBench, 49 rows, with what each does, whether PlasBench has it today, and what the next step would be. It is a planning inventory, not a list of supported tools: the tools PlasBench actually runs are in `config/tool_capabilities.tsv`, and their validation level is in `docs/COMPATIBILITY.md`.

**Written 14 December 2026.** The starting list was compiled outside this repository and not verified against its sources. What was checked here:

- every GitHub repository was looked up on 14 December 2026 (found or not, date of the last push, licence as GitHub detects it). Repositories marked "not checked" are tools that PlasBench already has; their sources are in `config/tool_installers.tsv`;
- three paths in the starting list do not exist (FishingForPlasmids under gbouras13, mlplasmids on GitHub, Deeplasmid under wandrewlab); the correct ones are in the file;
- the publication column is empty ("not recorded"). No DOI was filled in without being opened.

**Columns.** `group`: reconstruction/binning, detection/classification or assembler. `plasbench_status`: built in, metagenomics track only, optional add-on (`tools.d/available`), used only as a baseline, not in PlasBench. `plasbench_validation`: the registry's own level (`real_binary_checked`, `adapter_tested`, `untested`).

**Reading it.** "Built in" does not mean validated: only MOB-recon, Platon and plasmidSPAdes have a real-binary check. A repository with no push for years may no longer install; check before adding. A tool with no licence file should not be added without reading its terms.

**Feature freeze.** Adding any of the missing tools to PlasBench is a tool integration, which `docs/FEATURE_FREEZE.md` does not allow until its exit conditions are met or an exception is recorded there. This inventory is documentation only.
