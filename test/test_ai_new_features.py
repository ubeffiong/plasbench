#!/usr/bin/env python3
"""The AI help and the new features: what it may propose (and may never), what it can fill in, and that questions find the new guides."""
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plasbench import ai_actions as A, ai_kb, ai_ui, batching, cli  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        failures.append(name)


print("safe: reading commands")
for cmd in ("plasbench setup", "plasbench disk-usage --study big", "plasbench clean --study big --policy reads", "plasbench batches status --study big", "plasbench hpc doctor",
            "plasbench settings describe THREADS", "plasbench study list", "plasbench databases status", "plasbench support-tools status", "plasbench cohort-summary --cohort public-v4",
            "plasbench commands run", "plasbench troubleshoot disk", "plasbench explain --last", "plasbench results show --study big", "plasbench logs --study big"):
    v = A.validate(cmd)
    check(f"{cmd}", v["runnable"] and v["risk"] == "safe" and not v["needs_extra_confirm"], v)

print("destructive: asks once more")
for cmd in ("plasbench clean --study big --policy reads --apply --yes", "plasbench run --cohort public-v1 --cleanup reads", "plasbench study delete mine --yes",
            "plasbench setup --fix --yes", "plasbench databases install platon --yes", "plasbench hpc script --scheduler slurm --cohort public-v1 --submit",
            "plasbench hpc prestage --cohort public-v1", "plasbench runs delete old"):
    v = A.validate(cmd)
    check(f"{cmd}", v["ok"] and v["risk"] == "destructive" and v["needs_extra_confirm"] and v["why_extra"], v)

print("refused")
for cmd in ("plasbench run --cohort public-v1 --set THREADS=2", "plasbench run --cohort public-v1 --set=NCBI_API_KEY=abc", "plasbench run --cohort public-v1 --se=AI_OPENROUTER_BASE=x",
            "plasbench clean --study big --policy reads --appl", "plasbench settings set THREADS=2", "plasbench settings unset THREADS", "plasbench curate-cohort --candidates c.tsv --out-dir o --api-key abc",
            "plasbench logs --study big --follow", "plasbench submission submit b/manifest.json --panel p.json", "plasbench study list --workspace /etc"):
    v = A.validate(cmd)
    check(f"{cmd}", not v["runnable"] and v["reason"], v)

print("every plasbench command of the assistant's guide is a real command")
guide = (ROOT / "docs" / "AI_CAPABILITIES.md").read_text(encoding="utf-8")
part = guide[guide.index("## Guiding setup"):guide.index("## Action blocks")]
parser = cli.build_parser()
bad = []
for cmd in re.findall(r"`(plasbench [^`]+)`", part):
    argv = shlex.split(cmd)[1:]
    try:
        parser.parse_args(batching.rewrite_plan_argv(argv) or argv)
    except SystemExit:
        bad.append(cmd)
check("all parse", not bad, bad)

print("window actions")
v = ai_ui.validate({"ui": "go", "target": "storage"})
check("it can open the Storage page", v["ok"], v)
v = ai_ui.validate({"ui": "prefill", "fields": {"source": "cohort", "organism": ["Escherichia coli"], "date_from": "2024", "batch_size": 1000, "include_missing": True}})
check("it can fill the filters and batch size", v["ok"] and v["params"]["fields"]["organism"] == ["Escherichia coli"] and v["params"]["fields"]["batch_size"] == "1000", v)
for fields in ({"organism": ["x; rm -rf /"]}, {"date_from": "yesterday"}, {"batch_size": 0}, {"cleanup": "aggressive"}):
    check(f"refused form field {fields}", not ai_ui.validate({"ui": "prefill", "fields": fields})["ok"])

print("retrieval: questions reach the new material")
index = ai_kb.load()
for question, wanted in (("how do I run 7000 isolates in batches of 1000", ("BATCHES", "COMMANDS", "AI_CAPABILITIES", "README", "FAQ")),
                         ("delete the raw reads to free disk space", ("CLEANUP", "COMMANDS", "AI_CAPABILITIES", "TROUBLESHOOTING", "troubleshooting")),
                         ("filter isolates by collection date and country", ("FILTERS", "COMMANDS", "AI_CAPABILITIES")),
                         ("submit a slurm job array on the cluster without a window", ("HPC", "COMMANDS", "AI_CAPABILITIES")),
                         ("what is MultiQC and how do I install it", ("SUPPORT_TOOLS", "support_tools", "COMMANDS", "FAQ", "troubleshooting")),
                         ("local inputs mode is missing files on the compute node", ("TROUBLESHOOTING", "troubleshooting", "HPC")),
                         ("prepare a sample sheet for my own isolates", ("AI_CAPABILITIES", "INPUT_GUIDE", "USER_GUIDE", "README", "COMMANDS", "FAQ"))):
    hits = index.search(question, k=5)
    sources = " | ".join(f"{h['src']}#{h['anchor']}"[:120] for h in hits)
    check(question, any(w.lower() in sources.lower() for w in wanted), sources)

if failures:
    print("FAILED: " + ", ".join(failures))
    sys.exit(1)
print("AI NEW-FEATURE TESTS PASSED")
