#!/usr/bin/env python3
"""
report_help_text.py -- the words behind the "?" help button on every section and tab of the HTML report.

One entry per section id and per tab (panel) id. Each entry answers the same six questions, in plain language for a reader who is not a specialist:

  plain    what this shows, in one or two plain sentences (what question it answers)
  data     the data it uses
  how      how the numbers were made (the method)
  read     how to read it: what a high or low value, a bar, a colour or a row means
  why      why it matters: what it tells you, what decision it informs
  careful  what to keep in mind: the limits and the usual misreadings

Terms used throughout (they are also in the Keys section): "truth" is the complete, trusted reference assembly of an isolate; a "tool" is one plasmid-reconstruction
method; a "track" is one kind of input (short-read, long-read or hybrid) and tracks are never mixed; "F1" is one number that balances precision (how much of what the
tool called plasmid really is plasmid) and recall (how much of the real plasmid the tool found), from 0 (nothing right) to 1 (perfect); "CPRR" is the share of truth
plasmids a tool reconstructed correctly.

Entries are checked by test/test_report_help.py: every section and tab of the demo report has one, and every entry fills all six fields. Add an entry here when a section
or tab is added; the build leaves a section without an entry without a button, and the test names it.

Standard library only.
"""

FIELDS = (("plain", "In plain words"), ("data", "Data used"), ("how", "How it was made"), ("read", "How to read it"), ("why", "Why it matters"),
          ("careful", "Keep in mind"))


def H(plain, data, how, read, why, careful):
    return {"plain": plain, "data": data, "how": how, "read": read, "why": why, "careful": careful}


