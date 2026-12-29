# Tool coverage: which tools PlasBench runs, and how far each has been checked

This page lists every tool PlasBench can run or read, grouped by what it does, with the validation level of each. It was written on 15 December 2026 from [config/tool_capabilities.tsv](../config/tool_capabilities.tsv), [config/metagenomic_tools.tsv](../config/metagenomic_tools.tsv) and the [master tool registry](tool-inventory/master_tool_registry.tsv). The registry also lists tools that PlasBench does not have, and why. Real runs of the optional add-ons are in [tool-inventory/RUNS.md](tool-inventory/RUNS.md).

## How to read the validation levels

- **Real binary checked**: a reviewed record of the real program running is committed.
- **Adapter tested**: the wrapper that reads the tool's output is tested with a stand-in file. The tool itself was not run for that test.
- **Run once on one isolate**: the add-on ran end to end on a single isolate. That shows the add-on works. It says nothing about how good the tool is.
- **Untested**: neither of the above.

No tool here has a ranked result on an independent cohort. PlasBench ranks tools only within one task (classification, binning reconstruction or sequence reassembly) and one input track (short read, long read or hybrid), never across them.

Two kinds of tool are on this page. **Built in** tools run by default. **Optional add-ons** live under `tools.d/available`, are off the default search path, and are added with `plasbench tools add tools.d/available/<tool>`.

## Reconstruction tools (binning and reassembly)

Built in (they run by default; the track is the input type):

| Tool | Task | Track | Validation level |
|---|---|---|---|
| MOB-suite (MOB-recon) | binning | short read | real binary checked |
| plasmidSPAdes | reassembly | short read | real binary checked |
| gplas2 (MOB-seeded and external-label variants) | binning | short read | adapter tested |
| plsMD | reassembly | short read | adapter tested |
| PlasBin-Flow (imports its finished output) | binning | short read | adapter tested; never run, needs Gurobi |
| Flye + MOB-recon | binning | long read | adapter tested |
| Trycycler + MOB-recon | binning | long read | adapter tested |
| Hybracter (long-read and hybrid modes) | reassembly | long read, hybrid | adapter tested |
| Plassembler | reassembly | hybrid | untested, needs a real-binary check |

Optional add-ons (off the default path, under `tools.d/available`):

| Tool | Task | Validation level |
|---|---|---|
| SCAPP | reassembly | run once on one isolate (F1 0.055) |
| Recycler | reassembly | run once on one isolate (0 of 1 plasmids recovered) |
| gplasCC | binning | run once on one isolate (F1 0.808) |
| Plasmid Extractor | reassembly | run once on one isolate (recall 0) |
| HyAsP | binning | adapter tested with a stand-in output only |
| PlasMAAG | binning | written, never run (needs about 32 GB RAM) |
| PlasBin-HMF | binning | import only, never run (needs Gurobi) |
| gplas (original) | binning | run once on one isolate (F1 0.758) |
| plasmidID | reassembly | run once on one isolate (F1 0.094) |

## Classification tools (contig labels)

A classifier labels each contig as plasmid or chromosome. It makes no bins, so it is scored per base on the contigs it calls plasmid. All of them are short-read tools (they read the assembly or the assembly graph).

Built in:

| Tool | Task | Track | Validation level | Limits to know |
|---|---|---|---|---|
| Platon | classification | short read | real binary checked | |
| geNomad | classification | short read | adapter tested | |
| PLASMe | classification | short read | adapter tested | |
| RFPlasmid | classification | short read | adapter tested | one model per species or genus |
| PlasmidHunter | classification | short read | adapter tested | |
| Plasmer | classification | short read | adapter tested | needs a custom conda channel and a documented 32 GB RAM minimum |
| PlaScope | classification | short read | adapter tested | E. coli and Klebsiella only |
| PlasmidEC | classification | short read | adapter tested | pre-loaded models for eight species only |
| plASgraph2 | classification | short read | adapter tested | reads the assembly graph; one label per node |
| PlasmidFinder (replicon baseline, through Abricate) | classification | short read | see the add-on row below | marks a contig only when it carries a replicon hit |

Optional add-ons:

