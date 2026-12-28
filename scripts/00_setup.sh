#!/usr/bin/env bash
# Stage 0 — create directories, check that required tools and databases are
# installed, and (interactively, or with --yes) offer to install whatever is
# missing: a conda-family manager if none exists, the install-tools profile
# that provides a missing binary, and any missing tool database (Platon,
# MOB-suite, Bakta).
#
# Usage: bash scripts/00_setup.sh [-y|--yes]
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../config/config.sh"
source "$HERE/lib.sh"

ASSUME_YES=0
[[ "${1:-}" == "-y" || "${1:-}" == "--yes" ]] && ASSUME_YES=1

log "Project root: $PROJECT_ROOT"
mkdir -p "$DATA_DIR" "$RESULTS_DIR" "$LOG_DIR" "$TMP_DIR"
stage_timing_begin 0       # stage 0 records its time and the disk it holds like every other stage (stage_timing.tsv, disk_usage.tsv)

CORE_OK=1
declare -A NEEDED_PROFILES=()      # install-tools profile -> 1, for every gap it would fix
UNFIXABLE=()                       # human-readable notes for gaps install-tools cannot fix
NEED_CONDA=0
NEED_PLATON_DB=0
NEED_PLASSEMBLER_DB=0
NEED_MOBSUITE_DB=0
NEED_BAKTA_DB=0
NEED_GENOMAD_DB=0
NEED_PLASME_DB=0
NEED_PLASCOPE_DB=0

for candidate in micromamba mamba conda; do
    have "$candidate" && { CONDA_TOOL="$candidate"; break; }
done
if [[ -n "${CONDA_TOOL:-}" ]]; then
    log "Checking for a conda-family package manager... [ok] $CONDA_TOOL"
else
    warn "Checking for a conda-family package manager... [MISS] none of micromamba/mamba/conda found"
    NEED_CONDA=1
    CORE_OK=0
fi

# " (profile revision, release)" for a tool that PlasBench installed from a pinned source checkout (python/source_install.py), else nothing.
source_tool_note() {
    local info
    info="$(python3 "$HERE/../python/source_install.py" command-info "$1" 2>/dev/null)" || return 0
    python3 -c 'import json,sys; d=json.loads(sys.argv[1]); print(" (%s, revision %s, release %s)" % (d["profile"], d["commit"][:12], d.get("ref","")))' "$info" 2>/dev/null || true
}

# A tool installed from source: also report what it still needs that PlasBench cannot install ("runtime installed, input X missing").
source_tool_inputs() {
    local profile="$1" line
    while IFS= read -r line; do
        [[ -n "$line" ]] && warn "         runtime installed; input missing: $line"
    done < <(python3 "$HERE/../python/source_install.py" missing-inputs "$profile" 2>/dev/null || true)
}

# check_tool BINARY PROFILE_OR_EMPTY [REQUIRED=1]
# Always returns 0: every call site below is a bare top-level statement (not
# guarded by if/&&/||), and this function's job is purely to log and record
# the gap via NEEDED_PROFILES/UNFIXABLE/CORE_OK -- a nonzero return here
# would make set -e treat "tool is missing" as a script-aborting error.
check_tool() {
    local binary="$1" profile="$2" required="${3:-1}"
    if have "$binary"; then
        log "  [ok]   $binary$(source_tool_note "$binary")"
        return 0
    fi
    if [[ "$required" -eq 1 ]]; then
        warn "  [MISS] $binary"
        CORE_OK=0
    else
        warn "  [MISS] $binary (optional)"
    fi
    if [[ -n "$profile" ]]; then
        NEEDED_PROFILES["$profile"]=1
    else
        UNFIXABLE+=("$binary: not installable via 'plasbench install-tools'; see INSTALL.md")
    fi
    return 0
}

# Say what was detected and what will be used, so a user can see at a glance
# whether the assembler is about to be promised memory the machine does not
# have -- the failure that turns a 12-minute assembly into a two-hour one.
log "Resources: ${THREADS} thread(s), ${MEMORY_GB}GB assembler budget (detected ${PLASBENCH_AVAILABLE_GB:-?}GB available)"
if [[ -n "${PLASBENCH_AVAILABLE_MB:-}" ]]; then
    if [[ "${MEMORY_GB}" == "$(plasbench_default_budget_gb "$PLASBENCH_AVAILABLE_MB")" ]]; then
        log "  assembler budget rule: 85% of the memory available now (${PLASBENCH_AVAILABLE_MB} MB) minus 512 MB, rounded down to whole GB, between 2 and 64 GB (AUTO_RESOURCES=1 also raises it for one isolate when SPAdes says it needs more). Override: MEMORY_GB or --memory-gb. If SPAdes says it needs more, PlasBench retries once with the size it asks for when that fits in free memory."
    else
        log "  assembler budget set by you (MEMORY_GB / --memory-gb); the default rule would have given $(plasbench_default_budget_gb "$PLASBENCH_AVAILABLE_MB") GB."
    fi
fi
if [[ -n "${PLASBENCH_AVAILABLE_GB:-}" && "$MEMORY_GB" -gt "$PLASBENCH_AVAILABLE_GB" ]]; then
    warn "  MEMORY_GB=${MEMORY_GB} exceeds the ${PLASBENCH_AVAILABLE_GB}GB currently available."
    warn "  The assembler will be told it has memory the machine cannot give it, and may swap"
    warn "  rather than fail -- which is far slower. Lower it with --memory-gb, or free memory."
fi
preflight_resources 0
log "Checking core dependencies..."
check_tool datasets core
check_tool prefetch core
check_tool fasterq-dump core
check_tool fastp core
check_tool minimap2 core
# unzip/python3 ship with the base plasbench env (env/environment.yml), not a
# separate install-tools profile: the fix is re-running env/setup_conda.sh.
check_tool unzip "" 1
check_tool python3 "" 1

