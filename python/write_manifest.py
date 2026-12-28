#!/usr/bin/env python3
"""Write a portable, machine-readable provenance manifest for a PlasBench run."""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path


TOOLS = ("datasets", "prefetch", "fasterq-dump", "fastp", "spades.py", "unicycler",
         "mob_recon", "platon", "plasmidspades.py", "gplas", "minimap2", "python3",
         "plassembler", "plsMD", "flye", "hybracter", "trycycler", "genomad", "PLASMe.py",
         "plASgraph2_classify.py", "rfplasmid", "plasmidhunter", "Plasmer", "plaScope.sh", "plasmidEC.sh")


from plasbench_common import sha256  # noqa: E402,F401
from plasbench_common import SCORING_VERSION  # noqa: E402


def hardware_record():
    """The CPUs and memory this run was allowed to use (python/hpc_env.py: the smallest of the host, the cgroup and the scheduler's allocation), with where each came from.

    Recorded because runtimes and memory peaks only compare between runs on comparable hardware (docs/PERFORMANCE_AUDIT.md). Blank values mean the figure could not be read."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import hpc_env
        got = hpc_env.allocation()
        return {"cpus": got.get("cpus"), "cpus_source": got.get("cpus_source"), "memory_mb": got.get("mem_mb"), "memory_source": got.get("mem_source"),
                "host_memory_mb": (got.get("host") or {}).get("total_mb"), "scheduler": (got.get("scheduler") or {}).get("name") or ""}
    except Exception as exc:        # a manifest must never fail because the hardware could not be read
        return {"error": f"{type(exc).__name__}: {exc}"}


def tool_version():
    """Report the version of the checkout that actually produced this run.

    Stage 6 invokes this script from the source tree, so the sibling package is
    the code that ran. An installed `plasbench` may be older than the checkout
    (a stale `pip install .`), and recording that version would misattribute the
    results, so the checkout wins and the installed package is only a fallback.
    """
    init = Path(__file__).resolve().parent.parent / "plasbench" / "__init__.py"
    if init.is_file():
        match = re.search(r"""__version__\s*=\s*["']([^"']+)["']""",
                          init.read_text(encoding="utf-8"))
        if match:
            return match.group(1)
    try:
        from plasbench import __version__
        return __version__
    except ImportError:
        return "unknown"


def checksum_record(path, warnings, category):
    """Return a checksum record without making a transient Windows lock fatal."""
    try:
        return {"sha256": sha256(path), "bytes": path.stat().st_size}
    except OSError as error:
        message = f"Could not checksum {category} '{path.name}': {error}"
        warnings.append(message)
        return {"sha256": None, "bytes": None, "checksum_status": "unavailable",
                "checksum_error": str(error)}


def user_tool_records(results_dir=None):
    """Provenance for the user tools this run selected (USER_TOOLS): manifest path and checksum, task, track, run
    mode and the version its version_command reports. Returns (records, method_versions keyed by tool)."""
    selection = os.environ.get("USER_TOOLS", "").strip()
    if not selection:
        return {}, {}
    try:
        import user_tools
        names = user_tools.enabled_names(selection)
        tools = user_tools.cached()
    except (ImportError, ValueError) as exc:
        return {"error": str(exc)}, {}
    records, versions = {}, {}
    for name in names:
        tool = tools[name]
        version = "unreported"
        command = tool.get("tool", "version_command")
        if command:
            try:
                result = subprocess.run(["bash", "-c", command], text=True, capture_output=True, timeout=30)
                lines = (result.stdout or result.stderr).strip().splitlines()
                version = lines[0] if lines else "unreported"
            except (OSError, subprocess.TimeoutExpired):
                version = "unreported"
        records[name] = {"manifest": str(tool.path), "manifest_sha256": tool.checksum(), "display_name": tool.display_name,
                         "task": tool.task, "analysis_track": tool.track, "run_mode": tool.get("run", "mode"),
                         "output_format": tool.get("output", "format"), "install": tool.get("install", "method", "none"),
                         "citation": tool.get("tool", "citation"), "version": version}
        # Tasks (one registry row each), where the tool came from (method, URL or path, checksum, size) and the output type
        # each row used for each sample, as recorded by the converter (docs/ADDING_TOOLS.md).
        records[name].update(tool.run_record())
        if results_dir:
            records[name]["output_choices"] = user_tools.chosen_outputs(results_dir, tool)
        # The report's "Tool version" column and filter show this, so readers see the tool was user-declared.
        for tool_id, _ in tool.task_ids():   # each task row of a multi-task tool carries the same version
            versions[tool_id] = f"{version} (user tool)"
    return records, versions


def command_version(name):
    """The tool's version, plus (for a tool PlasBench installed from a pinned source checkout) its install provenance: revision, source, time, environment."""
    answer = _command_version(name)
    try:
        import source_install
        info = source_install.command_info(name)
    except Exception:  # noqa: BLE001 - provenance is extra detail, never a reason to lose the manifest
        info = None
    if info:
        answer["install_provenance"] = {k: info[k] for k in ("profile", "commit", "ref", "installed_at", "repo", "env_prefix", "source_tree_sha256", "dependency_files_sha256")}
    return answer


def command_versions(names):
    """command_version for every name, several at a time: each waits for a program to start, which in series took most of stage 6's time."""
    names = list(names)
    with ThreadPoolExecutor(max_workers=8) as pool:
        return dict(zip(names, pool.map(command_version, names)))


