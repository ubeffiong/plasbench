"""The curated half of the command dictionary (`plasbench commands`, docs/COMMANDS.md).

The command line itself (plasbench/cli.py) says which commands and options exist. This file adds what a parser cannot say:
working examples, exit codes, what to run when a command fails, related commands, and help for options that have none.
test/test_command_dictionary.py fails when a command has no entry here, an entry names a command that no longer exists,
an example does not parse, or an option has no help. Data only.

NOTES[command] = (examples, if it fails, related)      examples are separated by "\n"
EXITS[command] = exit codes, where they differ from DEFAULT_EXIT
"""

DEFAULT_EXIT = "0 done; 1 failed (the message says why); 2 wrong usage"

_ISSUE = "plasbench explain --last ; plasbench issue-report"
_NET = "plasbench net ; plasbench troubleshoot download"

NOTES = {
    # ------------------------------------------------------------------ running
    "run": ("plasbench run --cohort public-v1 --threads 8\n"
            "plasbench run --cohort public-v4 --organism 'Escherichia coli' --date-from 2024 --max-isolates 100\n"
            "plasbench run --cohort public-v4 --batch-size 1000 --all-batches --cleanup reads --study big\n"
            "plasbench run --samples my_samples.tsv --local-inputs --study mine\n"
            "plasbench run 5 6 --study mine",
            "plasbench status --study NAME ; plasbench logs --study NAME ; plasbench explain --last. Run the same command again to resume: finished work is reused.",
            "status, logs, explain, batches status, clean"),
    "report": ("plasbench report --study mine\nplasbench report --cohort public-v1 -o results",
               "plasbench check-results results ; stage 6 needs scores.tsv (run stages 4 and 5 first).",
               "check-results, regenerate-visuals, results, open-report"),
    "batches": ("plasbench batches status --study big", "plasbench batches status --study NAME shows which batch failed; re-run with run --batch K.", "run, batches plan, batches consolidate"),
    "batches plan": ("plasbench batches plan --cohort public-v4 --batch-size 1000 --study big",
                     "A changed sheet, size or order is refused: add --replan (old batches are kept under batches/superseded/).", "run, batches status"),
    "batches status": ("plasbench batches status --study big\nplasbench batches status --study big --json",
                       "An 'interrupted' batch is re-run with: plasbench run ... --batch K.", "run, batches consolidate"),
    "batches consolidate": ("plasbench batches consolidate --study big\nplasbench batches consolidate --from /mnt/node2/results --from /mnt/node3/results --out merged",
                            "A header mismatch means results from different versions; conflicting duplicate scores need --prefer latest or first.", "batches status, report"),
    "reconstruct": ("plasbench reconstruct --sample isolate1 --sra SRR000000", _ISSUE, "select-unknown, run"),
    "demo": ("plasbench demo", "plasbench setup ; the demo needs minimap2 and Python only.", "run, setup"),
    "test": ("plasbench test", "Read the first FAIL line of the output; run that test file alone.", "setup"),
    # ------------------------------------------------------------------ looking at runs
    "status": ("plasbench status --study mine\nplasbench status --study mine --watch 30\nplasbench status --study mine --exit-code",
               "No status usually means no run has started in that folder: check --study / --results-dir.", "diagnose, logs, explain"),
    "diagnose": ("plasbench diagnose --study mine", "Use when a run seems stuck; then plasbench logs --study NAME.", "status, stop, explain"),
    "logs": ("plasbench logs --study mine --lines 100\nplasbench logs --study mine --follow\nplasbench logs --study mine --events",
             "No log: the run has not started, or it used --log-dir.", "tail, status, explain"),
    "tail": ("plasbench tail --study mine --follow", "Same as logs.", "logs"),
    "results": ("plasbench results show --study mine\nplasbench results show --results-dir results --tool-status",
                "plasbench check-results RESULTS says what is missing.", "report, open-report"),
    "profile-run": ("plasbench profile-run --study mine", "Needs a finished or running study with stage timings.", "status"),
    "check-results": ("plasbench check-results results", "It names the missing files and the command that makes them.", "regenerate-visuals, report"),
    "regenerate-visuals": ("plasbench regenerate-visuals results", "Needs the per-sample predictions and truth; run check-results first.", "check-results, report"),
    "open-report": ("plasbench open-report --results-dir results", "On a server without a browser it prints the path and exits 2: copy the HTML file to your computer.", "results, report-pdf"),
    "report-pdf": ("plasbench report-pdf --results-dir results", "Needs Edge or Chrome (set PLASBENCH_BROWSER); otherwise print the HTML from any browser.", "open-report"),
    "explain": ("plasbench explain 137\nplasbench explain --last\nplasbench explain --log logs/run.latest.log",
                "When nothing matches, send plasbench issue-report.", "troubleshoot, status, issue-report"),
    "troubleshoot": ("plasbench troubleshoot\nplasbench troubleshoot 'no space left'", "Try fewer words; see docs/TROUBLESHOOTING.md.", "explain"),
    "issue-report": ("plasbench issue-report > issue.txt", "Run it from the PlasBench folder with --study NAME for run details.", "explain, ui-state"),
    "peap": ("plasbench peap pack --participant P03 --study pilot --dry-run\nplasbench peap pack --participant P03 --study pilot\nplasbench peap draw --participant P03 --pool pool.tsv --n 6",
             "pack: a participant ID is P and two digits; give --study or --study-dir; a zip over 25 MB is sent privately (--no-logs makes it smaller). draw: --n is 3 to 10 and the pool comes from the owner.",
             "issue-report, study, run"),
    "stop": ("plasbench stop --dry-run\nplasbench stop --runs --yes", "Runs on another node must be stopped with the scheduler (scancel, qdel).", "status"),
    # ------------------------------------------------------------------ choosing isolates, storage
    "coverage": ("plasbench coverage --rank family --top 20\nplasbench coverage --rank genus --samples my.tsv --json",
                 "Counts what the sheets hold; it says nothing about how a tool performed. Run plasbench run to score tools.", "cohort-summary, run"),
    "cohort-summary": ("plasbench cohort-summary --cohort public-v4\nplasbench cohort-summary --samples my.tsv --json",
                       "Missing dates or places: plasbench enrich-sheet.", "enrich-sheet, run, cohorts"),
    "enrich-sheet": ("plasbench enrich-sheet --samples my.tsv --out my.enriched.tsv",
                     "Needs NCBI access; run it again to resume from the cache.", "cohort-summary, net"),
    "disk-usage": ("plasbench disk-usage --study mine", "Check --study / --results-dir / --data-dir point at the right folders.", "clean"),
    "clean": ("plasbench clean --study mine --policy reads\nplasbench clean --study mine --policy reads --apply --yes",
              "Skipped isolates are listed with the reason (results not complete). Removed reads: CLEANUP_REFETCH_READS=1 downloads them again.", "disk-usage, run"),
    "cohorts": ("plasbench cohorts list\nplasbench cohorts info public-v4", "plasbench cohorts list shows the exact names.", "cohort-summary, run"),
    # ------------------------------------------------------------------ setup, tools, databases
    "setup": ("plasbench setup\nplasbench setup --fix --yes", "Each missing item prints its fix command; exit 3 means something required is missing.", "check, doctor, databases"),
    "doctor": ("plasbench doctor --json", "Same as setup.", "setup, hpc doctor"),
    "check": ("plasbench check\nplasbench check --yes", "plasbench install-tools PROFILE --dry-run shows what an install would do.", "setup, install-tools"),
    "databases": ("plasbench databases list\nplasbench databases status\nplasbench databases install platon --yes",
                  "A half-downloaded database is fetched again by the same command.", "setup, support-tools"),
    "install-conda": ("plasbench install-conda", "Without administrator rights it installs into your home folder.", "install-tools, setup"),
    "update-tools": ("plasbench update-tools\n"
                     "plasbench update-tools genomad --dry-run\n"
                     "plasbench update-tools reconstruction assembly --yes\n"
                     "plasbench update-tools genomad --latest --yes\n"
                     "plasbench update-tools all --latest --dry-run",
                     "Nothing changes without --yes. The previous package list is saved under ~/.plasbench/tool-backups/ with the command that restores it.",
                     "install-tools, upgrade, check"),
    "install-tools": ("plasbench install-tools list\nplasbench install-tools multiqc --dry-run\nplasbench install-tools multiqc",
                      "The log names the failing step; plasbench explain --log FILE reads it.", "support-tools, setup"),
    "support-tools": ("plasbench support-tools status\nplasbench support-tools show multiqc\nplasbench support-tools needs",
                      "A 'broken' tool: show NAME prints its verify and install commands.", "install-tools, setup"),
    "install-git": ("plasbench install-git", "Git is optional.", "setup"),
    "upgrade": ("plasbench upgrade --check-only\nplasbench upgrade", "plasbench upgrade --rollback returns to the previous release.", "net, ui-state"),
    "runtime": ("plasbench runtime status\nplasbench runtime use apptainer\nplasbench runtime doctor",
                "plasbench runtime doctor says what is wrong with Docker or Apptainer.", "setup, hpc doctor"),
    "settings": ("plasbench settings list\nplasbench settings describe THREADS\nplasbench settings set THREADS=8",
                 "Unknown keys get a suggestion; plasbench settings unset KEY restores the default.", "run, setup"),
    "net": ("plasbench net", "A blocked service: ask your network administrator, or pre-stage inputs and use --local-inputs.", "hpc prestage"),
    "net-bench": ("plasbench net-bench", _NET, "net"),
    "computer": ("plasbench computer\nplasbench computer --json", "Compare with plasbench hpc doctor inside a job.", "hpc doctor, setup"),
    "ui-state": ("plasbench ui-state", "Use after an upgrade to see which copy runs.", "upgrade, issue-report"),
    # ------------------------------------------------------------------ cluster
    "hpc": ("plasbench hpc doctor", "See docs/HPC.md.", "hpc doctor, hpc prestage, hpc script"),
    "hpc doctor": ("plasbench hpc doctor\nplasbench hpc doctor --compute --cohort public-v1", "Exit 3 prints a numbered fix list.", "hpc prestage, setup"),
    "hpc prestage": ("plasbench hpc prestage --cohort public-v1 --dry-run\nplasbench hpc prestage --cohort public-v1 --dbs", _NET, "hpc doctor, hpc script"),
    "hpc script": ("plasbench hpc script --scheduler slurm --cohort public-v4 --batch-size 1000 --out run.sbatch",
                   "Nothing is submitted without --submit; read the script first.", "run, batches status"),
    # ------------------------------------------------------------------ studies
    "study": ("plasbench study list\nplasbench study show mine\nplasbench study resume mine --dry-run",
              "plasbench study list shows the names; delete asks for --yes.", "workspace, runs, run"),
    "workspace": ("plasbench workspace show\nplasbench workspace check /scratch/me/studies", "The folder must exist and be writable.", "study"),
    "runs": ("plasbench runs list", "plasbench runs add FOLDER registers a results folder made elsewhere.", "study, results"),
    # ------------------------------------------------------------------ own isolates
    "init-local": ("plasbench init-local --sample iso1 --reads-1 R1.fastq.gz --reads-2 R2.fastq.gz --reference ref.fasta",
                   "The message names the file problem; reads must be paired gzipped FASTQ.", "scan-isolates, intake"),
    "scan-isolates": ("plasbench scan-isolates /data/isolates", "Exit 3 lists the isolates that are not ready.", "intake, init-local"),
    "intake": ("plasbench intake template --out my_samples.tsv\nplasbench intake scan /data/isolates", "intake check names every problem per isolate.", "init-local, scan-isolates"),
    # ------------------------------------------------------------------ tools you add
    "tools": ("plasbench tools list", "See docs/ADDING_TOOLS.md.", "tools new, tools add"),
    "tools list": ("plasbench tools list", "A broken manifest: plasbench tools validate.", "tools validate"),
    "tools validate": ("plasbench tools validate\nplasbench tools validate mytool", "Each problem is listed with the manifest key.", "tools show"),
    "tools remove": ("plasbench tools remove mytool", "Built-in tools cannot be removed.", "tools list"),
    "tools show": ("plasbench tools show mytool", "plasbench tools list shows the names.", "tools validate"),
    "tools new": ("plasbench tools new mytool", "Edit the template, then tools validate.", "tools add"),
    "tools add": ("plasbench tools add ./mytool", "plasbench tools validate lists what to fix.", "tools install"),
    "tools install": ("plasbench tools install mytool", _NET, "run"),
    # ------------------------------------------------------------------ selection and ladders
    "select-candidates": ("plasbench select-candidates --scores results/scores.tsv --samples samples.tsv --results-dir results --out-prefix selected",
                          "Needs a scored run.", "select-unknown, reconstruct"),
    "select-unknown": ("plasbench select-unknown --recommendations results/benchmark.recommendations.tsv --sample-id new1 --results-dir results",
                       "No eligible method means the evidence is too thin for that sample.", "reconstruct"),
    "candidate-dataset": ("plasbench candidate-dataset --scores results/scores.tsv --samples samples.tsv --results-dir results --out-prefix candidates",
                          "Needs a scored run.", "select-candidates"),
    "depth-ladder": ("plasbench depth-ladder --samples samples.tsv --data-dir data --out-dir ladder", "Needs seqtk: plasbench support-tools show seqtk.", "depth-report"),
    "depth-report": ("plasbench depth-report --scores ladder/results/scores.tsv --manifest ladder/manifest.tsv --out-prefix depth", "Run the ladder cohort first.", "depth-ladder"),
    "read-quality-ladder": ("plasbench read-quality-ladder --samples samples.tsv --data-dir data --out-dir rq", "Needs filtlong: plasbench support-tools show filtlong.", "read-quality-report"),
    "read-quality-report": ("plasbench read-quality-report --scores rq/results/scores.tsv --manifest rq/manifest.tsv --out-prefix rq", "Run the ladder cohort first.", "read-quality-ladder"),
    "analysis": ("plasbench analysis --list", "Each analysis needs a completed run.", "report"),
    # ------------------------------------------------------------------ truth and evidence
    "derive-amr-truth": ("plasbench derive-amr-truth --features features.tsv --truth truth.tsv --out amr.draft.tsv", "Needs the annotation and truth tables of the isolate.", "promote-amr-truth"),
    "promote-amr-truth": ("plasbench promote-amr-truth --draft amr.draft.tsv --truth truth_amr.tsv --reviewed-by NAME --database-version v1",
                          "A deliberate human step: review the draft first.", "derive-amr-truth"),
    "amr-truth": ("plasbench amr-truth check", "See docs/AMR_CURATION.md.", "amr-truth draft"),
    "amr-truth draft": ("plasbench amr-truth draft --features truth_features.tsv --truth truth.tsv --reference reference.fna --accession GCF_000000000.1 --out review.tsv",
                        "Needs the annotation of stage 2; a GFF must name the sequences as truth.tsv does.", "amr-truth promote"),
    "amr-truth compare": ("plasbench amr-truth compare --record review.tsv.record.json --review curator_a.tsv --review curator_b.tsv",
                          "Exit 1 means the curators differ; the rows are listed.", "amr-truth promote"),
    "amr-truth promote": ("plasbench amr-truth promote --record review.tsv.record.json --truth truth.tsv --reference reference.fna --tier curated --curator NAME --review review.tsv"
                          " --database-version amrfinderplus=VERSION --date 2026-01-31 --confirm-reviewed",
                          "The message names the row or option that blocks it; nothing is stored then.", "amr-truth check"),
    "amr-truth check": ("plasbench amr-truth check", "A DAMAGED entry is never used; promote it again.", "amr-truth promote"),
    "audit-truth-labels": ("plasbench audit-truth-labels --help", "Advisory: it never changes truth.", "check-results"),
    "validate-orthogonal-evidence": ("plasbench validate-orthogonal-evidence --evidence evidence.tsv", "The message names the row and column.", "report"),
    # ------------------------------------------------------------------ cohort building
    "validate-cohort": ("plasbench validate-cohort --samples cohorts/public-v1.tsv\nplasbench validate-cohort --samples my.tsv --online", _NET, "curate-cohort"),
    "curate-cohort": ("plasbench curate-cohort --candidates candidates.tsv --out-dir curated", _NET, "validate-cohort"),
    "discover-cohort": ("plasbench discover-cohort --organism 'Escherichia coli' --out-dir found", _NET, "curate-cohort"),
    "discover-design-cohort": ("plasbench discover-design-cohort --species 'Escherichia coli' --out design.tsv --evidence-out evidence.tsv", _NET, "collect-truth-provenance"),
    "collect-truth-provenance": ("plasbench collect-truth-provenance --samples my.tsv --evidence-out provenance.tsv", _NET, "validate-cohort"),
    "review-candidates": ("plasbench review-candidates --candidates candidates.tsv --out-dir shortlist", "Check the candidates file columns.", "curate-cohort"),
    "import-contributed-cohort": ("plasbench import-contributed-cohort --out-dir imported", "Reads cohorts/candidates/.", "resolve-contributed-cohort"),
    "resolve-contributed-cohort": ("plasbench resolve-contributed-cohort --candidates imported/candidates.tsv --out-dir resolved", _NET, "selection-report"),
    "selection-report": ("plasbench selection-report --name c1 --sheet c1.tsv --importer-dir imported --resolver-dir resolved --out c1.selection.json", "Give the folders of the same selection run.", "cohorts"),
    "build-publication-cohorts": ("plasbench build-publication-cohorts --out-dir pubs", _NET, "compare-published"),
    "compare-published": ("plasbench compare-published --results-dir results --samples cohorts/pub-mobsuite.tsv", "Needs a publication cohort and its results.", "build-publication-cohorts"),
    "build-ledger": ("plasbench build-ledger", "Run it from a source checkout.", "prepare-contribution"),
    "prepare-contribution": ("plasbench prepare-contribution --cohort public-v1 --new-rows new.tsv --scores results/scores.tsv", "Nothing is pushed; read the message for the failed check.", "validate-cohort"),
    # ------------------------------------------------------------------ panels, submissions, benchmark program
    "panels": ("plasbench panels list", "See docs/BENCHMARK_PANELS_AND_SUBMISSIONS.md.", "submission create"),
    "panels list": ("plasbench panels list", "Run from a source checkout.", "panels validate"),
    "panels validate": ("plasbench panels validate", "The message names the file that differs from its lock.", "panels lock"),
    "panels draft": ("plasbench panels draft panel.json v2", "Start from a released manifest.", "panels lock"),
    "panels lock": ("plasbench panels lock panel.json", "A released lock is written once only.", "panels validate"),
    "submission": ("plasbench submission list", "See docs/SUBMISSION_TROUBLESHOOTING.md.", "submission create"),
    "submission offer": ("plasbench submission offer --results-dir results", "It only reads: a run that fits no panel is told so, and nothing is sent.", "submission create"),
    "submission create": ("plasbench submission create --panel panel.json --help", "The run must cover the panel's isolates.", "submission validate"),
    "submission validate": ("plasbench submission validate bundle/manifest.json --panel panel.json", "Each code is explained in docs/SUBMISSION_TROUBLESHOOTING.md.", "submission package"),
    "submission package": ("plasbench submission package bundle/manifest.json --panel panel.json", "Validate first.", "submission submit"),
    "submission submit": ("plasbench submission submit bundle/manifest.json --panel panel.json", "Needs a GitHub sign-in; nothing is sent before you confirm.", "submission package"),
    "submission ingest": ("plasbench submission ingest bundle.zip --panel panel.json", "Duplicates are reported, not overwritten.", "submission state"),
    "submission add": ("plasbench submission add bundle.zip --checkout repo --submitter NAME", "Curator step.", "submission ingest"),
    "submission state": ("plasbench submission state ID --to accepted --actor NAME --reason checked", "submission list shows ids and states.", "submission list"),
    "submission list": ("plasbench submission list", "Check the archive folder.", "submission export"),
    "submission export": ("plasbench submission export ID --out bundle.zip", "submission list shows ids.", "submission list"),
    "submission score": ("plasbench submission score bundle/manifest.json --panel panel.json", "Needs the panel's truth references on this computer.", "submission validate"),
    "benchmark": ("plasbench benchmark --help", "See docs/EXTERNAL_BENCHMARK_PROTOCOL.md.", "panels, submission"),
    "metric-audit": ("plasbench metric-audit list", "validate names the definition without a review.", "benchmark"),
    "import-external-benchmark": ("plasbench import-external-benchmark --predictions pred.tsv --out-dir ext --source-repository URL --source-revision abc --citation REF",
                                  "Native ranks are never changed.", "report"),
    # ------------------------------------------------------------------ metagenomics
    "metagenomics": ("plasbench metagenomics validate --samples communities.tsv", "See docs/METAGENOMICS.md.", "run"),
    "metagenomics validate": ('plasbench metagenomics validate -s meta_samples.tsv',
        'Each message names the row and column; docs/METAGENOMICS.md#the-community-sheet.', 'metagenomics init-sheet, metagenomics score'),
    "metagenomics score": ('plasbench metagenomics score -s meta_samples.tsv -p predictions_meta -o results_meta',
        'Check the file names and contig IDs: docs/METAGENOMICS.md#when-something-goes-wrong.', 'metagenomics validate, metagenomics report'),
    "metagenomics report": ('plasbench metagenomics report -s meta_samples.tsv -o results_meta',
        'The folder needs the result tables of metagenomics score.', 'metagenomics score, open-report'),
    "metagenomics init-sheet": ('plasbench metagenomics init-sheet --reads-dir reads --out meta_samples.tsv',
        'Files must be named <sample>_R1/_R2 or _1/_2; an existing sheet is never overwritten.', 'metagenomics validate, run'),
    "metagenomics simulate": ('plasbench metagenomics simulate --replicons replicons.tsv --out-dir sim --seed 42',
        "Check the replicon table's record and fasta columns.", 'metagenomics build-truth, run'),
    "metagenomics build-truth": ('plasbench metagenomics build-truth --assembly assembly.fasta --replicons replicons.tsv --out truth_contigs.tsv',
        'minimap2 must be installed, and the references must be the ones behind the assembly.', 'metagenomics simulate, metagenomics score'),
    "metagenomics compare": ('plasbench metagenomics compare --first results_a --second results_b',
        'Both folders need metagenomic result tables.', 'metagenomics score'),
    "metagenomics export-bioboxes": ('plasbench metagenomics export-bioboxes -s meta_samples.tsv -p predictions_meta --out-dir bioboxes',
        'The sheet needs truth, or the folder needs bins tables.', 'metagenomics import-bioboxes'),
    "metagenomics import-bioboxes": ('plasbench metagenomics import-bioboxes --input binning.tsv --tool mytool --predictions-dir predictions_meta',
        'Give a file of plasmid bins with SEQUENCEID and BINID columns.', 'metagenomics export-bioboxes, metagenomics score'),
    "metagenomics normalize-plasmids": ('plasbench metagenomics normalize-plasmids --assembly assembly.fasta --plasmids plasmids.fasta --tool mytool --out predictions_meta/mytool/c1.bins.tsv',
        'Use the assembly the tool was run on.', 'metagenomics score'),
    "metagenomics bin-classifier": ('plasbench metagenomics bin-classifier --clusters clusters.tsv --classification c1.classification.tsv --assembly assembly.fasta --tool mybinner --out predictions_meta/mybinner/c1.bins.tsv',
        "Cluster contig names must be the assembly's.", 'normalize-meta-classifier, metagenomics score'),
    "metagenomics coverage": ('plasbench metagenomics coverage --assembly assembly.fasta --sample s1,r1.fastq.gz,r2.fastq.gz --out coverage.tsv',
        'minimap2 must be installed.', 'metagenomics bin-classifier'),
    "metagenomics import-host-evidence": ('plasbench metagenomics import-host-evidence --table hosts.tsv --community c1 --source hic_run --out results_meta/metagenomics.host_evidence.tsv',
        'The table needs contig_id, host and method.', 'metagenomics report'),
    "metagenomics tools": ('plasbench metagenomics tools',
        'The registry is config/metagenomic_tools.tsv.', 'run'),
    "metagenomics hpc-script": ('plasbench metagenomics hpc-script -s meta_samples.tsv -o results_meta --scheduler slurm --meta-tools genomad --out run_meta.sbatch',
        'Check partition and account names with your cluster.', 'run, hpc script'),
    "metagenomics fetch-references": ('plasbench metagenomics fetch-references --out-dir references',
        'plasbench net ; a changed record is refused by its checksum.', 'metagenomics simulate'),
    "metagenomics replicons-from-genomes": ('plasbench metagenomics replicons-from-genomes --genomes genomes --out replicons.tsv',
        'Check the .review.tsv and give --overrides for wrong calls.', 'metagenomics build-truth'),
    "metagenomics camisim-truth": ('plasbench metagenomics camisim-truth --mapping gsa_mapping.tsv.gz --genomes source_genomes --out truth_contigs.tsv',
        'Give --sequence-id-map when record ids were renamed.', 'metagenomics score'),
    "metagenomics scenarios": ('plasbench metagenomics scenarios',
        'The catalogue is config/metagenomic_scenarios.tsv.', 'metagenomics stress-design'),
    "metagenomics stress-design": ('plasbench metagenomics stress-design --replicons replicons.tsv --scenario depth --out-dir stress',
        'The base table must hold replicons that fit the scenario.', 'metagenomics scenarios, metagenomics combine'),
    "metagenomics consensus": ('plasbench metagenomics consensus -p predictions_meta --tools toolA toolB --community c1',
        'Every named tool needs a bins table for the community.', 'metagenomics score'),
    "metagenomics replay": ('plasbench metagenomics replay --results-dir results_meta --out-dir replayed',
        'Exit 1 means not reproduced; replay_report.json says why.', 'metagenomics compare'),
    "metagenomics combine": ('plasbench metagenomics combine --results results_a results_b --out-dir combined',
        'Every folder needs metagenomic result tables.', 'metagenomics compare'),
    "metagenomics scaling": ('plasbench metagenomics scaling --sizes 1000 100000 --out scaling.tsv',
        'Sizes are contig counts of at least 10.', 'profile-run'),
    "metagenomics import-plasmaag": ("plasbench metagenomics import-plasmaag --candidates candidate_plasmids.tsv --assembly assembly.fasta --out predictions_meta/plasmaag/c1.bins.tsv",
        "Run PlasMAAG on the same assembly the truth was built for.", "metagenomics score"),
    "audit-meta-cohort": ("plasbench audit-meta-cohort --manifest communities.tsv --out audit.json", "The report lists each gap.", "metagenomics"),
    "design-meta-synthetic": ("plasbench design-meta-synthetic --members members.tsv --out-dir design --seed 1 --simulator-version v1 --container-image img --container-digest sha256:abc",
                              "It writes a design only.", "audit-meta-cohort"),
    "validate-meta-intake": ("plasbench validate-meta-intake --help", "Check the intake table columns.", "metagenomics"),
    "materialize-meta-bmock12": ("plasbench materialize-meta-bmock12 --out-dir bmock12", _NET, "metagenomics"),
    "normalize-meta-classifier": ("plasbench normalize-meta-classifier --tool genomad --input sample_aggregated_classification.tsv --out predictions_meta/genomad/community_01.classification.tsv", "Check the tool's output columns.", "metagenomics"),
    "import-mobilome-evidence": ("plasbench import-mobilome-evidence --gff map.gff --community c1 --sample s1 --out evidence.tsv", "Evidence is never scored.", "metagenomics"),
    # ------------------------------------------------------------------ help, window
    "commands": ("plasbench commands\nplasbench commands run\nplasbench commands --search 'disk space'", "Use fewer words.", "docs, troubleshoot"),
    "docs": ("plasbench docs\nplasbench docs --help", "The guides are also in the docs/ folder.", "commands"),
    "concept-note": ("plasbench concept-note", "Read docs/ instead.", "docs"),
    "ask": ("plasbench ask 'how do I run a cohort in batches?'", "Needs an AI provider signed in (plasbench ai status); the commands dictionary works offline.", "commands, troubleshoot"),
    "ai": ("plasbench ai status", "Sign in is done in the window.", "ask"),
    "ai status": ("plasbench ai status", "Not signed in is not an error for runs.", "ask"),
    "ai signout": ("plasbench ai signout --help", "ai status shows the providers.", "ai status"),
    "ui": ("plasbench ui\nplasbench ui --help", "On a server without a display use the commands instead: docs/CLI_PARITY.md.", "stop, ui-state"),
    "desktop-icon": ("plasbench desktop-icon", "Desktop only.", "ui"),
    "picker-check": ("plasbench picker-check", "Desktop only.", "ui"),
}

