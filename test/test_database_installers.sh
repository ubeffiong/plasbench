#!/usr/bin/env bash
# Regression for env/download_mobsuite_db.sh and env/download_bakta_db.sh:
# each must detect a missing tool binary and refuse cleanly, ask before
# downloading (unless --yes), never re-download when already present, and
# actually invoke the right underlying command with the right arguments.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TMP="$(mktemp -d)"
# The installers write to the database store; keep it in this test's scratch data/db.
export PLASBENCH_DB_DIR="$TMP/data/db"
trap 'rm -rf "$TMP"' EXIT

# --- MOB-suite ---
mkdir -p "$TMP/bin_mob"
cat > "$TMP/bin_mob/mob_init" <<EOF
#!/usr/bin/env bash
echo "mob_init ran" >> "$TMP/mob_calls.log"
EOF
chmod +x "$TMP/bin_mob/mob_init"

source "$HERE/hide_tool.sh"
NO_MOB_PATH="$(hide_tool mob_recon)"   # the installer follows mob_recon to the real MOB-suite database, or imports mob_suite; on a machine that has it the database is "already present"
mkdir -p "$TMP/nomob/mob_suite"; : > "$TMP/nomob/mob_suite/__init__.py"; export PYTHONPATH="$TMP/nomob${PYTHONPATH:+:$PYTHONPATH}"   # an empty mob_suite shadows a real one
if PATH="/usr/bin:/bin" bash "$ROOT/env/download_mobsuite_db.sh" --yes 2>"$TMP/err.log"; then
    echo "FAIL: missing mob_init should be refused" >&2; exit 1
fi
grep -qi "mob_init not found" "$TMP/err.log" || { echo "FAIL: expected a clear mob_init-missing error" >&2; cat "$TMP/err.log" >&2; exit 1; }
echo "download_mobsuite_db.sh refuses cleanly when mob_init is missing -> PASS"

: > "$TMP/mob_calls.log"
PATH="$TMP/bin_mob:$NO_MOB_PATH" bash "$ROOT/env/download_mobsuite_db.sh" --yes
[[ -s "$TMP/mob_calls.log" ]] || { echo "FAIL: --yes should have run mob_init" >&2; exit 1; }
echo "download_mobsuite_db.sh --yes actually runs mob_init -> PASS"

: > "$TMP/mob_calls.log"
if PATH="$TMP/bin_mob:$NO_MOB_PATH" bash "$ROOT/env/download_mobsuite_db.sh" < /dev/null; then
    echo "FAIL: declining should exit non-zero" >&2; exit 1
fi
[[ ! -s "$TMP/mob_calls.log" ]] || { echo "FAIL: declining must not run mob_init" >&2; exit 1; }
echo "download_mobsuite_db.sh declines cleanly without running mob_init -> PASS"