def _command_version(name):
    executable = shutil.which(name)
    if not executable:
        return {"available": False}
    if os.environ.get("PB_SKIP_TOOL_PROBES") == "1":
        # A check that only needs a manifest to exist (the aggregation test) skips starting every tool: on a cluster each start loads an environment from a shared disk.
        return {"available": True, "path": executable, "version": "not probed (PB_SKIP_TOOL_PROBES=1)"}
    try:
        limit = float(os.environ.get("PB_TOOL_PROBE_TIMEOUT") or 15)
    except ValueError:
        limit = 15.0
    for flag in ("--version", "-V", "version"):
        try:
            # stdin is closed so a program that waits for input fails at once instead of waiting out the time limit.
            result = subprocess.run([executable, flag], text=True, capture_output=True, timeout=limit, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            continue
        output = (result.stdout or result.stderr).strip().splitlines()
        if output:
            return {"available": True, "path": executable, "version": output[0]}
    return {"available": True, "path": executable, "version": "unreported"}


def sample_rows(path):
    rows, header = [], None
    with open(path, encoding="utf-8") as handle:
        for raw in handle:
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            fields = raw.rstrip("\n").split("\t")
            if header is None:
                header = fields
            else:
                rows.append(dict(zip(header, fields)))
    return rows


def previous_panel_declaration(sample_sheet, results_dir):
    """(manifest path, selection rule) an earlier run of this results folder declared for the same sample sheet, else None.

    `plasbench report` and a resumed run rewrite run_manifest.json without repeating --panel-manifest; the declaration must
    survive that, but must not pass to a different set of samples.
    """
    try:
        previous = json.loads((Path(results_dir) / "run_manifest.json").read_text(encoding="utf-8"))["benchmark_panel"]
        if previous.get("status") != "declared" or previous.get("run_sample_sheet_sha256") != sha256(sample_sheet):
            return None
        return previous["manifest_path"], previous.get("selection_rule", "not recorded")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def made_submissions(results_dir):
    try:
        found = json.loads((Path(results_dir) / "submissions.json").read_text(encoding="utf-8"))
        return found if isinstance(found, list) else []
    except (OSError, ValueError):
        return []


def data_version_record(sample_sheet_record, truth_tables, panel_record):
    """One identifier for the DATA a run was scored on, separate from the software version.

    `data_id` is the SHA-256 of the sample sheet's and every truth table's checksum, in sample order, so two runs that scored the same cohort
    carry the same id and a changed truth table changes it. A checksum that could not be read is named in `unavailable` and the id is None
    (never a hash of the readable part).
    """
    sheet = (sample_sheet_record or {}).get("sha256")
    truth = {name: (record or {}).get("sha256") for name, record in sorted((truth_tables or {}).items())}
    unavailable = sorted(name for name, digest in truth.items() if not digest) + ([] if sheet else ["sample_sheet"])
    data_id = None
    if not unavailable:
        data_id = hashlib.sha256("\n".join([f"sample_sheet:{sheet}"] + [f"{n}:{d}" for n, d in truth.items()]).encode("utf-8")).hexdigest()
    return {"data_id": data_id, "sample_sheet_sha256": sheet, "truth_tables": len(truth), "panel_id": (panel_record or {}).get("panel_id"),
            "unavailable": unavailable}


def benchmark_panel_record(sample_sheet, samples, warnings, results_dir=None):
    """Record the validated panel release and exact run subset, when declared."""
    manifest_value = os.environ.get("PLASBENCH_PANEL_MANIFEST", "").strip()
    selection_rule = os.environ.get("PLASBENCH_PANEL_SELECTION_RULE", "not recorded")
    carried = False
    if not manifest_value and results_dir:
        previous = previous_panel_declaration(sample_sheet, results_dir)
        if previous:
            manifest_value, selection_rule = previous
            carried = True
    if not manifest_value:
        return {"status": "not_declared"}
    root = Path(__file__).resolve().parents[1]
    panel_path = Path(manifest_value)
    panel_path = (panel_path if panel_path.is_absolute() else root / panel_path).resolve()
    try:
        portable_panel_path = panel_path.relative_to(root).as_posix()
    except ValueError:
        portable_panel_path = str(panel_path)
    record = {"status": "declared", "manifest_path": portable_panel_path, "carried_forward": carried}
    try:
        import benchmark_panels
        report = benchmark_panels.validate(panel_path)
        panel_path, panel = benchmark_panels.load_manifest(panel_path)
        record.update({"schema_version": panel.get("schema_version"), "panel_id": panel.get("panel_id"),
                       "release": panel.get("release"), "visibility": panel.get("status"),
                       "evaluation_task": panel.get("evaluation_task"), "analysis_track": panel.get("analysis_track"),
                       "source_population": panel.get("source_population"), "evaluated_population": report.get("evaluated_sample_count"),
                       "manifest_sha256": sha256(panel_path), "valid": report.get("valid", False),
                       "warnings": report.get("warnings", []), "errors": report.get("errors", [])})
        lock_path = panel_path.parent / benchmark_panels.LOCK_NAME
        record["lock_sha256"] = sha256(lock_path) if lock_path.is_file() else None
        record["cohort_sheet"] = panel.get("cohort_sheet")
        record["cohort_sheet_sha256"] = sha256(Path(benchmark_panels.ROOT) / panel["cohort_sheet"])
        panel_ids = {row.get("sample_id", "") for row in benchmark_panels.read_tsv(Path(benchmark_panels.ROOT) / panel["cohort_sheet"])[0]}
        run_ids = [row.get("sample_id", "") for row in samples if row.get("sample_id")]
        unknown = sorted(set(run_ids) - panel_ids)
        if unknown:
            record["valid"] = False
            record.setdefault("errors", []).append("run sample(s) outside the declared panel: " + ", ".join(unknown[:20]))
        record["run_sample_count"] = len(run_ids)
        record["run_sample_ids"] = run_ids
        record["run_sample_sheet_sha256"] = sha256(sample_sheet) if Path(sample_sheet).is_file() else None
        record["selection_rule"] = selection_rule
        record["strata"] = panel.get("strata", [])
        from collections import Counter
        stratum_counts = {}
        for field in panel.get("strata", []):
            counts = Counter((str(row.get(field, "")).strip() or "(unknown)") for row in samples)
            ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
            shown = ordered[:20]
            stratum_counts[field] = {"sample_count": len(samples), "levels": [{"value": value, "count": count} for value, count in shown],
                                     "suppressed_level_count": max(0, len(ordered) - len(shown)),
                                     "suppressed_sample_count": sum(count for _value, count in ordered[len(shown):])}
        record["strata_counts"] = stratum_counts
        record["claim_scope"] = "public regression; not a blind independent-performance claim"
        if not record["valid"]:
            warnings.append("Declared benchmark panel failed validation or does not cover the run samples; see benchmark_panel.errors")
        if panel.get("status") != "public_regression":
            warnings.append("A non-public-regression panel was attached to a run; this status is not supported for public reports")
    except (ImportError, OSError, ValueError, KeyError, TypeError) as exc:
        record["valid"] = False
        record["errors"] = [str(exc)]
        warnings.append(f"Could not validate declared benchmark panel: {exc}")
    return record


def container_engine_record():
    """What python/docker_setup.py last recorded about Docker ({} when it was never checked): state, client and server version, context, when."""
    try:
        import docker_setup
        return docker_setup.recorded() or {}
    except Exception:  # noqa: BLE001 - a manifest never fails because of an optional engine
        return {}


def status_rows(results_dir):
    path = Path(results_dir) / "tool_status.tsv"
    if not path.is_file():
        return []
    import csv
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def recommendation_model_status(results_dir):
    """Provenance for the decision-support recommendation model: was one fit
    for this run, and did it clear its own leave-one-study-out gate. Read
    straight from fit_recommendation_model.py's own JSON rather than
    recomputed -- this is not a database, just a small status readout."""
    path = Path(results_dir) / "benchmark.recommendation_model.json"
    if not path.is_file():
        return {"available": False}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"available": False}
    card = Path(results_dir) / "benchmark.recommendation_model.card.md"
    validation = payload.get("validation") or {}
    return {
        "available": True,
        "model_ready": bool(payload.get("model_ready")),
        "reason": payload.get("reason", ""),
        "validation_strategy": validation.get("strategy", "not_recorded"),
        "validation_claim": validation.get("claim", "not_recorded"),
        "model_card": str(card) if card.is_file() else None,
    }


