#!/usr/bin/env python3
"""
rfplasmid_species.py -- the RFPlasmid model for one isolate's organism.

RFPlasmid needs --species. One model for a whole mixed cohort is unfair to every organism it was not built for, so with
RFPLASMID_SPECIES=auto (the default) stage 4 asks this script per isolate.

Model names are those of RFPlasmid's specieslist.txt (github.com/aldertzomer/RFPlasmid, read 1 December 2026): the genus
models below, the family model "Enterobacteriaceae", and "Generic" (which its authors recommend for unknown or
metagenomic samples). The README does not say which genera the family model was trained on; the list used here is the
classical Enterobacteriaceae genera and is PlasBench's choice. Any other organism, or none, has no model of its own.

Usage: rfplasmid_species.py "<organism name>" [skip|generic]
  prints the model name. For an organism without a model of its own: `generic` (the default of this script) prints "Generic";
  `skip` (RFPLASMID_UNSUPPORTED=skip, the default of stage 4) prints nothing, and stage 4 records the isolate as skipped.

Standard library only.
"""

import sys

GENUS_MODELS = ("Bacillus", "Borrelia", "Burkholderia", "Campylobacter", "Clostridium", "Corynebacterium", "Cyanothece",
                "Enterococcus", "Lactobacillus", "Lactococcus", "Listeria", "Pseudomonas", "Rhizobium", "Staphylococcus",
                "Streptomyces", "Vibrio")
ENTEROBACTERIACEAE = ("Citrobacter", "Cronobacter", "Enterobacter", "Escherichia", "Klebsiella", "Kluyvera", "Kosakonia",
                      "Leclercia", "Lelliottia", "Pluralibacter", "Raoultella", "Salmonella", "Shigella")
FALLBACK = "Generic"


def model_for(organism):
    words = (organism or "").replace("[", "").replace("]", "").split()
    if words and words[0].lower() == "candidatus":
        words = words[1:]
    if not words:
        return FALLBACK
    genus = words[0].capitalize()
    if genus in GENUS_MODELS:
        return genus
    if genus in ENTEROBACTERIACEAE or genus == "Enterobacteriaceae":
        return "Enterobacteriaceae"
    return FALLBACK


def choose(organism, unsupported="generic"):
    """The model for `organism`, or "" when it has none of its own and `unsupported` is `skip`."""
    model = model_for(organism)
    if model == FALLBACK and unsupported == "skip":
        return ""
    return model


if __name__ == "__main__":
    mode = sys.argv[2] if len(sys.argv) > 2 else "generic"
    if mode not in ("skip", "generic"):
        sys.exit("rfplasmid_species.py: the second argument must be skip or generic")
    print(choose(sys.argv[1] if len(sys.argv) > 1 else "", mode))
