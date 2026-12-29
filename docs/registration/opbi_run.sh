#!/usr/bin/env bash
# The OPBI run, for anybody: set up, try, run, and prepare a submission. Linux 64-bit with conda or mamba. Run from the PlasBench folder.
# Nothing here publishes anything: "bundle" makes and checks the files; sending them is your own step (docs/COHORT_RUN.md).
#
#   bash docs/registration/opbi_run.sh status                     read-only: what is in place (ok | missing | differs | unverified)
#   bash docs/registration/opbi_run.sh setup                      environments from the committed locks; skips what is already as locked, never overwrites
#   bash docs/registration/opbi_run.sh databases                  MOB-suite, Platon and geNomad databases: downloads only what is missing, stops on anything unverified
#   bash docs/registration/opbi_run.sh trial                      four isolates: proves the setup, measures time and disk
#   bash docs/registration/opbi_run.sh run cohort|negatives       the registered run (needs OPBI_REGISTRATION=https://...)
#   bash docs/registration/opbi_run.sh bundle RESULTS_DIR cohort|negatives     one checked submission bundle and zip per tool
#
# status, setup and databases are safe to re-run: they skip what is already right and never overwrite. For the other steps, first:  conda activate plasbench
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
DB_ROOT="${OPBI_DB_ROOT:-$HOME/plasbench-db}"
export GENOMAD_DB="${GENOMAD_DB:-$DB_ROOT/genomad}"
export RUN_MOB_RECON=1 RUN_PLATON=1 RUN_PLASMIDSPADES=1 RUN_GENOMAD=1 RUN_GPLAS2_MOB=1      # the registered tool set

die() { echo "ERROR: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "$1 is not on PATH${2:+ ($2)}"; }

sheet_of() {
    case "$1" in
        cohort) echo cohorts/proposed-independent-v1.tsv ;;
        negatives) echo cohorts/negative-controls-v1.tsv ;;
        *) die "say 'cohort' or 'negatives'" ;;
    esac
}

# ---- what is already in place -------------------------------------------------------------------------------------------------------------------------------
# Everything below is READ-ONLY: it looks, it never creates, renames, deletes or downloads. Each item is  ok | missing | differs | unverified  (| noconda).
export PLASBENCH_DB_DIR="${PLASBENCH_DB_DIR:-$HOME/.plasbench/databases}"
PLATON_DB_DIR="${PLATON_DB:-$PLASBENCH_DB_DIR/platon/db}"
MOB_DB_ROOT="$PLASBENCH_DB_DIR/mob_suite"
STATUS_FILE="${OPBI_STATUS_FILE:-$ROOT/opbi-setup.status.txt}"

conda_prefix() { conda env list 2>/dev/null | awk -v n="$1" '$1 == n && $NF ~ /^\// {print $NF}'; }

# env_state NAME LOCK: the installed packages against the committed lock (the difference is kept in opbi-NAME.difference.txt)
env_state() {
    local name="$1" lock="$2" prefix
    command -v conda >/dev/null 2>&1 || { echo noconda; return; }
    prefix="$(conda_prefix "$name")"
    [ -n "$prefix" ] || { echo missing; return; }
    if diff <(grep '^https' "$lock" | sed 's/#.*//' | sort) \
            <(conda list -p "$prefix" --explicit 2>/dev/null | grep '^https' | sed 's/#.*//' | sort) > "$ROOT/opbi-$name.difference.txt"; then
        rm -f "$ROOT/opbi-$name.difference.txt"; echo ok
    else
        echo differs
    fi
}

# edit_state: which folder the main environment imports plasbench from, against this checkout
edit_state() {
    command -v conda >/dev/null 2>&1 || { echo noconda; return; }
    [ -n "$(conda_prefix plasbench)" ] || { echo missing; return; }
    local where
    where="$(conda run -n plasbench python -c 'import os, plasbench; print(os.path.dirname(os.path.dirname(os.path.realpath(plasbench.__file__))))' 2>/dev/null | tail -n 1)"
    [ -n "$where" ] || { echo missing; return; }
    if [ "$(realpath "$where")" = "$(realpath "$ROOT")" ]; then echo ok; else echo "differs:$where"; fi
}

pinned_sha() { awk -F'\t' -v l="$1" 'NR > 1 && $1 == l && $5 == "pinned" && length($3) == 64 {print tolower($3); exit}' "$ROOT/config/download_checksums.tsv" 2>/dev/null; }

