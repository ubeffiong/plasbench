#!/usr/bin/env bash
# Native install of plsMD, with no Docker. It runs after env/install_tools.sh has created plsMD's own conda environment
# (the `plsmd` profile), and adds what upstream's Dockerfile adds on top of the conda packages:
#
#   1. the plsMD scripts, from a git checkout at one pinned commit (verified with git rev-parse);
#   2. the two small databases the repository carries (rep.mob.typer, IS), fetched from the SAME pinned commit, with their sha256 recorded;
#   3. the replicon database registered with abricate (abricate --setupdb) and the AMRFinderPlus data (amrfinder_update);
#   4. a `plsMD` command in the main environment that dispatches like upstream's container entry point.
#
# Why this exists: upstream ships only a Dockerfile, which downloads "Miniconda3-latest" and unpinned packages, so two builds differ.
# This install pins the plsMD revision and records the package list it resolved (share/plsMD/plasbench-install.json); the PLSDB BLAST
# index is a separate download (bash env/download_plsdb.sh), set as PLSMD_DB. The upstream repository has no licence file: PlasBench
# fetches the code to your computer at your request and does not redistribute it.
#
# Usage: bash env/install_plsmd.sh ISO_PREFIX MAIN_PREFIX
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/../config/config.sh"
source "$HERE/../scripts/lib.sh"

ISO="${1:?usage: install_plsmd.sh ISO_PREFIX MAIN_PREFIX}"
MAIN="${2:?usage: install_plsmd.sh ISO_PREFIX MAIN_PREFIX}"
REPO="${PLSMD_REPO:-https://github.com/Genomics-and-Metagenomics-Unit-57357/plsMD.git}"
RAW="${PLSMD_RAW:-https://raw.githubusercontent.com/Genomics-and-Metagenomics-Unit-57357/plsMD}"
PIN="${PLSMD_PIN:-9cbff566cdad115b8dd5801ea53ff75092aaeaf7}"      # the head of upstream's main on 2026-11-19 (config/source_tools.json used the same revision)
SRC="$ISO/share/plsMD"
DATA="$ISO/share/plsMD-data"

export PATH="$ISO/bin:$PATH"   # abricate and amrfinder are perl and need their own environment first, not the system perl
say() { echo "[plasbench] plsMD: $*"; }
die() { echo "ERROR: plsMD: $*" >&2; exit 1; }
[[ -x "$ISO/bin/abricate" && -x "$ISO/bin/python" ]] || die "its environment is missing or incomplete ($ISO); run: plasbench install-tools plsmd --yes"
[[ "$PIN" =~ ^[0-9a-f]{40}$ ]] || die "PLSMD_PIN must be a full 40-character revision"

# 1. The scripts, at the pinned revision.
if [[ -d "$SRC/.git" && "$(git -C "$SRC" rev-parse HEAD 2>/dev/null)" == "$PIN" ]]; then
    say "scripts already at $PIN"
else
    say "fetching the scripts at $PIN"
    require_internet --action "Fetching plsMD" --hint "Tools that are already installed keep working offline. Install on a computer with internet." github
    rm -rf "$SRC"; mkdir -p "$(dirname "$SRC")"
    git clone --quiet "$REPO" "$SRC"
    git -C "$SRC" -c advice.detachedHead=false checkout --quiet "$PIN"
    [[ "$(git -C "$SRC" rev-parse HEAD)" == "$PIN" ]] || die "the checkout is not at $PIN"
