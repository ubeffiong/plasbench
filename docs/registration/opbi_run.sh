#!/usr/bin/env bash
# The OPBI run, for anybody: set up, try, run, and prepare a submission. Linux 64-bit with conda or mamba. Run from the PlasBench folder.
# Nothing here publishes anything: "bundle" makes and checks the files; sending them is your own step (docs/COHORT_RUN.md).
#
#   bash docs/registration/opbi_run.sh setup                      environments from the committed locks
#   bash docs/registration/opbi_run.sh databases                  MOB-suite, Platon and geNomad databases, checked
#   bash docs/registration/opbi_run.sh trial                      four isolates: proves the setup, measures time and disk
#   bash docs/registration/opbi_run.sh run cohort|negatives       the registered run (needs OPBI_REGISTRATION=https://...)
#   bash docs/registration/opbi_run.sh bundle RESULTS_DIR cohort|negatives     one checked submission bundle and zip per tool
#
# setup and databases are done once. For the other steps, first:  conda activate plasbench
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

setup() {
    need conda "install Miniforge, or: bash env/bootstrap_conda.sh --yes"
    [ "$(uname -sm)" = "Linux x86_64" ] || die "the locks are for 64-bit Linux only"
    conda create -y -n plasbench --file env/environment.genomad.lock.yml
    conda run -n plasbench python -m pip install --no-deps -e .
    local main mob
    main="$(conda run -n plasbench python -c 'import sys; print(sys.prefix)')"
    mob="$(dirname "$main")/plasbench-mobsuite"
    conda create -y -p "$mob" --file env/mobsuite.lock.yml
    conda run --no-capture-output -n plasbench plasbench install-tools mobsuite --yes
    conda run --no-capture-output -n plasbench plasbench install-tools gplas2 --yes
    conda list -n plasbench-gplas2 --explicit --md5 > gplas2.installed.txt
    if diff <(grep '^https' env/gplas2.lock.yml | sed 's/#.*//' | sort) <(grep '^https' gplas2.installed.txt | sed 's/#.*//' | sort) > gplas2.difference.txt; then
        echo "gplas2: the installed packages match the lock"
    else
        echo "gplas2: installed packages differ from the lock; keep gplas2.difference.txt with your results"
    fi
}

databases() {
    need plasbench "conda activate plasbench"
    bash env/download_mobsuite_db.sh --yes
    bash env/download_platon_db.sh
    bash env/download_genomad_db.sh --yes
    (cd "$GENOMAD_DB" && grep -v '^#' "$ROOT/env/genomad_db.files.sha256" | sha256sum -c --quiet) \
        || die "the geNomad database is not the registered one (env/genomad_db.files.sha256): do not run"
    echo "databases ready"
}

trial() {
    need plasbench "conda activate plasbench"
    plasbench check
    local start
    start="$(date +%s)"
    plasbench run --samples docs/registration/trial-isolates.tsv --study opbi-trial 2>&1 | tee opbi-trial.log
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
    local sheet
    sheet="$(sheet_of "${1:-}")"
    case "${OPBI_REGISTRATION:-}" in
        https://*) : ;;
        *) die "the registered run needs the registration link first: export OPBI_REGISTRATION=https://...  (results made before it are exploratory)" ;;
    esac
    [ -z "$(git status --porcelain --untracked-files=no)" ] || die "the PlasBench folder has local changes; run the registered commit unchanged"
    echo "registration: $OPBI_REGISTRATION   commit: $(git rev-parse HEAD)" | tee "opbi-$1.provenance.txt"
    plasbench run --samples "$sheet" --study "opbi-$1" --batch-size "${OPBI_BATCH_SIZE:-5}" --all-batches --keep-going 2>&1 | tee "opbi-$1.log"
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
    setup|databases|trial) "$1" ;;
    run) run "${2:-}" ;;
    bundle) bundle "${2:-}" "${3:-}" ;;
    *) sed -n '2,12p' "${BASH_SOURCE[0]}"; exit 2 ;;
esac