def database_registry(project_root):
    try:
        import database_provenance
        return database_provenance.registry_summary(project_root)
    except (ImportError, OSError, ValueError, KeyError, TypeError) as exc:    # a malformed registry row must not abort the manifest
        return {"unavailable": f"{type(exc).__name__}: {exc}"}


def support_tools_record(project_root):
    """The support tools, companions and databases this run's settings use, with state and version (python/support_tools.py, config/support_tools.tsv). Extra detail,
    never a reason to lose the manifest."""
    try:
        import support_tools
        return support_tools.manifest_record(project_root)
    except Exception as exc:  # noqa: BLE001
        return {"unavailable": f"{type(exc).__name__}: {exc}"}


def directory_identity(path):
    """Identify a database without hashing multi-gigabyte contents on every run."""
    if not path:
        return {"available": False, "path": None}
    path = Path(path)
    if not path.is_dir():
        return {"available": False, "path": str(path)}
    files = sorted(item for item in path.rglob("*") if item.is_file())
    digest = hashlib.sha256()
    for item in files:
        stat = item.stat()
        digest.update(f"{item.relative_to(path)}\t{stat.st_size}\t{stat.st_mtime_ns}\n".encode())
    return {"available": True, "path": str(path.resolve()), "file_count": len(files),
            "identity_sha256": digest.hexdigest()}


def collect_selected_candidates(results_dir, warnings):
    """sample -> checksum of its selection report and the files beside it.

    Two layouts exist. A benchmark run (stage 6) writes
    selected_candidates/<sample>/<sample>.selection_report.json; an operational
    reconstruction (stage 8) writes <sample>/selected_candidate/selection_report.json.
    This used to look only for the second, so the manifest of an ordinary
    benchmark run listed no selected candidates at all.
    """
    found = {}
    layouts = [
        (results_dir.glob("selected_candidates/*/*.selection_report.json"), lambda r: r.parent.name),
        (results_dir.glob("*/selected_candidate/selection_report.json"), lambda r: r.parents[1].name),
    ]
    for reports, sample_of in layouts:
        for report in sorted(reports):
            sample = sample_of(report)
            if sample in found:
                continue
            found[sample] = {
                "selection_report": checksum_record(report, warnings, "selection report"),
                "files": sorted(path.name for path in report.parent.iterdir() if path.is_file()),
            }
    return found