HELP = {
    "ev-reconstruction": H(
        "How far each plasmid was reconstructed and what went wrong when it was not.",
        "The correctness ladder and the failure-cause tables of stage 6.",
        "Levels run from L0 (lowest) to L4; counts of causes are counts of rows. A cause is tagged only when its evidence is there.",
        "Select a coloured cell or a plasmid name to open it on the plasmid map. Highlight a tool with the filter.",
        "Two tools with the same average can fail in different ways, and the way matters for what can be trusted.",
        "Causes are inferred, not proven, and can overlap."),
    "bins": H(
        "For every predicted bin, whether its content is what a self-replicating plasmid would hold and whether its contigs belong together.",
        "The per-bin check tables written by plasbench analysis bin-scorecard (replicon, mobility, maintenance genes, chromosomal markers, copy number, structure).",
        "One row per bin and one column per check. A flag asks for a look; 'not measured' means the evidence was not there, which is not a pass. Select a row to open its contigs and figures.",
        "Use it to decide which bins to inspect by hand, or to see why a tool's bin looks merged or incomplete.",
        "A bin can score well on every rule and still be wrong, and a real plasmid can trip one, so the checks point at bins to read, not bins to drop.",
        "The thresholds are a checklist's numbers, not fitted; nothing here changes a score, a rank or a recommendation."),
    "bins-truth": H(
        "How each check behaves against the reference, where the isolate has one.",
        "The bin-check tables joined to the per-plasmid truth, for isolates that have a reference. The reference is read after the checks are made.",
        "Each check is set against whether its bin matched a true plasmid. A check that flags true and false bins alike separates nothing.",
        "Read it to see which checks are worth trusting before you use them on an isolate with no reference.",
        "A check that sounds biological may still fail to tell a correct bin from a chimera on real data.",
        "Only isolates with a reference appear; a small count makes every rate loose."),
    "bins-thresholds": H(
        "Where each numeric threshold sits among the values this cohort produced.",
        "A sweep of every numeric threshold over the bin-check values of this run, written by the calibration step.",
        "Each curve shows how the flags change as one threshold moves; the marked value is the one in use.",
        "Use it to see whether a threshold sits in a steep part of the curve, where a small change flips many bins.",
        "A threshold in a steep part of the curve makes the flags depend on an arbitrary number.",
        "A curve to read, not a setting: nothing here changes a threshold, and a sweep needs isolates with a reference."),
    "bins-provenance": H(
        "What produced these checks: program versions, the rules and their hashes, and what could not be measured.",
        "The provenance records the bin-check step writes beside its tables.",
        "Versions and hashes identify the rules used; 'not measured' lists each check that lacked its input and why.",
        "Use it to confirm two runs used the same rules before comparing their flags.",
        "Flags from different rule versions are not comparable.",
        "It records what ran, not whether the result is right."),
    "rel-overview": H(
        "What the evaluation-side models can and cannot say yet, and how far each one is from the evidence it needs.",
        "The model tables and cards stage 6 writes, the gates in config/model_gates.tsv and, when the run was split, batches/state.json.",
        "Each bar counts what the card recorded (clusters, or held-out units for the conformal gate) against the gate. A model below its gate is withheld and says why; a model that has not been run says which command runs it.",
        "A full bar means the gate is met, not that the model is right. 'Not measured' means the card does not hold the count, which is not zero.",
        "A number from a model fitted on too few independent plasmids would look as sure as one from many, so the page shows the evidence first.",
        "Gates are fixed in advance but untested on real data; nothing here changes a score, a rank or a recommendation."),
    "wb-overview": H(
        "Which PEFR, posterior-graph and model tables the run wrote, where each is drawn, and a selection that every panel of the view follows.",
        "The benchmark.pefr_*.tsv, benchmark.posterior_*.tsv and model tables stage 6 writes, counted and listed against config/workbench_wiring.tsv.",
        "Each row is one table: its row count, whether it is drawn here, in the Reliability and models view, or still planned. Pick an isolate or a tool in the bar and the marks and rows that do not match dim or hide; click a row to see its source in the drawer.",
        "A table marked not run was not written, which is not the same as an empty result. Planned names the work package that draws it; every row is in the Artifact explorer meanwhile.",
        "Evidence spread over many tables is hard to audit; one board shows at a glance what exists and what is still undrawn.",
        "The view describes evidence; it never scores, ranks or recommends, and the browser recomputes nothing."),
    "rel-cards": H(
        "The exact recipe behind every model output: algorithm, parameters, seeds, how it ended and what it read.",
        "The benchmark.<name>.card.json file each model writes beside its tables.",
        "Each card lists its parameters, strata, gates and the SHA-256 of every input, so a reader can rerun it and compare hashes.",
        "Copy a hash and compare it with the one printed by your own run; a mismatch means a different input.",
        "A number that cannot be rerun from its inputs cannot be checked.",
        "A card says how a table was made, not that its conclusions hold."),
    "rel-calibration": H(
        "Whether a probability of 0.8 means 80% of such contigs are plasmid.",
        "The calibrated contig probabilities joined to the truth label, and the score and tier calibration tables.",
        "An isotonic fit of the observed plasmid share against the calibrated probability, plus ten equal bins with their Wilson intervals.",
        "A curve on the diagonal matches what happened; below it the probability is over-confident. Each chart has its table.",
        "A probability that does not match reality misleads everyone who uses it as a threshold.",
        "Only contigs with a truth label are drawn, so it exists for isolates with a reference; a blank is never a zero."),
    "rel-conformal": H(
        "How often the stated reliability held on contigs the model had not seen.",
        "The conformal coverage and per-unit risk tables.",
        "Observed coverage per stratum with a 1.96 standard error band, beside the nominal level; the gate counts held-out units.",
        "A band that includes the dashed line is consistent with the nominal level. A withheld stratum shows its reason.",
        "A reliability claim is only as good as the held-out evidence under it.",
        "The coverage chart design is exploratory: no published convention was found. It says reliability, not guaranteed precision."),
    "rel-consensus": H(
        "How good each kind of evidence is without a reference, and which kinds repeat each other.",
        "The latent-class tool, contig and pair tables.",
        "Sensitivity and specificity of each evidence family are estimated from how the families agree, and excess agreement between pairs is tested.",
        "Up and to the left of the diagonal is better. A red cell means two families are not independent votes.",
        "Counting two copies of the same evidence as two votes overstates confidence.",
        "The estimates rest on an assumption of conditional independence that the pair table tests but cannot prove."),
    "rel-repeats": H(
        "What the read depth says about how many times each molecule carries a repeat.",
        "The repeat multiplicity and alternatives tables.",
        "Non-negative integer assignments are searched for those that fit the depth; every one within the limit is kept.",
        "A single mark means the depth fixes the count; a wide bar or several close alternatives mean it does not.",
        "A repeat copied on two plasmids cannot be placed by assembly alone.",
        "Depth is noisy and GC dependent; an assignment that fits is not proof it is the true one."),
    "rel-ablation": H(
        "What each added piece of the scoring adds over the baseline.",
        "The model ablation tables.",
        "Each arm is scored on the same contigs; its F1 difference from the baseline has a cluster bootstrap interval.",
        "An interval that includes zero means no measured gain. The genus matrix shows where an arm fails.",
        "A piece that adds nothing, or hurts in one genus, should not be trusted on faith.",
        "Arms are compared on the isolates that have a truth label, which may not match yours."),
    "rel-features": H(
        "Whether a richer model beats the simple ridge model on held-out groups.",
        "The feature-model comparison and per-unit prediction tables.",
        "Each model is fitted out of fold with whole groups held out; the AUC difference from ridge has an interval.",
        "An interval that includes zero is no measured gain; points on the diagonal are units both models treat alike.",
        "A more complex model is only worth its cost if it wins on data it has not seen.",
        "With few groups the intervals are wide; a withheld model shows its reason."),
    "rel-exact": H(
        "The registered dissimilarity beside the exact one.",
        "The exact dissimilarity table.",
        "The registered scorer caps its search on large graphs; this runs the search exactly and reports both.",
        "On the diagonal the capped search found the best value; below it the exact value is lower.",
        "It shows how much the cap could matter.",
        "It changes no score: the registered value stays the one in scores.tsv."),
    "ev-amr": H(
        "Where the resistance genes of the true plasmids ended up in each tool's output.",
        "The resistance placement table (benchmark.amr_placement.tsv).",
        "Each true gene copy is correct, on a wrong plasmid, on a shared contig, unassigned or not recovered, as the table counts it.",
        "Read each bar as the split of all true copies. The gene-class chart and table show co-location and flanking context.",
        "Finding a gene is not the same as knowing which plasmid carries it.",
        "A bar describes how sequence was classified, not a movement of DNA."),
    "ev-difficulty": H(
        "Which plasmids are hard, how independent the truth is, and whether performance carries over to what a tool has not met.",
        "The difficulty model, lineage, generalisation, deposition-date, baseline-skill, held-out and hypothesis tables stage 6 writes.",
        "Each chart draws the table under it. A model, band or group with too little evidence is withheld rather than drawn.",
        "A coefficient above zero goes with recovery, below zero with failure. Highlight a tool with the filter.",
        "A score from a few closely related plasmids says little about the next one.",
        "Associations in this run's plasmids; none of it is a registered result."),
    "ev-calibration": H(
        "Whether the probability a tool gives can be used to decide what to act on.",
        "The selective prediction table and its risk-coverage points (benchmark.selective_prediction*.tsv).",
        "Records are taken from the most to the least confident; precision is the share of what has been accepted that is plasmid.",
        "A line that stays high further to the right lets more sequence be used. The slider only moves the reference line.",
        "A confident wrong call is worse than an admitted doubt.",
        "Only tools that give a probability appear; a missing tool is not a tool that failed."),
    "ev-robustness": H(
        "What happens to a tool's answer when its input is rearranged, damaged or swapped.",
        "The metamorphic, defect-injection, arm-comparison, graph and interval-coverage tables, when those experiments were run.",
        "These are deliberate experiments on changed inputs, kept apart from the measured results on the real run.",
        "Read the grids cell by cell; the table under each gives the numbers behind a cell.",
        "A result that changes when nothing biological changed is not a result to build on.",
        "Most of these need their own command; a panel with no table says which."),
    "ev-cost": H(
        "What each tool needs to run, beside what it achieved.",
        "The cost-accuracy and cost-estimate tables.",
        "Thread-hours and memory are recorded from the run; money and carbon come from the stated profile's prices and factors.",
        "On the scatter, up and to the left is better. The memory slider only moves a reference line.",
        "A method that does not fit the computer in front of you is not an option there.",
        "Runtime depends on the hardware; the peak of temporary files is not sampled."),
    "ev-design": H(
        "What the metrics guarantee, what each tool is, and which isolate would add most.",
        "The metric axiom checks, tool cards and adaptive-design table.",
        "An axiom is checked on random trials; one counterexample is enough to mark it violated.",
        "Open the table under the grid for the counterexample of a violated cell.",
        "A ranking is only as trustworthy as the measure behind it.",
        "A property satisfied in the trials run is not a proof."),
    "ev-graph": H(
        "What the assembly graph looks like around one truth plasmid.",
        "Each isolate's assembly_graph.gfa, its contigs and their alignment to the reference, the annotated features and the tools' plasmid records.",
        "A segment is labelled only when a contig with the same sequence aligns to a truth molecule; the layout follows link distance and segment name.",
        "Choose a plasmid. Blue segments carry it, orange another plasmid, grey the chromosome, white are unlabelled. A dashed ring is a dead end.",
        "A plasmid tangled with repeats or the chromosome is hard for every tool.",
        "Only nearby segments are drawn, and an unlabelled segment is not evidence of anything."),
    "ev-epidemiology": H(
        "Whether plasmids that are close in truth are still close after reconstruction, and keep their labels.",
        "The epidemiological fidelity, distance-pair, class agreement and outbreak linkage tables.",
        "Distances are k-mer distances; a plasmid with no matching reconstruction is counted as unmatched and left out of the pairs.",
        "On the scatter, a point on the dashed line kept its distance. Highlight a tool with the filter.",
        "A surveillance conclusion rests on these relationships, not on base-level scores.",
        "Descriptive; with few matched plasmids no correlation is shown."),
    "ev-ranking": H(
        "How sure this run can be about the order of the tools.",
        "The rank posteriors (irt_rank), the paired equivalence table and the isolate difficulty table that stage 6 writes, one card per analysis track.",
        "Python draws the numbers in those tables; nothing is scored in the browser. A group with too few independent study clusters is hatched and shows no rank, interval or verdict.",
        "Read a dot's area as the share of posterior draws at that rank. Filter by track, or highlight a tool. Each chart has its table under it.",
        "A leader that is only ahead on average may not be ahead once isolate difficulty and shared studies are counted.",
        "Exploratory and not registered. A tie inside the margin is not proof that two tools are equal."),
    "ev-truth": H(
        "How much of each result rests on truth that is in doubt.",
        "The truth ledger, the truth-uncertainty tables, the robustness variants and the boundary classes, when the run has them.",
        "Each score is recomputed by stage 6 under other readings of the truth; this view only draws the resulting ranges and shares.",
        "A wide range means the score depends on contested replicons. A share of readings says how often one tool stays above another across them.",
        "A conclusion that changes with a defensible change of truth is not a conclusion about the tools.",
        "A range over truth readings is a sensitivity range, not a confidence interval, and a share of readings is not a probability."),
    "evidence-board": H(
        "What this run can and cannot support, in one place, before any ranking.",
        "The run's scores, the reference tier of each isolate, the record of which gold-standard analyses ran (benchmark.plan_analyses.tsv), the claim tiers and the claims ledger.",
        "Nothing is computed: rows are read from those tables. Each analysis gets one state: available, exploratory, underpowered, not applicable, unavailable, failed, withheld or invalid.",
        "Filter by state or claim tier. Select a row to see its sources. A missing result shows why, and the command that would produce it.",
        "A reader can tell an analysis that found nothing from one that never ran, and can see how far each number may be trusted.",
        "A claim tier is the most an analysis could show, not proof that it does. Exploratory results are not registered."),
    # ------------------------------------------------------------------ Overview
    "summary": H(
        "The one-screen answer: how many methods and isolates were compared, which method leads, and what to look at first.",
        "Everything on this page is taken from the other sections of this report; nothing new is measured here.",
        "The headline numbers are counted from the run. The leading method is the one with the highest ranking score in the leaderboard. Each method gets a letter grade "
        "from four parts: base F1, plasmid recall, how little chromosome it wrongly calls plasmid, and how many runs completed.",
        "Start with 'Start here'. A grade A-E is a quick label; open the leaderboard for the actual numbers. The matrix shows, for each real plasmid and each tool, how much "
        "of that plasmid the tool covered.",
        "It tells you where to look and whether the result is solid enough to act on. It is the entry point, not a second source: every figure is repeated, in full, below.",
        "A grade is an opinion built from the stated weights, not a standard. The leader is only the leader on this cohort and this track."),
    "leaderboard": H(
        "The ranking of reconstruction methods: which tool recovered plasmids best on this cohort.",
        "Scores of every tool on every isolate, compared with the complete reference assembly (the truth).",
        "Tools are ranked separately for each track and task, never mixed. On the short-read track the ranking score is length-weighted binning F1; on long-read and hybrid "
        "tracks it is the share of truth plasmids reconstructed correctly (CPRR).",
        "Higher is better. Rank 1 leads. Read the interval and the 'significant vs runner-up' column before treating a gap as real.",
        "It answers the main question of the benchmark: which method to trust to rebuild plasmids from a given kind of data.",
        "A top rank on this cohort is not proof that a tool is right for every isolate. A failed run on an isolate that has plasmids counts as zero."),
    "leaderboard-main": H(
        "The full ranking table, one row per tool.",
        "Per-isolate scores of tools whose output is a set of per-plasmid units (binners and reassemblers) against the reference.",
        "The ranking score is computed per isolate and averaged. Plasmid recall counts every real plasmid equally, so one huge plasmid cannot dominate. 'Perfect' means "
        "everything found and nothing extra; 'strict' also forbids ambiguous bases.",
        "Compare the ranking score first, then precision (is what it called plasmid really plasmid?) and recall (did it find the plasmid?). The 95% interval shows the "
        "uncertainty.",
        "Shows who is best and how the leader wins: by finding more, or by being more careful.",
        "With few isolates the interval is wide and ranks can swap. Columns marked 'not computed' were not available for this run. If a banner says the primary "
        "analysis is unavailable, no reference met the requirement and this table is provisional, not the headline."),
    "chart": H(
        "The ranking as bars: precision, recall and F1 for each tool.",
        "The same scores as the ranking table.",
        "Each bar is a tool's average over isolates. Green is precision, amber is recall, dark green is F1; the bar length runs from 0 to 1.",
        "A long dark-green bar is good. A tool with high precision but low recall is cautious and misses plasmids; the opposite over-calls.",
        "A quick picture of the trade-off each tool makes.",
        "Averages hide isolates where the tool did badly; use the figures for the spread."),
    "robustness": H(
        "How far the ranking can be trusted: the checks behind the headline and the paired tests between tools.",
        "The same scores as the ranking, re-examined on shared samples and in pairs.",
        "Tools are compared on the isolates they all have, and paired differences are tested, grouping isolates that come from the same study so they are not counted twice.",
        "Look for gaps that are large and clearly different from chance.",
        "Tells you whether 'A beats B' is a real difference or noise.",
        "These checks never change the ranking; they add or remove confidence in it."),
    "robustness-main": H(
        "A set of checks on how solid each headline number is.",
        "Scores on the isolates all ranked tools share, and the number of independent studies behind them.",
        "Every tool is ranked on the same shared isolates. Isolates from one study are grouped into one 'independent cluster' because they are not independent evidence. "
        "Strict precision, recall ceiling and database overlap are extra safeguards.",
        "'Ranked on' says how many isolates the number rests on; 'independent clusters' says how many separate studies. Small numbers mean weak evidence.",
        "Shows whether the result rests on enough independent data.",
        "These columns are not the ranking score: mean base F1 here is a different, simpler measure. The last four columns show the predicted sequence that precision does not charge "
        "(unmapped, off-truth, and with an alternative placement) and how much precision would fall if unmapped bases counted."),
    "statistics": H(
        "Tool-against-tool tests: is the difference between two tools bigger than chance?",
        "Scores of both tools on the isolates they share.",
        "For each pair the difference (A minus B) is averaged, with a confidence interval and permutation and Wilcoxon p-values. Whole studies are resampled together when "
        "the sample sheet records them. Holm adjustment corrects for making many comparisons.",
        "A small adjusted p-value and an interval that excludes zero point to a real difference. 'Equivalent within delta' means the tools are practically the same.",
        "Stops you from over-reading small gaps.",
        "With fewer than six independent units (studies, not isolates) a test is 'not estimated': five units can never reach p below 0.05. The 'Permutation test' column says "
        "whether the p-value is exact or an estimate and the smallest p it could ever report; 'underpowered' means the data cannot show significance whatever the effect. "
        "A p-value says a difference is unlikely to be chance, not that it matters in practice."),
    "metadata": H(
        "What was run: the folder, the cohort, when the report was made, which inputs were used, and which analyses were not run.",
        "The run's own records (manifest, execution status and the files it wrote).",
        "Read straight from the run's manifest and output folder; the 'not run' list names every analysis that was skipped and why.",
        "Use it to confirm you are looking at the run you expect, and to see what is missing.",
        "Lets a reader reproduce or audit the run, and shows gaps honestly instead of hiding them.",
        "An analysis listed as not run is not a failure of the tools; it simply was not switched on or lacked its input."),
    # ------------------------------------------------------------------ Recommendation
    "recommendations": H(
        "Which reconstruction method to use where. This is advice for choosing, not the ranking.",
        "Per-isolate scores grouped by organism, plasmid size, read depth and resistance genes.",
        "A tool is recommended for a group only when enough isolates support it. The choice weighs accuracy first, then failure rate, structure checks, runtime and memory. A failed run on an isolate that has plasmids counts as zero accuracy.",
        "'Primary' is the first choice for that group; the reason column says why. A group with too little data gets no recommendation.",
        "Turns the benchmark into a practical choice for a real laboratory.",
        "Only reconstruction tools are compared here, never classifiers. The advice is only as good as the cohort behind it."),
    "recommendations-main": H(
        "The recommendation table: the suggested method for each group of isolates.",
        "Scores of reconstruction tools in each group (organism, size, depth, resistance).",
        "A multi-objective choice that is gated by evidence: groups with too few isolates are withheld, not guessed.",
        "Find your situation in the 'Group' column and read the primary method and its reason.",
        "It informs which tool to run on a new isolate that looks like one of these groups.",
        "It is advisory. A recommendation is not proof that any individual predicted plasmid is right."),
    "stratified": H(
        "The evidence behind each recommendation, group by group.",
        "Per-tool scores inside each organism, size, depth or resistance group.",
        "Coverage (how many isolates in the group the tool was scored on) and mean F1 are tabulated, and the evidence gate decides whether a recommendation is allowed.",
        "Look at coverage and the number of samples first; a high score on two isolates means little.",
        "Shows whether a recommendation stands on enough data.",
        "It never changes the leaderboard."),
    "selected": H(
        "For each isolate, the reconstruction chosen as the best candidate, with the evidence for it and a warning when it needs checking.",
        "The tool outputs that were already produced and the comparison with the reference.",
        "The selected output is the retained file from the completed run; downloading it does not re-run anything. The confidence line lists the reasons for caution.",
        "Read 'Why this selection needs review' before using a sequence.",
        "Helps a user pick a sequence and see how far to trust it.",
        "A benchmark-validated candidate is still a prediction. Confirm important plasmids with long reads."),
    "recommender-eval": H(
        "A research check: does choosing a tool per isolate really beat always using the single best tool?",
        "Scores of each tool of the recommended task on each isolate, with each study held out in turn.",
        "The recommender is trained without a study and tested on it (leave-one-study-out). Regret is how much F1 is lost against the best tool for that isolate.",
        "The verdict line says whether per-isolate choice helps or whether to simply use the leaderboard.",
        "Guards against recommendations that look clever but add nothing.",
        "This is method research, not the benchmark result. It is closed by default."),
    "recommender-eval-main": H(
        "The verdict and numbers for per-isolate selection.",
        "Held-out isolates and the single best tool.",
        "Regret = best tool's F1 minus the recommended tool's F1. Gap closed = how much of the single-best tool's regret the recommender removes. If the possible gain is tiny, "
        "the verdict is 'use the leaderboard'.",
        "Lower regret is better; a gap closed near 100% means the recommender is close to ideal.",
        "Says whether a per-isolate recommender is worth using.",
        "With few isolates the verdict is weak evidence."),
    "taxon-transfer": H(
        "Does the advice still work on organisms the recommender never saw?",
        "Isolates grouped by genus or phylum, each left out in turn.",
        "The recommender is built without one genus or phylum and tested on it; isolates without a taxon are counted, not dropped.",
        "Low regret on unseen groups means the advice transfers.",
        "Shows how far a recommendation can be trusted for a new organism.",
        "Holdout isolates stay locked until they are evaluated once on purpose."),
    "validation": H(
        "Does the advice still work on studies it was not built from?",
        "Isolates grouped by source study.",
        "For each study, the method is chosen from all other studies and judged only on that study.",
        "'Withheld' means there are not enough independent studies yet; it is not a failure.",
        "The fairest test of whether a recommendation generalises.",
        "A cohort with few studies cannot show this well."),
    # ------------------------------------------------------------------ Figures
    "fig-forest": H(
        "Do tools do better or worse on some kinds of isolate (species, plasmid size, reference quality) than on average?",
        "The share of plasmids reconstructed correctly (CPRR) per isolate, grouped.",
        "Each row is a group; the square is the group's CPRR minus the tool's overall CPRR, the line is its 95% interval. The diamond is the overall value.",
        "A square left of the dashed line is worse than the tool's average; right is better. A line crossing the dashed line means no clear difference.",
        "Shows where a tool is strong or weak, which an overall average hides.",
        "Groups with few plasmids have long lines; read them as hints."),
    "fig-distributions": H(
        "How the results spread across isolates, not just the average.",
        "One CPRR value per isolate and tool.",
        "Each point is one isolate. Violins or boxes show where most isolates sit; points show the individuals.",
        "A tool with a tall thin shape near 1 is consistently good; a wide shape is erratic.",
        "Two tools with the same average can behave very differently; this shows it.",
        "Groups with fewer than the minimum isolates are drawn as points only."),
    "fig-heatmap": H(
        "Every tool against every metric on one grid.",
        "The scorecard metrics and the leaderboard metrics, per tool and track.",
        "Each cell shows the value; colour runs from poor to good, with lower-is-better metrics flipped so bright always means good.",
        "Scan rows for an all-bright tool and columns for a metric nobody does well.",
        "A fast overview of strengths and weaknesses across families of metrics.",
        "Colours are relative within a column unless you choose raw values; gaps ('not measured') are not zeros."),
    "fig-radar": H(
        "Each tool's strengths and weaknesses as one shape, per analysis track.",
        "The same numbers as the tool heatmap: accuracy, recovery, reconstruction, structure, verified sequence, efficiency and reliability.",
        "One axis per question, 0 at the centre and 1 at the rim; a polygon joins a tool's values. Runtime is drawn as its scorecard score over 100. The S / M / L buttons change the tile size; click or press Enter on a tile for its panel.",
        "A tool that reaches far on every axis is strong all round; a dent shows where it is weak.",
        "Shows trade-offs, for example a fast tool that reconstructs little, that a single ranking hides.",
        "An axis that is not available is skipped, never drawn as zero. Polygon area is not a score and ranks nothing; the table beneath is the record."),
    "fig-complexity": H(
        "Whether harder isolates are harder for every tool.",
        "Each tool's base F1 on each isolate, against characteristics of the isolates: plasmids in the truth, repeat content, contigs and read depth.",
        "One point per tool and isolate in a small chart for each characteristic, with the rank correlation per tool underneath.",
        "A downward slope shows a tool struggling as the characteristic grows; a flat cloud shows it does not matter for that tool.",
        "Explains low scores by the kind of isolate, and shows which characteristics could be known in advance.",
        "Each chart says whether the characteristic is knowable without a reference or needs it. With few isolates the correlation is a description, not evidence of cause; under five isolates it is not computed."),
    "fig-facets": H(
        "How each tool performs under each condition at once: sequencing depth, species, reference tier, plasmid size and more.",
        "Per-isolate scores (precision, recall, F1, CPRR) from the score table, and per-plasmid results (recovered, CPRR correct, completeness) when the per-sample folders are present; the strata come from the sample sheet, the reference tiers and the truth tables.",
        "Columns are tools, rows are conditions nested in blocks (you choose both from the strata the data record), and each panel is one metric on one shared 0 to 1 colour scale. A cell is the mean (or, for CPRR and recovered share, the pooled share) over the isolates or plasmids in it, and shows its n.",
        "Brighter is better. A hatched cell has fewer than three units: it is labelled with its n and should not be read as a result. A dashed empty cell has no data (never zero). Click a cell to list the isolates or plasmids in it, their values, a strip plot and the interval.",
        "Shows where a tool is strong or weak across conditions, which one overall ranking number hides, and which conditions are too thinly covered to say.",
        "Cells hold few units in a small run. The interval for a mean is the range of the units, not a confidence interval; for a share it is a Wilson interval over plasmids, not cluster-aware. Conditions are not controlled: depth and species can be confounded with study. The table under the figure holds every cell."),
    "fig-presence": H(
        "Which resistance genes, replicon types, mobility types and other features each truth plasmid carries, and whether each tool recovered it.",
        "The truth annotation tables of each sample (resistance genes, replicon and mobility features, other annotated gene classes) and, for the tool overlay, the per-plasmid results of each tool.",
        "Plasmids are clustered on the features they carry (Jaccard distance, average linkage, deterministic). Bars above each block give the share of annotated plasmids that carry the feature, with n. Choosing a tool colours each present feature by that tool's real outcome on the plasmid.",
        "Blue is present, blank is annotated and absent, hatched is not annotated (different from absent). With a tool chosen: solid is recovered, striped partly recovered, hollow red outline missed. Click a plasmid row or a feature column for its details.",
        "Shows whether recovery depends on what a plasmid carries, for example whether a tool misses plasmids with a given resistance gene or replicon type.",
        "Only features an annotation table lists appear; nothing is inferred. Prevalence is among plasmids annotated for that block. The clustering is a visual aid, not a phylogeny. Few plasmids give wide intervals; the table under the figure holds every plasmid."),
    "fig-decision": H(
        "What a reader needs before choosing a tool: whether one tool is really better than another, what accuracy costs, where each tool fails, what it does to each plasmid, and how far the references can be trusted.",
        "The paired comparisons, the decision summary, the per-plasmid results with the sample sheet, the plasmid outcome counts of the leaderboard and the truth provenance table of this run.",
        "Six drawings, each repeated as numbers under it. Differences are paired over shared isolates with intervals that resample whole studies; the trade-off drawing plots the endpoint against median runtime with failure rate as marker size; the profile drawing shows, for each tool, the share of shared isolates on which it is within a margin of the best tool (a curve that starts high and rises fast is consistently near the best); the grids count recovered plasmids by size class and species; the bars split every truth plasmid into perfect, fragmented, merged, both, partial or missed; the evidence bars count reference groups and recorded evidence.",
        "In the differences, a blue interval that excludes zero is a separated pair; grey is not separated. In the trade-off drawing an outlined tool is not beaten on endpoint, failures and runtime together. Hatched grid cells have fewer than five plasmids. A tool with a long bar of missed or merged plasmids has a different problem from one with many fragmented ones.",
        "Shows what a single ranking hides: how sure a difference is, what is given up for accuracy, and in which conditions a tool is not to be trusted.",
        "Nothing here ranks anything; ranks and tests come from the leaderboard. Runtimes compare only within one machine and one set of resource settings. A pair or cell with few clusters or plasmids is thin evidence, and a drawing that lacks its input says so instead of showing zero.",
    ),
    "fig-pr": H(
        "The trade-off between finding plasmid sequence (recall) and not calling chromosome by mistake (precision).",
        "Plasmid bases recovered and falsely called, from tools that write a score for each call.",
        "A curve is drawn by moving a score threshold; tools without a score show their single operating point.",
        "The closer a line is to the top-right corner, the better.",
        "Shows how a tool behaves if you make it stricter or looser.",
        "If no tool wrote a curve file for a track, the figure says so and nothing is drawn."),
    "compare-table": H(
        "A chart per question that compares the tools, with the full grid of every metric folded under it. Click any mark for the detail behind it.",
        "The same numbers as the plain table folded under it (kept, under 'Table'), plus the per-isolate values from the scores table where the run has them.",
        "Each chart row is one metric and each numbered dot is one tool, on one axis for the whole row (shares run from 0 to 1). A ring and a star mark the best tool, using the direction in the metric registry "
        "(higher or lower is better); tied tools share a rank. A whisker is the interval where the run has one. 'Heatmap' shows the same rows as shaded cells (worst red, median white, best blue), shaded by rank and not by raw value.",
        "Click a mark, a metric or a tool: a drawer opens under the chart with the exact value, the interval, n, the evidence tier and the isolates behind it, with a link to the full table row. "
        "Tick or untick a tool chip to filter; arrow keys move between marks, Enter opens, Escape closes. 'All N metrics' opens the full grid with its sort, filter, heatmap, group and CSV controls. "
        "A hatched cell or a dash was not assessed: it is never shaded and never zero. An information mark says why a row is not ranked (no direction defined, fewer than two tools assessed, or all tied); "
        "with one tool the values are drawn on a fixed scale and not ranked.",
        "It shows quickly which tool leads on which question, and which isolates drive a value, without leaving the page.",
        "Position and rank compare tools within one row of one table, so they are not comparable across rows, tracks or tasks. With few isolates a spread is a description, not evidence of a difference. "
        "Rank hides how far apart two tools are: read the values. Hiding a tool re-ranks the rows among the tools still shown."),
    "fig-ladder": H(
        "A map of how this benchmark scores a result, from raw contigs to a verified plasmid.",
        "No data; it explains the five scoring steps.",
        "Five steps: contigs, binning, ordering and orientation, the reconstructed plasmid, and checking against the reference. Each step lists the score that judges it.",
        "Click a step to see which report sections cover it.",
        "Helps a newcomer see what each score actually measures.",
        "It is a guide; the numbers are in the sections it links to."),
    "fig-landscape": H(
        "A 3D view of how accurate, how complete and how structurally faithful each result is, all at once.",
        "Per-run accuracy, completeness and structure scores.",
        "Each point is one tool on one isolate (or a tool average): across = accuracy, depth = completeness, up = structure. Structure is estimated from alignments and is "
        "not independently validated.",
        "Points near the far top corner are best on all three. Drag to rotate.",
        "Shows trade-offs, for example a tool that is accurate but incomplete.",
        "The axes are metrics, not a physical shape. A run missing any axis is listed, never drawn at zero."),
    "enterprise": H(
        "An interactive dashboard of the same results with filters, a heatmap and drill-downs.",
        "This run's measured results (nothing else).",
        "It draws the existing results in its own frame, so values never measured show 'not measured' rather than 0.",
        "Use the filters to narrow isolates, then click a cell to see the plasmid.",
        "Lets you explore without reading every table.",
        "It repeats information found elsewhere and is optional."),
    # ------------------------------------------------------------------ Plasmid maps
    "plasmid-maps": H(
        "Pictures of each real plasmid with what every tool recovered.",
        "Reference plasmid sequences and annotations, and the alignments of each tool's output.",
        "A circular map per plasmid: genes on the outside, one ring per tool showing which parts it covered, plus structure and GC content.",
        "A solid ring means the tool covered that part. Gaps mean missing parts. Hover for details.",
        "Lets you see where and how a tool failed, not just a score.",
        "A map shows coverage, not proof that the plasmid was joined in the right order."),
    "plasmid-maps-main": H(
        "The interactive maps.",
        "Truth plasmids, annotated genes and each tool's alignments.",
        "Choose a sample and plasmid. Outer ring: genes; tool rings: covered regions; markers: structural events.",
        "Click anything to open its detail tab.",
        "Shows exactly which parts of a plasmid were rebuilt.",
        "Plasmids over the size limit are shown as a note, not a map."),
    "per-plasmid-detail": H(
        "A table with one row for every real plasmid and every tool.",
        "Coverage, outcome class and bin for each plasmid and tool.",
        "Taken from the per-plasmid outputs; filter by sample, tool, outcome or repeat content.",
        "Outcome classes say whether a plasmid was recovered perfectly, split, merged or missed.",
        "Answers 'which plasmids did this tool get?' directly.",
        "Without JavaScript every row is shown."),
    "evidence-explorer": H(
        "A close-up of one truth plasmid: alignments, structural calls and annotation.",
        "Alignment blocks, structural calls and bin relationships from this run.",
        "Loaded only when opened. Identity and mapping quality are measured; read depth is not computed, so it reads 'not measured'.",
        "Pick a plasmid, then step through tools and regions.",
        "For checking a specific result in detail.",
        "It is large; use the Load now button if it has not opened."),
    "amr-placement": H(
        "Did each tool put antibiotic-resistance genes on the right plasmid?",
        "A curated list of resistance gene positions on the reference plasmids.",
        "Each gene copy is matched by position. Level 2: the bin holding it is matched to the gene's own plasmid. Level 1: it shares a replicon type. Shared or unassigned "
        "contigs form their own category.",
        "More genes at Level 2 is better. A gene on the wrong plasmid can mislead a resistance spread study.",
        "Resistance genes are the reason many people study plasmids; this tests whether a tool keeps them with the right plasmid.",
        "Only curated genes are counted. AMR-PRR, pairs kept together and flank context need the same curated truth; a draft from reference annotation is not curated until it is promoted after review."),
    "contig-layer": H(
        "A second, contig-by-contig way of scoring, shown beside the main one.",
        "Assembly contigs labelled against the reference.",
        "Each contig is labelled plasmid or chromosome and each tool's calls are scored per contig, weighted by length. Its recall denominator is defined by contigs, not "
        "by reference bases.",
        "Compare it with the main layer; big disagreements flag a scoring-choice effect.",
        "A cross-check that the ranking does not depend on one way of counting.",
        "It is never the headline."),
    # ------------------------------------------------------------------ Detailed results
    "more-metrics": H(
        "More ways to score the same results beyond the headline.",
        "The same predictions, scored with other metrics.",
        "MCC and F-beta, graded recovery, a negative control and baselines.",
        "Use a tab when the headline hides something you care about.",
        "Different users value different things: precision, recall or completeness.",
        "None of these replaces the ranking metric."),
    "scoring-additions": H(
        "Extra single-number scores: MCC, F2 and F0.5, and how often a tool returned nothing.",
        "Base-level results against the reference.",
        "MCC counts chromosome bases not called as correct rejections; it is blank on plasmid-free isolates. F2 favours recall, F0.5 favours precision. Macro averages per "
        "isolate; micro pools all bases.",
        "Higher is better. A high abstention rate means the tool often gave no answer.",
        "Shows whether a tool's rank holds under a metric that suits your needs.",
        "MCC is undefined where there are no plasmids."),
    "graded-tiers": H(
        "How much of each plasmid was recovered: half, most, or all, and circular when it should be.",
        "Per-plasmid coverage and known circularity.",
        "The share of a tool's real plasmids reaching at least 50% and at least 90% coverage, and complete-and-circular recovery where circularity is known.",
        "Higher is better at every level; the drop from 50% to 90% shows how often a tool leaves gaps.",
        "A plasmid that is 60% found is not a usable plasmid; this shows how many are really usable.",
        "Circular recovery is only measured where circular truth is known."),
    "zero-plasmid": H(
        "Does a tool wrongly invent plasmids on isolates that have none?",
        "Isolates with no true plasmid.",
        "Precision, recall and F1 are undefined here, so specificity and the chromosome bases wrongly called plasmid are reported.",
        "High specificity and few false bases are good.",
        "It is the only direct measure of false alarms.",
        "Needs plasmid-free isolates in the cohort."),
    "baselines-calibration": H(
        "How the tools compare with simple rules, and whether their confidence is honest.",
        "Two trivial baselines (a depth rule and a reference-similarity rule) and tool confidence scores.",
        "Baselines are scored like tools. Calibration (Brier score and expected error) checks whether a tool's stated confidence matches how often it is right.",
        "A tool should beat the baselines. Lower Brier and ECE mean better-calibrated.",
        "A tool that cannot beat a simple rule is not adding value.",
        "Baselines are shown only when they were run."),
    "ranking-sensitivity": H(
        "Would the ranking change under other choices, and is there enough data to say?",
        "The saved alignments and the cohort.",
        "Scoring settings are changed one at a time, power is estimated, database leakage is checked and repeat runs are compared.",
        "Stable rankings under many choices are trustworthy.",
        "Separates solid results from fragile ones.",
        "These are advisory checks."),
    "rank-robustness": H(
        "Does the order of tools change if scoring choices change?",
        "The saved alignments, re-scored under variants.",
        "Each row changes one filter, or ranks by strict precision or per-plasmid recovery, and reports Kendall tau against the baseline order.",
        "Tau near 1 means the same order. 'Top tool unchanged' says whether the leader holds.",
        "Shows if the winner depends on a technical choice.",
        "It never changes the leaderboard. The 'Compared with' column says which ranking each row is compared to: the F1 baseline, or (for CPRR rows) the pre-registered 0.95 ranking."),
    "power": H(
        "How big a difference between two tools this cohort could actually detect.",
        "Paired differences between tools, grouped by study.",
        "Differences are averaged within each study first. The minimum detectable difference is the smallest gap that would show up reliably.",
        "If the observed gap is smaller than the minimum detectable difference, the cohort cannot tell.",
        "Prevents confident claims from too little data.",
        "'Clusters needed' tells you how many more studies would help."),
    "database-membership": H(
        "Did a tool see the answer in its own database?",
        "Tool databases (such as plasmid reference collections) and the truth plasmids.",
        "A truth plasmid is 'in the database' when one record covers at least 95% of it at 99% identity. Scores are compared for in-database and novel plasmids.",
        "A tool much better on in-database plasmids is partly remembering, not inferring.",
        "Shows if a score will carry over to new plasmids.",
        "Not checked when no database or tool was available; the section says so."),
    "stats-validation": H(
        "A check on the report's own statistics: do the confidence intervals and tests behave the way they claim?",
        "No benchmark data: simulated paired differences with study-to-study differences, correlated isolates, unequal study sizes and missing observations.",
        "The real interval and test functions are run on thousands of simulated data sets where the truth is known. Interval coverage is the share of intervals that contain the "
        "true effect (should be near 95%); the rejection rate is how often the test says 'different' (near 5% when there is no real effect, higher when there is).",
        "Coverage clearly below 95% means the intervals are too narrow, so treat them as optimistic. A rejection rate far above 5% with no real effect means the test "
        "raises false alarms. Power tells you how large an effect this many studies could detect.",
        "It tells you how far the confidence statements elsewhere in the report can be trusted for a cohort of this size.",
        "A 'smoke' run (100 replicates per scenario) only exposes gross failures; the 'full' run (1,000) is the evidence. Results are grouped by the number of independent studies, and the procedures stay provisional until a full run supports them at the number you have. In the committed full run the tests and Holm are calibrated; the default cluster-t interval covers 94-96% with balanced or moderately unbalanced studies but only 64-79% when one or two studies hold most of the isolates, so above 30% of the isolates in one study the interval switches to the percentile bootstrap (87-91% there). Read intervals from such a cohort as optimistic. Simulated data are not your data."),
    "reproducibility": H(
        "If the benchmark is run again, do we get the same answer?",
        "Two or more results folders from repeat runs.",
        "Compared with the compare-runs tool: identical scores and sequences, same scores from different sequences, or moved scores.",
        "'Reproducible' is the best outcome; 'variable' means scores moved between runs.",
        "A result that cannot be repeated cannot be trusted.",
        "Needs at least two runs."),
    "replicon-recovery": H(
        "Which kinds of plasmid each tool recovers.",
        "Replicon (Inc/rep) and relaxase (MOB) labels on the truth plasmids.",
        "Recovery is tabulated by plasmid type for each tool.",
        "Look for a type with low recovery for every tool.",
        "Shows biases: tools can be good at common plasmid types and poor at others.",
        "Rare types have few examples."),
    "is-truth": H(
        "The reference list of mobile elements on the reference plasmids that the tools are judged against.",
        "Insertion sequence calls on the complete reference plasmids, curated elements and resistance gene calls.",
        "Each element has a confidence: high (curated, or both callers), moderate (one caller) or uncertain (partial, or at the end of a sequence that is not circular).",
        "There is nothing to rank: check the counts and the confidence before reading the tool results.",
        "A tool comparison is only as good as this list; uncertain entries should not be read as fact.",
        "Built from callers that can be wrong or incomplete. Transposons and other elements appear only where someone curated them."),
    "is-census": H(
        "Whether the cohort holds enough independent studies with insertion-sequence plasmids to support the mobile element results.",
        "The stage 2 annotation of the reference plasmids and the cohort sheet; no tool's prediction is read.",
        "Counts plasmids and independent studies in the groups fixed in config/is_census_criterion.tsv before any census was run.",
        "go means every required group has enough plasmids and studies; no_go means it does not; incomplete means some isolates are unmeasured.",
        "A cohort of many plasmids from one study is less evidence than the same number from many studies.",
        "Describes the reference annotation only. Annotation callers can be wrong or incomplete. Changes no score or rank."),
    "is-retention": H(
        "Whether each tool keeps the insertion sequences of the reference plasmids, and the resistance genes beside them.",
        "Insertion sequence calls on the reference plasmids and each tool's sequences aligned to the references.",
        "Each copy is followed into the predictions: joined to sequence on both sides, joined on one side, unjoined, truncated, unplaceable or missed.",
        "A higher joined share is better. Read the underpowered flag first: few plasmids cannot separate tools.",
        "Short reads break at repeats, so a plasmid can score well while the genes beside its insertion sequences are cut apart.",
        "Depends on the caller that annotated the references. Exploratory; it changes no score or rank."),
    "repeat-aware": H(
        "Whether plasmids with more insertion sequences, or identical copies of them, are reconstructed worse, and whether a loss is real or only ambiguity.",
        "The reference insertion sequence and resistance gene calls, the per-plasmid scores and each tool's all-placements alignments.",
        "Identical copies are grouped by sequence similarity and followed into each tool's records; windows around them are compared with matched control windows; genes are followed by sequence.",
        "Higher recovery and continuity are better. Read the exploratory flags and the denominators before any comparison.",
        "Separates a repeat that cannot be resolved from a tool that lost it, and keeps a shared bin apart from physical linkage.",
        "Associations from a few isolates, not causes. Depends on the reference annotation. Changes no score or rank."),
    "consensus": H(
        "Whether the tools repeat each other's evidence, how well supported each plasmid contig is by independent evidence, and which bins look merged or fragmented.",
        "The tools' own outputs on the shared assembly, MOB-recon's report (replicon and relaxase), contig depth, the insertion sequence and resistance gene calls, and the reference label where there is one.",
        "Tools are grouped into evidence families so a tool that repeats another adds no vote; a contig gets a tier from fixed rules (agreement of independent families, a replicon in the agreed group, depth, insertion sequences and resistance genes); diversity is Yule's Q and kappa of being right or wrong together.",
        "Tier 1 is supported by independent families and a replicon; tier 3 is a conflict or a likely chromosomal contig. A low Q and a large share found by only one tool is the condition under which combining tools can help.",
        "Shows whether agreement between tools is independent support or the same evidence counted twice, and where a database bin spans graph bins of different depth.",
        "A tier is a rule's output, not a measurement; the thresholds are judgment calls and no cohort has validated them. Diversity needs truth labels and five isolates for an interval. Changes no score or rank."),
    "mge-maps": H(
        "Where on each reference plasmid each tool kept, cut or lost the insertion sequences, the genes beside them and composite transposons.",
        "The reference catalogue, the outcome of every insertion sequence copy and the stage 5 alignments of each tool's records.",
        "The reference is the top row and each tool a row beneath it on the same coordinates; frames show each copy's outcome, and the circular map and structure view show the same plasmid as rings and as left copy, cargo and right copy.",
        "Look for a copy framed green (joined) in every row, and for where a record ends beside a copy that is not.",
        "Shows why a tool lost an element: a break at a repeat, a truncated copy, a copy put on another plasmid, or a run that produced nothing.",
        "Drawn from the reference and the alignments, not from any caller's opinion of the reconstruction. Showing only the most insertion-sequence-rich plasmids. Exploratory; it changes no score or rank."),
    "is-context": H(
        "Whether mobile elements and the genes beside insertion sequences stay together.",
        "Insertion sequence calls, neighbouring genes, any hand-curated elements and the alignments of each tool.",
        "An element or neighbour pair counts as kept when one predicted sequence holds all of it.",
        "More kept whole and fewer broken or lost is better.",
        "Shows what a reconstruction preserves of the structure that moves resistance genes between plasmids.",
        "Transposons, integrons and conjugative elements appear only where someone curated them. Exploratory; it changes no score or rank."),
    "bin-diagnostics": H(
        "How well each tool grouped contigs into plasmid bins.",
        "Predicted bins and the truth plasmids.",
        "Bins are matched one-to-one to truth plasmids; splits, merges and contamination are counted.",
        "More matched bins, fewer splits and merges is better.",
        "Explains why a tool scores as it does.",
        "Only tools that output bins are shown."),
    "bin-diagnostics-main": H(
        "Bin counts and bin-level scores for each sample and tool.",
        "Predicted bins and truth plasmids.",
        "A split is one real plasmid spread over several bins; a merge is one bin that holds several plasmids; contaminated bins carry chromosome.",
        "Fewer splits, merges and contaminated bins is better.",
        "Shows the type of mistake.",
        "Repeats inside plasmids make some splits unavoidable."),
    "bin-quality": H(
        "Would a laboratory trust each bin?",
        "Bin completeness and contamination against the truth.",
        "Bins are put into quality tiers by thresholds on both.",
        "High-tier bins are those you could use directly.",
        "A practical test for surveillance work.",
        "A secondary measure, not the endpoint."),
    "plasmid-outcomes": H(
        "What happened to each real plasmid: perfect, fragmented, merged, partial or missed.",
        "Each truth plasmid and the bin holding most of it.",
        "Perfect: its bin is precise and complete enough. Fragmented: another bin holds a share. Merged: its bin also holds another plasmid. Missed: nothing reached the bar.",
        "More 'perfect' is better. A high 'merged' count means the tool lumps plasmids together.",
        "Gives a plain count of successes and failure types.",
        "Thresholds are set in the configuration."),
    "learn-agreement": H(
        "A second opinion on bin quality using an independent definition.",
        "Predicted bins against the truth.",
        "Best-match precision, recall and F1, and a dissimilarity score that separates splits from joins, re-implemented from a published method.",
        "Agreement with the main score is reassuring.",
        "Checks that the ranking does not depend on one definition.",
        "It never changes the ranking."),
    "scores": H(
        "Every score for every tool and every isolate in one place.",
        "The full score table.",
        "Each row is one tool on one isolate; filters narrow the rows and you can export what you see.",
        "Sort and filter to find an isolate where a tool failed.",
        "The ground truth of the report; every other number is derived from it.",
        "Unavailable values are shown as '-', never as zero."),
    "scores-main": H(
        "The full table of scores.",
        "One row per tool and isolate.",
        "Filter by performance, tool or cohort information. Predicted bases are split into unambiguous, ambiguous and unmapped.",
        "Use it to look up an exact value.",
        "Lets you verify any figure.",
        "Resistance and circular recovery need curated truth annotations."),
    "tools": H(
        "Results grouped by tool.",
        "The score table.",
        "Open a tool to see its scores on every isolate, ordered by F1.",
        "Look for isolates far below the tool's average.",
        "Shows whether a tool is consistently good or only good on some isolates.",
        "A tool's average hides its bad cases."),
    "samples": H(
        "Results grouped by isolate.",
        "The score table.",
        "Open an isolate to compare every tool side by side.",
        "Look for isolates where every tool struggles; they are hard cases.",
        "Shows which isolates drive the differences.",
        "One hard isolate can pull down every average."),
    # ------------------------------------------------------------------ Data and reference quality
    "headline-design": H(
        "What the ranking rests on: the samples, species and the quality of the reference.",
        "Sample sheet, truth assembly details and the pre-registered settings.",
        "Truth assemblies are graded in tiers by how independent and checked they are. Alternative labelling schemes are re-ranked as sensitivity checks.",
        "Prefer Tier 1 truth. A ranking resting on lower tiers is weaker.",
        "A ranking is only as good as its reference standard.",
        "Settings fixed in advance cannot be tuned after seeing results."),
    "headline-design-main": H(
        "The design in one table: reference standard, truth provenance, tiers and species balance.",
        "Truth assembly provenance and the sample sheet.",
        "Tiers: 1 = long-read-first truth independent of the benchmark reads with checked labels; 2 = long-read-first truth that fails a tier-1 condition.",
        "Check the tier and species basis for your track.",
        "Shows how trustworthy and balanced the headline is.",
        "Tiers describe the reference, not the tool. The 'Evidence recorded' column shows what is known beyond the tier (technology, circularity, long-read support, replicon "
        "evidence, structure, independent validation); an unknown value is a gap, not a mark against the reference."),
    "prereg": H(
        "The scoring decisions that were fixed before the results were seen.",
        "The pre-registration file and this run's settings.",
        "The file is hashed and this run's settings are checked against it.",
        "'Frozen' and matching means no changes after the fact.",
        "Protects against tuning the scoring to favour a tool.",
        "If it says 'not frozen' or 'DRAFT', the protection is not fully in force: some values are still proposed and await confirmation."),
    "truth-label-audit": H(
        "Are the plasmid and chromosome labels in the truth actually right?",
        "Truth sequences and their replicon and MOB evidence.",
        "Each label is compared with replicon, relaxase and related evidence. Flags add size checks (large plasmids, secondary chromosomes), plasmids with two replicons, tandem copies "
        "(dimers, trimers and more) and read-depth anomalies. A second table lists tools whose database is the same as, or may overlap with, the one that labelled the truth.",
        "'Consistent' is good; conflicts and flags mark sequences to look at. 'Shared: yes' means a tool and the truth evidence use the same database.",
        "Wrong truth gives wrong scores, and a tool that shares the truth's evidence can look better than it is.",
        "It never relabels a sequence or changes a score. Size flags are heuristics. The overlap table compares database names, not sequences."),
    "label-schemes": H(
        "How the truth was labelled, and what happens if it were labelled differently.",
        "Three labelling schemes: the pre-registered NCBI scheme, one that calls every non-main replicon a plasmid, and an evidence-checked scheme.",
        "The ranking is repeated under each scheme as a sensitivity analysis.",
        "A stable ranking across schemes is reassuring.",
        "Shows if the winner depends on labelling choices.",
        "The headline stays on the pre-registered scheme."),
    "orthogonal-evidence": H(
        "Independent laboratory evidence, if any was supplied.",
        "Optional laboratory or independent-technology results.",
        "Recorded next to the run; it never alters a score.",
        "'None supplied' is normal.",
        "Adds confidence when available: an independent measurement agreeing with a prediction is stronger than a computed score alone.",
        "It is optional, and it never changes a benchmark score."),
    "learn-readqc": H(
        "Whether each sample's raw reads were fit to assemble, decided before any tool ran.",
        "One row per sample from the short-read QC gate, shown as a MultiQC-style panel: a section list, a General statistics table with inline bars and a toolbar (Copy table, Configure columns, Scatter plot, Violin plot, Export as CSV), and a record per sample.",
        "Each read pair is measured (file integrity, read count, estimated depth, Phred, Q30, read length, GC, adapters, duplication) against the thresholds and given PASS, WARN or REJECT with reasons. Click a sample, a row or a point, to open its record: each metric as a gauge against its limits, why it passed, warned or was rejected, and its assembly selection.",
        "PASS proceeds. WARN proceeds with a flag. REJECT is excluded from the primary analysis when the gate is set to enforce. The panel also shows what the reviewer asked: how quality was assessed, the thresholds and their status and hash, what was excluded, whether the flagged samples change the ranking, and how the assembly was selected. All sections print stacked, in full.",
        "Separates poor sequencing data from a poor tool.",
        "A run with no QC table says Not measured in this run and gives the command that produces it. A table marked Synthetic is the offline demo's, not a measurement. Check the thresholds status: provisional values are not universal cut-offs."),
    "learn-assembly": H(
        "Which short-read assembly the tools were run on, and why.",
        "One column per candidate assembly with its measured quality, as in QUAST's comparison table.",
        "Each candidate is measured and a declared rule picks one from those measurements only, never from a score; ineligible candidates are marked and their samples skipped.",
        "The starred, outlined column is the one used, with the reason beneath. Colour runs from worst to best across the candidates; the Show heatmap box switches it off.",
        "A tool should not be blamed for an assembly it was given.",
        "Running every tool on every alternative assembly is a separate run per condition."),
    "learn-multiplicity": H(
        "What happens when a tool reports several sequences for one plasmid.",
        "Every predicted record and where it falls on each true plasmid.",
        "Combined coverage is the union of aligned stretches, never the sum of lengths. Each record is labelled primary, complementary fragment, redundant, chimeric, off-target or unmapped.",
        "Each tool is one row: a bar of where its predicted sequence went, a dot-and-diamond for the best single candidate against all candidates combined, and a bar of what happened to each reference plasmid. "
        "Click a tool to open its plasmids and the tracks (one closed fold each). A reference covered once is clean; covered by several is overlap; not represented is missing.",
        "Stops a tool gaining credit by emitting many overlapping candidates.",
        "Alternative circular paths are not modelled."),
    "learn-stability": H(
        "Whether the order of the tools survives removing one study or one species.",
        "The ranking recomputed with each study left out, each species left out, and every study weighted equally.",
        "Tools are re-ranked on the shared isolates; the table gives the leader, how many leave-outs change it and a stable or fragile verdict.",
        "Stable: the leader holds. Fragile: it changes, so report the ranking with that caveat.",
        "A ranking carried by one study should not be read as general.",
        "Descriptive; it never changes the leaderboard."),
    "learn-refaudit": H(
        "How far each isolate's truth assembly can be trusted, and why.",
        "One row per isolate from the reference evidence audit.",
        "Tier, independence, how many evidence fields are recorded and flags such as polishing with the benchmark's own reads, repeat-rich plasmids and depth anomalies are combined; a missing input can only lower the status.",
        "Strong, usable with caveats or weak, with every reason written out.",
        "A benchmark is only as reliable as its truth.",
        "A reference that is independent but wrong cannot be detected."),
    "learn-amrregions": H(
        "Whether each tool kept the resistance genes and their mobile context on the right plasmid.",
        "Each truth resistance region with a lane per tool, from the per-gene AMR placement tables.",
        "Genes within 10 kb on one plasmid form a region. For each gene a mark shows correct plasmid, wrong plasmid, shared or unassigned contig or not recovered, and an underline shows the flank is covered. A region is intact, partial or lost.",
        "Hover or focus a gene or mark to highlight it in every lane and read its details; click to keep them. The funnel shows where information is lost.",
        "A gene on the wrong plasmid, or without the integron or insertion sequences around it, can change a transmission conclusion.",
        "A tool that does not bin is attributed record by record, so its correct plasmid is not a reconstructed plasmid."),
    "learn-synteny": H(
        "How each tool's records sit on a truth plasmid, in order and orientation.",
        "The retained alignment blocks of every tool on one truth plasmid.",
        "A ribbon joins a stretch of the plasmid to the stretch of a predicted record that matches it; records are placed by where they land, so a clean reconstruction is parallel ribbons.",
        "Orange straight ribbons are forward, blue crossed ribbons are reversed; crossings mean a rearrangement. Opacity is identity.",
        "Full coverage can hide a plasmid cut into pieces, shuffled or inverted.",
        "Only the largest blocks are drawn; smaller ones are counted, not shown."),
    "learn-truthqc": H(
        "Which parts of the truth are hard: repeats and unusual read depth.",
        "The reference sequences and, if available, read depth.",
        "k-mer repeat content flags repeat-rich plasmids; windows with depth far from the median flag collapsed repeats or misjoins.",
        "Repeat-rich plasmids are harder to separate.",
        "Explains why some plasmids are missed by every tool.",
        "Advisory; it edits nothing."),
    "assembly-quality": H(
        "Was each short-read assembly good enough to start from?",
        "The assembly of each isolate.",
        "Size, contig count, N50 and GC are computed and a quality gate is applied.",
        "'Passed' means the assembly is usable.",
        "Bad assemblies make every tool look bad.",
        "Failing the gate does not remove an isolate by itself."),
    "assembly-quality-main": H(
        "The size and quality gate for each assembly.",
        "The short-read assembly of each isolate (its contigs and their statistics).",
        "Size, contigs, long contigs, N50 and GC are tabulated with a pass/fail reason.",
        "Read the reason when an isolate fails.",
        "Flags isolates where poor assembly rather than a tool is the cause.",
        "Thresholds are in the configuration."),
    "learn-adequacy": H(
        "Does the assembly even contain the plasmids?",
        "The isolate's own assembly and the truth plasmids.",
        "The share of each truth plasmid present in the assembly, and the share of contig bases that are chimeric or unplaced.",
        "'Adequate' means a tool had a chance to find the plasmid.",
        "No tool can recover what the assembly never contained.",
        "A low value is about the data, not the tool."),
    "cohort-qc": H(
        "Checks on the set of isolates itself.",
        "Assembly statistics, sample metadata and difficulty signals.",
        "Outliers are flagged statistically; missing metadata is listed; difficulty comes from the truth.",
        "Flagged isolates may need a second look.",
        "A skewed cohort gives a skewed ranking.",
        "A flag is a prompt to check, not an exclusion."),
    "cohort-qc-main": H(
        "Isolates that are statistical outliers.",
        "N50, contig count, GC% and plasmid count per isolate.",
        "A robust outlier test (modified z-score) per measure.",
        "An outlier is unusual compared with the rest.",
        "Spots odd isolates early.",
        "Not rule-based; a flagged isolate may be fine."),
    "metadata-completeness": H(
        "Which isolates lack information, and what that changes.",
        "The sample sheet.",
        "Missing fields are listed with the analysis each one affects.",
        "Missing study or species changes how an isolate is grouped.",
        "Explains odd groupings.",
        "Isolates still run without metadata."),
    "which-tool": H(
        "Which tool does well for which plasmids, how it fails, and at what cost, read from the report's own tables.",
        "Performance by plasmid characteristic, the share of plasmids that were whole, fragmented, duplicated, chimeric or missed, accuracy per thread-hour, and (when a stress simulation was run) where a tool breaks.",
        "For each cell: the value, how many plasmids or isolates it rests on, and an evidence word and shape: measured, underpowered, simulated only or not assessed.",
        "A value in a stratum is a descriptive lead: many strata were examined, and a small one is shown as underpowered, not hidden. Simulated thresholds show where a tool breaks in a controlled condition.",
        "It lets a reader see in one place what a tool is good at and what it costs, instead of one number.",
        "No composite score, no best tool, no recommendation; read by no ranking or recommender. A blank was not measured; it is not zero. Simulated results are never accuracy on real isolates."),
    "reads-only": H(
        "What can and cannot be said about isolates that have no reference sequence.",
        "The isolate's own reads and assembly, the predictions of each tool and the isolates the benchmark did score.",
        "Whether the isolate resembles the scored isolates (platform, organism, Gram group, assembly size, contigs, N50, GC, read depth), and what can be observed about each tool's output without a reference.",
        "Within means the benchmark scored isolates like this one; it does not mean the reconstruction is right. Agreement between tools is not independent, because every tool bins the same assembly.",
        "A recommendation is worth less for an isolate unlike any the benchmark scored, and a reader should know that nothing here is scored.",
        "Never a score and read by no ranking or recommender. Not yet checked against isolates whose reference is known. A blank value was not measured; it is not zero."),
    "isolate-difficulty": H(
        "How hard each isolate is to separate into plasmid and chromosome, regardless of tool.",
        "Assembly graph and truth-derived signals.",
        "Features like graph dead ends and plasmid-to-chromosome depth ratio.",
        "Higher difficulty means every tool should struggle.",
        "Helps explain low scores.",
        "Never a tool measure and not used in recommendations. The signals are off by default (RUN_DIFFICULTY_FEATURES); the dataset-characteristics table below them is always built and marks every column as knowable without a reference or not."),
    "health": H(
        "How every run ended and what it cost.",
        "Execution status, runtime and memory records.",
        "Counted from the run records.",
        "Failed runs and their reasons are the ones to read.",
        "A tool that often fails is a poor choice even if it is accurate when it works.",
        "Infrastructure failures say nothing about the tool."),
    "health-main": H(
        "One row per run.",
        "Status, runtime, peak memory and reason.",
        "Elapsed wall-clock seconds and peak memory when the machine recorded them.",
        "Sort to find slow or failed runs.",
        "Reproduces the status of any run.",
        "A failed tool run counts as F1 = 0 in the ranking."),
    "outcome-states": H(
        "A count of every kind of run ending, per tool, with the most common reason.",
        "The run records written by the pipeline: the status and exit code of every tool run.",
        "States: completed, reused, failed (tool), failed (resource), infrastructure failure, not applicable, retried.",
        "Read the reason column.",
        "Separates tool faults from machine faults.",
        "Infrastructure failures are never scored."),
    "performance": H(
        "Speed and memory.",
        "Runtime and memory records.",
        "Medians of elapsed seconds, memory and success rate; cost per recovered plasmid.",
        "Lower time and memory is better.",
        "Informs whether a tool is practical at scale.",
        "Depends on the computer used."),
    # ------------------------------------------------------------------ Methods and limits
    "metric-framework": H(
        "The metrics used, and the five questions they answer: the reconstruction evaluation ladder from detecting plasmid sequence to keeping resistance genes in the right plasmid.",
        "None; the ladder is built from the metric registry (config/metrics.tsv), which names each metric's table and column.",
        "Three tasks are scored separately: classification (is a contig plasmid?), binning reconstruction (which plasmid does each existing contig belong to?) and sequence reassembly (is the plasmid sequence itself produced?). Each metric is placed on one rung of the ladder and marked as "
        "ranking tools or reported only, and as a published definition, a PlasBench definition, an unvalidated estimate, or not available.",
        "Read the rung before the number: detection (F1, MCC) is not binning (binning F1) and binning is not reconstruction (CPRR). The gaps list says which rungs have no ranked or "
        "published-definition metric.",
        "Makes sure numbers are not compared across different questions, and states where the evidence is weakest.",
        "Labels for short contigs follow stated rules. 'Unvalidated' means an alignment-derived estimate with no independent check."),
    "interpretation-limits": H(
        "What the results support and what they do not.",
        "The design, the reference tiers and validation coverage.",
        "A plain statement of valid and invalid claims.",
        "Read before quoting a number.",
        "Prevents over-claiming: it keeps a methods benchmark from being quoted as proof about patients or outbreaks.",
        "A methods benchmark does not answer surveillance questions."),
    "interpretation-limits-main": H(
        "A plain list of what these results do and do not show, and what the key words mean.",
        "The study design: which reference tiers, how many independent studies, which tracks.",
        "Written from the run's own facts, so the list changes when the cohort changes.",
        "Use only the claims listed as supported when you quote the results; treat the rest as open questions.",
        "A benchmark of reconstruction tools answers a methods question (which tool rebuilds plasmids best here). It does not by itself answer surveillance or lineage "
        "questions, and this keeps readers from stretching it.",
        "Supported does not mean proven for every isolate or organism."),
    "validity": H(
        "Which conclusions were actually tested on data held back from the choice, and which are extrapolations.",
        "Reference tiers, the number of independent studies and how much of the cohort was evaluated.",
        "Each claim (for example 'the ranking holds for these isolates') is marked validated when it was measured on held-out data here, and extrapolated when it was not.",
        "'Extrapolated' means do not rely on it yet. 'Validated' means it was checked here.",
        "Sets honest expectations for how far a result can be generalised.",
        "More independent studies are needed to move a claim from extrapolated to validated."),
    "method": H(
        "How a result is turned into a score, step by step, so anyone could repeat it.",
        "The complete reference assemblies (the truth) and each tool's predicted plasmid sequences.",
        "Every sequence in the truth is labelled plasmid or chromosome from the NCBI sequence report. Each tool's output is aligned to the truth; the aligned bases are "
        "counted as correct, wrong or missing, and those counts become precision, recall, F1 and the other metrics.",
        "Follow the steps in order to see where a number comes from; the same rules apply to every tool.",
        "It lets you check that the comparison was fair, and reproduce any number yourself.",
        "Choices such as the alignment filters are fixed in advance (see Pre-registration) and tested for their effect in the sensitivity section."),
    "keys": H(
        "A searchable glossary: every term used in the report, what it measures and why it matters.",
        "No data; it is a dictionary of the report's own terms.",
        "Each entry is the same text that pops up when you hover over the term elsewhere in the report.",
        "Type part of a term in the filter box to find it, then read 'what it measures' and 'why it matters'.",
        "Plasmid benchmarking uses many abbreviations (F1, CPRR, MCC, N50). This is the place to look them up.",
        "Colour bands such as 'High F1' are visual aids, not acceptance thresholds."),
    # ------------------------------------------------------------------ Scorecard (exploratory)
    "scorecard": H(
        "An exploratory score-sheet of every tool against 17 metrics.",
        "Scores for accuracy, completeness, structure, biology and performance.",
        "Each metric becomes 0-100 using example thresholds and weights; the overall score is the weighted mean of the metrics that could be scored.",
        "Bands: Excellent, Good, Moderate, Poor. Compare overall score and the share of weight scored.",
        "A single glance at breadth of performance.",
        "Not the ranking; thresholds are mostly proposed, not standards."),
    "scorecard-main": H(
        "The tools-by-metrics table.",
        "Per-tool metric values.",
        "Value, band and score per cell. The isolate filter re-scores on one isolate.",
        "Look across a row for a profile.",
        "Shows strengths and weaknesses.",
        "Metrics that cannot be computed are 'not available' and their weight is excluded."),
    "scorecard-scenarios": H(
        "The scorecard repeated for kinds of isolate.",
        "Isolates tagged by scenario.",
        "Scenarios overlap; fewer than five isolates is flagged underpowered.",
        "Read underpowered rows as illustration.",
        "A tool should not look good by meeting only easy isolates.",
        "Runtime, memory and success are not scored per scenario."),
    "scenarios": H(
        "Performance by kind of isolate, counting each isolate once.",
        "Scenario tags from sample facts.",
        "Each isolate falls into the first matching scenario: plasmid-free, challenging, complex, annotated, simple.",
        "Compare a tool's results across scenarios.",
        "Shows where performance drops.",
        "Small groups are flagged."),
    "composite": H(
        "A five-dimension composite score and how it changes with the weights.",
        "Accuracy, completeness, structure, biology and performance scores.",
        "Each is scored 0-100 and combined with proposed weights (30, 20, 25, 15, 10).",
        "Check whether the order changes when weights change.",
        "Shows the effect of value choices.",
        "Not the benchmark ranking."),
    "scorecard-definitions": H(
        "The weights and thresholds behind the scorecard.",
        "The scorecard configuration.",
        "Score is piecewise linear through excellent 100, good 85, moderate 60.",
        "Status 'fixed' is a stated definition, 'proposed' is open to change.",
        "So thresholds can be challenged.",
        "'Undefined' metrics cannot be graded."),
    # ------------------------------------------------------------------ Appendix
    "appendix-reference": H(
        "The detailed tables behind the scorecard and the structure checks, for anyone who wants to trace a number back to its source.",
        "Alignments of each tool's output to the truth, and the optional QUAST comparison.",
        "Each tab is a complete section with its own downloads; the scorecard takes its accuracy and feature values from these tables.",
        "Open a tab when a scorecard cell surprises you and you want to see the rows it came from.",
        "It gives a full audit trail: nothing in the scorecard is a black box.",
        "Reference material; the ranking does not depend on it."),
    "accuracy-dimension": H(
        "Are the bases a tool recovered correct?",
        "Alignments of tool output to the truth.",
        "Identity, mismatches and indels in the aligned parts, plus the share of the plasmid missing.",
        "Higher identity and less missing is better.",
        "Coverage alone can hide wrong bases.",
        "Only aligned bases are judged."),
    "feature-preservation": H(
        "Do genes and functional elements survive in order?",
        "Truth features projected through the alignments.",
        "Full length = at least 95% covered; truncated = partly covered; missed = not covered. NGOC is the share of adjacent genes kept in order.",
        "Higher full-length rate is better.",
        "A plasmid is only useful if its genes work.",
        "Gene order is estimated from alignments and not independently validated."),
    "quast-diagnostics": H(
        "An extra structural check using QUAST.",
        "Predicted plasmid sequences and the truth.",
        "Run three ways: all truth plasmids, one at a time and chromosome only.",
        "High chromosome genome fraction means chromosome leaked into the call.",
        "A second, independent way to see structural errors (misjoins, duplications, chromosome leaking into a plasmid call).",
        "It is an optional check and shows only when QUAST was run."),
    "files": H(
        "Every file the run produced, with a description of each.",
        "The results folder.",
        "Listed as a tree with size, date, producer and where it is shown.",
        "Open a folder, then click a file to download.",
        "Lets you reuse the raw results.",
        "Large files are not shown inline."),
    # ------------------------------------------------------------------ appear only when the data exist
    "excluded-replicons": H(
        "Replicons the evidence-checked labelling excluded as ambiguous.",
        "The labelling scheme results.",
        "Replicons where the sources conflicted were left out of that scheme.",
        "Few excluded is good.",
        "Shows the truth that could not be settled.",
        "Appears only when something was excluded."),
    "learn-published": H(
        "Your results beside what a publication reported for the same isolates.",
        "The publication's own per-isolate or per-plasmid outcomes, matched to this run by BioSample.",
        "For each tool the paper also ran: the published mean, PlasBench's mean, their difference, correlation and the share within tolerance, with the tools' order compared.",
        "Small differences mean PlasBench reproduces the paper's picture; a large gap can come from the assembly, tool or database version or the metric definition.",
        "Lets you justify a PlasBench result against published work.",
        "Not a gate or a ranking. Studies are never pooled, and a published value PlasBench could not match is counted as published only, not as zero."),
    "learn-novelty": H(
        "Whether a tool recovers plasmids PLSDB has never seen as well as the ones it holds.",
        "Each truth plasmid aligned to PLSDB, and the tool's per-plasmid recovery.",
        "Truth plasmids are called known, related or novel by how much of them a single PLSDB record covers; the gap in mean recovery to the known class is shown with a study-clustered interval.",
        "A large positive gap means the tool recognises plasmids more than it reconstructs them; no gap means its recovery does not depend on PLSDB membership.",
        "Tells you whether a score on familiar plasmids will hold on new ones.",
        "Novel is relative to the PLSDB release used. Needs a PLSDB FASTA; otherwise it says not run."),
    "learn-drivers": H(
        "Which plasmid and isolate characteristics go with worse recovery.",
        "Every scored truth plasmid of a tool with its size, repeat content, replicon family, resistance genes, species, read depth and data age.",
        "One regression per tool of recovery on all of them together; intervals treat each study as one unit; each driver's share of the explained variance is shown.",
        "A negative effect means recovery is lower when that characteristic is higher, holding the others fixed. 'Supported' survives a correction for the number of terms.",
        "Separates plasmid size from repeats, replicon family and species, which a one-factor breakdown mixes up.",
        "Associations, not causes. Few studies give wide intervals; a tool with too few plasmids is not modelled."),
    "learn-copynumber": H(
        "Estimated copy number of each plasmid.",
        "Assembly read-depth headers and matched bins.",
        "Plasmid depth relative to chromosome depth.",
        "Higher ratio means more copies.",
        "Copy number relates to plasmid behaviour.",
        "Needs depth headers; otherwise listed as not run."),
    "extended": H(
        "Optional extended analyses and next steps.",
        "Depth and read-quality ladders.",
        "Shown only when results exist.",
        "Read the status lines to see which extra analyses ran.",
        "Gives extra context on how read depth and read quality affect results.",
        "It is optional and appears only when its results exist."),
}

