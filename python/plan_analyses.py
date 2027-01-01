#!/usr/bin/env python3
"""Run the descriptive analyses of docs/GOLD_STANDARD_PLAN.md that a finished run has the inputs for.

Stage 6 calls this once, after the scores and the earlier analyses exist. Each analysis is run only
when its inputs are there; one that cannot run is written down with the reason, one that fails is
written down with the last lines of its error, and neither stops the others or changes a score:

    benchmark.plan_analyses.tsv   analysis, command, status (ran | skipped | failed), reason, seconds, outputs

The table is the answer to "was this analysis part of my run, and if not, why". Analyses that need
something no run holds by itself (a second arm, candidate isolates, a GFA with truth nodes, tool
re-runs, a simulator) stay commands, listed by `--list` with the reason; `WIRING` below is the one
registry, and `test_plan_analyses.py` checks that every analysis of `config/claim_tiers.tsv` is in it.

Inputs found by name: `scores.tsv`, the sample sheet, `<results>/<sample>/<tool>.per_plasmid.tsv`,
`<data>/<sample>/{reference.fna,truth.tsv,truth_features.tsv}`, the truth ledger (`--ledger`, else
`TRUTH_LEDGER`, else `<data>/truth_ledger.tsv`), and the tables earlier stage-6 jobs wrote
(`benchmark.plsdb_novelty.tsv`, `benchmark.candidate_multiplicity.tsv`, `benchmark.cost_accuracy.tsv`,
`benchmark.rank_robustness.tsv`). Pairwise analyses that pool every isolate (ladder, epi-fidelity,
class-agreement) are skipped above --max-plasmids truth plasmids (default 400): they compare every
truth plasmid with every record, so run them per isolate instead. Standard library only.
"""
import argparse
import csv
import os
import subprocess
import sys
import time
from pathlib import Path

from plasbench_common import read_tsv_rows

HERE = Path(__file__).resolve().parent
FIELDS = ("analysis", "command", "status", "reason", "seconds", "outputs")

# analysis -> (how it runs, why a run does not start it by itself). "stage6" = this driver; "manual" = a command with the named input.
WIRING = {
    "metric-axioms": ("stage6", ""), "tool-cards": ("stage6", ""), "irt-rank": ("stage6", ""), "rank-equivalence": ("stage6", ""),
    "baseline-skill": ("stage6", ""), "deposition-split": ("stage6", ""), "selective-prediction": ("stage6", ""), "plasmid-lineage": ("stage6", ""),
    "difficulty-model": ("stage6", ""), "ladder": ("stage6", ""), "epi-fidelity": ("stage6", ""), "class-agreement": ("stage6", ""), "plasmid-transport": ("stage6", "experimental"), "hypothesis-tests": ("stage6", "proposed hypotheses; each is not_assessable without its evidence"), "right-of-reply": ("manual", "a process with a steward and developers, not a computation on one run"), "cluster-sensitivity": ("stage6", "needs the lineage clusters that plasmid-lineage writes first"), "outbreak-linkage": ("stage6", "needs an outbreak truth table; skipped without one"),
    "truth-ledger": ("stage6", ""), "boundary-classes": ("stage6", ""), "boundary-stratum": ("stage6", ""), "truth-uncertainty": ("stage6", ""),
    "ledger-readings": ("stage6", ""), "truth-region": ("stage6", ""), "generalisation-curve": ("stage6", ""), "failure-causes": ("stage6", ""),
    "consensus-calibration": ("stage6", "runs when the consensus tables exist, else is skipped with the reason"), "latent-class-tools": ("stage6", "runs when the consensus tables exist, else is skipped with the reason"),
    "repeat-depth": ("stage6", "runs when the consensus tables exist, else is skipped with the reason"),
    "cost-estimate": ("stage6", ""), "plan-analyses": ("stage6", "the driver itself"),
    "amr-placement": ("stage6", "its own stage-6 job"), "tool-complementarity": ("stage6", "its own stage-6 job"), "leave-taxon-out": ("stage6", "its own stage-6 job"),
    "arm-gap": ("manual", "needs a second run (real against twin, or one database against another)"),
    "digital-twin": ("manual", "builds new data from real isolates and needs InSilicoSeq; run the pipeline on its output, then arm-gap"),
    "adaptive-design": ("manual", "needs a table of candidate isolates the run does not hold"),
    "graph-eval": ("manual", "needs an assembly graph (GFA) and truth nodes the run does not hold"),
    "metamorphic-audit": ("manual", "re-runs every tool on transformed inputs"),
    "defect-injection": ("manual", "re-runs every tool on damaged assemblies"),
    "simulate-stress": ("manual", "builds simulated isolates from a reference"),
    "irt-calibration": ("manual", "a simulation that does not depend on the run's data (set PLAN_IRT_CALIBRATION=1 to run it here)"),
    "cite": ("manual", "printed on request for a run manifest and a cohort lock"),
    "claim-tiers": ("manual", "documentation, checked in the test suite"),
}


