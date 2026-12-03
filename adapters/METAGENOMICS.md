# Metagenomic Adapter Contract

This contract applies only to the metagenomic track. It is intentionally
separate from `adapters/REGISTRY.md`, whose FASTA contract is for isolate
reconstruction.

## Required preserved evidence

An adapter must retain the command, tool/version, input checksums, original
output directory, and where applicable the input GFA, contig FASTA, graph-path
file, paired-read links, coverage/abundance data, classification scores, and
long-read linkage inputs. The normalized table is a pointer to evidence, not a
replacement for it.

## Normalized output

Write one TSV at:

```text
PREDICTIONS/<tool>/<community_id>.bins.tsv
```

with exactly these required fields:

```text
predicted_bin_id  contig_id  graph_path  orientation  path_confidence  plasmid_score  ambiguity_status  source_tool
```

Do not invent values. Use `?` orientation, `unknown` ambiguity, and an empty
`graph_path` only when the upstream tool truly does not expose that evidence.
Scores must be numeric in `[0,1]`; a hard-call-only tool should declare its
real hard-call confidence convention in its adapter provenance.

## Classification-only output

For a tool that classifies contigs but does not reconstruct bins, write:

```text
PREDICTIONS/<tool>/<community_id>.classification.tsv
contig_id  predicted_class  plasmid_probability  chromosome_probability  phage_probability  uncertainty_status  source_tool  supported_classes
```

Do not create one-record bins for classifiers. `predicted_class` is
`plasmid`, `chromosome`, `virus`, or `uncertain`; `uncertainty_status` is
`resolved`, `uncertain`, `abstained`, or `unknown`. A missing biological model
must be documented in adapter provenance, never inferred from another class.
`supported_classes` states the biological classes the tool actually models.

## Integration status

| Candidate | Role | Adapter | Run on real software by PlasBench | Install |
|---|---|---|---|---|
| metaSPAdes | assembler and graph | built into the workflow | yes (one simulated community) | `plasbench install-tools metagenomics` |
| geNomad | classifier | `adapt_meta_genomad.sh` | see the guide's adapter status | `plasbench install-tools metagenomics` + database |
| metaplasmidSPAdes | plasmid assembly | `adapt_meta_metaplasmidspades.sh` | see the guide's adapter status | as metaSPAdes |
| SCAPP | graph cycles | `adapt_meta_scapp.sh` | yes | yourself |
| MetaBAT2 + geNomad | binner plus classifier baseline | `meta bin-classifier` | yes | yourself |
| PlasMAAG | graph-aware multisample binning | `adapt_meta_plasmaag.sh` (import only) | no | yourself |
| PPR-Meta, PlasmidHunter | classifiers | `plasbench normalize-meta-classifier` | importer only | their own |
| EBI MAP | mobilome evidence | `plasbench import-mobilome-evidence` | importer only; never alters truth scores | `plasbench install-tools mobilome-map` |
| plsMD, Plassembler | isolate / mock stress test | none | no | planned |

The current status of each runnable adapter is kept in [the guide](../docs/METAGENOMICS.md#adapter-status). An adapter must never turn a crash into "no
plasmids found": no output is a failed run, a header-only table is an answer.

“Planned” is deliberately not presented as executable. When a candidate becomes
supported, it must gain a pinned installer registry entry, native smoke test,
provenance fixture, and normalized-table regression before appearing in a
public benchmark.