def prereg_status(project_root):
    """freeze_prereg.status() for config/prereg.tsv, or an error record."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import freeze_prereg
    except ImportError as exc:  # pragma: no cover - same directory
        return {"error": str(exc)}
    root = Path(project_root)
    tsv = Path(os.environ.get("PREREG_FILE") or root / "config" / "prereg.tsv")
    lock = Path(os.environ.get("PREREG_LOCK") or root / "config" / "prereg.lock.json")
    record = freeze_prereg.status(tsv, lock)
    record["PREREG_SHA256"] = record.get("sha256", "")
    return record



def runtime_record():
    """{'runtime': conda|docker, and for docker: image, image_source (pulled|built-locally), docker_version, mounts, extras}: honest about where the tools ran."""
    runtime = os.environ.get("PLASBENCH_RUNTIME") or "conda"
    record = {"runtime": runtime}
    if runtime != "docker":
        return record
    record.update(image=os.environ.get("CONTAINER_IMAGE"), image_id=os.environ.get("CONTAINER_IMAGE_DIGEST"),
                  image_source=os.environ.get("PLASBENCH_IMAGE_SOURCE") or "unknown", docker_version=os.environ.get("PLASBENCH_DOCKER_VERSION") or "")
    try:
        record["mounts"] = json.loads(os.environ.get("PLASBENCH_RUNTIME_MOUNTS") or "[]")
    except ValueError:
        record["mounts"] = []
    extra = os.environ.get("PLASBENCH_EXTRA_HOME")
    tools, provenance, packages = [], [], []
    if extra and os.path.isdir(extra):
        try:
            for folder in (os.path.join(extra, "bin"), os.path.join(extra, "envs", "extras", "bin")):
                if os.path.isdir(folder):
                    tools += [n for n in os.listdir(folder) if n not in tools]
            tools.sort()
            for meta in sorted(Path(extra).glob("envs/extras/conda-meta/*.json"))[:2000]:
                try:
                    found = json.loads(meta.read_text(encoding="utf-8"))
                    packages.append("%s=%s" % (found.get("name"), found.get("version")))
                except (OSError, ValueError):
                    pass
            for found in sorted(Path(extra).glob("*/plasbench-install.json"))[:50] + sorted(Path(extra).glob("envs/*/plasbench-install.json"))[:50]:
                try:
                    provenance.append(json.loads(found.read_text(encoding="utf-8")))
                except (OSError, ValueError):
                    pass
        except OSError:
            pass
    record["extras"] = {"home": extra, "tools": tools, "provenance": provenance, "packages": packages}
    return record

def read_downloads(data_dir, samples):
    """{sample: {...}} from each sample's <run>.ena_provenance.json: where the reads came from and whether the read-depth cap (READ_DEPTH_CAP_X) cut them. Missing files are skipped."""
    out = {}
    for sample in samples:
        sample_id = sample.get("sample_id")
        if not sample_id:
            continue
        for path in sorted((Path(data_dir) / sample_id).glob("*.ena_provenance.json")):
            try:
                prov = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            out[sample_id] = {"run": prov.get("run"), "source": prov.get("source"), "file": path.name, "read_depth_cap": prov.get("read_depth_cap") or {},
                              "transfer": prov.get("transfer") or {}}
            break
    return out
