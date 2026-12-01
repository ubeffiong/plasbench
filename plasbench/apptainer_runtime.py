"""Apptainer / Singularity as a place where PlasBench's tools run: no root, no daemon, the usual container runtime on clusters.

Docker needs a daemon and root-equivalent rights, which a shared cluster does not give. Apptainer (formerly Singularity) runs the same published PlasBench image
as an unprivileged `.sif` file. This module is the Apptainer counterpart of docker_runtime.py and re-uses its path and mount planning, so a run sees the same
folders under the same names whichever runtime started it:

  detect()            which executable is present (apptainer, else singularity) and its version
  sif_dir() / sif_path()   where the image file lives (PLASBENCH_SIF_DIR, default ~/.plasbench/images)
  pull_argv()         `apptainer pull FILE docker://ghcr.io/ubeffiong/plasbench:vX.Y.Z`  (needs the internet: do it on the login node)
  exec_argv()         `apptainer exec --containall --bind DATA,DB,WORKSPACE,TMP ... IMAGE sh -c ... command` (secrets travel as APPTAINERENV_*, never in argv)
  execute()           run a command in the image and return its exit code (what `plasbench run --runtime apptainer` calls)
  status() / doctor() what `plasbench runtime status|doctor` print for this runtime

Settings (environment or config/local.env): PLASBENCH_RUNTIME=apptainer (or singularity), PLASBENCH_SIF_DIR, PLASBENCH_APPTAINER_IMAGE (a .sif path or a docker:// URI).
Not carried over from the Docker runtime: the writable "extras" tool environment (the image is read-only); tools missing from the image cannot be added in place.
Standard library only.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from . import __version__
from . import docker_runtime as dr

NAMES = ("apptainer", "singularity")
ALIASES = {"apptainer": "apptainer", "singularity": "apptainer"}
CONTAINER_HOME = dr.CONTAINER_HOME
SECRET_SUFFIXES = ("_API_KEY", "_TOKEN", "_SECRET", "_PASSWORD")


def canonical(value):
    """'apptainer' for apptainer or singularity (any case), else None."""
    return ALIASES.get((value or "").strip().lower())


def detect(which=shutil.which, run=None):
    """{'exe': path or '', 'name': 'apptainer'|'singularity'|'', 'version': str}."""
    for name in NAMES:
        exe = which(name)
        if exe:
            version = ""
            try:
                done = (run or (lambda a: subprocess.run(a, capture_output=True, text=True, timeout=20, check=False)))([exe, "--version"])
                text = ((done.stdout or "") + (done.stderr or "")).strip()
                version = text.splitlines()[0] if text else ""
            except (OSError, subprocess.SubprocessError, IndexError):
                version = ""
            return {"exe": exe, "name": name, "version": re.sub(r"^\w+(?:\s+version)?\s+", "", version)}
    return {"exe": "", "name": "", "version": ""}


def sif_dir(root, environ=None):
    custom = dr.setting(root, "PLASBENCH_SIF_DIR", "", environ)
    return Path(custom).expanduser() if custom else Path(os.path.expanduser("~")) / ".plasbench" / "images"


def image_ref(root, environ=None, version=__version__):
    """What to pull: PLASBENCH_APPTAINER_IMAGE when it is a docker:// (or other) URI, else docker://<published image>."""
    custom = dr.setting(root, "PLASBENCH_APPTAINER_IMAGE", "", environ)
    if custom and "://" in custom:
        return custom
    return "docker://" + dr.published_image(version)


def sif_path(root, environ=None, version=__version__):
    """The .sif file: PLASBENCH_APPTAINER_IMAGE when it names a file, else <sif_dir>/plasbench_v<version>.sif."""
    custom = dr.setting(root, "PLASBENCH_APPTAINER_IMAGE", "", environ)
    if custom and "://" not in custom:
        return Path(custom).expanduser()
    return sif_dir(root, environ) / f"plasbench_v{version}.sif"


def pull_env(root, environ=None):
    """The environment for a pull: Apptainer's cache defaults to the home folder, which is small on a cluster; keep it beside the images unless it is set."""
    env = dict(os.environ if environ is None else environ)
    cache = str(sif_dir(root, environ) / "cache")
    env.setdefault("APPTAINER_CACHEDIR", cache)
    env.setdefault("SINGULARITY_CACHEDIR", env["APPTAINER_CACHEDIR"])
    return env


def pull_argv(exe, sif, ref, force=False):
    return [exe, "pull"] + (["--force"] if force else []) + [str(sif), ref]