# prov_state LABEL DIR PROVENANCE: a download is verified only when the record made at download time holds the pinned SHA-256 of the archive
prov_state() {
    local label="$1" dir="$2" prov="$3" pin
    { [ -d "$dir" ] && [ -n "$(ls -A "$dir" 2>/dev/null)" ]; } || { echo missing; return; }
    pin="$(pinned_sha "$label")"
    { [ -n "$pin" ] && [ -f "$prov" ]; } || { echo unverified; return; }
    if grep -qi "\"sha256\": *\"$pin\"" "$prov"; then echo ok; else echo differs; fi
}

genomad_state() {
    [ -d "$GENOMAD_DB/genomad_db" ] || { echo missing; return; }
    if (cd "$GENOMAD_DB" && grep -v '^#' "$ROOT/env/genomad_db.files.sha256" | sha256sum -c --quiet >/dev/null 2>&1); then echo ok; else echo differs; fi
}

collect() {
    ST_main="$(env_state plasbench env/environment.genomad.lock.yml)"
    ST_mob="$(env_state plasbench-mobsuite env/mobsuite.lock.yml)"
    ST_gp="$(env_state plasbench-gplas2 env/gplas2.lock.yml)"
    ST_edit="$(edit_state)"
    ST_genomad="$(genomad_state)"
    ST_platon="$(prov_state 'Platon database' "$PLATON_DB_DIR" "$(dirname "$PLATON_DB_DIR")/download_provenance.jsonl")"
    ST_mobdb="$(prov_state 'MOB-suite database' "$MOB_DB_ROOT" "$MOB_DB_ROOT/download_provenance.jsonl")"
}

print_status() {
    {
        echo "PlasBench commit: $(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)   $(date -u +%Y-%m-%dT%H:%MZ)   $(hostname)"
        printf '%-28s %-12s %s\n' item state detail
        printf '%-28s %-12s %s\n' "env plasbench" "$ST_main" "locked: env/environment.genomad.lock.yml"
        printf '%-28s %-12s %s\n' "env plasbench-mobsuite" "$ST_mob" "locked: env/mobsuite.lock.yml"
        printf '%-28s %-12s %s\n' "env plasbench-gplas2" "$ST_gp" "built from a pinned commit; a difference is recorded, not an error"
        printf '%-28s %-12s %s\n' "plasbench imported from" "${ST_edit%%:*}" "$([ "$ST_edit" = ok ] && echo "this checkout" || echo "${ST_edit#*:}")"
        printf '%-28s %-12s %s\n' "geNomad database" "$ST_genomad" "$GENOMAD_DB (every file against env/genomad_db.files.sha256)"
        printf '%-28s %-12s %s\n' "Platon database" "$ST_platon" "$PLATON_DB_DIR (archive SHA-256 in its download record)"
        printf '%-28s %-12s %s\n' "MOB-suite database" "$ST_mobdb" "$MOB_DB_ROOT (archive SHA-256 in its download record)"
    } | tee "$STATUS_FILE"
    echo "(unverified: present, but nothing shows it is the registered file; see docs/COHORT_RUN.md)"
}

status() { collect; print_status; }

accepted() { case ",${OPBI_ACCEPT_UNVERIFIED_DB:-}," in *",$1,"*) return 0 ;; *) return 1 ;; esac; }
recreate_ok() { case ",${OPBI_RECREATE:-}," in *",$1,"*) return 0 ;; *) return 1 ;; esac; }

# make_env NAME LOCK PREFIX_OR_EMPTY STATE: create when missing, leave alone when ok, stop when it differs (never overwrites)
make_env() {
    local name="$1" lock="$2" prefix="$3" state="$4"
    case "$state" in
        ok) echo "env $name: already as locked; left alone" ;;
        missing)
            if [ -n "$prefix" ]; then conda create -y -p "$prefix" --file "$lock"; else conda create -y -n "$name" --file "$lock"; fi ;;
        differs)
            recreate_ok "$name" || die "env $name exists and differs from $lock (see opbi-$name.difference.txt). Nothing was changed. To rebuild it, set OPBI_RECREATE=$name: the old one is renamed, not deleted."
            conda rename -n "$name" "$name-before-$(date +%Y%m%d%H%M)" || die "could not rename the old $name environment; nothing was changed"
            conda create -y -n "$name" --file "$lock" ;;
        noconda) die "conda is not on PATH" ;;
    esac
}