# Docker is optional (run PlasBench in a container; the runtime for container-based tools). Its state is reported with the same diagnosis `plasbench install-tools docker` gives; it is never
# required and never added to the profiles that get installed (installing it starts an installer the operating system asks you to approve, so it only runs when you ask for it).
docker_line="$(python3 "$HERE/../python/docker_setup.py" check-line 2>/dev/null || true)"
[[ -n "$docker_line" ]] && log "$docker_line"

if [[ "${RUN_PLASMIDSPADES:-0}" -eq 1 ]]; then
    check_tool plasmidspades.py assembly
fi
if [[ "$ASSEMBLER" == "spades" ]]; then
    check_tool spades.py assembly
elif [[ "$ASSEMBLER" == "unicycler" ]]; then
    check_tool unicycler assembly
fi

# A tool that is on PATH but cannot start (a broken Python dependency, for
# example MOB-suite importing a name newer pandas removed) is worse than a
# missing one: every run fails and, under failure-as-zero, scores 0. So each
# enabled Python-based tool is started once with --version.
smoke_test() {
    local binary="$1" out
    out="$("$binary" --version 2>&1)" && return 0
    if grep -qE "ImportError|ModuleNotFoundError|cannot import name|No module named" <<<"$out"; then
        warn "  [BROKEN] $binary is installed but cannot start: $(grep -m1 -E 'Error' <<<"$out")"
        BROKEN_TOOLS+=("$binary")
        return 1
    fi
    return 0   # some tools exit non-zero for --version; only an import failure is "broken"
}
BROKEN_TOOLS=()
log "Checking optional plasmid reconstruction tools (only those switched on in config)..."
if [[ "${RUN_MOB_RECON:-0}" -eq 1 ]]; then
    if have mob_recon; then smoke_test mob_recon && log "  [ok]   mob_recon"
    else warn "  [MISS] mob_recon (RUN_MOB_RECON=1)"; NEEDED_PROFILES["reconstruction"]=1; fi
fi
if [[ "${RUN_PLASSEMBLER:-0}" -eq 1 ]]; then
    check_tool plassembler plassembler
fi
if [[ "${RUN_HYBRACTER_LONG:-0}" -eq 1 || "${RUN_HYBRACTER_HYBRID:-0}" -eq 1 ]]; then
    check_tool hybracter hybracter
fi
# Shared by Plassembler and both Hybracter modes -- one database, checked once
# regardless of which of the three tools actually enabled it.
if [[ "${RUN_PLASSEMBLER:-0}" -eq 1 || "${RUN_HYBRACTER_LONG:-0}" -eq 1 || "${RUN_HYBRACTER_HYBRID:-0}" -eq 1 ]]; then
    if compgen -G "$PLASSEMBLER_DB/*.msh" > /dev/null 2>&1; then
        log "  [ok]   Plassembler/Hybracter DB at $PLASSEMBLER_DB"
    else
        warn "  [MISS] Plassembler/Hybracter DB not found at $PLASSEMBLER_DB"
        NEED_PLASSEMBLER_DB=1; CORE_OK=0
    fi
fi

if [[ "${RUN_PLATON:-0}" -eq 1 ]]; then
    if have platon; then smoke_test platon && log "  [ok]   platon"
    else warn "  [MISS] platon (RUN_PLATON=1)"; NEEDED_PROFILES["reconstruction"]=1; fi
fi
# gplas2 (not bioconda's gplas 0.6.1): the run passes -P/--prediction, which only gplas2 has, so an older gplas on PATH counts as missing.
check_gplas2() {
    local why="$1"
    if have gplas && gplas --help 2>&1 | grep -q -- '--prediction'; then
        log "  [ok]   gplas ($why)$(source_tool_note gplas)"
    elif have gplas; then
        warn "  [MISS] gplas2 ($why): the gplas on PATH has no -P/--prediction option (it is the older gplas 0.6.1)"; NEEDED_PROFILES["gplas2"]=1
    else
        warn "  [MISS] gplas ($why)"; NEEDED_PROFILES["gplas2"]=1
    fi
}
if [[ "${RUN_GPLAS2_MOB:-0}" -eq 1 ]]; then check_gplas2 "gplas2_mob, RUN_GPLAS2_MOB=1"; fi
if [[ "${RUN_GPLAS2_EXTERNAL:-0}" -eq 1 ]]; then check_gplas2 "gplas2_external, RUN_GPLAS2_EXTERNAL=1"; fi
if [[ "${RUN_FLYE_MOB_RECON:-0}" -eq 1 ]]; then
    check_tool flye long-read
fi
if [[ "${RUN_TRYCYCLER_MOB_RECON:-0}" -eq 1 ]]; then
    check_tool trycycler trycycler
    check_tool flye trycycler
    [[ "${TRYCYCLER_MEDAKA_POLISH:-0}" -eq 1 ]] && check_tool medaka_consensus trycycler
fi
if [[ "${RUN_GENOMAD:-0}" -eq 1 ]]; then
    check_tool genomad genomad
    if [[ -d "$GENOMAD_DB/genomad_db" ]] && [[ -n "$(ls -A "$GENOMAD_DB/genomad_db" 2>/dev/null)" ]]; then
        log "  [ok]   geNomad DB at $GENOMAD_DB/genomad_db"
    else
        warn "  [MISS] geNomad DB not found at $GENOMAD_DB/genomad_db"
        NEED_GENOMAD_DB=1; CORE_OK=0
    fi