def exec_argv(root, command, env=None, *, sif, exe="apptainer", environ=None, extra_mounts=(), cpus=None, exists=os.path.exists, isdir=os.path.isdir, makedirs=os.makedirs):
    """The full `apptainer exec` command -> (argv, run_env, plan). The study folders are bound at their own paths (the same plan as Docker's mounts); --containall keeps the
    host's home, /tmp and environment out, so only what is bound or passed is seen. A secret (NCBI_API_KEY) is exported as APPTAINERENV_NCBI_API_KEY in `run_env`."""
    environ = dict(os.environ if environ is None else environ)
    env = {k: str(v) for k, v in (env or {}).items()}
    paths = dr.effective_paths(root, env, environ)
    mounts, notes = dr.plan_mounts(paths, "posix", list(extra_mounts), exists, isdir, makedirs)
    tools_dir = Path(os.path.expanduser("~")) / ".plasbench" / "tools"
    if tools_dir.is_dir() and not any(dr._inside(str(tools_dir), m["container"]) for m in mounts if not m["file"]):
        mounts.append({"host": str(tools_dir), "container": str(tools_dir), "rw": False, "file": False, "name": "user tools"})
    run_env = dict(environ)
    run_env.update(env)
    argv = [exe, "exec", "--containall", "--writable-tmpfs", "--pwd", dr.APP_DIR]
    for m in mounts:
        argv += ["--bind", f"{m['host']}:{m['container']}" + ("" if m["rw"] else ":ro")]
    shown = {"HOME": CONTAINER_HOME, "PLASBENCH_IN_DOCKER": "1", "CONTAINER_IMAGE": str(sif)}
    shown.update(paths)
    if cpus:
        shown["THREADS"] = str(cpus)
    allowed = (dr.config_names(root) | set(dr.ALWAYS_PASS) | set(env)) - dr.NEVER_PASS - set(paths) - set(shown)
    for key in sorted(allowed):
        if key in run_env and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            if key.endswith(SECRET_SUFFIXES):
                run_env["APPTAINERENV_" + key] = run_env[key]       # not on the command line, so `ps` cannot show it
                run_env["SINGULARITYENV_" + key] = run_env[key]
            else:
                shown[key] = run_env[key]
    for key, value in sorted(shown.items()):
        argv += ["--env", f"{key}={value}"]
    argv += [str(sif), "sh", "-c", 'exec "$@"', "plasbench-runtime"] + [str(c) for c in command]
    plan = {"image": str(sif), "mounts": [{"host": m["host"], "container": m["container"], "rw": m["rw"]} for m in mounts], "notes": notes}
    return argv, run_env, plan


def status(root, environ=None, which=shutil.which, run=None):
    env = os.environ if environ is None else environ
    found = detect(which, run)
    sif = sif_path(root, environ)
    return {"installed": bool(found["exe"]), "exe": found["exe"], "name": found["name"], "version": found["version"],
            "sif": str(sif), "sif_present": sif.is_file(), "sif_bytes": sif.stat().st_size if sif.is_file() else None, "sif_dir": str(sif_dir(root, environ)),
            "image_ref": image_ref(root, environ), "cache_dir": env.get("APPTAINER_CACHEDIR") or env.get("SINGULARITY_CACHEDIR") or ""}


def doctor(root, environ=None, which=shutil.which, run=None):
    """[{'step', 'ok', 'detail', 'fix'}]: each check reads the machine, none changes it."""
    st = status(root, environ, which, run)
    probe = Path(st["sif_dir"])
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    return [
        {"step": "apptainer or singularity on PATH", "ok": st["installed"], "detail": st["exe"] or "not found",
         "fix": "on a cluster: `module avail apptainer`, then `module load apptainer` (or singularity); otherwise ask the administrators, or use conda (docs/HPC.md)"},
        {"step": "image folder writable", "ok": os.access(str(probe), os.W_OK), "detail": st["sif_dir"],
         "fix": "set PLASBENCH_SIF_DIR to a folder you can write, for example on the project file system"},
        {"step": "PlasBench image (.sif) present", "ok": st["sif_present"], "detail": st["sif"],
         "fix": "on a login node with internet: plasbench runtime pull apptainer"},
    ]


def pull(root, *, out=print, environ=None, which=shutil.which, runner=None, force=False):
    """Pull the published image into a .sif without root. -> exit code (0 ok, 1 failure, 2 no apptainer)."""
    st = status(root, environ, which)
    if not st["installed"]:
        out("[plasbench] ERROR: neither apptainer nor singularity is on PATH. On a cluster try `module load apptainer`.")
        return 2
    sif = Path(st["sif"])
    if sif.is_file() and not force:
        out(f"[plasbench] {sif} is already here (use --rebuild to pull it again).")
        return 0
    env = pull_env(root, environ)
    try:
        sif.parent.mkdir(parents=True, exist_ok=True)
        Path(env["APPTAINER_CACHEDIR"]).mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        out(f"[plasbench] ERROR: cannot create {sif.parent}: {exc}. Set PLASBENCH_SIF_DIR to a writable folder.")
        return 1
    argv = pull_argv(st["exe"], sif, st["image_ref"], force)
    out("[plasbench] " + " ".join(argv))
    code = (runner or (lambda a, e: subprocess.run(a, env=e, check=False).returncode))(argv, env)
    if code != 0:
        out(f"[plasbench] ERROR: the pull failed (exit {code}). It needs the internet: run it on a login node, then use the .sif on the compute nodes.")
    else:
        out(f"[plasbench] Image ready: {sif}")
    return code


def execute(root, command, env=None, *, out=print, environ=None, which=shutil.which, runner=None) -> int:
    """Run `command` (e.g. ['bash', 'scripts/run_all.sh', '0', '1']) inside the .sif. -> the container's exit code; 2 when apptainer or the image is missing."""
    environ = dict(os.environ if environ is None else environ)
    st = status(root, environ, which)
    if not st["installed"]:
        out("[plasbench] ERROR: apptainer/singularity is not available here (module load apptainer?). To run with conda instead: plasbench runtime use conda  (or --runtime conda).")
        return 2
    if not st["sif_present"]:
        out(f"[plasbench] ERROR: the image {st['sif']} is not there. On a login node: plasbench runtime pull apptainer")
        return 2
    try:
        cpus = int(env["THREADS"]) if env and env.get("THREADS") else None
    except ValueError:
        cpus = None
    try:
        argv, run_env, plan = exec_argv(root, command, env, sif=st["sif"], exe=st["exe"], environ=environ, cpus=cpus)
    except dr.PathError as exc:
        out(f"[plasbench] ERROR: {exc}")
        return 2
    out(f"[plasbench] Runtime: {st['name']}  image {st['sif']}")
    for note in plan["notes"]:
        out("[plasbench] note: " + note)
    return (runner or (lambda a, e: subprocess.run(a, env=e, check=False).returncode))(argv, run_env)