def read_tsv(path):
    return read_tsv_rows(path)


def read_fasta(path):
    out, name, parts = [], None, []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith(">"):
                if name is not None:
                    out.append((name, "".join(parts)))
                name, parts = (line[1:].split() or [""])[0], []
            elif name is not None:
                parts.append(line.strip())
    if name is not None:
        out.append((name, "".join(parts)))
    return out


class Skip(Exception):
    pass


class Context:
    def __init__(self, args):
        self.R, self.D = Path(args.results_dir), Path(args.data_dir) if args.data_dir else None
        self.scores, self.sheet, self.args = Path(args.scores), args.sample_sheet, args
        self.work = self.R / ".plan_analyses"
        rows = read_tsv(self.scores) if self.scores.is_file() else []
        self.tools = sorted({r["tool"] for r in rows if r.get("tool") and not r["tool"].startswith("baseline_")})
        self.has_baseline = any((r.get("tool") or "").startswith("baseline_") for r in rows)
        self.samples = sorted({r["sample"] for r in rows if r.get("sample")})
        found = {}
        for r in rows:
            if r.get("tool") and r.get("analysis_track"):
                found.setdefault(r["tool"], set()).add(r["analysis_track"])
        self.tracks = {t: next(iter(v)) for t, v in found.items() if len(v) == 1}   # a tool scored in two tracks gets no track here
        self.status = {}
        self._truth = None

    def out(self, name):
        return str(self.R / f"benchmark.{name}.tsv")

    def exists(self, path):
        return Path(path).is_file() and Path(path).stat().st_size > 0

    def truth_plasmids(self):
        """{<sample>/<replicon>: sequence} of the truth plasmids of the scored samples, from <data>/<sample>/reference.fna and truth.tsv."""
        if self._truth is None:
            found = {}
            for sample in self.samples:
                if not self.D:
                    break
                ref, truth = self.D / sample / "reference.fna", self.D / sample / "truth.tsv"
                if ref.is_file() and truth.is_file():
                    kinds = {r["sequence_id"]: r["molecule_type"] for r in read_tsv(truth) if r.get("sequence_id")}
                    for name, seq in read_fasta(ref):
                        if kinds.get(name) == "PLASMID":
                            found[f"{sample}/{name}"] = seq
            self._truth = found
        return self._truth

    def truth_fasta(self):
        plasmids = self.truth_plasmids()
        if not plasmids:
            raise Skip("no truth plasmids found (needs <data>/<sample>/reference.fna and truth.tsv)")
        self.work.mkdir(exist_ok=True)
        path = self.work / "truth_plasmids.fasta"
        path.write_text("".join(f">{n}\n{s}\n" for n, s in plasmids.items()), encoding="utf-8")
        return str(path)

    def pooled_pred(self, tool):
        samples = {n.split("/")[0] for n in self.truth_plasmids()}
        path = self.work / f"pred_{tool}.fasta"
        self.work.mkdir(exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            for sample in sorted(samples):
                fasta = self.R / sample / f"pred_{tool}.plasmid.fasta"
                if fasta.is_file():
                    for name, seq in read_fasta(fasta):
                        handle.write(f">{sample}/{name}\n{seq}\n")
        return str(path)

    def pairwise_guard(self):
        n = len(self.truth_plasmids())
        if n > self.args.max_plasmids:
            raise Skip(f"{n} truth plasmids is over the pooled limit of {self.args.max_plasmids}: run it per isolate")
        if not self.tools:
            raise Skip("no tool in scores.tsv")

    def ledger(self):
        for candidate in (self.args.ledger, os.environ.get("TRUTH_LEDGER", ""), str(self.D / "truth_ledger.tsv") if self.D else ""):
            if candidate and Path(candidate).is_file():
                return candidate
        raise Skip("no truth ledger (--ledger, TRUTH_LEDGER or <data>/truth_ledger.tsv)")

    def has_per_plasmid(self):
        return any(self.R.glob("*/*.per_plasmid.tsv"))


def py(name, *args):
    return [sys.executable, str(HERE / name), *map(str, args)]


# tool -> the setting that is its own minimum contig length (config/config.sh, exported to stage 6). A tool not listed has no filter known here.
LENGTH_FILTERS = (("plasmidec", "PLASMIDEC_MIN_LENGTH"), ("plasmer", "PLASMER_MIN_LENGTH"), ("gplas2", "GPLAS2_MIN_CONTIG_LENGTH"), ("baseline_", "BASELINE_MIN_CONTIG_LENGTH"))
PAYLOAD_FEATURES = ("replicon", "mob", "mobility", "relaxase", "orit", "amr")


def min_length_args(tools):
    """--min-length tool=bp for each tool whose filter setting is in the environment; nothing is guessed."""
    out = []
    for tool in tools:
        for prefix, setting in LENGTH_FILTERS:
            value = os.environ.get(setting, "")
            if tool.startswith(prefix) and value.isdigit():
                out += ["--min-length", f"{tool}={value}"]
                break
    return out


def add_track(path, tracks):
    """Append analysis_track to a table that names a tool, so a reader cannot compare tools of different tracks by accident."""
    path = Path(path)
    if path.suffix != ".tsv" or not path.is_file():
        return
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        fields, rows = list(reader.fieldnames or []), list(reader)
    if "tool" not in fields or "analysis_track" in fields:
        return
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields + ["analysis_track"], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows({**r, "analysis_track": tracks.get(r["tool"], "")} for r in rows)


def need_scores(c, minimum_tools=1):
    if not c.scores.is_file():
        raise Skip("no scores.tsv")
    if len(c.tools) < minimum_tools:
        raise Skip(f"needs at least {minimum_tools} tools in scores.tsv, found {len(c.tools)}")


def recipes(c):
    """[(analysis, plan)] where a plan is a function returning ([argv, ...], [outputs]) or raising Skip."""
    sheet = ["--sample-sheet", c.sheet] if c.sheet and Path(c.sheet).is_file() else []

    def metric_axioms():
        return [py("metric_axioms.py", "--trials", c.args.axiom_trials, "--out", c.out("metric_axioms"))], [c.out("metric_axioms")]

    def tool_cards():
        return [py("tool_cards.py", "--out", c.out("tool_cards"))], [c.out("tool_cards")]

    def irt_rank():
        need_scores(c, 2)
        outs = [c.out("irt_rank"), c.out("irt_pairs"), c.out("irt_isolates"), c.out("irt_rank_distribution")]
        return [py("irt_rank.py", "--scores", c.scores, *sheet, "--rank-out", outs[0], "--pairs-out", outs[1], "--isolates-out", outs[2],
                   "--distribution-out", outs[3])], outs

    def rank_equivalence():
        need_scores(c, 2)
        return [py("rank_equivalence.py", "--scores", c.scores, *sheet, "--out", c.out("rank_equivalence"))], [c.out("rank_equivalence")]

    def baseline_skill():
        need_scores(c)
        if not c.has_baseline:
            raise Skip("no baseline_* rows in scores.tsv (run the baseline tools)")
        return [py("baseline_skill.py", "--scores", c.scores, *sheet, "--out", c.out("baseline_skill"))], [c.out("baseline_skill")]

    def deposition_split():
        if not c.sheet or not Path(c.sheet).is_file():
            raise Skip("no sample sheet")
        if "truth_release_date" not in (read_tsv(c.sheet)[0] if read_tsv(c.sheet) else {}):
            raise Skip("the sample sheet has no truth_release_date column")
        if not c.has_per_plasmid():
            raise Skip("no per_plasmid tables")
        return [py("deposition_split.py", "--sample-sheet", c.sheet, "--results-dir", c.R, "--out", c.out("deposition_split"))], [c.out("deposition_split")]

    def selective_prediction():
        if not any(c.R.glob("*/*.records.tsv")):
            raise Skip("no <sample>/<tool>.records.tsv (stage 5 writes them for tools that give a probability)")
        outs = [c.out("selective_prediction"), c.out("selective_prediction_curve")]
        return [py("selective_prediction.py", "--results", c.R, "--out", outs[0], "--curve-out", outs[1])], outs

    def plasmid_lineage():
        fasta = c.truth_fasta()
        outs = [c.out("plasmid_lineage"), str(c.R / "benchmark.plasmid_lineage_samples.tsv")]
        return [py("plasmid_lineage.py", "--plasmids", fasta, "--out", outs[0], "--sample-out", outs[1])], outs

    def plasmid_transport():
        if not c.tools:
            raise Skip("no tool in scores.tsv")
        fasta = c.truth_fasta()
        preds = [x for t in c.tools for x in ("--pred", f"{t}={c.pooled_pred(t)}")]
        return [py("plasmid_transport.py", "--truth", fasta, *preds, "--out", c.out("plasmid_transport"))], [c.out("plasmid_transport")]

    def hypothesis_tests():
        args = []
        if c.tools and c.truth_plasmids():
            rows = []
            for sample in sorted({n.split("/")[0] for n in c.truth_plasmids()}):
                path = c.D / sample / "truth_features.tsv"
                if path.is_file():
                    rows += [{**r, "sequence_id": f"{sample}/{r['sequence_id']}"} for r in read_tsv(path) if r.get("feature_type") == "insertion_sequence"]
            if rows:
                features = c.work / "truth_is_features.tsv"
                with open(features, "w", newline="", encoding="utf-8") as handle:
                    writer = csv.DictWriter(handle, fieldnames=["sequence_id", "start", "end", "feature_type", "label"], delimiter="\t", lineterminator="\n", extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(rows)
                args += ["--truth", c.truth_fasta(), "--features", str(features)] + [x for t in c.tools for x in ("--pred", f"{t}={c.pooled_pred(t)}")]
                if c.sheet:
                    args += ["--sample-sheet", c.sheet]
        if c.exists(c.out("generalisation_slope")):
            args += ["--slopes", c.out("generalisation_slope")]
        if os.environ.get("STRESS_THRESHOLDS") and Path(os.environ["STRESS_THRESHOLDS"]).is_file():
            args += ["--stress", os.environ["STRESS_THRESHOLDS"]]
        return [py("hypothesis_tests.py", *args, "--out", c.out("hypothesis_tests"))], [c.out("hypothesis_tests")]

    def cluster_sensitivity():
        lineage = str(c.R / "benchmark.plasmid_lineage_samples.tsv")
        if not c.exists(lineage):
            raise Skip("no plasmid lineage clusters (plasmid-lineage did not write benchmark.plasmid_lineage_samples.tsv)")
        if not c.sheet:
            raise Skip("no sample sheet for the study clusters")
        return [py("cluster_sensitivity.py", "--scores", str(c.scores), "--sample-sheet", c.sheet, "--cluster-file", lineage, "--out", c.out("cluster_sensitivity"))], [c.out("cluster_sensitivity")]

    def difficulty_model():
        fasta = c.truth_fasta()
        if not c.has_per_plasmid():
            raise Skip("no per_plasmid tables")
        outs = [c.out("difficulty_model"), c.out("difficulty_plasmids")]
        return [py("difficulty_model.py", "--plasmids", fasta, "--results-dir", c.R, "--out", outs[0], "--plasmids-out", outs[1])], outs

    def pooled(script, name, extra=()):
        c.pairwise_guard()
        fasta = c.truth_fasta()
        preds = [x for t in c.tools for x in ("--pred", f"{t}={c.pooled_pred(t)}")]
        return fasta, preds

    def payload():
        """Payload regions (replicon, mobility and resistance) of the truth plasmids, or None when no truth file names one."""
        rows = []
        for sample in sorted({n.split("/")[0] for n in c.truth_plasmids()}):
            for name, keep in (("truth_features.tsv", lambda r: (r.get("feature_type") or "").lower() in PAYLOAD_FEATURES), ("truth_amr.tsv", lambda r: True)):
                path = c.D / sample / name
                if path.is_file():
                    rows += [{"plasmid": f"{sample}/{r['sequence_id']}", "start": r["start"], "end": r["end"], "kind": r.get("feature_type") or "amr"}
                             for r in read_tsv(path) if keep(r) and str(r.get("start", "")).isdigit() and str(r.get("end", "")).isdigit()]
        if not rows:
            return None
        path = c.work / "payload.tsv"
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["plasmid", "start", "end", "kind"], delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        return str(path)

    def ladder():
        fasta, preds = pooled("reconstruction_ladder.py", "ladder")
        regions = payload()
        outs = [c.out("ladder"), c.out("ladder_summary")]
        return [py("reconstruction_ladder.py", "--truth-plasmids", fasta, *preds, *(["--payload", regions] if regions else []), "--out", outs[0], "--summary", outs[1])], outs

    def epi_fidelity():
        fasta, preds = pooled("epi_fidelity.py", "epi_fidelity")
        outs = [c.out("epi_fidelity"), c.out("epi_fidelity_pairs")]
        return [py("epi_fidelity.py", "--truth", fasta, *preds, "--out", outs[0], "--pairs-out", outs[1])], outs

    def class_agreement():
        fasta, preds = pooled("class_agreement.py", "class_agreement")
        rows = []
        for sample in sorted({n.split("/")[0] for n in c.truth_plasmids()}):
            path = c.D / sample / "truth_features.tsv"
            if path.is_file():
                # annotate_reference.py writes relaxase features as "mob"; class agreement reports that kind as "mobility"
                rows += [{**r, "sequence_id": f"{sample}/{r['sequence_id']}", "feature_type": "mobility" if r.get("feature_type") == "mob" else r["feature_type"]}
                         for r in read_tsv(path) if r.get("feature_type") in ("replicon", "mob", "mobility")]
        if not rows:
            raise Skip("no replicon or mobility features in any truth_features.tsv")
        features = c.work / "truth_features.tsv"
        with open(features, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=["sequence_id", "start", "end", "feature_type", "label"], delimiter="\t", lineterminator="\n", extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        return [py("class_agreement.py", "--truth", fasta, "--features", features, *preds, "--out", c.out("class_agreement"))], [c.out("class_agreement")]

    def outbreak_linkage():
        table = next((x for x in (os.environ.get("OUTBREAK_TRUTH", ""), str(c.D / "outbreak_truth.tsv") if c.D else "") if x and Path(x).is_file()), None)
        if not table:
            raise Skip("no outbreak truth table (set OUTBREAK_TRUTH or put outbreak_truth.tsv in the data directory; see docs/OUTBREAK_LINKAGE.md)")
        fasta, preds = pooled("outbreak_linkage.py", "outbreak_linkage")
        return [py("outbreak_linkage.py", "--truth", fasta, "--outbreaks", table, *preds, "--out", c.out("outbreak_linkage"))], [c.out("outbreak_linkage")]

    def ledger_table(name):
        """The ledger table the other ledger analyses read; skip when this run could not write it, so a stale one is never read."""
        c.ledger()
        if c.status.get("truth-ledger") in ("failed", "skipped"):
            raise Skip(f"truth-ledger {c.status['truth-ledger']} in this run")
        if not c.exists(c.out(name)):
            raise Skip(f"no benchmark.{name}.tsv (run truth-ledger first)")
        return c.out(name)

    def truth_ledger():
        outs = [c.out("truth_ledger"), c.out("truth_ledger_variants"), c.out("truth_ledger_agreement")]
        return [py("truth_ledger.py", "--ledger", c.ledger(), "--out", outs[0], "--variants-out", outs[1], "--agreement-out", outs[2])], outs

    def boundary_classes():
        outs = [c.out("boundary_classes"), c.out("boundary_summary")]
        return [py("boundary_classes.py", "--ledger-table", ledger_table("truth_ledger"), "--out", outs[0], "--summary", outs[1])], outs

    def boundary_stratum():
        if not c.has_per_plasmid():
            raise Skip("no per_plasmid tables")
        ledger_table("truth_ledger")
        if c.status.get("boundary-classes") in ("failed", "skipped") or not c.exists(c.out("boundary_classes")):
            raise Skip("no boundary classes")
        return [py("boundary_stratum.py", "--classes", c.out("boundary_classes"), "--results-dir", c.R, "--out", c.out("boundary_stratum"))], [c.out("boundary_stratum")]

    def truth_uncertainty():
        if not c.has_per_plasmid():
            raise Skip("no per_plasmid tables")
        outs = [c.out("truth_uncertainty"), c.out("truth_uncertainty_pairs")]
        more = ["--repeat-groups", c.out("reference_repeat_groups")] if c.exists(c.out("reference_repeat_groups")) else []
        evidence = os.environ.get("ORTHOGONAL_EVIDENCE") or (str(c.D / "orthogonal_evidence.tsv") if c.D else "")
        if evidence and Path(evidence).is_file():
            more += ["--orthogonal", evidence]
        return [py("truth_uncertainty.py", "--results-dir", c.R, "--ledger-table", ledger_table("truth_ledger"), "--variants", ledger_table("truth_ledger_variants"),
                   *more, "--out", outs[0], "--pairs-out", outs[1])], outs

    def ledger_readings():
        if not c.scores.is_file():
            raise Skip("no scores.tsv")
        table, variants = ledger_table("truth_ledger"), ledger_table("truth_ledger_variants")
        outs = [c.out("ledger_variants"), c.out("ledger_readings"), c.out("truth_region_ledger"), c.out("rank_stability_ledger")]
        return [py("ledger_readings.py", "--scores", c.scores, "--results-dir", c.R, *(["--data-dir", str(c.D)] if c.D else []), "--ledger-table", table, "--variants", variants,
                   "--variants-out", outs[0], "--readings-out", outs[1]),
                py("truth_region.py", "--variants", outs[0], "--include", "^(baseline|ledger:.*)$", "--region-out", outs[2], "--stability-out", outs[3])], outs

    def truth_region():
        if not c.exists(c.out("rank_robustness")):
            raise Skip("no benchmark.rank_robustness.tsv (rank-sensitivity did not run)")
        return [py("truth_region.py", "--variants", c.out("rank_robustness"), "--region-out", c.out("truth_region"), "--stability-out", c.out("rank_stability_truth"))], [c.out("truth_region"), c.out("rank_stability_truth")]

    def generalisation():
        if not c.exists(c.out("plsdb_novelty")):
            raise Skip("no benchmark.plsdb_novelty.tsv (needs PLSDB_FASTA)")
        return [py("generalisation_curve.py", "--novelty", c.out("plsdb_novelty"), "--results-dir", c.R, "--out", c.out("generalisation"))], [c.out("generalisation"), c.out("generalisation_slope")]

    def failure_causes():
        if not c.exists(c.out("candidate_multiplicity")):
            raise Skip("no benchmark.candidate_multiplicity.tsv")
        evidence = ["--results-dir", c.R, *(["--data-dir", str(c.D)] if c.D else [])]
        for flag, name in (("--candidates", "candidates"), ("--novelty", "plsdb_novelty")):
            if c.exists(c.out(name)):
                evidence += [flag, c.out(name)]
        return [py("failure_causes.py", "--multiplicity", c.out("candidate_multiplicity"), *min_length_args(c.tools), *evidence, "--out", c.out("failure_causes"), "--summary", c.out("failure_causes_summary"))], [c.out("failure_causes"), c.out("failure_causes_summary")]

    def cost_estimate():
        if not c.exists(c.out("cost_accuracy")):
            raise Skip("no benchmark.cost_accuracy.tsv")
        return [py("cost_estimate.py", "--cost-accuracy", c.out("cost_accuracy"), "--out", c.out("cost_estimate"))], [c.out("cost_estimate")]

    def irt_calibration():
        if os.environ.get("PLAN_IRT_CALIBRATION", "0") != "1":
            raise Skip("off by default: a simulation that does not depend on the run (PLAN_IRT_CALIBRATION=1)")
        return [py("irt_calibration.py", "--out", c.out("irt_calibration"))], [c.out("irt_calibration")]

    def consensus_tables():
        contigs = c.R / "benchmark.consensus_contigs.tsv"
        if not c.exists(contigs):
            raise Skip("no benchmark.consensus_contigs.tsv (run the consensus tiers first)")
        if not c.sheet or not Path(c.sheet).is_file():
            raise Skip("no sample sheet")
        return contigs

    def consensus_calibration():
        contigs = consensus_tables()
        outs = [c.out(n) for n in ("tier_calibration", "score_calibration", "tier_calibration_contigs")] + [str(c.R / "benchmark.tier_calibration.card.json")]
        return [py("consensus_calibration.py", "--contigs", contigs, "--sample-sheet", c.sheet, "--out-prefix", c.R / "benchmark")], outs

    def latent_class_tools():
        contigs = consensus_tables()
        outs = [c.out(n) for n in ("latent_class_tools", "latent_class_contigs", "latent_class_pairs")] + [str(c.R / "benchmark.latent_class.card.json")]
        return [py("latent_class_tools.py", "--contigs", contigs, "--sample-sheet", c.sheet, "--out-prefix", c.R / "benchmark")], outs

    def repeat_depth_decomposition():
        contigs, bins = c.R / "benchmark.consensus_contigs.tsv", c.R / "benchmark.consensus_bins.tsv"
        if not (c.exists(contigs) and c.exists(bins)):
            raise Skip("no benchmark.consensus_contigs.tsv and benchmark.consensus_bins.tsv (run the consensus tiers first)")
        outs = [c.out(n) for n in ("repeat_multiplicity", "repeat_alternatives")] + [str(c.R / "benchmark.repeat_multiplicity.card.json")]
        return [py("repeat_depth_decomposition.py", "--from-consensus", "--contigs", contigs, "--bins", bins, "--out-prefix", c.R / "benchmark")], outs

    return [("metric-axioms", metric_axioms), ("tool-cards", tool_cards), ("irt-rank", irt_rank), ("rank-equivalence", rank_equivalence), ("baseline-skill", baseline_skill),
            ("deposition-split", deposition_split), ("selective-prediction", selective_prediction), ("plasmid-lineage", plasmid_lineage), ("cluster-sensitivity", cluster_sensitivity), ("plasmid-transport", plasmid_transport), ("hypothesis-tests", hypothesis_tests), ("difficulty-model", difficulty_model),
            ("ladder", ladder), ("epi-fidelity", epi_fidelity), ("class-agreement", class_agreement), ("outbreak-linkage", outbreak_linkage), ("truth-ledger", truth_ledger), ("boundary-classes", boundary_classes), ("boundary-stratum", boundary_stratum),
            ("truth-uncertainty", truth_uncertainty), ("ledger-readings", ledger_readings), ("truth-region", truth_region),
            ("generalisation-curve", generalisation), ("failure-causes", failure_causes), ("cost-estimate", cost_estimate), ("irt-calibration", irt_calibration),
            ("consensus-calibration", consensus_calibration), ("latent-class-tools", latent_class_tools), ("repeat-depth", repeat_depth_decomposition)]


def run_one(name, plan, timeout):
    row = {"analysis": name, "command": "", "status": "", "reason": "", "seconds": "", "outputs": ""}
    started = time.time()
    try:
        steps, outputs = plan()
    except Skip as exc:
        row.update(status="skipped", reason=str(exc))
        return row
    except Exception as exc:  # an input that cannot be read is a failure of this analysis, not of the run
        row.update(status="failed", reason=f"{type(exc).__name__}: {exc}")
        return row
    row["command"] = " && ".join(os.path.basename(s[1]) for s in steps)
    for step in steps:
        try:
            r = subprocess.run(step, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            row.update(status="failed", reason=f"{os.path.basename(step[1])} timed out after {timeout}s")
            break
        if r.returncode != 0:
            tail = " | ".join((r.stderr or r.stdout).strip().splitlines()[-2:])
            row.update(status="failed", reason=f"{os.path.basename(step[1])} exit {r.returncode}: {tail[:300]}")
            break
    else:
        made = [os.path.basename(o) for o in outputs if Path(o).is_file()]
        row.update(status="ran", outputs=";".join(made))
    row["seconds"] = f"{time.time() - started:.1f}"
    return row


def render_wiring():
    """docs/PLAN_WIRING.md: how each analysis of the plan runs."""
    lines = ["# How each analysis of the gold-standard plan runs", "",
             "Generated by `python python/plan_analyses.py --write-doc`; `test_plan_analyses.py` fails when it is stale.", "",
             "Stage 6 (and the offline demo) run `plasbench analysis plan-analyses` once; it starts every analysis marked `stage6` whose inputs the run holds and writes",
             "`benchmark.plan_analyses.tsv`: which ran, which were skipped and why, which failed. `RUN_PLAN_ANALYSES=0` skips it. An analysis marked `manual` needs something",
             "no run holds by itself, so it stays a command: [MANUAL_ANALYSES.md](MANUAL_ANALYSES.md) says what each needs and gives templates for the input tables.", "", "| Analysis | Runs | Why a run does not start it |", "|---|---|---|"]
    for name, (how, why) in sorted(WIRING.items()):
        lines.append(f"| `{name}` | {'in stage 6' if how == 'stage6' else 'on request'} | {why or ''} |")
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results-dir")
    ap.add_argument("--data-dir")
    ap.add_argument("--scores")
    ap.add_argument("--sample-sheet")
    ap.add_argument("--ledger")
    ap.add_argument("--only", help="comma-separated analyses to run")
    ap.add_argument("--skip", default="", help="comma-separated analyses to leave out")
    ap.add_argument("--max-plasmids", type=int, default=400)
    ap.add_argument("--axiom-trials", type=int, default=500)
    ap.add_argument("--timeout", type=int, default=1800, help="seconds one step may take")
    ap.add_argument("--out", help="status table (default <results>/benchmark.plan_analyses.tsv)")
    ap.add_argument("--write-doc", action="store_true", help="write docs/PLAN_WIRING.md")
    ap.add_argument("--list", action="store_true", help="print how each plan analysis runs, and why the manual ones do not")
    args = ap.parse_args(argv)
    if args.write_doc:
        with open((HERE.parent / "docs" / "PLAN_WIRING.md"), "w", encoding="utf-8", newline="\n") as _fh:
            _fh.write(render_wiring())
        print("wrote docs/PLAN_WIRING.md")
        return 0
    if args.list:
        for name, (how, why) in sorted(WIRING.items()):
            print(f"{name}\t{how}\t{why}")
        return 0
    if not args.results_dir or not args.scores:
        print("--results-dir and --scores are required", file=sys.stderr)
        return 2
    c = Context(args)
    wanted = {x.strip() for x in args.only.split(",")} if args.only else None
    skipped = {x.strip() for x in args.skip.split(",") if x.strip()}
    rows = []
    for name, plan in recipes(c):
        if (wanted and name not in wanted) or name in skipped:
            continue
        rows.append(run_one(name, plan, args.timeout))
        c.status[name] = rows[-1]["status"]
        if rows[-1]["status"] == "ran":
            for output in rows[-1]["outputs"].split(";"):
                add_track(c.R / output, c.tracks)
        print(f"[plan_analyses] {name}: {rows[-1]['status']}" + (f" ({rows[-1]['reason']})" if rows[-1]["reason"] else ""))
    if c.work.is_dir():
        import shutil
        shutil.rmtree(c.work, ignore_errors=True)
    out = args.out or str(c.R / "benchmark.plan_analyses.tsv")
    with open(out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"[plan_analyses] {sum(r['status'] == 'ran' for r in rows)} ran, {sum(r['status'] == 'skipped' for r in rows)} skipped, {sum(r['status'] == 'failed' for r in rows)} failed -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