| Tool | Task | Validation level |
|---|---|---|
| PlasClass | classification | run once on one isolate (F1 0.562) |
| mlplasmids | classification | run once on one isolate (F1 0.891, Klebsiella pneumoniae model) |
| PlasFlow | classification | run once on one isolate (F1 0.437) |
| Deeplasmid | classification | run once on one isolate (F1 0.602); scored from the log of a real Docker run, because the add-on's own command has not been run end to end |
| PlasmidFinder (full add-on) | classification | run once on one isolate (F1 0.100, precision 1.000, recall 0.053) |

## Baselines and demo stand-ins

These are not tools under test. Baselines give a floor that a tool should beat; the demo stand-ins exist only so the offline demo can run every stage.

| Name | What it is |
|---|---|
| baseline_coverage | contigs with depth at or above 1.5 times the median are called plasmid |
| baseline_reference | contigs aligning for at least 80% to the local plasmid reference set are called plasmid |
| baseline_replicon | contigs carrying a replicon marker (PlasmidFinder) are called plasmid |
| mob_like, platon_like, spades_like, gplas_like, weak_like | demo stand-ins; their output is made up and is never a result |

## Metagenomics track (experimental, separate)

A separate track for mixed communities, with its own three-class truth. Its tools are listed in [config/metagenomic_tools.tsv](../config/metagenomic_tools.tsv): geNomad (classifier), geNomad contigs (baseline), metaplasmidSPAdes, SCAPP, MetaBAT2 with geNomad, Flye circular contigs, and PlasMAAG (import only). A real run is recorded for all except PlasMAAG. See [METAGENOMICS.md](METAGENOMICS.md).

## Assemblers and support programs

| Name | Role |
|---|---|
| SPAdes, Unicycler, Flye | used inside the pipeline to assemble; never scored |
| Canu, Raven, hifiasm, MEGAHIT, metaSPAdes | named in the registry; not in PlasBench as tools (they are assemblers and give no plasmid output to score) |
| fastp, minimap2, Mash, samtools, BLAST+, Abricate, AMRFinderPlus and others | support programs a stage needs; never scored. See [SUPPORT_TOOLS.md](SUPPORT_TOOLS.md) |

## Tried or named, not in PlasBench

| Tool | Why not |
|---|---|
| TaDReP | tried 2026-12-15, not built: its reference-database steps did not complete on the 8 GB test setup |
| FFP (FishingForPlasmids) | E. coli only; needs two figshare databases and pMLST |
| PlasmidTron | needs two read sets, with and without a trait; cannot run on one isolate |
| PlasBin (original) | needs the Gurobi solver licence; PlasBin-Flow is its successor |
| PLACNET, PLACNETw, cBar, SourceFinder | no verifiable output format, or the host did not respond; any contig-to-bin table can still be brought in with the generic import mode |
| MOSTPLAS | predicts the host range of known plasmids; no PlasBench task |
| PlasmidSeeker | reports known plasmids present in reads and writes no sequence |
| PlasCAT | its pipeline assumes purified plasmid DNA |
| PPR-Meta | needs Python 2.7, TensorFlow 1.4 and the MATLAB runtime |

The reason for each, with the date it was checked, is in the `next_step` column of the [registry](tool-inventory/master_tool_registry.tsv).

## How the tools that are not real-binary checked get there

On 28 December 2026, 3 of the 28 registry rows are real-binary checked (MOB-recon, plasmidSPAdes, Platon). Eight are baselines or demo stand-ins, for which the level does not apply. The other 17 are adapter tested (16) or untested (Plassembler): 2 + 9 + 5 + 1 in the table below. The real-binary check (`test/real_tools/check_real_tool.py`, run by `.github/workflows/real-tools.yml`) supports only the first three, so each of the 17 needs a command, a database where it has one, and a fixture added to it before a record can exist. The order, by how close each is:

| Order | Tools | Why this order | Needs |
|---|---|---|---|
| 1 | geNomad, gplas2 (MOB hard-label seeds) | Both ran for real on real isolates in the four-isolate trial; only a reviewed record is missing. | A command in `run_tool` (done for both: 29 December), the geNomad database identity, a run of the check on the plasmid fixture, and a person's review of its artifact. |
| 2 | PLASMe, RFPlasmid, PlasmidHunter, Plasmer, PlaScope, PlasmidEC, plsMD (assembly input); plASgraph2, gplas2 external (assembly graph input) | Short-read tools; most need a database download, and the two graph tools need the assembler's graph, not only its contigs. | Per tool: install route, database identity, command, expected output floor in `test/real_tools/expected.tsv`; for the graph tools a graph in the fixture. |
| 3 | Flye + MOB-recon, Trycycler + MOB-recon, Hybracter (long and hybrid), Plassembler | Long-read or hybrid inputs. The current fixture is an assembly, so they need a long-read fixture. | A long-read fixture with a recorded hash, and the time and disk the runner allows. |
| 4 | PlasBin-Flow | Needs a Gurobi licence, which a public runner cannot hold. | A licence on a machine the owner controls; a record made there and reviewed. |

**Acceptance for a tool to become `real_binary_checked`:** a record that names the tool and its version, the database identity, the fixture hash, the adapter's exit and the naming and known-output checks; a person reviews it; the JSON is committed under `test/real_tools/records/`; only then is `config/tool_capabilities.tsv` changed. A workflow artifact alone is not enough.

**Until a tool has a record, it stays labelled as it is**, and under [the decision of 28 December 2026](decisions/2026-12-28-inferential-claims.md) it may appear in descriptive tables but not in an inferential claim. **Status, 29 December 2026:** the checker has run recipes for geNomad and gplas2_mob, and one local run of each passed (geNomad called pBR322 with score 0.9948; gplas2_mob returned the 7,231 bp segment that carries the known 7,154 bp plasmid of E. coli EcPF14, recovered 1.0). Their records are in `test/real_tools/records/` and wait for a person's review, so both tools are still labelled `adapter_tested`. Two limits are written into the records: they come from one computer, not the workflow, and the floors in `expected.tsv` are not set, so they show that each tool ran and returned the plasmid, not an accuracy standard.

**Short-read tools, 29 December 2026:** six of the nine were run on the same real isolate (E. coli EcPF14: the SPAdes contigs and graph of the first 600,000 read pairs of SRR11905452, measured against its known plasmid NZ_CP054231.1). Five passed and recovered the whole plasmid: PlasmidHunter 1.4, RFPlasmid 0.0.18 (Enterobacteriaceae model), PlaScope 1.3.1 (E. coli database), PlasmidEC 1.3.1 and plASgraph2 v1.0.0. They also over-call, which the records show in `plasmid_share` (the bases called plasmid over the plasmid's length): PlasmidHunter 11.1, RFPlasmid 8.1, plASgraph2 2.6, PlaScope 1.9, PlasmidEC 1.7. **gplas2_external failed at first, and the failure was a real fault:** stage 4 ran `gplas -c predict` on the raw SPAdes graph, and gplas stops with "Error in contig names" for a classifier table that it accepts on the copy of the graph without depth tags (the one `gplas2_mob` uses). Stage 4 now uses that copy (and the shared `gplas_predict_or_none` step), and the rerun passed (share 1.0108, recovered 1.0, with the table the gplas2_mob run wrote as the stand-in). The failed record is kept as `gplas2_external.failed-before-fix.json`. Not run: PLASMe (not installed, no database), Plasmer (no database) and plsMD (no PLSDB index, and it needs a Unicycler assembly). PlasmidEC installed its own conda environments and downloaded its classifier databases on its first run. All six records were made on one computer, and the same limits as above apply.

## Adding a tool that is not listed

PlasBench runs any classification, binning or reassembly tool you describe in one manifest, with no change to its code: `plasbench tools new my_tool`, then `plasbench tools validate`, `plasbench install-tools` and `plasbench run --tool my_tool`. If you cannot run the tool, bring its finished output in with the import mode or a submission. See [ADDING_TOOLS.md](ADDING_TOOLS.md) and [LONG_READS_AND_WEB_TOOLS.md](LONG_READS_AND_WEB_TOOLS.md). A feature freeze is in force: new built-in tools wait until it lifts, and optional add-ons follow [FEATURE_FREEZE.md](FEATURE_FREEZE.md).