fi
if [[ "${RUN_PLASME:-0}" -eq 1 ]]; then
    check_tool PLASMe.py plasme
    if [[ -d "$PLASME_DB" ]] && [[ -n "$(ls -A "$PLASME_DB" 2>/dev/null)" ]]; then
        log "  [ok]   PLASMe DB at $PLASME_DB"
    else
        warn "  [MISS] PLASMe DB not found at $PLASME_DB"
        NEED_PLASME_DB=1; CORE_OK=0
    fi
fi
if [[ "${RUN_RFPLASMID:-0}" -eq 1 ]]; then
    check_tool rfplasmid rfplasmid
    # CheckM's reference data (288 MB, a transitive dependency of RFPlasmid) is
    # downloaded by `install-tools rfplasmid --yes` (python/bundled_database.py);
    # stage 4 asks the same module whether it is there before RFPlasmid starts,
    # so a missing copy is reported there as an infrastructure failure.
fi
if [[ "${RUN_PLASMIDHUNTER:-0}" -eq 1 ]]; then
    check_tool plasmidhunter plasmidhunter
    # No separate database to verify -- PlasmidHunter's Naive Bayes model
    # ships inside its own PyPI package.
fi
if [[ "${RUN_PLASMIDEC:-0}" -eq 1 ]]; then
    # PlasmidEC installs its own conda environments and databases on first use, so only the launcher is checked here.
    plasmidec_bin="${PLASMIDEC_CMD%% *}"
    check_tool "$plasmidec_bin" plasmidec
fi
if [[ "${RUN_PLSMD:-0}" -eq 1 || ",${SETUP_ADDONS:-}," == *,plsmd,* ]]; then
    # plsMD installs natively (no Docker): `plasbench install-tools plsmd` builds its own environment, pins the scripts and fetches the two small databases.
    plsmd_bin="${PLSMD_CMD%% *}"
    if have "$plsmd_bin"; then log "  [ok]   $plsmd_bin (plsmd)"; else
        warn "  [MISS] $plsmd_bin (plsmd)"; NEEDED_PROFILES["plsmd"]=1
        [[ "${RUN_PLSMD:-0}" -eq 1 ]] && CORE_OK=0
    fi
    if [[ "${RUN_PLSMD:-0}" -eq 1 ]] && ! compgen -G "${PLSMD_DB:-/nonexistent}.*" >/dev/null 2>&1; then
        warn "  [MISS] plsMD needs a PLSDB BLAST index (PLSMD_DB='${PLSMD_DB:-}')"
        UNFIXABLE+=("plsMD database: bash env/download_plsdb.sh --yes fetches PLSDB; build the BLAST index with makeblastdb and set PLSMD_DB to its prefix")
        CORE_OK=0
    fi
fi
if [[ "${RUN_PLASBIN_FLOW:-0}" -eq 1 ]]; then
    check_tool plasbin_flow.py plasbin_flow 0
    source_tool_inputs plasbin_flow
fi
if [[ "${RUN_PLASMER:-0}" -eq 1 ]]; then
    check_tool Plasmer plasmer
    # Unlike Platon/MOB-suite/geNomad/PLASMe/PlaScope, Plasmer's database has
    # no scripted downloader here -- it is hosted on Zenodo/Google Drive with
    # no single stable direct-download URL this project can automate, so a
    # missing database is an UNFIXABLE manual step (same treatment as
    # PLASGRAPH2_MODEL_DIR below), not one install-tools/00_setup.sh can fetch.
    if [[ -d "${PLASMER_DB:-}" ]] && [[ -n "$(ls -A "$PLASMER_DB" 2>/dev/null)" ]]; then
        log "  [ok]   Plasmer DB at $PLASMER_DB"
    else
        warn "  [MISS] Plasmer DB not found at ${PLASMER_DB:-not set}"
        UNFIXABLE+=("Plasmer database: download it from Zenodo/Google Drive per Plasmer's own README, then point PLASMER_DB at it; see INSTALL.md")
        CORE_OK=0
    fi
    # Plasmer's own README documents a real 32GB kmer-db RAM floor -- a soft
    # warning here, like warn_resource_oversubscription elsewhere, never a
    # hard block, since the user may still choose to try it.
    if [[ "$PLASBENCH_AVAILABLE_GB" -lt "${PLASMER_MEMORY_GB:-32}" ]]; then
        warn "  [WARN] Plasmer documents a ~${PLASMER_MEMORY_GB:-32}GB RAM minimum (kmer-db database loading), but only ~${PLASBENCH_AVAILABLE_GB}GB is currently available -- it may fail or be forced to swap."
    fi
fi
if [[ "${RUN_PLASCOPE:-0}" -eq 1 ]]; then
    check_tool plaScope.sh plascope
    plascope_ecoli_ok=0; plascope_kleb_ok=0
    [[ -n "${PLASCOPE_ECOLI_DB:-}" && -s "${PLASCOPE_ECOLI_DB}.1.cf" ]] && plascope_ecoli_ok=1
    [[ -n "${PLASCOPE_KLEBSIELLA_DB:-}" && -s "${PLASCOPE_KLEBSIELLA_DB}.1.cf" ]] && plascope_kleb_ok=1
    if [[ "$plascope_ecoli_ok" -eq 1 || "$plascope_kleb_ok" -eq 1 ]]; then
        log "  [ok]   PlaScope DB(s) present (E. coli: $plascope_ecoli_ok, Klebsiella: $plascope_kleb_ok)"
    else
        warn "  [MISS] no PlaScope database found (neither E. coli nor Klebsiella) -- every sample will be skipped with 'no PlaScope database for organism <X>' until at least one is installed"
        NEED_PLASCOPE_DB=1; CORE_OK=0
    fi