EXITS = {
    "status": "0 shown; with --exit-code: 0 finished clean, 1 failed or finished with warnings, 2 running, 3 stale or unknown",
    "run": "0 done (failed tool runs are listed as warnings unless PLASBENCH_FAIL_ON_WARNINGS=1); 2 wrong usage; 6 too little disk or an unwritable folder; 130 interrupted; other codes: plasbench explain CODE",
    "setup": "0 ready; 3 something required is missing; 2 wrong usage",
    "doctor": "0 ready; 3 something required is missing; 2 wrong usage",
    "hpc doctor": "0 ready; 3 problems found (numbered fix list); 2 wrong usage",
    "open-report": "0 opened; 2 no browser or display (the path is printed)",
    "scan-isolates": "0 all ready; 3 some isolates are not ready",
    "net": "0 reachable; 3 something is unreachable",
}

# Help for options whose parser definition has none. Key: the long option, or the argument name.
FLAGS = {
    "--account": "Scheduler account to charge.", "--actor": "Who is making this change (recorded).",
    "--allow-short-read-first": "Also accept truth assembled short-read-first.", "--analysis-track": "Input track to select within: short_read, long_read or hybrid.",
    "--ani": "ANI table of the external benchmark.", "--api-key": "NCBI API key. Prefer the NCBI_API_KEY environment variable: arguments are visible to other users.",
    "--candidates": "Candidate table to read.", "--citation": "How to cite the external source.", "--cohorts-dir": "Folder of the cohort files.",
    "--community": "Community identifier the evidence belongs to.", "--conda-env": "Conda environment the job activates.", "--container-digest": "Digest of the simulator container.",
    "--container-image": "Simulator container image.", "--country": "Keep only these countries.", "--cpus": "CPUs per job.", "--data-dir": "Folder holding the downloaded inputs.",
    "--depths": "Read depths of the ladder.", "--email": "Contact e-mail sent to NCBI (or NCBI_EMAIL).", "--evidence-out": "Where to write the evidence table.",
    "--gff": "GFF3 file to import.", "--importer-command": "Importer command to record in the report.", "--importer-dir": "Output folder of the importer.",
    "--input": "Input file.", "--intake": "Intake table to check.", "--json": "Print machine-readable JSON.", "--ledger": "Accession ledger of cohorts already used.",
    "--lines": "Number of lines to print.", "--manifest": "Manifest file to read.", "--max-assemblies": "Stop after this many assemblies.",
    "--max-checks": "Stop after this many online checks.", "--max-clusters-per-species": "At most this many clusters per species.",
    "--max-per-bioproject": "At most this many per BioProject.", "--max-per-organism": "At most this many per organism.", "--max-reports": "Stop after this many assembly reports.",
    "--mem-gb": "Memory per job in GB.", "--metric": "Score column to summarize.", "--min-clusters": "Smallest number of clusters required.",
    "--min-coverage": "Smallest coverage a candidate needs.", "--min-recent": "Smallest number of recent isolates required.", "--min-samples": "Smallest number of samples a recommendation needs.",
    "--name": "Name of the cohort.", "--out": "Output file.", "--out-dir": "Output folder.", "--out-prefix": "Path prefix of the output files.",
    "--predictions": "Predictions table to import.", "--reason": "Why the state changes (recorded).", "--region": "Keep only these regions.",
    "--release-ready": "Require everything a public release needs.", "--resolver-command": "Resolver command to record in the report.",
    "--resolver-dir": "Output folder of the resolver.", "--results-dir": "Results folder of the run.", "--sample": "Sample identifier.", "--sample-id": "Sample identifier.",
    "--samples": "Sample sheet (TSV).", "--scheduler": "Batch scheduler: slurm, pbs or sge.", "--scores": "scores.tsv of the run.", "--seed": "Random seed (the same seed gives the same result).",
    "--sheet": "Cohort sheet.", "--simulator": "Read simulator.", "--simulator-version": "Simulator version.", "--source-repository": "Repository the results came from.",
    "--source-revision": "Commit or release of that repository.", "--species": "Species to search for.", "--study": "Study name.", "--target-clusters": "Clusters wanted per species.",
    "--target-per-species": "Isolates wanted per species.", "--threshold": "Probability above which a call counts.", "--tool": "Tool whose output is read.",
    "--tool-status": "tool_status.tsv of the run.", "--validate-command": "Validation command to record in the report.",
    "action": "What to do.", "code_or_text": "An exit code, or words from the error.", "cohorts_action": "list or info.", "items": "Setting names, or KEY=VALUE pairs for set.",
    "name": "Name.", "names": "Study names.", "path": "Folder or file path.", "runs_action": "list, show, add, forget or delete.", "submission_id": "Submission identifier.",
    "target": "Run identifier or folder.", "workspace_action": "show, check or set.",
}