HELP.update({
    'atlas': H('A gallery of the analysis tables this run wrote, one card per table, in five themes.', 'The benchmark.*.tsv tables the analyses wrote beside the scores; nothing is recomputed.', 'Each card is hand-drawn SVG from one or two tables; clicking a mark highlights that tool in every card, the bar hides tools, and each card exports its chart and the exact rows plotted.', 'Read the caption under each chart, then the evidence chip: it names the source table, how far the numbers may be read and whether they are exploratory.', 'Shows in one place what the extra analyses found, without opening files, and makes every one of them checkable against its table.', 'Nothing here ranks or scores a tool. A card with no data says why; a blank is never drawn as zero. A derived arm is dashed and hollow and is in no ranking.'),
    'atlas-mge': H('Insertion sequences, resistance genes and repeats: what each tool kept.', 'IS copy recovery, retention, ARG-MGE linkage, repeat complexity, repeat resolution and resistance-gene placement tables.', 'Per tool intervals, outcome bars, a flank sensitivity curve and a gene-by-tool placement matrix; the per-plasmid maps are in the Plasmid maps view.', 'A wide interval or an underpowered flag means few plasmids or studies; ambiguous repeat groups are a limit of the data.', 'Resistance genes sit in mobile, repeated sequence, which is exactly what short-read assemblies lose.', 'Element calls come from annotation tools and are never proof that a reconstruction is right.'),
    'atlas-consensus': H('Where tools agree, how their bins overlap, what the assembly graph allows and how the PEFR posterior behaves.', 'Consensus contig, bin, diversity and overlap tables, the derived-arm table, bin-scorecard tables, graph paths and PEFR tables.', 'Tier counts, a contig by family matrix, tool-pair error overlap, an alluvial of bin overlap, the graph ceiling and the decoy and perturbation curves.', "Yule's Q near one means two tools err together, so a vote adds little. A tier is a rule's output, not a measurement.", 'Shows whether combining tools can help at all before anything is fused, and what the graph makes impossible.', 'A fused method is a derived arm: dashed, hollow, in no ranking. The PEFR posterior is not calibrated.'),
})