# --- Bakta ---
mkdir -p "$TMP/bin_bakta" "$TMP/data"
cat > "$TMP/bin_bakta/bakta_db" <<EOF
#!/usr/bin/env bash
echo "bakta_db \$*" >> "$TMP/bakta_calls.log"
out="" type=""
while [[ \$# -gt 0 ]]; do case "\$1" in --output) out="\$2"; shift 2;; --type) type="\$2"; shift 2;; *) shift;; esac; done
dir="\$out/db"; [[ "\$type" == light ]] && dir="\$out/db-light"
mkdir -p "\$dir"
printf '{"major":6,"minor":0}' > "\$dir/version.json"
EOF
chmod +x "$TMP/bin_bakta/bakta_db"

if PATH="/usr/bin:/bin" bash "$ROOT/env/download_bakta_db.sh" --yes 2>"$TMP/err.log"; then
    echo "FAIL: missing bakta_db should be refused" >&2; exit 1
fi
grep -qi "bakta_db not found" "$TMP/err.log" || { echo "FAIL: expected a clear bakta_db-missing error" >&2; cat "$TMP/err.log" >&2; exit 1; }
echo "download_bakta_db.sh refuses cleanly when bakta_db is missing -> PASS"

: > "$TMP/bakta_calls.log"
DATA_DIR="$TMP/data" PATH="$TMP/bin_bakta:$PATH" bash "$ROOT/env/download_bakta_db.sh" --yes
grep -q -- "--type light" "$TMP/bakta_calls.log" || { echo "FAIL: expected the default 'light' database type" >&2; cat "$TMP/bakta_calls.log" >&2; exit 1; }
[[ -s "$TMP/data/db/bakta/db-light/version.json" ]] || { echo "FAIL: expected a populated db-light directory" >&2; exit 1; }
echo "download_bakta_db.sh --yes defaults to the light database -> PASS"

: > "$TMP/bakta_calls.log"
DATA_DIR="$TMP/data" PATH="$TMP/bin_bakta:$PATH" bash "$ROOT/env/download_bakta_db.sh" --yes
[[ ! -s "$TMP/bakta_calls.log" ]] || { echo "FAIL: an already-present database must not be re-downloaded" >&2; cat "$TMP/bakta_calls.log" >&2; exit 1; }
echo "download_bakta_db.sh does not re-download an already-present database -> PASS"

: > "$TMP/bakta_calls.log"
DATA_DIR="$TMP/data" PATH="$TMP/bin_bakta:$PATH" bash "$ROOT/env/download_bakta_db.sh" --yes --full --output "$TMP/data/custom"
grep -q -- "--type full" "$TMP/bakta_calls.log" || { echo "FAIL: --full should request the full database type" >&2; cat "$TMP/bakta_calls.log" >&2; exit 1; }
[[ -s "$TMP/data/custom/db/version.json" ]] || { echo "FAIL: --output should control the destination directory" >&2; exit 1; }
echo "download_bakta_db.sh --full and --output are honored -> PASS"

# --- geNomad ---
mkdir -p "$TMP/bin_genomad"
cat > "$TMP/bin_genomad/genomad" <<EOF
#!/usr/bin/env bash
echo "genomad \$*" >> "$TMP/genomad_calls.log"
if [[ "\$1" == "download-database" ]]; then
    mkdir -p "\$2/genomad_db"
    printf 'marker' > "\$2/genomad_db/version.txt"
fi
EOF
chmod +x "$TMP/bin_genomad/genomad"

if PATH="/usr/bin:/bin" bash "$ROOT/env/download_genomad_db.sh" --yes 2>"$TMP/err.log"; then
    echo "FAIL: missing genomad should be refused" >&2; exit 1
fi
grep -qi "genomad not found" "$TMP/err.log" || { echo "FAIL: expected a clear genomad-missing error" >&2; cat "$TMP/err.log" >&2; exit 1; }
echo "download_genomad_db.sh refuses cleanly when genomad is missing -> PASS"

: > "$TMP/genomad_calls.log"
DATA_DIR="$TMP/data" PATH="$TMP/bin_genomad:$PATH" bash "$ROOT/env/download_genomad_db.sh" --yes
[[ -s "$TMP/genomad_calls.log" ]] || { echo "FAIL: --yes should have run genomad download-database" >&2; exit 1; }
[[ -s "$TMP/data/db/genomad/genomad_db/version.txt" ]] || { echo "FAIL: expected a populated genomad_db directory" >&2; exit 1; }
echo "download_genomad_db.sh --yes actually runs genomad download-database -> PASS"

: > "$TMP/genomad_calls.log"
DATA_DIR="$TMP/data" PATH="$TMP/bin_genomad:$PATH" bash "$ROOT/env/download_genomad_db.sh" --yes
[[ ! -s "$TMP/genomad_calls.log" ]] || { echo "FAIL: an already-present database must not be re-downloaded" >&2; cat "$TMP/genomad_calls.log" >&2; exit 1; }
echo "download_genomad_db.sh does not re-download an already-present database -> PASS"

: > "$TMP/genomad_calls.log"
if PATH="$TMP/bin_genomad:$PATH" bash "$ROOT/env/download_genomad_db.sh" --output "$TMP/data/genomad_custom" < /dev/null; then
    echo "FAIL: declining should exit non-zero" >&2; exit 1
fi
[[ ! -s "$TMP/genomad_calls.log" ]] || { echo "FAIL: declining must not run genomad" >&2; exit 1; }
echo "download_genomad_db.sh declines cleanly without running genomad -> PASS"

# --- PLASMe ---
mkdir -p "$TMP/bin_plasme"
cat > "$TMP/bin_plasme/PLASMe_db.py" <<EOF
#!/usr/bin/env bash
echo "PLASMe_db.py \$*" >> "$TMP/plasme_calls.log"
# the real script takes --threads only and builds DB (with its DIAMOND index) next to itself; the installer fetches the archive with curl, so the URL is a local file
out="\$(cd "\$(dirname "\$0")" && pwd)/DB"
mkdir -p "\$out"
printf 'marker' > "\$out/db.marker"
: > "\$out/plsdb_Mar30.dmnd"
EOF
chmod +x "$TMP/bin_plasme/PLASMe_db.py"
printf 'not a real archive\n' > "$TMP/DB.zip.src"; export PLASME_ZIP_URL="file://$TMP/DB.zip.src"

if PATH="/usr/bin:/bin" bash "$ROOT/env/download_plasme_db.sh" --yes 2>"$TMP/err.log"; then
    echo "FAIL: missing PLASMe_db.py should be refused" >&2; exit 1
fi
grep -qi "PLASMe_db.py not found" "$TMP/err.log" || { echo "FAIL: expected a clear PLASMe_db.py-missing error" >&2; cat "$TMP/err.log" >&2; exit 1; }
echo "download_plasme_db.sh refuses cleanly when PLASMe_db.py is missing -> PASS"

: > "$TMP/plasme_calls.log"
DATA_DIR="$TMP/data" PATH="$TMP/bin_plasme:$PATH" bash "$ROOT/env/download_plasme_db.sh" --yes
[[ -s "$TMP/plasme_calls.log" ]] || { echo "FAIL: --yes should have run PLASMe_db.py" >&2; exit 1; }
[[ -s "$TMP/data/db/plasme/db.marker" ]] || { echo "FAIL: expected a populated plasme database directory" >&2; exit 1; }
echo "download_plasme_db.sh --yes actually runs PLASMe_db.py -> PASS"

: > "$TMP/plasme_calls.log"
DATA_DIR="$TMP/data" PATH="$TMP/bin_plasme:$PATH" bash "$ROOT/env/download_plasme_db.sh" --yes
[[ ! -s "$TMP/plasme_calls.log" ]] || { echo "FAIL: an already-present database must not be re-downloaded" >&2; cat "$TMP/plasme_calls.log" >&2; exit 1; }
echo "download_plasme_db.sh does not re-download an already-present database -> PASS"

: > "$TMP/plasme_calls.log"
if PATH="$TMP/bin_plasme:$PATH" bash "$ROOT/env/download_plasme_db.sh" --output "$TMP/data/plasme_custom" < /dev/null; then
    echo "FAIL: declining should exit non-zero" >&2; exit 1
fi
[[ ! -s "$TMP/plasme_calls.log" ]] || { echo "FAIL: declining must not run PLASMe_db.py" >&2; exit 1; }
echo "download_plasme_db.sh declines cleanly without running PLASMe_db.py -> PASS"

echo "ALL DATABASE INSTALLER TESTS PASSED"
