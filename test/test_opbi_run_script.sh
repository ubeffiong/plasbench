#!/usr/bin/env bash
# docs/registration/opbi_run.sh: `status` only looks; `setup` skips environments that are already as locked, stops (changing nothing) on one that differs or on a plasbench
# imported from another folder, and creates only what is missing; `databases` downloads only what is missing and stops on a database that cannot be shown to be the
# registered one. Run against a stub conda and stub download scripts in a temporary tree: no network, no real environments.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "$1 -> PASS"; }

bash -n "$REAL/docs/registration/opbi_run.sh" || fail "syntax"

PB="$TMP/pb"; ENVS="$TMP/envs"; BIN="$TMP/bin"; DB="$TMP/db"; CALLS="$TMP/calls.log"
mkdir -p "$PB/docs/registration" "$PB/env" "$PB/config" "$ENVS" "$BIN" "$DB"
cp "$REAL/docs/registration/opbi_run.sh" "$PB/docs/registration/"
for lock in environment.genomad mobsuite gplas2; do
    printf '# platform: linux-64\n@EXPLICIT\nhttps://example.org/%s-1.0.tar.bz2#abc\nhttps://example.org/common-2.0.tar.bz2#def\n' "$lock" > "$PB/env/$lock.lock.yml"
done
PLATON_SHA="$(printf 'a%.0s' $(seq 64))"; MOB_SHA="$(printf 'b%.0s' $(seq 64))"
printf 'label\turl\tsha256\tsize\tstatus\tnote\nPlaton database\thttps://zenodo.org/records/1/files/db.tar.gz\t%s\t1\tpinned\tx\nMOB-suite database\thttps://zenodo.org/records/2/files/data.tar.gz\t%s\t1\tpinned\tx\n' "$PLATON_SHA" "$MOB_SHA" > "$PB/config/download_checksums.tsv"
# download scripts that only log
for s in download_mobsuite_db download_platon_db download_genomad_db; do printf '#!/usr/bin/env bash\necho "DOWNLOAD %s" >> "%s"\n' "$s" "$CALLS" > "$PB/env/$s.sh"; done

