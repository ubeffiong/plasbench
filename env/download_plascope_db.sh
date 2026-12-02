#!/usr/bin/env bash
# One-time download of PlaScope's Centrifuge databases into
# data/db/plascope/{ecoli,klebsiella}, matching PLASCOPE_ECOLI_DB and
# PLASCOPE_KLEBSIELLA_DB in config/config.sh. Only two pre-built databases
# exist; every other organism is a structural gap run_plascope() skips with
# its own distinct reason, not something this script can fix.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../config/config.sh"
source "$HERE/../scripts/lib.sh"

# Each database is downloaded here, from the URL pinned in config/download_checksums.tsv, and checked against the pinned SHA-256 before it is unpacked.
# ${url_var} may name another copy (a mirror, a newer file); it is then checked by Zenodo record id + file name against the same pin, so a different
# file gets no pin: the download is accepted only without PLASBENCH_REQUIRE_CHECKSUMS=1 and only with a notice (or with ${sha_var} set).
fetch_one() {
    local label="$1" prefix="$2" url_var="$3" sha_var="$4" archive_name="$5" doi="$6" pin_label="$7"
    local dest_parent; dest_parent="$(dirname "$prefix")"
    mkdir -p "$dest_parent"

    if [[ -s "${prefix}.1.cf" ]]; then
        echo "[plascope_db] $label already present at $prefix — nothing to do."
        return 0
    fi

    local url="${!url_var:-}" sha="${!sha_var:-}"
    [[ -n "$url" ]] || url="$(download_pin_url "$pin_label")"
    [[ -n "$url" ]] || url="https://zenodo.org/records/${doi##*.}/files/$archive_name"
    echo "[plascope_db] PlaScope's $label database is hosted on Zenodo (DOI $doi)."
    if url_needs_internet "$url"; then
        require_internet --action "Downloading the PlaScope $label database" --hint "Download $archive_name on a computer with internet and unpack it at $prefix." zenodo
    fi
    echo "[plascope_db] downloading $label from $url ..."
    resumable_download "$url" "$dest_parent/$archive_name" \
        || die "the PlaScope $label download did not finish; run 'bash env/download_plascope_db.sh' again to continue it"
    verify_or_record_download "$dest_parent/$archive_name" "$url" "$pin_label" "$sha" "$dest_parent/download_provenance.jsonl" || {
        rm -f "$dest_parent/$archive_name"
        die "downloaded $archive_name did not match its SHA-256 pin (config/download_checksums.tsv or ${sha_var}); it was deleted and not used"
    }
    (cd "$dest_parent" && tar -xzf "$archive_name" && rm -f "$archive_name")
    echo "[plascope_db] done. $label DB should be at $prefix"
}

fetch_one "E. coli" "$PLASCOPE_ECOLI_DB" PLASCOPE_ECOLI_DB_URL PLASCOPE_ECOLI_DB_SHA256 \
    chromosome_plasmid_db.tar.gz 10.5281/zenodo.1311641 "PlaScope E. coli database"
fetch_one "Klebsiella" "$PLASCOPE_KLEBSIELLA_DB" PLASCOPE_KLEBSIELLA_DB_URL PLASCOPE_KLEBSIELLA_DB_SHA256 \
    Klebsiella_PlaScope.tar.gz 10.5281/zenodo.1311647 "PlaScope Klebsiella database"