fi
if [[ "${RUN_PLASGRAPH2:-0}" -eq 1 ]]; then
    check_tool plASgraph2_classify.py plasgraph2
    # No database to download -- the pretrained model ships inside the git
    # checkout itself, so this is a manual PLASGRAPH2_MODEL_DIR path check,
    # not a NEED_*_DB/downloader pair like the other tools above.
    if [[ -z "${PLASGRAPH2_MODEL_DIR:-}" ]]; then
        warn "  [MISS] PLASGRAPH2_MODEL_DIR is not set"
        UNFIXABLE+=("PLASGRAPH2_MODEL_DIR: point it at plASgraph2's model/ESKAPEE_model/ (or your own trained model); 'plasbench install-tools plasgraph2 --yes' installs the checkout that contains it")
        CORE_OK=0
    elif [[ ! -d "$PLASGRAPH2_MODEL_DIR" ]]; then
        warn "  [MISS] PLASGRAPH2_MODEL_DIR does not exist: $PLASGRAPH2_MODEL_DIR"
        UNFIXABLE+=("PLASGRAPH2_MODEL_DIR does not exist: $PLASGRAPH2_MODEL_DIR")
        CORE_OK=0
    else
        log "  [ok]   plASgraph2 model dir at $PLASGRAPH2_MODEL_DIR"
    fi
fi
# mash is used by default stages, not only the opt-in difficulty features: clonal grouping
# (stage 6), the truth-evidence plasmid sketch and the reference-set build. Without it clonal
# groups silently fall back to BioProject/study only, which can change the headline's
# independence clusters, so a missing mash is worth saying out loud. Advisory (required=0).
check_tool mash utilities 0
# The default reference-annotation stage (RUN_REFERENCE_ANNOTATION) calls these. Each absent
# caller leaves its feature class not_evaluated, never "absent", so they are advisory too.
if [[ "${RUN_REFERENCE_ANNOTATION:-0}" -eq 1 ]]; then
    check_tool barrnap utilities 0
    check_tool abricate reference-annotation 0
    check_tool amrfinder reference-annotation 0
    check_tool isescan.py reference-annotation 0
    check_tool mob_typer reference-annotation 0
    # Present is not ready: ask each caller what it needs (python/tool_readiness.py), so a missing AMRFinder database or an ISEScan that fails after its long search is
    # reported here, in a second, not after an 11-minute run. Advisory (the callers are optional), but the fix is offered like any other (install-tools reference-annotation).
    for ready_tool in amrfinder abricate isescan; do
        have "$ready_tool" || { [[ "$ready_tool" == "isescan" ]] && have isescan.py || continue; }
        ready_args=(); [[ "$ready_tool" == "abricate" ]] && ready_args=(--db "${ANNOTATION_AMR_DB:-ncbi}" --db "${ANNOTATION_REPLICON_DB:-plasmidfinder}")
        ready_out="$(python3 -I "$HERE/../python/tool_readiness.py" "$ready_tool" ${ready_args[@]+"${ready_args[@]}"} 2>/dev/null </dev/null)" && ready_rc=0 || ready_rc=$?
        if [[ "$ready_rc" -eq 1 ]]; then
            IFS=$'\t' read -r _ ready_what ready_fix <<< "$ready_out"
            warn "  [MISS] $ready_tool is installed but not ready: $ready_what. Fix: $ready_fix"
            NEEDED_PROFILES["reference-annotation"]=1
        elif [[ "$ready_rc" -eq 0 ]]; then
            log "  [ok]   $ready_tool is ready ($(cut -f2 <<< "$ready_out"))"
        fi
    done
fi
if [[ "${RUN_DIFFICULTY_FEATURES:-0}" -eq 1 ]]; then
    # Each of the three difficulty fields is independently optional by
    # design (a missing tool leaves that one field empty, never a guessed
    # value, per python/compute_difficulty_features.py) -- these checks are
    # therefore advisory only (required=0: warn, never CORE_OK=0), so
    # enabling this never blocks a run over a supplementary diagnostic.
    # minimap2 is checked with the core tools above. samtools is checked here because
    # only this feature uses it; mash is checked for every run (just above).
    check_tool samtools utilities 0
    check_tool deadends "" 0
fi
if [[ "${RUN_QUAST_DIAGNOSTICS:-0}" -eq 1 ]]; then
    check_tool quast.py quast 0
fi
# MultiQC is an optional companion to the report's own QC panel (MULTIQC_REPORT; python/run_multiqc.py). In the default `auto` mode a missing one is only noted: it must not
# turn every setup into an "install now?" prompt that ends in a failure. With MULTIQC_REPORT=on the user asked for it, so a missing one is offered like any optional tool.
if [[ "${MULTIQC_REPORT:-auto}" == "on" ]]; then
    check_tool multiqc multiqc 0
elif [[ "${MULTIQC_REPORT:-auto}" != "off" ]]; then
    if have multiqc; then log "  [ok]   multiqc (optional)"; else log "  [--]   multiqc not installed (optional; the report's own QC panel does not need it: plasbench install-tools multiqc)"; fi
fi
if [[ "${RUN_PROTEIN_ANNOTATION:-0}" -eq 1 ]]; then
    if [[ "$PROTEIN_ANNOTATION_ENGINE" == "bakta" ]]; then
        check_tool bakta annotation
    elif [[ "$PROTEIN_ANNOTATION_ENGINE" == "prokka" ]]; then
        check_tool prokka annotation-prokka
    fi
fi

if [[ "${RUN_PLATON:-0}" -eq 1 ]]; then
    if [[ -d "$PLATON_DB" ]] && [[ -n "$(ls -A "$PLATON_DB" 2>/dev/null)" ]]; then
        log "  [ok]   Platon DB at $PLATON_DB"
    else
        warn "  [MISS] Platon DB not found at $PLATON_DB"
        NEED_PLATON_DB=1; CORE_OK=0
    fi