# command -> rows of config/troubleshooting.tsv shown with it (`plasbench commands NAME`, docs/COMMANDS.md)
TOPICS = {
    "metagenomics validate": ["meta-truth-missing"], "metagenomics score": ["meta-id-mismatch", "meta-no-tables", "meta-truth-missing"],
    "metagenomics build-truth": ["meta-truth-projection"], "install-tools": ["conda_solve", "read_only_env", "download_failed", "meta-missing-tools"],
    "run": ["meta-assembly-failed", "meta-tool-failed", "meta-missing-tools", "run_stuck", "run_killed", "out_of_memory", "disk_full", "stale_lock", "download_failed", "stale_results", "resume_crash", "array_task_failed", "batch_plan_refused",
            "filter_matches_nothing", "local_inputs_missing", "wrong_allocation", "reads_removed", "setting_ignored"],
    "report": ["report_problem", "multiqc_absent"], "status": ["run_stuck", "stale_marker", "warnings_exit_zero"], "diagnose": ["run_stuck", "run_killed"],
    "logs": ["tool_failed_one", "adapter_columns"], "results": ["tool_failed_one", "empty_prediction", "warnings_exit_zero"], "explain": ["run_killed", "report_issue"],
    "batches": ["array_task_failed"], "batches status": ["array_task_failed"], "batches plan": ["batch_plan_refused"], "batches consolidate": ["consolidate_conflict"],
    "cohort-summary": ["filter_matches_nothing"], "enrich-sheet": ["offline_node", "rate_limit"], "clean": ["disk_full", "reads_removed"], "disk-usage": ["disk_full"],
    "check": ["conda_solve", "database_missing"], "setup": ["conda_solve", "read_only_env", "database_missing", "disk_full"], "doctor": ["conda_solve", "database_missing"],
    "update-tools": ["conda_solve", "read_only_env", "download_failed"], "databases": ["database_missing", "checksum_mismatch"], "support-tools": ["multiqc_absent", "database_missing"],
    "runtime": ["docker_problem", "apptainer_problem"], "hpc doctor": ["wrong_allocation", "offline_node", "other_host_lock"], "hpc prestage": ["offline_node", "download_failed", "checksum_mismatch"],
    "hpc script": ["array_task_failed", "warnings_exit_zero", "wrong_allocation"], "settings": ["setting_ignored"], "validate-cohort": ["cohort_invalid", "crlf_sheet"],
    "net": ["offline_node", "rate_limit"], "stop": ["other_host_lock", "stale_marker"], "study": ["resume_crash"], "upgrade": ["offline_node"], "ui": ["window_wont_open"],
}


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------
# More worked examples for the commands people combine most: what to type for each real situation. They are checked like the first examples (they must parse).
# Which tools a run uses, and the commands for every tool: docs/TOOL_COMMANDS.md (generated).
_MORE = {
    "run": (
        "plasbench run --cohort public-v4 --batch-size 200 --all-batches                      # every batch in turn, then the consolidated results and report\n"
        "plasbench run --cohort public-v4 --batch-size 200 --batch 3                           # only batch 3 (for example one array task)\n"
        "plasbench run --cohort public-v4 --batch-size 200 --batches 2-4,7 --keep-going        # these batches; carry on when one fails\n"
        "plasbench run --cohort public-v4 --batch-size 200 --all-batches --no-consolidate      # all batches, merge later with: plasbench batches consolidate\n"
        "plasbench run --cohort public-v4 --batch-size 200 --plan-only                         # write and print the batch plan; run nothing\n"
        "plasbench run --cohort public-v4 --set RUN_GENOMAD=1 --set RUN_PLASME=1               # the default tools plus two more (docs/TOOL_COMMANDS.md)\n"
        "plasbench run --cohort public-v4 --set RUN_PLATON=0 --set RUN_PLASMIDSPADES=0         # fewer tools: only mob_recon\n"
        "plasbench run --cohort public-v4 --install-missing-tools --set RUN_PLASCOPE=1         # install an enabled tool that is missing, then run\n"
        "plasbench run --cohort public-v4 --force-rerun-tools                                  # run the tools again even where results exist\n"
        "plasbench run --cohort public-v4 --analysis-track long_read                           # score only long-read tools this run\n"
        "plasbench run --cohort public-v4 --tool all --accept-tool-changes                     # also run every tool you added yourself\n"
        "plasbench run --cohort public-v4 --threads 16 --parallel-samples 4 --parallel-tools 2 --memory-gb 64\n"
        "plasbench run --local-inputs --cohort public-v4 --data-dir /scratch/data --study big  # offline: inputs already staged (hpc prestage)\n"
        "plasbench run 0 1 --cohort public-v4 --study big                                      # only stages 0-1: set up and download\n"
        "plasbench run 6 --study big                                                           # only stage 6: aggregate and report again\n"
        "plasbench run --mode meta -s meta_samples.tsv --meta-tools genomad --study meta-first # metagenomic track: assemble, run tools, score\n"
        "plasbench run --mode meta -s meta_samples.tsv -p predictions_meta -o results_meta     # metagenomic track: score your own tables"),
    "hpc prestage": (
        "plasbench hpc prestage --cohort public-v4 --dbs --tools all --dry-run                 # every tool profile and database, show only\n"
        "plasbench hpc prestage --cohort public-v4 --dbs --tools all --batch-size 200          # download every batch; prints a compute command that runs all batches and consolidates\n"
        "plasbench hpc prestage --cohort public-v4 --dbs --enable genomad plasme --batch-size 200   # install just those tools and switch them on for the compute run\n"
        "plasbench hpc prestage --cohort public-v4 --tools reconstruction assembly             # whole install profiles\n"
        "plasbench hpc prestage --samples my_samples.tsv --data-dir /scratch/data --study mine\n"
        "plasbench hpc prestage --cohort public-v4 --batch-size 200 -- --max-isolates 1000     # other run flags go after --"),
    "hpc script": (
        "plasbench hpc script --scheduler slurm --cohort public-v4 --batch-size 200 --partition long --time 2-00:00:00 --cpus 16 --mem-gb 64 --out run.sbatch\n"
        "plasbench hpc script --scheduler slurm --cohort public-v4 --batch-size 200 --plan --out run.sbatch   # count tasks from the real batch plan\n"
        "plasbench hpc script --scheduler slurm --cohort public-v4 --batch-size 200 --out run.sbatch -- --set RUN_GENOMAD=1 --set RUN_PLASME=1\n"
        "plasbench hpc script --scheduler pbs --cohort public-v4 --batch-size 200 --out run.pbs\n"
        "plasbench hpc script --scheduler sge --cohort public-v4 --batch-size 200 --sge-pe smp --out run.sge\n"
        "plasbench hpc script --scheduler slurm --cohort public-v1 --single --modules 'apptainer' --requeue --out one.sbatch\n"
        "plasbench hpc script --scheduler slurm --cohort public-v4 --batch-size 200 --out run.sbatch --submit   # submit the array and the dependent consolidate job"),
    "hpc": (
        "plasbench hpc doctor --compute --cohort public-v4                                     # on a compute node: is it ready, offline?\n"
        "plasbench hpc prestage --cohort public-v4 --dbs --tools all --batch-size 200          # on the login node\n"
        "plasbench hpc script --scheduler slurm --cohort public-v4 --batch-size 200 --out run.sbatch"),
    "install-tools": (
        "plasbench install-tools list                                   # every profile and what it installs\n"
        "plasbench install-tools all --dry-run                          # what installing everything would do\n"
        "plasbench install-tools reconstruction --yes                   # the default tools (mob_recon, platon)\n"
        "plasbench install-tools genomad --yes                          # one tool's profile; then switch it on with --set RUN_GENOMAD=1\n"
        "plasbench install-tools plasme --yes\n"
        "plasbench install-tools trycycler --yes                        # isolated environment (its own conda env)\n"
        "plasbench install-tools docker                                 # the container engine (prints the steps if it cannot install it)"),
    "settings": (
        "plasbench settings list\n"
        "plasbench settings describe RUN_GENOMAD\n"
        "plasbench settings set RUN_GENOMAD=1\n"
        "plasbench settings unset RUN_GENOMAD\n"
        "plasbench settings get THREADS"),
    "batches": (
        "plasbench batches plan --cohort public-v4 --batch-size 200 --study big\n"
        "plasbench batches status --study big\n"
        "plasbench batches consolidate --study big"),
    "batches plan": (
        "plasbench batches plan --cohort public-v4 --batch-size 200 --study big --replan       # accept a changed plan; the old one is kept\n"
        "plasbench batches plan --samples my_samples.tsv --batch-size 50 --study mine"),
    "tools": (
        "plasbench tools new mytool                                     # write a commented manifest template\n"
        "plasbench tools validate\n"
        "plasbench tools install --help"),
    "check": (
        "plasbench check --yes                                          # install missing tools and databases"),
    "clean": (
        "plasbench clean --study big --policy minimal --apply --yes\n"
        "plasbench clean --study big --policy aggressive --apply --yes"),
}