fi
[[ -f "$SRC/Code/plsMD_preprocessing.sh" && -f "$SRC/Code/plsMD_processing.py" ]] || die "the checkout lacks Code/plsMD_*.* (unexpected layout)"
chmod +x "$SRC"/Code/*.sh "$SRC"/Code/*.py 2>/dev/null || true
# Make the BLAST search mode of the preprocessing step a setting. Upstream runs `blastn -task blastn` (the slowest mode); PlasBench now
# defaults the setting to megablast (config.sh), while the patched script itself still falls back to upstream's blastn when run on its own (about 40 times faster on the same slice of the first real isolate, 8 s against 335 s, with one record
# of four 611 bp shorter on the whole isolate; see docs/tool-inventory/evidence/2027-01-02_plsmd_blast_task_benchmark.tsv).
sed -i 's/-task blastn \\$/-task "${PLSMD_BLAST_TASK:-blastn}" \\/' "$SRC/Code/plsMD_preprocessing.sh"
grep -q 'PLSMD_BLAST_TASK:-blastn' "$SRC/Code/plsMD_preprocessing.sh" || die "could not make the BLAST task of plsMD a setting (unexpected layout of plsMD_preprocessing.sh)"

# 2. The two databases that come with the repository, from the same revision.
mkdir -p "$DATA/IS" "$ISO/db"
fetch() {   # URL DEST; prints the sha256
    require_internet --action "Fetching a plsMD database file" --hint "Tools that are already installed keep working offline. Install on a computer with internet." github
    local url="$1" dest="$2"
    curl -fsSL --retry 3 -o "$dest" "$url" || die "could not download $url"
    sha256sum "$dest" | awk '{print $1}'
}
tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
sha_rep="$(fetch "$RAW/$PIN/rep.mob.typer.tar.gz" "$tmp/rep.mob.typer.tar.gz")"
sha_is="$(fetch "$RAW/$PIN/IS.zip" "$tmp/IS.zip")"
tar -xzf "$tmp/rep.mob.typer.tar.gz" -C "$ISO/db" || die "rep.mob.typer.tar.gz did not unpack"
"$ISO/bin/python" - "$tmp/IS.zip" "$DATA/IS" <<'PY' || die "IS.zip did not unpack"
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    z.extractall(sys.argv[2])
PY

# 3. Register the replicon database with abricate, and fetch AMRFinderPlus data (upstream does both in its Dockerfile).
"$ISO/bin/abricate" --setupdb >/dev/null 2>&1 || die "abricate --setupdb failed"
"$ISO/bin/abricate" --list 2>/dev/null | grep -q "rep.mob.typer" || die "abricate does not list rep.mob.typer after --setupdb"
amr_dir="$ISO/share/amrfinderplus/data"
if [[ -d "$amr_dir" && -n "$(ls -A "$amr_dir" 2>/dev/null)" ]]; then
    say "AMRFinderPlus data already present"
else
    say "fetching the AMRFinderPlus data"
    mkdir -p "$amr_dir"
    "$ISO/bin/amrfinder_update" --force_update -d "$amr_dir" >/dev/null 2>&1 || die "amrfinder_update failed (needs internet)"
    [[ -e "$amr_dir/latest" ]] || ln -sf "$amr_dir" "$amr_dir/latest"
fi

# 4. The `plsMD` command: the same dispatch as upstream's container entry point, with this environment's paths.
mkdir -p "$ISO/bin" "$MAIN/bin"
mob_recon="$MAIN/bin/mob_recon"
cat > "$ISO/bin/plsMD" <<EOF
#!/usr/bin/env bash
# PlasBench native plsMD (env/install_plsmd.sh): plsMD revision $PIN, run from its own conda environment.
ISO="$ISO"
SRC="$SRC"
export PATH="\$ISO/bin:$MAIN/bin:\$PATH"
export BLAST_DB_DIR="\${BLAST_DB_DIR:-$DATA/blastdb}"
export IS_DB_DIR="\${IS_DB_DIR:-$DATA/IS}"
export MOB_RECON_BIN="\${MOB_RECON_BIN:-$mob_recon}"
case "\${1:-}" in
  --preprocessing) shift; exec "\$SRC/Code/plsMD_preprocessing.sh" "\$@";;
  --processing)    shift; exec "\$ISO/bin/python" "\$SRC/Code/plsMD_processing.py" "\$@";;
  --annotation)    shift; exec "\$SRC/Code/plsMD_annotation.sh" "\$@";;
  --phylogenetics) shift; exec "\$SRC/Code/plsMD_phylogenetics.sh" "\$@";;
  --db-path) echo "IS DB:       \$IS_DB_DIR"; echo "ABRicate DB: \$ISO/db"; "\$ISO/bin/abricate" --list;;
  --version) echo "plsMD (upstream revision $PIN)";;
  --help|-h|"")
    cat <<'HELP'
plsMD: plasmid reconstruction from short-read (Unicycler) assemblies. Run natively by PlasBench (no Docker).

Usage: plsMD COMMAND [options]
  --preprocessing    BLAST against PLSDB, replicon typing   (needs --db, the PLSDB BLAST index prefix)
  --processing       reconstruction from the preprocessing output
  --annotation       AMR, virulence and plasmid annotation
  --phylogenetics    batch phylogenetics
  --db-path          show database locations
  --version          show the upstream revision
HELP
    ;;
  *) echo "Error: unknown command '\$1'. Use --help for usage." >&2; exit 1;;
esac
EOF
chmod 0755 "$ISO/bin/plsMD"
ln -sf "$ISO/bin/plsMD" "$MAIN/bin/plsMD"

[[ -x "$mob_recon" ]] || echo "[plasbench] plsMD: NOTE: mob_recon is not in $MAIN/bin; plsMD's processing step runs it. Run: plasbench install-tools mobsuite --yes" >&2

# Provenance: what was installed, so a result can say which plsMD produced it.
"$ISO/bin/python" - "$SRC/plasbench-install.json" "$PIN" "$REPO" "$sha_rep" "$sha_is" "$ISO" <<'PY'
import json, subprocess, sys, datetime
out, pin, repo, sha_rep, sha_is, iso = sys.argv[1:7]
pkgs = subprocess.run([iso + "/bin/python", "-m", "pip", "list", "--format=freeze"], capture_output=True, text=True).stdout.split()
json.dump({"tool": "plsmd", "repo": repo, "commit": pin, "rep.mob.typer.tar.gz_sha256": sha_rep, "IS.zip_sha256": sha_is,
           "installed": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "python_packages": pkgs,
           "licence": "none declared upstream (no LICENSE file)"}, open(out, "w"), indent=1)
PY

# Verify: the command starts, and every program plsMD's scripts call is on its path.
"$ISO/bin/plsMD" --version >/dev/null || die "the plsMD command does not start"
for prog in abricate amrfinder blastn makeblastdb seqtk mafft fastp unicycler; do
    PATH="$ISO/bin:$PATH" command -v "$prog" >/dev/null 2>&1 || die "$prog is missing from $ISO/bin"
done
say "installed (revision $PIN). Next: a PLSDB BLAST index (bash env/download_plsdb.sh --yes), then set PLSMD_DB to its prefix and RUN_PLSMD=1 with ASSEMBLER=unicycler."