fi
if [[ "${RUN_MOB_RECON:-0}" -eq 1 || "${RUN_GPLAS2_MOB:-0}" -eq 1 || "${RUN_TRYCYCLER_MOB_RECON:-0}" -eq 1 ]] && have mob_init; then
    # mob_init is NOT idempotent: it re-downloads ~450MB unconditionally, with
    # no resume. So check for the database here rather than letting mob_init
    # "check" by downloading it again. The path is inside the installed
    # mob_suite package -- not fixed across machines, but derivable.
    # Keep it in the machine store ($PLASBENCH_DB_DIR/mob_suite), and link a
    # fresh environment to a stored copy instead of downloading it again.
    mobsuite_db_preserve
    MOBSUITE_DB_DIR="$(mobsuite_db_dir)"
    MOBSUITE_DB_OK=1
    MOBSUITE_DB_WHY=""
    for f in status.txt ncbi_plasmid_full_seqs.fas ncbi_plasmid_full_seqs.fas.msh repetitive.dna.fas; do
        if [[ -z "$MOBSUITE_DB_DIR" || ! -s "$MOBSUITE_DB_DIR/$f" ]]; then MOBSUITE_DB_OK=0; MOBSUITE_DB_WHY="${MOBSUITE_DB_WHY:+$MOBSUITE_DB_WHY, }$f"; fi
    done
    if [[ "$MOBSUITE_DB_OK" -eq 1 ]]; then
        log "  [ok]   MOB-suite DB at $MOBSUITE_DB_DIR (all four files present)"
    else
        warn "  [MISS] MOB-suite DB not usable${MOBSUITE_DB_DIR:+ at $MOBSUITE_DB_DIR}: ${MOBSUITE_DB_DIR:+missing or empty: $MOBSUITE_DB_WHY}${MOBSUITE_DB_DIR:-no database folder was found}"
        NEED_MOBSUITE_DB=1; CORE_OK=0
    fi
fi
for broken in "${BROKEN_TOOLS[@]:-}"; do
    [[ -z "$broken" ]] && continue
    UNFIXABLE+=("$broken is installed but cannot start (a dependency conflict in this environment); install it in its own environment and put that first on PATH, see INSTALL.md")
    CORE_OK=0
done
if [[ "${RUN_PROTEIN_ANNOTATION:-0}" -eq 1 && "$PROTEIN_ANNOTATION_ENGINE" == "bakta" ]]; then
    if [[ -n "${PROTEIN_ANNOTATION_DATABASE:-}" && -s "$PROTEIN_ANNOTATION_DATABASE/version.json" ]]; then
        log "  [ok]   Bakta DB at $PROTEIN_ANNOTATION_DATABASE"
    elif [[ -n "${PROTEIN_ANNOTATION_DATABASE:-}" ]]; then
        warn "  [MISS] Bakta DB not found at $PROTEIN_ANNOTATION_DATABASE"
        NEED_BAKTA_DB=1
    else
        warn "  [MISS] PROTEIN_ANNOTATION_DATABASE is not set"
        NEED_BAKTA_DB=1
    fi
fi

# Add-on tools that setup installs when asked (SETUP_ADDONS, or `plasbench check --with-addons NAME[,NAME]`): the tools under tools.d/available, plus plsmd (above).
# This only installs them: it does not switch one on for a run (use `plasbench run --tool NAME`, or RUN_PLSMD=1).
SETUP_ADDON_TOOLS=""
if [[ -n "${SETUP_ADDONS:-}" ]]; then
    log "Checking add-on tools (SETUP_ADDONS=$SETUP_ADDONS)..."
    IFS=',' read -r -a addon_list <<< "$SETUP_ADDONS"
    for addon in "${addon_list[@]}"; do
        addon="${addon// /}"; [[ -n "$addon" && "$addon" != "plsmd" ]] || continue
        if [[ ! -f "$HERE/../tools.d/available/$addon/plasbench-tool.ini" ]]; then
            warn "  [MISS] $addon: not a shipped add-on (the names are the folders of tools.d/available, and plsmd)"
            UNFIXABLE+=("SETUP_ADDONS names '$addon', which is not an add-on that ships with PlasBench: see plasbench tools list")
            CORE_OK=0; continue
        fi
        if ! python3 "$HERE/../python/user_tools.py" names --enabled "$addon" >/dev/null 2>&1; then
            if ! python3 "$HERE/../python/user_tools.py" add "$HERE/../tools.d/available/$addon" >/dev/null 2>&1; then
                warn "  [MISS] $addon: its manifest did not validate (plasbench tools validate $addon lists the problems)"
                CORE_OK=0; continue
            fi
        fi
        SETUP_ADDON_TOOLS="${SETUP_ADDON_TOOLS:+$SETUP_ADDON_TOOLS,}$addon"
    done
fi
CHECK_USER_TOOLS="${USER_TOOLS:-}${SETUP_ADDON_TOOLS:+${USER_TOOLS:+,}$SETUP_ADDON_TOOLS}"