def _merge_more():
    for name, extra in _MORE.items():
        if name in NOTES:
            examples, fails, related = NOTES[name]
            have = {e.split(" #")[0].strip() for e in examples.split("\n") if e}
            added = "\n".join(e for e in extra.split("\n") if e and e.split(" #")[0].strip() not in have)
            NOTES[name] = ((examples + "\n" + added) if added else examples, fails, related)


_merge_more()


# Values the generated one-line usage of an option should show (an option not listed gets a value guessed from its type, choices or metavar).
VALUES = {
    "--tools": "core", "--panel-manifest": "panel.json", "settings:items": "list", "databases:name": "list", "workspace:path": "check /data/plasbench-studies", "benchmark:benchmark_args": "baseline", "analysis:analysis_args": "stratify-recovery --out out.tsv", "runs:target": "list",
    "cohorts:name": "list", "runtime:choice": "status", "report-pdf:--out": "report.pdf",
    "stages": "0 1", "name": "NAME",
    "--cohort": "public-v4", "--samples": "my_samples.tsv", "--study": "mine", "--threads": "8", "--data-dir": "/scratch/data", "--results-dir": "results", "--batch-size": "200",
    "--batch": "3", "--batches": "2-4,7", "--max-isolates": "100", "--organism": "Escherichia coli", "--date-from": "2024", "--memory-gb": "64", "--parallel-samples": "4",
    "--parallel-tools": "2", "--set": "RUN_GENOMAD=1", "--tool": "all", "--scheduler": "slurm", "--cleanup": "reads", "--policy": "reads", "--analysis-track": "long_read",
    "--partition": "long", "--time": "2-00:00:00", "--cpus": "16", "--mem-gb": "64", "--out": "run.sbatch", "--plasmidec": "on", "--runtime": "docker",
}
