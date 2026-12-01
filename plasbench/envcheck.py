"""The setup checklist ("Set up this computer" in the window, `plasbench setup` on the command line): Python, bash, conda, the plasbench environment, the core and
annotation tools, databases, NCBI contact details and free disk. One function, so the window and the terminal always agree.

`fix` is one of: "" (nothing to do), a plasbench command to run (install-git, install-conda, "install-tools PROFILE", check), "settings:KEY" (a setting to fill in),
or a sentence of manual advice. Standard library only.
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from . import loadcache


def checks(project) -> list:
    """The setup checklist: one dict per check (id, label, ok, detail, fix, group, optional). Used by the window (Project.env_checks) and by `plasbench setup`."""
    from .cli import bash_command
    checks = []

    def add(id_, label, ok, detail, fix="", group="System", optional=False):
        checks.append({"id": id_, "label": label, "ok": bool(ok), "detail": detail, "fix": fix, "group": group,
                       "optional": optional})

    add("python", "Python 3.9 or newer", sys.version_info >= (3, 9), sys.version.split()[0])
    try:
        bash = bash_command()
        add("bash", "Bash (runs the pipeline stages)", bool(bash and loadcache.which_path(bash) or Path(str(bash)).exists()), str(bash),
            "" if os.name != "nt" else "install-git")
    except Exception as exc:
        add("bash", "Bash (runs the pipeline stages)", False, str(exc), "install-git" if os.name == "nt" else "")
    from . import platform_info
    solver, solver_exe = platform_info.conda_solver()
    add("conda", "Conda, mamba or micromamba (installs the tools)", solver, solver_exe or "not found",
        "" if solver else "install-conda")
    prefix = platform_info.env_prefix()
    add("plasbench_env", "The plasbench conda environment (holds the tools)", prefix, str(prefix) if prefix else "not created yet",
        "" if prefix else "install-tools core")
    from .terminal import git_path_dirs
    git = loadcache.which_path("git") or shutil.which("git", path=os.pathsep.join(git_path_dirs()))
    add("git", "Git for Windows with Git Bash (version control of your runs, terminal)" if os.name == "nt"
        else "Git (version control of your runs, upgrades)", git, git or "not found", "install-git", optional=True)
    core = [("datasets", "NCBI datasets"), ("prefetch", "SRA toolkit: prefetch"), ("fasterq-dump", "SRA toolkit: fasterq-dump"),
            ("fastp", "fastp (read trimming)"), ("minimap2", "minimap2 (scoring alignments)")]
    for exe, label in core:
        path = loadcache.which_path(exe)
        add(exe, label, path, path or "not on PATH", "" if path else "install-tools core", group="Core tools")
    for exe, label, profile in (("spades.py", "SPAdes (short-read assembly)", "assembly"), ("mash", "Mash (clonal groups)", "utilities")):
        path = loadcache.which_path(exe)
        add(exe, label, path, path or "not on PATH", "" if path else f"install-tools {profile}", group="Core tools",
            optional=exe == "mash")
    # The default reference-annotation stage (RUN_REFERENCE_ANNOTATION) calls these. Optional (an absent caller is recorded as not evaluated, never as "none found"), but listed
    # here so they can be installed from the window like any other tool: the profile also fetches AMRFinderPlus's database and pins the fastcluster ISEScan needs.
    for exe, label, profile in (("abricate", "abricate (AMR and replicon genes)", "reference-annotation"),
                                ("amrfinder", "AMRFinderPlus (AMR genes; needs its database)", "reference-annotation"),
                                ("isescan.py", "ISEScan (insertion sequences)", "reference-annotation"),
                                ("barrnap", "barrnap (rRNA genes)", "utilities"),
                                ("mob_typer", "MOB-typer (replicon typing)", "mobsuite"),
                                ("samtools", "samtools (alignment files)", "utilities")):
        path = loadcache.which_path(exe)
        detail, ok = path or "not on PATH", bool(path)
        if path and exe == "amrfinder":
            ready = project.amrfinder_ready()
            if not ready[0]:
                ok, detail = False, f"{path}: installed, but {ready[1]}"
        add(exe, label, ok, detail, "" if ok else f"install-tools {profile}", group="Annotation tools", optional=True)
    # Tools of features that are off until you switch them on (RUN_QUAST_DIAGNOSTICS, MULTIQC_REPORT, the annotators, RUN_DIFFICULTY_FEATURES): listed so they can be installed ahead of time.
    for exe, label, profile in (("quast.py", "QUAST (assembly diagnostics, optional)", "quast"), ("multiqc", "MultiQC (extra QC report, optional)", "multiqc"),
                                ("bakta", "Bakta (genome annotation, optional)", "annotation"), ("prokka", "Prokka (genome annotation, optional)", "annotation-prokka")):
        path = loadcache.which_path(exe)
        add(exe, label, path, path or "not on PATH", "" if path else f"install-tools {profile}", group="Optional tools", optional=True)
    path = loadcache.which_path("deadends")
    add("deadends", "deadends (assembly-graph dead ends, optional)", path, path or "not on PATH",
        "" if path else "No package exists: INSTALL.md describes the manual binary install.", group="Optional tools", optional=True)
    db = Path(os.environ.get("PLASBENCH_DB_DIR") or project.local_env().get("PLASBENCH_DB_DIR") or Path.home() / ".plasbench" / "databases")
    present = sorted(p.name for p in db.iterdir() if p.is_dir()) if db.is_dir() else []
    add("databases", "Tool databases", bool(present), f"{db}: " + (", ".join(present) if present else "none yet"),
        "" if present else "check", group="Databases", optional=not present)
    local = project.local_env()
    email = os.environ.get("NCBI_EMAIL") or local.get("NCBI_EMAIL")
    key = os.environ.get("NCBI_API_KEY") or local.get("NCBI_API_KEY")
    add("ncbi_email", "NCBI contact email", email, email or "not set", "settings:NCBI_EMAIL", group="NCBI access", optional=True)
    add("ncbi_key", "NCBI API key (faster downloads)", key, "set" if key else "not set", "settings:NCBI_API_KEY",
        group="NCBI access", optional=True)
    data = project.path_setting("DATA_DIR", "data")
    probe = data if data.exists() else project.root
    free = shutil.disk_usage(probe).free
    add("disk", "Free disk space for data", free > 50 * 2**30, f"{free / 2**30:,.0f} GB free at {probe}",
        "A full cohort needs hundreds of GB; free space or set DATA_DIR on a larger drive.", group="System", optional=True)
    return checks


# ------------------------------------------------------------------------------------------------------------------------------ the managed databases
# name, what it is, the tools that read it, the setting that overrides its place, its place under the machine-wide store (config.sh plasbench_db_path), the installer that
# fetches it (env/*.sh; None = no automatic installer) and whether that installer accepts --yes. The same places config/config.sh uses; the window's Databases card reads
# Project.databases() for the four run-form fields, this lists them all.
DATABASES = (
    {"name": "mobsuite", "label": "MOB-suite database", "tools": "mob_recon, mob_typer, gplas2_mob", "var": "", "rel": "mob_suite", "script": "download_mobsuite_db.sh", "yes": True,
     "size": "about 450 MB"},
    {"name": "platon", "label": "Platon database", "tools": "platon", "var": "PLATON_DB", "rel": "platon/db", "script": "download_platon_db.sh", "yes": False, "size": "about 1.7 GB"},
    {"name": "genomad", "label": "geNomad database", "tools": "genomad", "var": "GENOMAD_DB", "rel": "genomad", "script": "download_genomad_db.sh", "yes": True, "size": "several GB"},
    {"name": "plasme", "label": "PLASMe database", "tools": "plasme", "var": "PLASME_DB", "rel": "plasme", "script": "download_plasme_db.sh", "yes": True, "size": "about 12 GB"},
    {"name": "plassembler", "label": "Plassembler database (PLSDB mash sketch)", "tools": "plassembler, hybracter_long, hybracter_hybrid", "var": "PLASSEMBLER_DB", "rel": "plassembler",
     "script": "download_plassembler_db.sh", "yes": True, "size": "about 500 MB"},
    {"name": "plsdb", "label": "PLSDB plasmid FASTA (leakage screen and novelty)", "tools": "plsmd, reference baseline", "var": "PLSDB_FASTA", "rel": "plsdb/sequences.fasta",
     "script": "download_plsdb.sh", "yes": False, "size": "set PLSDB_URL first"},
    {"name": "bakta", "label": "Bakta database", "tools": "bakta (optional protein annotation)", "var": "", "rel": "bakta", "script": "download_bakta_db.sh", "yes": True, "size": "light about 2 GB"},
    {"name": "plascope", "label": "PlaScope Centrifuge databases", "tools": "plascope", "var": "PLASCOPE_ECOLI_DB", "rel": "plascope/ecoli/chromosome_plasmid_db", "script": "download_plascope_db.sh",
     "yes": False, "size": "a few GB"},
    {"name": "plasmer", "label": "Plasmer database", "tools": "plasmer", "var": "PLASMER_DB", "rel": "plasmer", "script": None, "yes": False, "size": "see INSTALL.md"},
    {"name": "amrfinder", "label": "AMRFinderPlus database", "tools": "amrfinder (reference annotation)", "var": "", "rel": None, "script": None, "yes": False, "size": "installed with `plasbench install-tools reference-annotation`"},
)


def database_rows(project) -> list:
    """One row per managed database: name, label, tools, path, found (True/False/None when it cannot be told), source (setting, project, store, tool) and the install command."""
    local = project.local_env()
    out = []
    for d in DATABASES:
        row = {"name": d["name"], "label": d["label"], "tools": d["tools"], "path": "", "found": None, "source": "", "size": d["size"], "variable": d["var"],
               "install": f"plasbench databases install {d['name']}" if d["script"] else ""}
        explicit = (os.environ.get(d["var"]) or local.get(d["var"])) if d["var"] else ""
        if d["name"] == "amrfinder":
            try:
                ok, why = project.amrfinder_ready()
            except Exception:  # noqa: BLE001
                ok, why = True, ""
            have = loadcache.which_path("amrfinder")
            row.update(found=bool(have and ok) if have else False, source="tool", path=have or "", note=("" if ok else why))
            row["install"] = "" if have and ok else "plasbench install-tools reference-annotation"
        elif explicit:
            path = Path(os.path.expanduser(explicit))
            row.update(path=str(path), found=project.installed(path), source="setting")
        else:
            path, source = project.db_location(d["rel"])
            found = project.installed(path)
            if not found and d["name"] == "mobsuite":
                found = _mobsuite_in_env()
                if found:
                    source = "conda environment"
            row.update(path=str(path), found=found, source=source)
        out.append(row)
    return out


def _mobsuite_in_env() -> bool:
    """MOB-suite may keep its database inside its own conda package folder (mob_init without -d)."""
    exe = loadcache.which_path("mob_typer")
    if not exe:
        return False
    import glob
    base = Path(exe).resolve().parent.parent
    for pattern in ("lib/python*/site-packages/mob_suite/databases", "Lib/site-packages/mob_suite/databases"):
        for hit in glob.glob(str(base / pattern)):
            if (Path(hit) / "ncbi_plasmid_full_seqs.fas").exists() or (Path(hit).is_dir() and any(Path(hit).glob("*.fas*"))):
                return True
    return False