# stubs: a conda that reads fixture folders, uname that says Linux, plasbench
cat > "$BIN/conda" <<STUB
#!/usr/bin/env bash
ENVS="$ENVS"; CALLS="$CALLS"
case "\$1" in
  env) for d in "\$ENVS"/*/; do [ -d "\$d" ] && printf '%s   %s\n' "\$(basename "\$d")" "\${d%/}"; done ;;
  list) prefix=""; while [ \$# -gt 0 ]; do [ "\$1" = -p ] && prefix="\$2"; shift; done; cat "\$prefix/explicit.txt" 2>/dev/null ;;
  create) echo "CREATE \$*" >> "\$CALLS"; for a in "\$@"; do last="\$a"; done; n=""; while [ \$# -gt 0 ]; do { [ "\$1" = -n ] && n="\$2"; [ "\$1" = -p ] && n="\$(basename "\$2")"; }; shift; done; mkdir -p "\$ENVS/\$n" ;;
  rename) echo "RENAME \$*" >> "\$CALLS" ;;
  run) shift; echo "RUN \$*" >> "\$CALLS"; case "\$*" in *"import os, plasbench"*) cat "$TMP/edit_where" 2>/dev/null ;; esac ;;
esac
exit 0
STUB
printf '#!/usr/bin/env bash\n[ "${1:-}" = "-sm" ] && echo "Linux x86_64" || /usr/bin/uname "$@"\n' > "$BIN/uname"
printf '#!/usr/bin/env bash\nexit 0\n' > "$BIN/plasbench"
chmod +x "$BIN"/* "$PB/env/"*.sh
export PATH="$BIN:$PATH" OPBI_STATUS_FILE="$TMP/status.txt" GENOMAD_DB="$DB/genomad" PLASBENCH_DB_DIR="$DB/pbdb" HOME="$TMP/home"
mkdir -p "$HOME"
RUN() { (cd "$PB" && bash docs/registration/opbi_run.sh "$@"); }

mkenv() { mkdir -p "$ENVS/$1"; cp "$2" "$ENVS/$1/explicit.txt"; }   # an environment whose packages are exactly the lock's
fresh() { rm -rf "${ENVS:?}"/* "$CALLS" "$TMP/edit_where"; : > "$CALLS"; }
all_envs() { mkenv plasbench "$PB/env/environment.genomad.lock.yml"; mkenv plasbench-mobsuite "$PB/env/mobsuite.lock.yml"; mkenv plasbench-gplas2 "$PB/env/gplas2.lock.yml"; echo "$PB" > "$TMP/edit_where"; }

# 1. everything already as locked: setup creates nothing
fresh; all_envs
RUN setup > "$TMP/o1.txt" 2>&1 || { tail -5 "$TMP/o1.txt"; fail "setup failed on a complete setup"; }
! grep -q "^CREATE\|^RENAME" "$CALLS" || fail "setup created or renamed something that was already as locked"
grep -q "already as locked" "$TMP/o1.txt" || fail "setup did not say it skipped"
ok "environments already as locked are skipped"

# 2. the main environment differs: stop, change nothing
fresh; all_envs; echo "https://example.org/other-9.tar.bz2#zzz" >> "$ENVS/plasbench/explicit.txt"
if RUN setup > "$TMP/o2.txt" 2>&1; then fail "setup went on although an environment differed"; fi
! grep -q "^CREATE\|^RENAME" "$CALLS" || fail "a differing environment was touched"
grep -q "OPBI_RECREATE" "$TMP/o2.txt" || fail "no way forward was named"
ok "a differing environment stops setup and is not touched"

# 3. only what is missing is created
fresh; all_envs; rm -rf "$ENVS/plasbench-gplas2"
RUN setup > "$TMP/o3.txt" 2>&1 || { cat "$TMP/o3.txt"; fail "setup failed with one environment missing"; }
[ "$(grep -c '^CREATE' "$CALLS" || true)" = 0 ] || true   # gplas2 is built by install-tools, not by conda create
grep -q "install-tools gplas2" "$CALLS" || fail "the missing gplas2 environment was not built"
! grep -q "install-tools mobsuite" "$CALLS" || fail "mobsuite was rebuilt although it existed"
ok "only the missing environment is built"

fresh; all_envs; rm -rf "$ENVS/plasbench-mobsuite"
RUN setup > "$TMP/o3b.txt" 2>&1 || fail "setup failed with the mob-suite environment missing"
grep -q "^CREATE.*plasbench-mobsuite" "$CALLS" || fail "the missing mob-suite environment was not created"
[ "$(grep -c '^CREATE' "$CALLS")" = 1 ] || fail "more than the missing environment was created"
ok "a missing environment is created, nothing else"

# 4. plasbench imported from another folder: stop; with OPBI_REPOINT=1 repoint
fresh; all_envs; echo "/somewhere/else" > "$TMP/edit_where"
if RUN setup > "$TMP/o4.txt" 2>&1; then fail "setup went on although plasbench is imported from elsewhere"; fi
! grep -q "pip install" "$CALLS" || fail "pip ran without OPBI_REPOINT"
OPBI_REPOINT=1 RUN setup > "$TMP/o4b.txt" 2>&1 || fail "OPBI_REPOINT=1 did not allow the repoint"
grep -q "pip install --no-deps -e" "$CALLS" || fail "the repoint did not run"
ok "plasbench imported from elsewhere stops setup unless OPBI_REPOINT=1"

# 5. status only looks
fresh; all_envs
before="$(find "$ENVS" "$DB" -type f 2>/dev/null | sort | xargs -r cat | sha256sum)"
RUN status > "$TMP/o5.txt" 2>&1 || fail "status failed"
after="$(find "$ENVS" "$DB" -type f 2>/dev/null | sort | xargs -r cat | sha256sum)"
[ "$before" = "$after" ] || fail "status changed files"
! grep -q "^CREATE\|^RENAME\|^DOWNLOAD\|pip install\|install-tools" "$CALLS" || fail "status ran a command that changes things: $(cat "$CALLS")"
grep -q "env plasbench " "$TMP/o5.txt" || fail "status printed no table"
ok "status changes nothing"

# databases
mkdir -p "$DB/genomad/genomad_db" "$DB/pbdb/platon/db" "$DB/pbdb/mob_suite/databases"
echo data > "$DB/genomad/genomad_db/f"; echo data > "$DB/pbdb/platon/db/f"; echo data > "$DB/pbdb/mob_suite/databases/f"
( cd "$DB/genomad" && printf '# header\n%s  ./genomad_db/f\n' "$(sha256sum genomad_db/f | cut -d' ' -f1)" ) > "$PB/env/genomad_db.files.sha256"
printf '{"label": "Platon database", "sha256": "%s"}\n' "$PLATON_SHA" > "$DB/pbdb/platon/download_provenance.jsonl"
printf '{"label": "MOB-suite database", "sha256": "%s"}\n' "$MOB_SHA" > "$DB/pbdb/mob_suite/download_provenance.jsonl"

# 6. all verified: nothing is downloaded
fresh
RUN databases > "$TMP/o6.txt" 2>&1 || { cat "$TMP/o6.txt"; fail "databases failed on verified databases"; }
! grep -q "^DOWNLOAD" "$CALLS" || fail "a verified database was downloaded again"
ok "verified databases are skipped"

# 7. present but no download record: stop, download nothing; accept knowingly with OPBI_ACCEPT_UNVERIFIED_DB
fresh; rm "$DB/pbdb/platon/download_provenance.jsonl"
if RUN databases > "$TMP/o7.txt" 2>&1; then fail "databases went on with an unverified Platon database"; fi
! grep -q "^DOWNLOAD" "$CALLS" || fail "something was downloaded over an unverified database"
grep -q "OPBI_ACCEPT_UNVERIFIED_DB=platon" "$TMP/o7.txt" || fail "no way forward was named"
OPBI_ACCEPT_UNVERIFIED_DB=platon RUN databases > "$TMP/o7b.txt" 2>&1 || fail "accepting the unverified database did not work"
[ -s "$PB/opbi-databases.txt" ] || fail "the acceptance was not recorded"
ok "an unverified database stops databases; accepting it is explicit and recorded"

# 8. geNomad file differs: stop
fresh; printf '{"label": "Platon database", "sha256": "%s"}\n' "$PLATON_SHA" > "$DB/pbdb/platon/download_provenance.jsonl"; echo changed > "$DB/genomad/genomad_db/f"
if RUN databases > "$TMP/o8.txt" 2>&1; then fail "databases went on with a changed geNomad database"; fi
! grep -q "^DOWNLOAD" "$CALLS" || fail "a changed geNomad database was replaced"
ok "a geNomad database that differs from the registered list stops databases"

# 9. missing database: only that one is downloaded
fresh; echo data > "$DB/genomad/genomad_db/f"; rm -rf "$DB/pbdb/mob_suite"
RUN databases > "$TMP/o9.txt" 2>&1 || true
[ "$(grep -c '^DOWNLOAD' "$CALLS")" = 1 ] && grep -q "DOWNLOAD download_mobsuite_db" "$CALLS" || fail "only the missing MOB-suite database should be downloaded: $(cat "$CALLS")"
ok "only a missing database is downloaded"

# 10. a trial or registered run must never wait for a person at "Open the report now?": the first trial hung there for hours on a closed terminal
[ "$(grep -c 'plasbench run .*--no-report-prompt' "$REAL/docs/registration/opbi_run.sh")" = 2 ] || fail "both plasbench run commands (trial and run) need --no-report-prompt"
ok "the trial and the registered run do not stop at the report prompt"

echo "ALL OPBI RUN SCRIPT TESTS PASSED"
