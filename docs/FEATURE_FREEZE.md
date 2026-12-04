# Feature freeze

**Lifted on 4 December 2026, approved by UbEffiong.** New features, tool integrations, analyses and metrics are accepted again.

Lifting the freeze changes what may be developed. It does **not** change what has been shown: no result in this repository supports comparing tools
([research question](RESEARCH_QUESTION.md)). The freeze was lifted before its exit conditions were met.

## Rules that stay

* **Scoring changes.** A change that can alter a number in `scores.tsv` or a rank needs: a changelog entry that says so, a test, a statement of
  which earlier results it affects, and, once registered, a dated protocol amendment.
* **Running evaluations.** Do not change the software of a running evaluation: it stays on the commit it started with.
* **Metrics.** A new primary metric still needs a metric card, an independently written oracle and a review.

## Still open before any scientific claim

These were the exit conditions of the freeze.

- [ ] The headline treatment of repeats and filtered sequence is decided and recorded
- [ ] The release gate passes for the core tools without a waiver
- [ ] Every environment used for the core tools is locked and database checksums are pinned
- [ ] The protocol is registered externally
- [ ] An independent-truth cohort is run and archived with a DOI
- [ ] Someone outside the project has rebuilt it

## History

The freeze limited work to fixes, evidence, tests and documentation, with this exception:

* **2026-12-03 — metagenomic track only — approved by UbEffiong.** A review found the track's report script did not parse, bundled sheets could not be scored, some
  inputs gave wrong scores, and it had no statistics, no plasmid-positive truth and no workflow. The exception covers new metrics, tool integrations, command line,
  window and assistant changes **for the metagenomic track**. It does not cover the isolate track: isolate scores, ranks and `scores.tsv` do not change, and the
  track stays labelled experimental until its own evidence exists.