# User-added tools (USER_TOOLS; python/user_tools.py): the manifest must be valid, and its verify_command must pass in
# the tool's own environment (or on PATH for [install] method = none). A failing one is fixed the same way as a
# built-in: `plasbench install-tools <name>` reads its [install] section.
if [[ -n "${CHECK_USER_TOOLS:-}" ]]; then
    log "Checking user tools (USER_TOOLS=${USER_TOOLS:-}${SETUP_ADDON_TOOLS:+ and add-ons $SETUP_ADDON_TOOLS})..."
    if ! user_names="$(python3 "$HERE/../python/user_tools.py" names --enabled "$CHECK_USER_TOOLS" 2>&1)"; then
        warn "  [MISS] $user_names"
        UNFIXABLE+=("USER_TOOLS=$CHECK_USER_TOOLS: fix the manifest(s); plasbench tools validate lists every problem")
        CORE_OK=0
    else
        while IFS= read -r user_tool; do
            user_tool="${user_tool%$'\r'}"; [[ -n "$user_tool" ]] || continue
            user_env="" user_verify=""
            while IFS=$'\t' read -r key value; do
                value="${value%$'\r'}"
                [[ "$key" == "ENV" ]] && user_env="$value"
                [[ "$key" == "VERIFY" ]] && user_verify="$value"
            done < <(python3 "$HERE/../python/user_tools.py" install-plan "$user_tool")
            if user_source_note="$(python3 "$HERE/../python/user_tools.py" source-status "$user_tool" 2>&1)"; [[ $? -eq 3 ]]; then
                warn "  [MISS] $user_tool (user tool): ${user_source_note}"
                NEEDED_PROFILES["$user_tool"]=1
            elif [[ -z "$user_verify" ]]; then
                log "  [ok]   $user_tool (user tool; no verify_command declared)"
            elif conda run -n "$user_env" bash -c "$user_verify" >/dev/null 2>&1 || bash -c "$user_verify" >/dev/null 2>&1; then
                log "  [ok]   $user_tool (user tool)"
            else
                warn "  [MISS] $user_tool (user tool): '$user_verify' failed"
                NEEDED_PROFILES["$user_tool"]=1
            fi
        done <<< "$user_names"
    fi
fi

