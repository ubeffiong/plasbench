#!/usr/bin/env python3
"""
rfplasmid_species.py -- the RFPlasmid model for one isolate's organism.

RFPlasmid needs --species. One model for a whole mixed cohort is unfair to every organism it was not built for, so with
RFPLASMID_SPECIES=auto (the default) stage 4 asks this script per isolate.

Model names are those of RFPlasmid's specieslist.txt (github.com/aldertzomer/RFPlasmid, read 1 December 2026): the genus
models below, the family model "Enterobacteriaceae", and "Generic" (which its authors recommend for unknown or
metagenomic samples). The README does not say which genera the family model was trained on; the list used here is the
classical Enterobacteriaceae genera and is PlasBench's choice. Any other organism, or none, gets "Generic".

Usage: rfplasmid_species.py "<organism name>"    prints the model name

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


if __name__ == "__main__":
    print(model_for(sys.argv[1] if len(sys.argv) > 1 else ""))
