#!/usr/bin/env bash
# Installs plasmidID (Bioconda 1.6.5, BU-ISCIII/plasmidID) with SPAdes into its own conda environment: install.sh ENV_NAME
# plasmidID needs a plasmid database as a FASTA. It would download the current NCBI plasmids (download_plasmid_database.py); that database changes every day and
# contains plasmids published after, and including, the benchmark isolates, so no release date could be recorded for the leakage screen. This add-on uses the same
# fixed, dated database as the Plasmid Extractor add-on instead (9,117 RefSeq plasmids, built 2017-11-08, SHA-256 checked). That is a choice that favours
# reproducibility over plasmidID's usual practice of a current database; the manifest says so.
set -euo pipefail
ENV_NAME="${1:?usage: install.sh ENV_NAME}"
DB_DIR="${PLASMIDID_DB:-$HOME/.plasbench/databases/plasmidid}"
OTHER="$HOME/.plasbench/databases/plasmidextractor/databases/plasmid_db.fasta"
DB_SHA=ba6024b5961e5199ef5e79d608300d72332338147a9138f3fd91d1a1c4405f0d
CONDA="$(command -v mamba || command -v conda)"
"$CONDA" create -y -n "$ENV_NAME" -c conda-forge -c bioconda plasmidid=1.6.5 spades
mkdir -p "$DB_DIR"
if [[ ! -f "$DB_DIR/plasmid_db.fasta" ]]; then
    if [[ -f "$OTHER" ]] && echo "$DB_SHA  $OTHER" | sha256sum -c - >/dev/null 2>&1; then
        ln -s "$OTHER" "$DB_DIR/plasmid_db.fasta"
    else
        (cd "$DB_DIR" && wget -q -O db.tar https://ndownloader.figshare.com/files/9827323 && tar xf db.tar && mv databases/plasmid_db.fasta . && rm -rf databases db.tar)
    fi
fi
echo "$DB_SHA  $DB_DIR/plasmid_db.fasta" | sha256sum -c -
echo "installed plasmidID into $ENV_NAME; database in $DB_DIR" >&2