def performance_record(data_dir, samples):
    """How this run was made fast or thorough, so it is never mistaken for a standard run: the run profile, the ISEScan scope actually used for each isolate (and whether the
    chromosome was searched), and whether the computer was kept awake. Read from the profile table and each isolate's annotation_provenance.json."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import run_profiles
    name = os.environ.get("RUN_PROFILE") or "standard"
    try:
        record = run_profiles.record(name)
    except ValueError:
        record = {"profile": name, "overrides": [], "headline_unchanged": True}
    scopes = {}
    for sample in samples:
        sid = sample.get("sample_id") if isinstance(sample, dict) else sample
        try:
            with open(os.path.join(data_dir, str(sid), "annotation_provenance.json"), encoding="utf-8") as handle:
                status = (json.load(handle).get("callers") or {}).get("isescan") or {}
        except (OSError, ValueError, AttributeError):
            continue
        if status.get("status") in ("ok", "timed_out", "failed"):
            scopes[str(sid)] = {"status": status.get("status"), "scope": status.get("scope", "all"), "chromosome_searched": status.get("chromosome_searched", True)}
    record["isescan_scope"] = os.environ.get("ISESCAN_SCOPE") or "plasmids"
    record["isescan_by_isolate"] = scopes
    record["chromosome_insertion_sequences"] = ("not evaluated (chromosome not searched)" if any(not v["chromosome_searched"] for v in scopes.values()) else "searched where ISEScan ran")
    record["keep_awake"] = os.environ.get("KEEP_AWAKE", "1")
    return record


# The settings that can change a score, a rank or which tools ran: the only settings run_identifier() hashes. Resource and placement settings
# (THREADS, MEMORY_GB, TOOL_TIMEOUT_SECONDS, ...), paths, databases' locations and report/visualisation options are deliberately absent, so the same
# inputs scored the same way keep the same id on any machine.
SCORING_SETTINGS = (
    "ISESCAN_SCOPE", "ASSEMBLER", "MIN_READ_LEN", "MINIMAP2_PRESET", "PLASMID_RECOVERY_THRESHOLD", "AMR_GENE_RECOVERY_THRESHOLD",
    "MIN_ALIGNMENT_LENGTH", "MIN_ALIGNMENT_IDENTITY", "MIN_ALIGNMENT_MAPQ", "MIN_ALIGNMENT_QUERY_COVERAGE", "REPORT_MAPPING_AMBIGUITY",
    "ANALYSIS_TRACK", "ANALYSIS_TRACK_FILTER", "DECISION_PROFILE", "RECOMMENDATION_MIN_SAMPLES", "RECOMMENDATION_MIN_COVERAGE",
    "RECOMMENDATION_MIN_EXPECTED_SCORE", "RECOMMENDATION_FAILURE_REGRET", "CPRR_MIN_COVERAGE", "CPRR_MIN_SHARE", "CPRR_MIN_IDENTITY",
    "HEADLINE_MAX_REFERENCE_TIER", "HEADLINE_INDEPENDENCE", "HEADLINE_REFERENCE_INDEPENDENCE", "PLASBENCH_CI_METHOD",
    "PLASBENCH_CI_METHOD_STRATIFIED", "PLASBENCH_DOMINANT_SHARE", "PLASBENCH_DOMINANT_FALLBACK", "HEADLINE_MIN_CLUSTERS",
    "ALLOW_PRIMARY_FALLBACK", "MIN_SPECIES_CLUSTERS", "CLONAL_MASH_DISTANCE", "SMALLEST_DIFFERENCE", "TRUTH_LABEL_SCHEME",
    "COLLAPSE_DIMERS", "DIMER_MIN_IDENTITY", "DIMER_MIN_HALF_COVERAGE", "PERFECT_THRESHOLD", "FRAGMENT_SHARE", "MISSED_RECALL",
    "EXCLUDE_DATABASE_OVERLAP", "LEAKAGE_CUTOFF_POLICY", "LEAKAGE_CUTOFF_DATE", "LEAKAGE_DATE_BASIS",
    "ASSEMBLY_SELECTION_MODE", "ASSEMBLY_SELECTION_POLICY", "ASSEMBLY_ALSO", "READ_DEPTH_CAP_X", "RFPLASMID_UNSUPPORTED",
    "PLASME_PROBABILITY", "CONTIG_MIN_LENGTH", "CONTIG_MIN_IDENTITY", "CONTIG_MIN_COVERAGE")


def tool_identity(record):
    """What identifies a tool's version, without where it is installed or when: availability, reported version and the pinned source revision."""
    record = record if isinstance(record, dict) else {}
    return {"available": record.get("available"), "version": record.get("version"),
            "commit": (record.get("install_provenance") or {}).get("commit")}


def amr_truth_records(data_dir, samples):
    """{sample: pickup record} from each sample's amr_truth_pickup.json; samples without one are skipped."""
    import amr_truth_store
    found = {}
    for sample in samples:
        if sample.get("sample_id"):
            record = amr_truth_store.read_record(os.path.join(data_dir, sample["sample_id"]))
            if record:
                found[sample["sample_id"]] = record
    return found


