#!/usr/bin/env bash
# One-time download of the Platon database, matching PLATON_DB in config/config.sh.
#
# By default it fetches Platon's published database archive from Zenodo
# (record 4066768, db.tar.gz, 1690687855 bytes -- the same file README step 7a
# documents), resumes an interrupted download, and refuses to unpack a file of
# the wrong size. To use a different release, set PLATON_DB_URL (and, for a file
# of another size, PLATON_DB_SIZE or PLATON_DB_SHA256).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../config/config.sh"
source "$HERE/../scripts/lib.sh"

DEFAULT_URL="https://zenodo.org/records/4066768/files/db.tar.gz"
DEFAULT_SIZE=1690687855

DEST_PARENT="$(dirname "$PLATON_DB")"
mkdir -p "$DEST_PARENT"

# A finished install carries the marker db_mark_complete writes; a folder with content but no marker is an install of an earlier release (kept as complete). An unpack
# that died half way never gets here as a final folder: it is extracted into a .partial folder and moved into place only when whole.
if db_dir_complete "$PLATON_DB"; then
    echo "[platon_db] already present at $PLATON_DB — nothing to do."
    exit 0
fi

URL="${PLATON_DB_URL:-$DEFAULT_URL}"
if [[ -n "${PLATON_DB_SIZE:-}" ]]; then
    SIZE="$PLATON_DB_SIZE"
elif [[ "$URL" == "$DEFAULT_URL" ]]; then
    SIZE="$DEFAULT_SIZE"
else
    SIZE=""
fi

if url_needs_internet "$URL"; then
    require_internet --action "Downloading the Platon database" --hint "Download db.tar.gz by hand on another computer and unpack it at $PLATON_DB." zenodo
fi
echo "[platon_db] downloading Platon's database (~1.7 GB) into $DEST_PARENT"
echo "[platon_db] from $URL"
echo "[platon_db] it resumes: a dropped connection or a re-run continues where it stopped,"
echo "[platon_db] and while the internet is down it waits instead of failing."
cd "$DEST_PARENT"
resumable_download "$URL" "$DEST_PARENT/db.tar.gz" "$SIZE" \
    || die "Platon database download did not finish (expected ${SIZE:-unknown} bytes); run 'bash env/download_platon_db.sh' again to continue it"
[[ -n "$SIZE" ]] && echo "[platon_db] size verified ($SIZE bytes)"
verify_or_record_download "$DEST_PARENT/db.tar.gz" "$URL" "Platon database" "${PLATON_DB_SHA256:-}" "$DEST_PARENT/download_provenance.jsonl" || {
    rm -f db.tar.gz
    die "downloaded db.tar.gz did not match PLATON_DB_SHA256; refusing to use it"
}

echo "[platon_db] unpacking ..."
PARTIAL="$DEST_PARENT/.platon_unpack.partial"
rm -rf "$PARTIAL"; mkdir -p "$PARTIAL"
tar -xzf db.tar.gz -C "$PARTIAL" || { rm -rf "$PARTIAL"; die "could not unpack db.tar.gz (kept for another try); nothing was installed"; }
rm -f db.tar.gz
# The archive holds one top folder (db/); take it by name, else its only folder.
UNPACKED="$PARTIAL/$(basename "$PLATON_DB")"
[[ -d "$UNPACKED" ]] || UNPACKED="$(find "$PARTIAL" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
if [[ -n "$UNPACKED" && -d "$UNPACKED" && -n "$(ls -A "$UNPACKED" 2>/dev/null)" ]]; then
    [[ -d "$PLATON_DB" ]] && rm -rf "$PLATON_DB"      # an empty or marker-less leftover; a populated legacy folder returned above
    mv "$UNPACKED" "$PLATON_DB"
    rm -rf "$PARTIAL"
    db_mark_complete "$PLATON_DB"
    echo "[platon_db] done: $PLATON_DB ($(ls "$PLATON_DB" | wc -l) files)"
else
    rm -rf "$PARTIAL"
    die "the archive did not unpack to $PLATON_DB; check the archive layout"
fi
