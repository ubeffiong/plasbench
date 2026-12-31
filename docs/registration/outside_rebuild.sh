#!/usr/bin/env bash
# For an outside reviewer (docs/OUTSIDE_REBUILD.md): rebuild an archived run's scores and write a report. Needs only Python 3.9+ and this PlasBench folder.
#   bash docs/registration/outside_rebuild.sh ARCHIVE_FOLDER MANIFEST_SHA256
#   bash docs/registration/outside_rebuild.sh ARCHIVE_FOLDER --unanchored     (a pilot or practice rebuild with no digest: it says so, and does not claim the archive was unchanged)
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
archive="${1:-}"
digest="${2:-}"
[ -d "$archive" ] || { echo "usage: outside_rebuild.sh ARCHIVE_FOLDER MANIFEST_SHA256 (the digest sent to you separately), or ARCHIVE_FOLDER --unanchored" >&2; exit 2; }
unanchored=0
if [ "$digest" = "--unanchored" ]; then unanchored=1; digest=""; echo "NOTE: no digest given, so this rebuild cannot show that the archive was not changed (it will say: not anchored)"; else
[[ "$digest" =~ ^[0-9a-f]{64}$ ]] || { echo "ERROR: give the 64-character manifest digest sent to you separately; it is what shows the archive was not changed" >&2; exit 2; }
fi
python="$(command -v python3 || command -v python)" || { echo "ERROR: Python 3.9 or later is needed" >&2; exit 2; }
{
    echo "date=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "system=$(uname -srm)"
    echo "python=$("$python" --version 2>&1)"
    echo "commit=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)"
    echo "manifest_sha256=${digest:-not given (unanchored)}"
    echo "--- rebuild output"
} > rebuild_report.txt
if [ "$unanchored" = 1 ]; then anchor=(); else anchor=(--manifest-sha256 "$digest"); fi
"$python" "$ROOT/python/archive_run.py" rebuild "$archive" ${anchor[@]+"${anchor[@]}"} --report rebuild_report.tsv 2>&1 | tee -a rebuild_report.txt
code=${PIPESTATUS[0]}
echo "exit=$code" | tee -a rebuild_report.txt
if [ "$code" -eq 0 ]; then echo "Rebuild finished. Please send rebuild_report.txt and rebuild_report.tsv."
else echo "The rebuild did NOT succeed. That is a result: please send rebuild_report.txt anyway."; fi
exit "$code"
