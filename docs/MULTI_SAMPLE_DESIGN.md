# Multi-sample panel (Phase E): a design

Status: **a design only, to be built after the first blind round.** Nothing here runs.

Some plasmid tools bin contigs across several samples of one environment (co-assembly or cross-sample alignment graphs). The metagenomic track scores single samples, so such a tool cannot be scored on the input it was built for.

## What the panel would add

- **Input.** Several samples from one environment with a shared assembly or per-sample assemblies, and a declared cross-sample plasmid-sharing truth (which plasmid appears in which samples).
- **Truth.** Simulated first (CAMI-style, with plasmid sharing set by design), then the paired isolate-plus-metagenome design described in `docs/REFERENCE_MATERIALS.md`.
- **Scoring.** The existing binning metrics per sample, plus a sharing score: for each truth plasmid present in k samples, whether the tool bins its contigs together across all k.

## Why it waits

It needs the blind-round machinery (`docs/HOLDOUT_OPERATION.md`) so that the first multi-sample results are not tuned on, and simulated multi-sample truth that does not yet exist. Figures quoted for specific multi-sample tools in outside reviews were not verified and are not used here.
