#!/usr/bin/env bash
# Installs PlasMAAG at a pinned commit into its own conda environment: install.sh ENV_NAME
# Follows the upstream README (clone, then `conda env create --file envs/PlasMAAG.yaml`). NOT RUN by the person who wrote it.
set -euo pipefail
ENV_NAME="${1:?usage: install.sh ENV_NAME}"
REF=45df4d288def12c2e0bbf1ae21761a5f61dd9b1e
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$HERE/src/PlasMAAG"
mkdir -p "$HERE/src"
if [[ ! -d "$SRC/.git" ]]; then
    git clone https://github.com/RasmussenLab/PlasMAAG "$SRC"
fi
git -C "$SRC" checkout --quiet "$REF"
CONDA="$(command -v mamba || command -v conda)"
"$CONDA" env create -y -n "$ENV_NAME" --file "$SRC/envs/PlasMAAG.yaml"
echo "installed PlasMAAG $REF into environment $ENV_NAME" >&2
