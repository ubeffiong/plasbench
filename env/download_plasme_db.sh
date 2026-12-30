#!/usr/bin/env bash
# One-time download of PLASMe's reference database, needed for RUN_PLASME=1.
# PLASMe bundles its own downloader script (PLASMe_db.py, ~12.4 GB) rather
# than a conda-packaged subcommand -- like PLASMe.py itself, it is expected
# on PATH after PLASMe's manual git-clone install (see env/install_tools.sh's
# plasme case).
#
# Usage:
#   bash env/download_plasme_db.sh              # asks first
#   bash env/download_plasme_db.sh --yes        # no prompt
#   bash env/download_plasme_db.sh --output DIR # default: $PLASME_DB
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../config/config.sh"
source "$HERE/../scripts/lib.sh"

ASSUME_YES=0
OUTPUT_DIR="$PLASME_DB"
while [[ $# -gt 0 ]]; do
    case "$1" in
        -y|--yes) ASSUME_YES=1; shift ;;
        --output) OUTPUT_DIR="$2"; shift 2 ;;
        *) die "unknown argument: $1 (usage: download_plasme_db.sh [-y|--yes] [--output DIR])" ;;
    esac
done

have PLASMe_db.py || die "PLASMe_db.py not found; install PLASMe first (see INSTALL.md: git clone + conda env create -f plasme.yaml)"

# database_present checks for any file at all, rather than one named marker,
# since PLASMe_db.py's exact extracted-file layout is not relied on here --
# only that the directory was actually populated, not left empty by a
# partial or failed download.
if db_dir_complete "$OUTPUT_DIR"; then
    log "PLASMe database already present at $OUTPUT_DIR — nothing to do."
    log "Point PlasBench at it with: export PLASME_DB=$OUTPUT_DIR"
    exit 0
fi

log "PLASMe needs its reference database before it can classify contigs (~12.4 GB)."
log "  Install to : $OUTPUT_DIR"
echo

if [[ "$ASSUME_YES" -ne 1 ]]; then
    REPLY=""
    printf '%s' "Download the PLASMe database now? [y/N] " >&2; read -r REPLY || true
    case "$REPLY" in
        y|Y|yes|YES|Yes) : ;;
        *) log "Skipped. Re-run with --yes to skip this prompt."; exit 1 ;;
    esac
fi

mkdir -p "$OUTPUT_DIR"
require_internet --action "Downloading the PLASMe database" --hint "Download it on a computer with internet and point PLASME_DB at it." zenodo
log "Running PLASMe_db.py (this can take a while for a ~12.4 GB database)..."
# PLASMe_db.py takes only --threads and --keep_zip: it has NO destination option. It downloads DB.zip from Zenodo (md5 checked), unpacks it into a DB folder
# NEXT TO ITS OWN SCRIPT and builds the DIAMOND and BLAST indexes there (checked against v1.1, 30 Dec 2026). So the database is built in place and then moved
# to OUTPUT_DIR (PLASME_DB), and run_plasme() points PLASMe at it with a DB link (PLASMe.py reads "DB" in its working folder, not next to the script).
PLASME_SCRIPT="$(command -v PLASMe_db.py)" || die "PLASMe_db.py not found; install PLASMe first (plasbench install-tools plasme --yes)"
# the command is a wrapper (python/source_install.py); the script it runs is the last quoted path of its exec line
PLASME_SRC="$(sed -n 's/^exec .* "\([^"]*PLASMe_db\.py\)".*/\1/p' "$PLASME_SCRIPT" | tail -1)"
[[ -f "$PLASME_SRC" ]] || PLASME_SRC="$PLASME_SCRIPT"
PLASME_SRC_DIR="$(cd "$(dirname "$PLASME_SRC")" && pwd)"
[[ ! -e "$PLASME_SRC_DIR/DB" ]] || die "$PLASME_SRC_DIR/DB already exists (a half-finished earlier download?); move it to $OUTPUT_DIR if it is complete, or remove it, then run this again"
# Zenodo now answers PLASMe_db.py's address (/record/8046934/files/DB.zip) with a 301 to /records/..., and PLASMe_db.py fetches it with `curl` WITHOUT -L, so it
# saves the 245-byte redirect page as DB.zip and stops ("not a zip file", checked 30 Dec 2026). So the archive is fetched here, following redirects and resuming a
# partial file; PLASMe_db.py then checks its md5 (its own, b32263ad...) and builds the indexes.
PLASME_ZIP_URL="${PLASME_ZIP_URL:-https://zenodo.org/records/8046934/files/DB.zip?download=1}"
if [[ ! -s "$PLASME_SRC_DIR/DB.zip" ]] || [[ "$(wc -c < "$PLASME_SRC_DIR/DB.zip")" -lt 1000000 ]]; then rm -f "$PLASME_SRC_DIR/DB.zip"; fi
curl -fL --retry 5 --retry-all-errors --connect-timeout 30 -C - "$PLASME_ZIP_URL" --output "$PLASME_SRC_DIR/DB.zip" || die "the PLASMe database download failed (rerun to resume)"
PLASMe_db.py --threads "${PLASME_THREADS:-4}" || { rm -rf "$PLASME_SRC_DIR/DB"; die "PLASMe_db.py failed"; }
[[ -f "$PLASME_SRC_DIR/DB/plsdb_Mar30.dmnd" ]] || { rm -rf "$PLASME_SRC_DIR/DB"; die "PLASMe_db.py did not build its indexes (no DB/plsdb_Mar30.dmnd)"; }
PARTIAL="${OUTPUT_DIR%/}.partial"
rm -rf "$PARTIAL"
mv "$PLASME_SRC_DIR/DB" "$PARTIAL"
rm -rf "$OUTPUT_DIR"      # an empty leftover (a populated folder returned above)
mv "$PARTIAL" "$OUTPUT_DIR"
db_mark_complete "$OUTPUT_DIR"

log "PLASMe database ready at $OUTPUT_DIR."
log "Point PlasBench at it with: export PLASME_DB=$OUTPUT_DIR"