NOTHING_MISSING=0
[[ "$CORE_OK" -eq 1 && ${#NEEDED_PROFILES[@]} -eq 0 && "$NEED_PLATON_DB" -eq 0 \
    && "$NEED_MOBSUITE_DB" -eq 0 && "$NEED_BAKTA_DB" -eq 0 && "$NEED_PLASSEMBLER_DB" -eq 0 \
    && "$NEED_GENOMAD_DB" -eq 0 && "$NEED_PLASME_DB" -eq 0 && "$NEED_PLASCOPE_DB" -eq 0 ]] && NOTHING_MISSING=1

echo
if [[ "$NOTHING_MISSING" -eq 1 ]]; then
    log "Core dependency check PASSED."
    exit 0
fi

warn "Some dependencies are missing."
FIXABLE=0
[[ "$NEED_CONDA" -eq 1 || ${#NEEDED_PROFILES[@]} -gt 0 || "$NEED_PLATON_DB" -eq 1 || "$NEED_MOBSUITE_DB" -eq 1 \
    || "$NEED_BAKTA_DB" -eq 1 || "$NEED_PLASSEMBLER_DB" -eq 1 || "$NEED_GENOMAD_DB" -eq 1 \
    || "$NEED_PLASME_DB" -eq 1 || "$NEED_PLASCOPE_DB" -eq 1 ]] && FIXABLE=1

if [[ "$FIXABLE" -eq 0 ]]; then
    for note in "${UNFIXABLE[@]:-}"; do [[ -n "$note" ]] && warn "  $note"; done
    warn "Install the missing item(s) above (see INSTALL.md) before running the full pipeline."
    exit 1
fi

echo "The following can be installed automatically:"
[[ "$NEED_CONDA" -eq 1 ]] && echo "  - a conda-family package manager (Miniforge)"
SOURCE_PROFILES=()
for profile in "${!NEEDED_PROFILES[@]}"; do
    echo "  - install-tools profile: $profile"
    if [[ "$(python3 "$HERE/../python/source_install.py" kind "$profile" 2>/dev/null || true)" == "source" ]]; then
        SOURCE_PROFILES+=("$profile")
        # A source-built tool shows what will be cloned (repository, pinned revision, size, licence) before you agree.
        python3 "$HERE/../python/source_install.py" plan "$profile" | sed 's/^/      /'
    fi
done
[[ "$NEED_PLATON_DB" -eq 1 ]] && echo "  - the Platon database (~1.7 GB from Zenodo; resumes if interrupted)"
[[ "$NEED_MOBSUITE_DB" -eq 1 ]] && echo "  - the MOB-suite database"
[[ "$NEED_BAKTA_DB" -eq 1 ]] && echo "  - the Bakta database"
[[ "$NEED_PLASSEMBLER_DB" -eq 1 ]] && echo "  - the Plassembler database (also used by both Hybracter modes)"
[[ "$NEED_GENOMAD_DB" -eq 1 ]] && echo "  - the geNomad database"
[[ "$NEED_PLASME_DB" -eq 1 ]] && echo "  - the PLASMe database (~12.4 GB)"
[[ "$NEED_PLASCOPE_DB" -eq 1 ]] && echo "  - a PlaScope database (E. coli and/or Klebsiella; needs a URL you provide, see prompt below)"
for note in "${UNFIXABLE[@]:-}"; do [[ -n "$note" ]] && echo "  (not automatic) $note"; done
echo

# The exact commands, for a run that cannot ask (no terminal) and for the notices below.
INSTALL_COMMANDS=()
for profile in "${!NEEDED_PROFILES[@]}"; do INSTALL_COMMANDS+=("plasbench install-tools $profile --yes"); done
[[ "$NEED_PLATON_DB$NEED_MOBSUITE_DB$NEED_BAKTA_DB$NEED_PLASSEMBLER_DB$NEED_GENOMAD_DB$NEED_PLASME_DB$NEED_PLASCOPE_DB" == *1* ]] && INSTALL_COMMANDS+=("plasbench check --yes")
MISSING_NAMES="${!NEEDED_PROFILES[*]}"

# Installing needs the internet; checking does not. Say so (naming what is unreachable) before asking, only when something must be fetched.
NET_NEEDS=()
[[ "$NEED_CONDA" -eq 1 ]] && NET_NEEDS+=(github)
if [[ ${#NEEDED_PROFILES[@]} -gt 0 ]]; then
    NET_NEEDS+=(conda pypi github)
    for profile in "${SOURCE_PROFILES[@]:-}"; do
        [[ -n "$profile" ]] || continue
        # shellcheck disable=SC2207
        NET_NEEDS+=($(python3 "$HERE/../python/source_install.py" services "$profile" 2>/dev/null || true))
    done
fi
[[ "$NEED_PLATON_DB" -eq 1 || "$NEED_MOBSUITE_DB" -eq 1 || "$NEED_BAKTA_DB" -eq 1 || "$NEED_PLASSEMBLER_DB" -eq 1 || "$NEED_GENOMAD_DB" -eq 1 || "$NEED_PLASME_DB" -eq 1 ]] && NET_NEEDS+=(zenodo)

# Consent. --yes, or INSTALL_MISSING_TOOLS=1 (plasbench run --install-missing-tools; the window sets it after its own confirmation dialog), installs without asking.
# At a terminal the user is asked. A run with no terminal and no consent stops HERE, before any isolate work, naming every missing tool and the exact command.
PROCEED=0
if [[ "$ASSUME_YES" -eq 1 || "${INSTALL_MISSING_TOOLS:-0}" == "1" ]]; then
    PROCEED=1
elif [[ -t 0 ]]; then
    REPLY=""
    printf '%s' "Install the missing item(s) above now? [y/N] " >&2; read -r REPLY || true
    case "$REPLY" in y|Y|yes|YES|Yes) PROCEED=1 ;; esac
else
    warn "Skipped: this run is not interactive and installing missing tools was not requested, so nothing was installed."
    warn "Missing: ${MISSING_NAMES:-databases only}. Enabled tools need them, so the run stops here, before any sample work."
    for command_line in "${INSTALL_COMMANDS[@]}"; do warn "  install them with:  $command_line"; done
    warn "  or run again with INSTALL_MISSING_TOOLS=1 (plasbench run --install-missing-tools) to install them first, or switch the tool off in Settings."
    exit 1
fi

if [[ "$PROCEED" -ne 1 ]]; then
    log "Skipped. Install the missing item(s) with: ${INSTALL_COMMANDS[*]:-plasbench check --yes}"
    exit 1
fi
if [[ ${#NET_NEEDS[@]} -gt 0 ]]; then
    require_internet --action "Installing the missing tools and databases" --hint "The check above worked offline. Connect and run 'plasbench check --yes' again, or install them on a computer with internet (see INSTALL.md)." "${NET_NEEDS[@]}"
fi

YES_FLAG=(); [[ "$ASSUME_YES" -eq 1 ]] && YES_FLAG=(--yes)
DB_YES_FLAG=("${YES_FLAG[@]}")
[[ "${INSTALL_MISSING_TOOLS:-0}" == "1" ]] && DB_YES_FLAG=(--yes)

if [[ "$NEED_CONDA" -eq 1 ]]; then
    bash "$HERE/../env/bootstrap_conda.sh" "${YES_FLAG[@]}" || die "conda bootstrap failed; cannot continue without it"
fi
# A read-only environment (the image's, when run as a plain user in a container) fails every profile the same way: install_tools.sh records it in this file and the
# remaining profiles are not attempted against the same prefix. Other failures (network, a solver conflict) do not stop the loop.
PLASBENCH_INSTALL_STOP_FILE="$(mktemp "${TMPDIR:-/tmp}/plasbench-stop.XXXXXX" 2>/dev/null || true)"
[[ -n "$PLASBENCH_INSTALL_STOP_FILE" ]] && { : > "$PLASBENCH_INSTALL_STOP_FILE"; export PLASBENCH_INSTALL_STOP_FILE; }
# What each requested install did in this invocation (carried across the "check again" re-run): one line per profile, "OK|FAILED|MANUAL name: reason". A profile is attempted at most
# once per invocation: a re-check that finds the same gap does not run the same failing install again.
SETUP_SUMMARY="${PLASBENCH_SETUP_SUMMARY:-}"
setup_attempted() { grep -qE "^(OK|FAILED|MANUAL) $1:" <<< "$SETUP_SUMMARY"; }
setup_note() { SETUP_SUMMARY+="${SETUP_SUMMARY:+$'\n'}$1 $2: $3"; export PLASBENCH_SETUP_SUMMARY="$SETUP_SUMMARY"; }
for profile in "${!NEEDED_PROFILES[@]}"; do
    if setup_attempted "$profile"; then
        log "not retrying $profile: it was already attempted above ($(grep -E "^(OK|FAILED|MANUAL) $profile:" <<< "$SETUP_SUMMARY" | head -1 | sed 's/^[A-Z]* [^:]*: //'))"
        continue
    fi
    if [[ -n "${PLASBENCH_INSTALL_STOP_FILE:-}" && -s "$PLASBENCH_INSTALL_STOP_FILE" ]]; then
        warn "install-tools $profile was not attempted: an earlier install could not write to its environment (the message above says where and what to do)"
        setup_note FAILED "$profile" "not attempted: an earlier install could not write to its environment"
        continue
    fi
    log "Installing 'install-tools $profile' ..."
    profile_status=0
    # The consent was given above (the plan of a source-built tool was shown), so the installer is told --yes.
    bash "$HERE/../env/install_tools.sh" --yes "$profile" || profile_status=$?
    if [[ "$profile_status" -eq 0 ]]; then python3 "$HERE/../python/tool_databases.py" after-install "$profile" --user-only || profile_status=$?; fi
    if [[ "$profile_status" -eq 20 ]]; then
        log "install-tools $profile needs a manual step (nothing failed, this is a verified limit); the steps are above"
        setup_note MANUAL "$profile" "a manual step is needed"
    elif [[ "$profile_status" -ne 0 ]]; then
        warn "install-tools $profile failed; see output above"
        if [[ -n "${PLASBENCH_INSTALL_STOP_FILE:-}" && -s "$PLASBENCH_INSTALL_STOP_FILE" ]]; then
            setup_note FAILED "$profile" "the environment is read-only for your user ($(awk '{print $2; exit}' "$PLASBENCH_INSTALL_STOP_FILE"))"
        else
            setup_note FAILED "$profile" "$(explain_exit "$profile_status") (exit $profile_status)"
        fi
    else
        setup_note OK "$profile" "installed"
    fi
done
if [[ "$NEED_PLATON_DB" -eq 1 ]]; then
    bash "$HERE/../env/download_platon_db.sh" || warn "Platon database step did not complete; see output above"
fi
if [[ "$NEED_MOBSUITE_DB" -eq 1 ]]; then
    bash "$HERE/../env/download_mobsuite_db.sh" "${DB_YES_FLAG[@]}" || warn "MOB-suite database step did not complete; see output above"
fi
if [[ "$NEED_BAKTA_DB" -eq 1 ]]; then
    bash "$HERE/../env/download_bakta_db.sh" "${DB_YES_FLAG[@]}" || warn "Bakta database step did not complete; see output above"
fi
if [[ "$NEED_PLASSEMBLER_DB" -eq 1 ]]; then
    bash "$HERE/../env/download_plassembler_db.sh" "${DB_YES_FLAG[@]}" || warn "Plassembler database step did not complete; see output above"
fi
if [[ "$NEED_GENOMAD_DB" -eq 1 ]]; then
    bash "$HERE/../env/download_genomad_db.sh" "${DB_YES_FLAG[@]}" || warn "geNomad database step did not complete; see output above"
fi
if [[ "$NEED_PLASME_DB" -eq 1 ]]; then
    bash "$HERE/../env/download_plasme_db.sh" "${DB_YES_FLAG[@]}" || warn "PLASMe database step did not complete; see output above"
fi
if [[ "$NEED_PLASCOPE_DB" -eq 1 ]]; then
    bash "$HERE/../env/download_plascope_db.sh" || warn "PlaScope database step did not complete; see output above"
fi

# A tool installed just now lives in a conda environment this process did not start in. Put that environment first on PATH and check again, so a run that
# installed what it needed carries on instead of stopping and asking you to open a new shell. A second pass that finds the same gaps stops (no progress).
refresh_tool_path() {
    local env_name="${PLASBENCH_ENV:-plasbench}" base cand
    local cands=()
    [[ -n "${CONDA_PREFIX:-}" ]] && cands+=("$CONDA_PREFIX")
    base="$(conda info --base 2>/dev/null || true)"
    [[ -n "$base" ]] && cands+=("$base/envs/$env_name")
    cands+=("${MAMBA_ROOT_PREFIX:-$HOME/micromamba}/envs/$env_name" "$HOME/miniforge3/envs/$env_name" "$HOME/mambaforge/envs/$env_name" "$HOME/miniconda3/envs/$env_name" "$HOME/anaconda3/envs/$env_name")
    for cand in "${cands[@]}"; do
        if [[ -d "$cand/bin" ]]; then
            case ":$PATH:" in *":$cand/bin:"*) ;; *) PATH="$cand/bin:$PATH" ;; esac
        fi
    done
    # Docker mode: the extras environment comes AFTER the image's tools (see docs: where extras live).
    if [[ -n "${PLASBENCH_EXTRA_PREFIX:-}" && -d "$PLASBENCH_EXTRA_PREFIX/bin" ]]; then
        case ":$PATH:" in *":$PLASBENCH_EXTRA_PREFIX/bin:"*) ;; *) PATH="$PATH:$PLASBENCH_EXTRA_PREFIX/bin" ;; esac
    fi
    export PATH
    hash -r
}
SETUP_ROUND="${PLASBENCH_SETUP_ROUND:-1}"
SETUP_SIGNATURE="${MISSING_NAMES}|${NEED_PLATON_DB}${NEED_MOBSUITE_DB}${NEED_BAKTA_DB}${NEED_PLASSEMBLER_DB}${NEED_GENOMAD_DB}${NEED_PLASME_DB}${NEED_PLASCOPE_DB}"
if [[ "$SETUP_ROUND" -lt 3 && "${PLASBENCH_SETUP_PREVIOUS:-}" != "$SETUP_SIGNATURE" ]]; then
    refresh_tool_path
    log "Checking again now that the installation has run ..."
    PLASBENCH_SETUP_ROUND=$(( SETUP_ROUND + 1 )) PLASBENCH_SETUP_PREVIOUS="$SETUP_SIGNATURE" exec bash "$HERE/00_setup.sh" "${YES_FLAG[@]}"
fi

print_setup_summary() {
    [[ -n "$SETUP_SUMMARY" ]] || return 0
    echo "Summary of the installs requested by this check:"
    sed 's/^/  /' <<< "$SETUP_SUMMARY"
}
echo
print_setup_summary
warn "Still missing after the installation: ${MISSING_NAMES:-a database}. The messages above say why (an install that failed, or a step only you can do)."
log "Re-run 'plasbench check' once that is fixed."
exit 1
