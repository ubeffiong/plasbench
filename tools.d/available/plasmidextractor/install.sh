#!/usr/bin/env bash
# Installs Plasmid Extractor (PyPI plasmidextractor 0.2.3, the Plasmid_Assembler repository) into its own conda environment: install.sh ENV_NAME
# It is unmaintained and needs an OLD stack, found by trial on 2026-12-14:
#   * OLCTools 1.0.0 (it imports `biotools`, which OLCTools dropped in 1.1.1) and biopython 1.77 (OLCTools uses Bio.Alphabet, removed in 1.78);
#   * mash 2.3 (mash 1.1 prints its usage instead of screening) and KMC 2.3 (the library calls the KMC 2 command line: `kmc_tools intersect A B out`);
#   * a wrapper that gives BBDuk a 5 GB Java heap: BBTools sizes it from free memory (2 GB here), and the baiting step against the 971 MB database runs out of memory.
# It also downloads the database (about 970 MB, 9,117 plasmids, built November 2017) and checks its SHA-256.
set -euo pipefail
ENV_NAME="${1:?usage: install.sh ENV_NAME}"
DB_DIR="${PLASMIDEXTRACTOR_DB:-$HOME/.plasbench/databases/plasmidextractor}"
DB_SHA=ba6024b5961e5199ef5e79d608300d72332338147a9138f3fd91d1a1c4405f0d
CONDA="$(command -v mamba || command -v conda)"
"$CONDA" create -y -n "$ENV_NAME" -c conda-forge -c bioconda python=3.8 samtools bcftools blast bedtools bbmap "mash>=2.3" "kmc=2.3" tabix pilon sourmash pip
ENV_BIN="$("$CONDA" run -n "$ENV_NAME" bash -c 'dirname "$(command -v python)"')"
"$ENV_BIN/pip" install -q "OLCTools==1.0.0" "biopython==1.77" "plasmidextractor==0.2.3"
if [[ ! -f "$ENV_BIN/bbduk.sh.orig" ]]; then
    mv "$ENV_BIN/bbduk.sh" "$ENV_BIN/bbduk.sh.orig"
    printf '#!/usr/bin/env bash\nexec "$(dirname "$0")/bbduk.sh.orig" -Xmx5g "$@"\n' > "$ENV_BIN/bbduk.sh"
    chmod +x "$ENV_BIN/bbduk.sh"
fi
mkdir -p "$DB_DIR"
if [[ ! -f "$DB_DIR/databases/plasmid_db.fasta" ]]; then
    # Unpacked aside and checked first: nothing enters the database folder unless it is the pinned file, and an interrupted download is simply redone.
    STAGE="$(mktemp -d "$DB_DIR/.incoming-XXXXXX")"
    trap 'rm -rf "$STAGE"' EXIT
    wget -q -O "$STAGE/db.tar" https://ndownloader.figshare.com/files/9827323
    tar xf "$STAGE/db.tar" -C "$STAGE"
    rm "$STAGE/db.tar"
    echo "$DB_SHA  $STAGE/databases/plasmid_db.fasta" | sha256sum -c -
    cp -R "$STAGE"/. "$DB_DIR"/
fi
echo "$DB_SHA  $DB_DIR/databases/plasmid_db.fasta" | sha256sum -c -
echo "installed Plasmid Extractor into $ENV_NAME; database in $DB_DIR/databases" >&2