setup() {
    need conda "install Miniforge, or: bash env/bootstrap_conda.sh --yes"
    [ "$(uname -sm)" = "Linux x86_64" ] || die "the locks are for 64-bit Linux only"
    collect; print_status
    local mobsuite_new=0 gplas2_new=0
    [ "$ST_mob" = missing ] && mobsuite_new=1
    [ "$ST_gp" = missing ] && gplas2_new=1
    make_env plasbench env/environment.genomad.lock.yml "" "$ST_main"
    local main mob
    main="$(conda_prefix plasbench)"
    mob="$(conda_prefix plasbench-mobsuite)"; [ -n "$mob" ] || mob="$(dirname "$main")/plasbench-mobsuite"
    make_env plasbench-mobsuite env/mobsuite.lock.yml "$mob" "$ST_mob"
    # plasbench must be imported from THIS checkout; changing that changes what the environment runs, so it needs your say-so (OPBI_REPOINT=1)
    local edit; edit="$(edit_state)"
    case "$edit" in
        ok) echo "plasbench: already imported from this checkout" ;;
        missing) conda run -n plasbench python -m pip install --no-deps -e "$ROOT" ;;
        differs:*) [ "${OPBI_REPOINT:-0}" = 1 ] || die "the plasbench environment imports plasbench from ${edit#differs:}, not from $ROOT. Nothing was changed. To point it here: OPBI_REPOINT=1 bash $0 setup (or: conda run -n plasbench python -m pip install --no-deps -e $ROOT)"
            conda run -n plasbench python -m pip install --no-deps -e "$ROOT" ;;
    esac
    [ "$mobsuite_new" = 1 ] && conda run --no-capture-output -n plasbench plasbench install-tools mobsuite --yes
    [ "$gplas2_new" = 1 ] && conda run --no-capture-output -n plasbench plasbench install-tools gplas2 --yes
    if [ "$gplas2_new" = 1 ] || [ "$ST_gp" = differs ]; then
        conda list -n plasbench-gplas2 --explicit --md5 > gplas2.installed.txt
        if diff <(grep '^https' env/gplas2.lock.yml | sed 's/#.*//' | sort) <(grep '^https' gplas2.installed.txt | sed 's/#.*//' | sort) > gplas2.difference.txt; then
            echo "gplas2: the installed packages match the lock"
        else
            echo "gplas2: installed packages differ from the lock; keep gplas2.difference.txt with your results"
        fi
    fi
    collect; print_status
}

# fetch_db NAME STATE SCRIPT [ARGS]: download only what is missing; stop on anything present that is not shown to be the registered file
fetch_db() {
    local name="$1" state="$2"; shift 2
    case "$state" in
        ok) echo "$name database: present and verified; skipped" ;;
        missing) "$@" ;;
        unverified)
            if accepted "$name"; then
                echo "$name database: accepted without verification ($(date -u +%Y-%m-%d))" | tee -a "$ROOT/opbi-databases.txt"
            else
                die "the $name database is present, but nothing shows it is the registered file (no download record with the pinned SHA-256 $(pinned_sha "$([ "$name" = platon ] && echo 'Platon database' || echo 'MOB-suite database')")). Nothing was changed or downloaded. Either point OPBI_DB_ROOT/PLASBENCH_DB_DIR at a fresh folder so the registered file is fetched there, or accept this one knowingly: OPBI_ACCEPT_UNVERIFIED_DB=$name"
            fi ;;
        differs) die "the $name database is not the registered one: do not run. Nothing was changed." ;;
    esac
}

databases() {
    need plasbench "conda activate plasbench"
    collect; print_status
    fetch_db mob_suite "$ST_mobdb" bash env/download_mobsuite_db.sh --yes
    fetch_db platon "$ST_platon" bash env/download_platon_db.sh
    case "$ST_genomad" in
        ok) echo "geNomad database: present and verified; skipped" ;;
        missing) bash env/download_genomad_db.sh --yes ;;
        differs) die "the geNomad database is not the registered one (env/genomad_db.files.sha256): do not run. Nothing was changed." ;;
    esac
    collect
    [ "$ST_genomad" = ok ] || die "the geNomad database is not the registered one (env/genomad_db.files.sha256): do not run"
    print_status
    echo "databases ready"
}

# memory_warning: SPAdes, plasmidSPAdes and gplas2 each need several GB; on the first trial (28 December 2026, a 12 GB WSL machine shared with other jobs) SPAdes ran out of
# memory on one isolate and plasmidSPAdes on two. A warning only: the run's own preflight decides what it can do.
memory_warning() {
    local available_gb
    available_gb="$(awk '/MemAvailable/ {printf "%d", $2 / 1048576}' /proc/meminfo 2>/dev/null || echo "")"
    [ -n "$available_gb" ] && [ "$available_gb" -lt 16 ] && echo "WARNING: only ${available_gb} GB of memory is available; the registered tools want about 16 GB free (gplas2_mob alone about 10 GB). Close other jobs first, or expect out-of-memory failures." >&2
    return 0
}

