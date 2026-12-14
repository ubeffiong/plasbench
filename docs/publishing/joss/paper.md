---
title: 'PlasBench: software for benchmarking plasmid-reconstruction tools against complete bacterial reference genomes'
tags:
  - Python
  - Bash
  - bioinformatics
  - plasmids
  - benchmarking
  - antimicrobial resistance
  - genomics
authors:
  - name: Ubokobong Effiong
    orcid: 0009-0004-2463-2501
    affiliation: '1'
affiliations:
  - name: 'AUTHOR TO COMPLETE: affiliation as authorised by the institution'
    index: 1
date: 14 December 2026
bibliography: paper.bib
---

# Summary

Bacteria often carry plasmids, small DNA molecules separate from the chromosome that can move between cells and frequently carry antimicrobial-resistance genes. Many
programs try to work out which pieces of a sequenced bacterial genome belong to plasmids. PlasBench is software for testing how well they do it. It takes isolates whose
genomes have been completely assembled, runs the programs on the isolates' sequencing reads, and compares each prediction with the complete genome. Every program is scored
under the same rules, and the results are summarised in tables and an offline report, so that a laboratory can see which approach works on the kind of data it has.

# Statement of need

Plasmid tools fall into different families: contig classifiers, binners that group contigs into plasmids, and re-assemblers. Their publications use different isolates,
different reference data and different units of accuracy, so reported values cannot be compared directly. A tool can also recover many plasmid bases while returning few
intact plasmids. Researchers choosing a tool for surveillance or outbreak genomics need to evaluate the candidates on data that resemble their own, and method developers
need a fixed, repeatable scoring contract.

PlasBench is intended for both groups. It builds reference truth from the NCBI sequence report of a complete long-read or hybrid assembly rather than from any tool under
test, records the evidence tier of each reference, converts every tool's output to one predicted-plasmid FASTA, and keeps short-read, long-read and hybrid results apart.

# State of the field

PlasEval [@Mane2024] provides measures for comparing predicted plasmid bins with a ground truth and with each other. Evaluations published with individual tools, for example
of PlasmidEC and gplas2 [@Paganini2024], compare selected methods on a chosen dataset. Studies of short-read reconstruction have shown that it is often limited by repeats
[@ArredondoAlonso2017].

PlasBench does not replace these. It was built as a separate package because the need was for the workflow around the measures: verified reference truth, installation and
execution of many third-party tools, one scoring contract across classifiers, binners and re-assemblers, separation of results by input type, and recorded provenance. Its
binning measures include a re-implementation of the PlasEval definitions, checked against the original program.

# Software design

Three choices shape the design. First, the scorer receives only a predicted-plasmid FASTA and a labelled reference, so it treats every tool alike and a new tool needs no
change to the scoring code. The cost is that information a tool holds internally, such as a confidence value, is not used by the base-level score. Second, predicted bases are
projected onto the reference with minimap2 [@Li2018], giving base-level precision, recall and F1 next to plasmid-level recovery; ambiguous and unmapped sequence is reported
separately, and stricter repeat-resolved scores are required before any tool is named a leader. Third, the pipeline is a sequence of resumable Bash and Python stages that
install third-party tools into isolated environments, because those tools have conflicting dependencies. The scoring code uses the Python standard library only. A local
browser window operates the same stages as the command line, and the scoring steps are also packaged as a CWL workflow.

# Research impact statement

PlasBench has so far been used by its developer and an affiliated team: a ten-isolate real-data run, runs on further public isolates that exposed and led to the correction of
failures in several tool adapters, and replicon typing of the 5,527 reference plasmids of a 2,000-isolate evaluation sheet. An expert-led evaluation using PlasBench is
planned, and a pilot with outside users is due to start on 15 December 2026. The software is archived on Zenodo and listed on bio.tools and WorkflowHub.

[AUTHOR: JOSS does not accept future plans as evidence of impact. Before submitting, replace the planned items with what has happened: citations or preprints that use
PlasBench, outside users or contributors, and the pilot results.]

# AI usage disclosure

Generative AI (Claude, by Anthropic, used through Claude Code) was used in developing the software, including writing and refactoring code, writing tests and documentation,
and drafting this paper. [AUTHOR: list each model and version used and any other AI tool.] The author made the design decisions and reviewed, edited and validated the
AI-assisted output, and takes responsibility for it. [AUTHOR: state how this was verified, for example by the automated test suite, comparison of the scorer with PlasEval
and simulated reference data, and confirm that the statement is true before submitting.]

# Acknowledgements

[AUTHOR: acknowledgements approved by the people and institution named.] [AUTHOR: state funding and the funder's role, or that the work received no specific funding.]

# References