def run_identifier(manifest):
    """A content-derived identifier: the same scored inputs give the same id on any computer, and a changed score gives another.

    Hashed: the PlasBench and scoring versions, the checksums of the score tables, of the sample sheet and of every truth table, each tool's version,
    the database registry, the pre-registration checksum and the SCORING_SETTINGS. Not hashed: the benchmark* files found on disk (they are derived from
    the score tables and change with every report), THREADS, MEMORY_GB, paths, timestamps and the host."""
    inputs = manifest.get("input_checksums") or {}
    sheet = (inputs.get("sample_sheet") or {}).get("sha256")
    truth = {name: (record or {}).get("sha256") for name, record in sorted((inputs.get("truth_tables") or {}).items())}
    core = {"tool_version": manifest.get("tool_version"), "scoring_version": manifest.get("scoring_version"),
            "score_tables": {name: (record or {}).get("sha256") for name, record in sorted((manifest.get("score_tables") or {}).items())},
            "sample_sheet": sheet, "truth_tables": truth,
            "tools": {name: tool_identity(record) for name, record in sorted((manifest.get("tools") or {}).items())},
            "database_registry": manifest.get("database_registry"),
            "preregistration": (manifest.get("preregistration") or {}).get("sha256"),
            "settings": {k: v for k, v in sorted((manifest.get("settings") or {}).items()) if k in SCORING_SETTINGS and v is not None}}
    blob = json.dumps(core, sort_keys=True, default=str).encode("utf-8")
    return "pb-" + hashlib.sha256(blob).hexdigest()[:20]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--sample-sheet", required=True)
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--keep-existing", action="store_true",
                        help="Keep the keys an earlier manifest at --out already has and only add or refresh the run record (run_id, scoring_version, score_tables, versions, hardware). The offline demo uses it.")
    args = parser.parse_args()
    settings = ("RUN_PROFILE", "ISESCAN_SCOPE", "KEEP_AWAKE", "THREADS", "MEMORY_GB", "ASSEMBLER", "MIN_READ_LEN", "MINIMAP2_PRESET",
                "RUN_MOB_RECON", "RUN_PLATON", "RUN_PLASMIDSPADES", "RUN_GPLAS2_MOB", "RUN_GPLAS2_EXTERNAL",
                "PLASMID_RECOVERY_THRESHOLD", "AMR_GENE_RECOVERY_THRESHOLD", "PLATON_DB",
                "MIN_ALIGNMENT_LENGTH", "MIN_ALIGNMENT_IDENTITY", "MIN_ALIGNMENT_MAPQ", "MIN_ALIGNMENT_QUERY_COVERAGE",
                "REPORT_MAPPING_AMBIGUITY",
                "RECOMMENDATION_MIN_SAMPLES", "RECOMMENDATION_MIN_COVERAGE", "ANALYSIS_TRACK", "ANALYSIS_TRACK_FILTER",
                # Long-read/hybrid track (previously missing from this allow-list
                # despite being real config knobs -- a reproducibility gap).
                "RUN_FLYE_MOB_RECON", "FLYE_READ_TYPE", "FLYE_MOB_RECON_ALLOW_CIRCULAR_TRUTH",
                "RUN_PLASSEMBLER", "PLASSEMBLER_DB", "PLASSEMBLER_CHROMOSOME_LENGTH", "PLASSEMBLER_ALLOW_CIRCULAR_TRUTH",
                "LONG_READS_FILE",
                "RUN_HYBRACTER_LONG", "RUN_HYBRACTER_HYBRID", "HYBRACTER_CHROMOSOME_LENGTH",
                "HYBRACTER_LONG_ALLOW_CIRCULAR_TRUTH", "HYBRACTER_HYBRID_ALLOW_CIRCULAR_TRUTH",
                "RUN_TRYCYCLER_MOB_RECON", "TRYCYCLER_ASSEMBLY_COUNT", "TRYCYCLER_READ_TYPE",
                "TRYCYCLER_MEDAKA_POLISH", "TRYCYCLER_MOB_RECON_ALLOW_CIRCULAR_TRUTH",
                "RUN_GENOMAD", "GENOMAD_DB", "RUN_PLASME", "PLASME_DB", "PLASME_PROBABILITY",
                "PLASME_VERSION", "PLASME_CHECKOUT_DIR",
                "RUN_PLASGRAPH2", "PLASGRAPH2_MODEL_DIR", "PLASGRAPH2_CPU_ONLY", "PLASGRAPH2_VERSION",
                "COHORT_QC_FLAGS_ENABLED", "COHORT_QC_MIN_COHORT_SIZE", "COHORT_QC_ZSCORE_THRESHOLD",
                "RUN_RECOMMENDATION_MODEL", "RECOMMENDATION_MODEL_MIN_STUDIES",
                "RECOMMENDATION_MODEL_MIN_SAMPLES", "RECOMMENDATION_MODEL_MIN_IMPROVEMENT",
                "RECOMMENDATION_MODEL_NESTED_MIN_SAMPLES", "RECOMMENDATION_MODEL_NESTED_MIN_STUDIES", "DECISION_PROFILE",
                # Headline design, endpoints and diagnostics: every setting that changes a
                # ranking or a reported number must be recorded, or the run cannot be
                # reproduced from its manifest (question bank Q36/Q38).
                "CPRR_MIN_COVERAGE", "CPRR_MIN_SHARE", "CPRR_MIN_IDENTITY",
                "HEADLINE_MAX_REFERENCE_TIER", "HEADLINE_INDEPENDENCE", "HEADLINE_REFERENCE_INDEPENDENCE", "PLASBENCH_CI_METHOD", "PLASBENCH_CI_METHOD_STRATIFIED", "PLASBENCH_DOMINANT_SHARE", "PLASBENCH_DOMINANT_FALLBACK", "HEADLINE_MIN_CLUSTERS", "ALLOW_PRIMARY_FALLBACK", "MIN_SPECIES_CLUSTERS", "CLONAL_MASH_DISTANCE",
                # release 0.4: the settings behind the statistics validation, the truth audits, the AMR context and the rank-sensitivity sweeps
                "RUN_STATS_VALIDATION", "STATS_VALIDATION_MODE", "CHROMID_MIN_BP", "LARGE_PLASMID_BP", "AMR_FLANK_BP", "RUN_RANK_SENSITIVITY",
                "RUN_TRUTH_LABEL_EVIDENCE", "TRUTH_LABEL_SCHEME", "READ_SOURCE", "READ_DEPTH_CAP_X", "PRESERVE_DOWNLOADS", "RUN_DIMER_DETECTION", "COLLAPSE_DIMERS", "DIMER_MIN_IDENTITY",
                "DIMER_MIN_HALF_COVERAGE",
                "REQUIRE_PREREG", "PERFECT_THRESHOLD", "FRAGMENT_SHARE", "MISSED_RECALL", "TOOL_RETRIES",
                "TOOL_TIMEOUT_SECONDS", "RUN_RECOMMENDER_EVAL", "NEAR_OPTIMAL_MARGIN", "ORACLE_GAP_FLOOR",
                "RECOMMENDATION_FAILURE_REGRET", "RECOMMENDATION_MIN_EXPECTED_SCORE", "SMALLEST_DIFFERENCE",
                "RUN_AMR_PLACEMENT", "AMR_TRUTH_PICKUP", "AMR_TRUTH_STORE", "RUN_ASSEMBLY_QC_GATE", "ASSEMBLY_QC_MAX_SIZE_MB", "ASSEMBLY_QC_MAX_GC_SPREAD", "TRUTH_MIN_LONG_READ_DEPTH", "TRUTH_LONG_READ_PRESET",
                "PLASMID_REFERENCE_SKETCH", "PLASMID_REFERENCE_FASTA",
                "RUN_SCORABLE_TRUTH", "SCORABLE_WINDOW_BP", "SCORABLE_STEP_BP",
                "EXCLUDE_DATABASE_OVERLAP", "LEAKAGE_CUTOFF_POLICY", "LEAKAGE_CUTOFF_DATE", "LEAKAGE_DATE_BASIS",
                "RUN_BASELINE_COVERAGE", "RUN_BASELINE_REFERENCE", "RUN_BASELINE_REPLICON", "REPLICON_ABRICATE_DBS", "BASELINE_COVERAGE_RATIO",
                "BASELINE_MIN_CONTIG_LENGTH", "BASELINE_REFERENCE_MIN_QUERY_COVERAGE",
                "RUN_PLSMD", "PLSMD_DB", "RUN_PLASBIN_FLOW", "PLASBIN_FLOW_OUTPUTS_DIR", "USER_TOOLS", "USER_TOOL_THREADS", "PLASBENCH_TOOLS_PATH", "ISFINDER_FASTA", "ANNOTATION_REPLICON_DB", "RUN_BIN_AGREEMENT", "DISSIMILARITY_ALPHA", "RUN_COPY_NUMBER",
                "RUN_ASSEMBLY_ADEQUACY", "MIN_ASSEMBLY_ADEQUACY", "RUN_REPEAT_CONTENT", "REPEAT_KMER",
                "RUN_TRUTH_DEPTH_ANOMALIES", "DEPTH_WINDOW_BP", "DEPTH_ANOMALY_Z",
                "ASSEMBLY_SELECTION_MODE", "ASSEMBLY_SELECTION_POLICY", "ASSEMBLY_ALSO", "ASSEMBLY_MIN_TOTAL_MB", "ASSEMBLY_MAX_TOTAL_MB",
                "ASSEMBLY_MIN_MAPPED_FRACTION", "ASSEMBLY_READ_SUPPORT",
                "SHORT_READ_QC_MODE", "SHORT_READ_QC_THRESHOLDS", "SHORT_READ_QC_MAX_PAIRS", "SHORT_READ_QC_GENOME_MB",
                # what plasbench regenerate-visuals needs to rebuild the report's per-sample files exactly as this run made them
                "VISUALIZATION_MAX_BLOCKS_PER_TOOL", "VISUALIZATION_MAX_NUCLEOTIDE_ALIGNMENT_BP", "ANNOTATION_AMR_DB", "KEEP_REPORT_INPUTS", "KEEP_REPORT_INPUTS_MAX_KB",
                "RUN_CANDIDATE_MULTIPLICITY", "MULTIPLICITY_NEW_FRACTION", "MULTIPLICITY_CHIMERA_MIN_BP", "MULTIPLICITY_CHIMERA_FRACTION",
                "RUN_PLASEVAL_GATE", "PLASEVAL_SRC", "PLASEVAL_TIMEOUT", "PLASEVAL_GATE_TOLERANCE", "DISSIMILARITY_ALPHA", "DISSIMILARITY_REPEATS",
                "DISSIMILARITY_MAX_CALLS",
                "RUN_CONTIG_CLASSIFICATION", "RUN_CONTIG_CROSSCHECK", "CONTIG_CROSSCHECK_SCALED", "CONTIG_MIN_LENGTH", "CONTIG_MIN_IDENTITY", "CONTIG_MIN_COVERAGE",
                "RUN_DATABASE_CONTAINMENT", "DATABASE_CONTAINMENT_MIN_COVERAGE",
                "DATABASE_CONTAINMENT_MIN_IDENTITY", "TOOL_DATABASE_FASTAS")
    sample_sheet = Path(args.sample_sheet)
    samples = sample_rows(sample_sheet)
    manifest_warnings = []
    truth_tables = {}
    if samples and not any(row.get("sample_id") for row in samples):
        # A folder whose sheet is not a benchmark sheet (an accession ledger, a published run kept as results only): a manifest is still written, without truth checksums.
        manifest_warnings.append(f"{sample_sheet} has no sample_id column; no truth-table checksums were recorded")
    for sample in samples:
        sample_id = sample.get("sample_id")
        if not sample_id:
            continue
        truth = Path(args.data_dir) / sample_id / "truth.tsv"
        if truth.is_file():
            truth_tables[sample_id] = checksum_record(
                truth, manifest_warnings, "truth table")
    outputs = {}
    for path in Path(args.results_dir).glob("benchmark*"):
        if path.is_file():
            outputs[path.name] = checksum_record(path, manifest_warnings, "output")
    score_tables = {}
    for name in ("scores.tsv",):
        path = Path(args.results_dir) / name
        if path.is_file():
            score_tables[name] = checksum_record(path, manifest_warnings, "score table")
    selected_candidates = collect_selected_candidates(Path(args.results_dir), manifest_warnings)
    user_records, user_versions = user_tool_records(args.results_dir)
    panel_record = benchmark_panel_record(sample_sheet, samples, manifest_warnings, args.results_dir)
    sheet_record = checksum_record(sample_sheet, manifest_warnings, "sample sheet")
    manifest = {
        "schema_version": "1.0", "tool": "PlasBench", "tool_version": tool_version(), "scoring_version": SCORING_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project_root": str(Path(args.project_root).resolve()),
        "platform": {"python": sys.version, "system": platform.platform(), "hardware": hardware_record()},
        "container": {"image": os.environ.get("CONTAINER_IMAGE"),
                      "image_digest": os.environ.get("CONTAINER_IMAGE_DIGEST")},
        # Where the tools ran (plasbench/docker_runtime.py): conda on the host, or a Docker container with these mounts and these extras in its persistent storage.
        "runtime": runtime_record(),
        "databases": {"platon": directory_identity(os.environ.get("PLATON_DB", "")),
                      "genomad": directory_identity(os.environ.get("GENOMAD_DB", "")),
                      "plasme": directory_identity(os.environ.get("PLASME_DB", ""))},
        # Not downloaded databases -- plASgraph2's pretrained model and
        # PLASMe's code both ship inside their own git checkouts.
        # directory_identity() (filename+size+mtime hash, not content hash)
        # still cheaply identifies which checkout/model produced a run,
        # without re-hashing model weights every time. PLASME_CHECKOUT_DIR is
        # optional -- unlike PLASGRAPH2_MODEL_DIR, nothing else in the
        # pipeline requires the PLASMe checkout's path, so this entry is only
        # ever populated if the user chooses to record it.
        # The registries as they were when the run was made (python/database_provenance.py): database version, source and checksum, and the
        # validation tier of each tool. A blank is "not recorded", never a guess.
        "database_registry": database_registry(args.project_root),
        "models": {"plasgraph2": directory_identity(os.environ.get("PLASGRAPH2_MODEL_DIR", "")),
                   "plasme": directory_identity(os.environ.get("PLASME_CHECKOUT_DIR", "")),
                   "recommendation": recommendation_model_status(args.results_dir)},
        "settings": {key: os.environ.get(key) for key in settings},
        "performance": performance_record(args.data_dir, samples),
        # Pre-registration (python/freeze_prereg.py): the frozen plan's SHA-256,
        # whether the lock still matches, TO_FIX parameters, and every config
        # variable that departs from its pre-registered value in this run.
        "preregistration": prereg_status(args.project_root),
        "input_checksums": {"sample_sheet": sheet_record, "truth_tables": truth_tables},
        "data_version": data_version_record(sheet_record, truth_tables, panel_record),
        "read_downloads": read_downloads(args.data_dir, samples),
        "samples": samples, "tools": command_versions(TOOLS),
        # Where each isolate's AMR truth came from (python/amr_truth_store.py): tier and curators of a store entry, or why none was used.
        "amr_truth": amr_truth_records(args.data_dir, samples),
        # Support tools and companions (not scored): MultiQC, fastp, SPAdes, annotation callers, databases: state and version when this manifest was written.
        "support_tools": support_tools_record(args.project_root),
        # User-added tools (python/user_tools.py): their manifests, and versions the report reads by tool name.
        "user_tools": user_records, "method_versions": user_versions,
        "execution_profiles": status_rows(args.results_dir),
        # A versioned external/public panel is an explicit, locked declaration;
        # the exact run subset and its selection rule are retained here too.
        "benchmark_panel": panel_record,
        # Submission bundles made from this results folder (python/submission_bundle.py): identities and digests.
        "submissions": made_submissions(args.results_dir),
        # The container engine as last verified by `plasbench install-tools docker` / `plasbench check` (version and context; empty when never checked). Read, never probed here.
        "container_engine": container_engine_record(),
        "score_tables": score_tables,   # content checksums the run_id is derived from
        "outputs": outputs, "selected_candidates": selected_candidates,
        "warnings": manifest_warnings,
    }
    # A consolidated folder (python/consolidate_results.py) keeps what describes the merge; its scoring version stays `mixed` when the sources were.
    try:
        with open(args.out, encoding="utf-8") as handle:
            previous = json.load(handle)
    except (OSError, ValueError):
        previous = {}
    if isinstance(previous, dict) and previous.get("consolidation"):
        for key in ("consolidation", "consolidated_sources", "scoring_versions", "parent_run_ids"):
            if key in previous:
                manifest[key] = previous[key]
        if previous.get("scoring_version") == "mixed":
            manifest["scoring_version"] = "mixed"
    manifest["run_id"] = run_identifier(manifest)
    if args.keep_existing and os.path.isfile(args.out):
        try:
            with open(args.out, encoding="utf-8") as handle:
                base = json.load(handle)
        except (OSError, ValueError):
            base = None
        if isinstance(base, dict):
            for key in ("schema_version", "tool", "tool_version", "scoring_version", "score_tables", "run_id"):
                base[key] = manifest.get(key)
            base["platform"] = manifest.get("platform", base.get("platform"))
            for key, value in manifest.items():       # every contract key the earlier manifest lacks
                base.setdefault(key, value)
            manifest = base
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
        handle.write("\n")
    print(f"Wrote run manifest: {args.out}")
    for warning in manifest_warnings:
        print(f"Manifest warning: {warning}", file=sys.stderr)


if __name__ == "__main__":
    main()