trial() {
    need plasbench "conda activate plasbench"
    status || true
    memory_warning
    plasbench check
    local start
    start="$(date +%s)"
    plasbench run --samples docs/registration/trial-isolates.tsv --study opbi-trial --no-report-prompt 2>&1 | tee opbi-trial.log
    {
        echo "seconds=$(( $(date +%s) - start ))"
        echo "cpus=$(nproc)"
        free -g | head -2
        df -h . "$HOME" | tail -2
        echo "scheduler=$(command -v sbatch qsub 2>/dev/null | head -1 || echo none)"
    } > opbi-trial.measurements.txt
    echo "send back: opbi-trial.log, opbi-trial.measurements.txt, the study's run_manifest.json and tool_status.tsv, and the sizes of its data and results folders"
}

run() {
    need plasbench "conda activate plasbench"
    memory_warning
    local sheet
    sheet="$(sheet_of "${1:-}")"
    case "${OPBI_REGISTRATION:-}" in
        https://*) : ;;
        *) die "the registered run needs the registration link first: export OPBI_REGISTRATION=https://...  (results made before it are exploratory)" ;;
    esac
    [ -z "$(git status --porcelain --untracked-files=no)" ] || die "the PlasBench folder has local changes; run the registered commit unchanged"
    echo "registration: $OPBI_REGISTRATION   commit: $(git rev-parse HEAD)" | tee "opbi-$1.provenance.txt"
    plasbench run --samples "$sheet" --study "opbi-$1" --batch-size "${OPBI_BATCH_SIZE:-5}" --all-batches --keep-going --no-report-prompt 2>&1 | tee "opbi-$1.log"
}

bundle() {
    need plasbench "conda activate plasbench"
    local results="${1:-}" which="${2:-}" panels tool panel out
    [ -d "$results" ] || die "usage: opbi_run.sh bundle RESULTS_DIR cohort|negatives"
    sheet_of "$which" >/dev/null
    : "${OPBI_LICENSE:=CC-BY-4.0}"
    [ -n "${OPBI_CONTACT:-}" ] || die "set OPBI_CONTACT to the public contact to show with the submission (it becomes public)"
    local pairs
    if [ "$which" = cohort ]; then
        pairs="platon:opbi-independent-classification genomad:opbi-independent-classification mob_recon:opbi-independent-binning gplas2_mob:opbi-independent-binning plasmidspades:opbi-independent-reassembly"
    else
        pairs="platon:opbi-negative-controls genomad:opbi-negative-controls"
    fi
    panels="$ROOT/cohorts/panels"
    for pair in $pairs; do
        tool="${pair%%:*}"; panel="$panels/${pair#*:}/1.0.0/panel.json"
        out="submissions/opbi-$which-$tool"
        local source db=()
        case "$tool" in
            mob_recon) source="release:v3.1.9"; db=(--database "mob_suite=3.1.8=531f2124269b13e6fe59d0b01936276b5a47c0c0eebbc787f710cd376f77d3cd") ;;
            platon) source="release:v1.8"; db=(--database "platon=1.5.0=68e6875b4a75fe156aa694e6baf1634c91f6b254e7945a6b56906d021edfeb9f") ;;
            genomad) source="release:v1.13.0"; db=(--database "genomad=1.9=4839af329e5fde258eba2d7ca26ab15b2fb8d119b912173067b07b5c2a685559") ;;
            plasmidspades) source="release:v4.3.0" ;;
            gplas2_mob) source="commit:9ec35cf6674c41ad91afc582dcbe9b2eee9161b0"; db=(--database "mob_suite=3.1.8=531f2124269b13e6fe59d0b01936276b5a47c0c0eebbc787f710cd376f77d3cd") ;;
        esac
        # the database digests above are completed from the committed registry, never typed by hand
        plasbench submission create --panel "$panel" --results-dir "$results" --tool "$tool" --tool-source "$source" \
            --license "$OPBI_LICENSE" --contact "$OPBI_CONTACT" "${db[@]}" --out "$out"
        plasbench submission package "$out/submission.json" --panel "$panel" --out "$out.zip"
        echo "ready: $out.zip"
    done
    echo "Nothing was sent. To publish, read the files, then: plasbench submission submit <bundle>/submission.json --panel <panel.json> --repo ubeffiong/plasbench-submissions --dry-run"
}

case "${1:-}" in
    setup|databases|trial|status) "$1" ;;
    run) run "${2:-}" ;;
    bundle) bundle "${2:-}" "${3:-}" ;;
    *) sed -n '2,12p' "${BASH_SOURCE[0]}"; exit 2 ;;
esac
