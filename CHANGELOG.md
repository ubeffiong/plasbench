# Changelog

All notable changes to PlasBench are documented here. Version numbers follow
[Semantic Versioning](https://semver.org/). A Git tag is a source snapshot;
the matching GitHub Release is the published distribution with verified
archives, container references, and release notes.

The v0.1.x series was renumbered on 2026-09-09 from an earlier, denser
v0.1.0-v0.2.8 sequence (19 tags) down to 5 milestone releases. Each entry
below folds in every change from the tags it supersedes -- nothing from that
history is lost, only the numbering is cleaner. See
[docs/releases/](docs/releases/) for the full per-version notes.

## [Unreleased]



### Added -- the Evidence workbench view of the report (package W0)

A new view of the existing report lists every PEFR, posterior-graph and model table the run wrote, says where each is drawn (not run, planned, or drawn in the Reliability and models view), and gives the report one selection that later panels follow: an isolate and tool bar, a detail drawer, a `pb:select` event and an address that restores the selection. A page with none of these tables is unchanged byte for byte, and the view adds no second page, file or command. `config/workbench_wiring.tsv` records the package that will draw each of the 284 columns; `test/test_workbench_wiring.py`, `test/test_workbench_view.py` and `test/test_workbench_browser.py` keep it true. README section "Shown in the report: the Evidence workbench view" and `docs/REPORT_WORKBENCH.md` describe it. The claim, posterior, structure and reliability panels follow in later packages.

### Added -- the command bar dims the chart marks of the rows it hides

The command bar of the Reliability and models view used to hide table rows only; a chart kept every mark. Now the marks of the range, bar, stacked-bar, matrix and scatter charts carry `data-row`, the position of their row in the table behind the card, and the bar dims the marks of the rows it hides (the opacity is set on the mark, so an exported SVG shows it too). The card says how many of the drawn rows are shown. A curve or a cell that sums several rows has no single row to follow; its card says so and the table under it is filtered. Nothing is recomputed: the axes stay where they are. One decision per row now comes from the rows stored with the card, for the table row and the mark alike. Tests: `test/test_chart_row_links.py` (every mark names its own row, also with the input reversed; a link is removed rather than left pointing at another row) and new checks in `test/test_models_bar_browser.py`.

### Fixed -- two tests that the merged work had left failing

`test/test_report_atlas_coverage.py` now lists `bin_features` as drawn in the Bins view's detail panel, and `test/test_models_neutrality.py` names the one chart module that may import the calibration helpers to draw a curve (no scorer may).

### Added -- `benchmark.bin_features.tsv` and a feature map for each predicted bin

`plasbench analysis bin-scorecard` now also writes `benchmark.bin_features.tsv` (append-only contract): one row per annotated feature of each predicted bin, with the contig, the contig's offset in the bin and the start and end on the contig. The report's detail panel draws it as a circle only when the assembly graph closes the bin, otherwise as contigs on a line (a boundary is not a join). Maintenance genes have no coordinates and are not on the map; a bin that was not annotated has no rows; a blank position is blank, never 0. No scorer reads it.

### Documented -- the model and bin views of the report

README sections "Shown in the report: the Reliability and models view" and "Added on 2 January" give the formulas (isotonic reliability curve, coverage band, kernel density, treemap, query grammar), the choices, what each is not and what is not built; `docs/METHODS.md`, `docs/MODEL_VALIDATION.md`, `docs/REPORT_MODELS.md` (with how each piece is tested) and `docs/BIN_SCORECARD.md` are updated; six capabilities are listed in `docs/CAPABILITIES.md`.

### Fixed -- gplas2_mob "no suitable plasmids" was still recorded as failed
- The fix that records gplas's own "There are no suitable plasmids to create the walks" answer as a completed run with an empty prediction wrote its marker one folder
  above the one `adapters/adapt_gplas.sh` reads (`OUT/`, while the adapter is given `OUT/results`). The adapter never saw it, exited 3 ("no output from gplas") and
  `tool_status.tsv` still said `failed` for *E. coli* samn21037614 in the fourth OPBI trial run (2 January 2027). The marker is now written under `OUT/results/`.
  `test/test_gplas_predict_or_none.sh` now runs the adapter on the folder `04_run_tools.sh` gives it, and fails without the fix (the earlier unit test put the marker in the
  adapter's own folder, so it could not see the mismatch).

### Added -- a figure pack, shared search and a measured budget for the model and bin views

Both the Reliability and models view and the Bins view get a **Figure pack (zip)** button that saves every visible card as SVG and CSV, each stamped with the version line (`assets/report/figure_pack.html`, a stored zip written in the page and checked against Python's `zipfile`). The models bar now folds away a card when none of its rows match, and its text box is shared with the Bins search. `test/test_report_budget.py` measures the size and build time of the new sections (a 30000-row table gives a section no bigger than a 4000-row one) and prints the margin.

### Added -- linked charts in the Bins view: brushing, parallel coordinates, ridgeline, treemap, summaries and comparison

Under the matrix of bins, an *Explore the bins* panel draws the table's rows as linked charts: parallel coordinates of seven features and a GC-difference against copy-number scatter, each with a brush that hides the bins outside the range everywhere; a ridgeline of copy number by tool; a treemap of bases by tool and summary that filters the table on click; summaries by size band, check and copy-number spread; and a comparison of up to four pinned bins. A blank is never read as zero, brush and pins are kept in the address, and the pure parts are tested in Node and the interactions in a headless browser. See [docs/BIN_SCORECARD.md](docs/BIN_SCORECARD.md).

### Changed -- plsMD now runs a faster BLAST mode by default (megablast), and the first timing is recorded

- `PLSMD_BLAST_TASK` now defaults to `megablast`; `blastn` (upstream's own mode) stays available by setting it. plsMD's preprocessing spent almost all of its 13,234 s on `blastn -task blastn` against the full PLSDB. On a 450 kb slice `megablast` took 8 s against 335 s with the same hits; on the whole first real isolate it finished preprocessing in 102 s, and three of four records were identical while the fourth was 611 bp shorter, so it is a departure from upstream, recorded in every completed status reason (`BLAST task: megablast (upstream uses blastn)`). plsMD itself is still opt-in and is not one of the five registered tools, so no registered score, rank or setting changes; the 13,234 s run of 31 December used `blastn`, so it is the reference for what `blastn` gives. `blastn -mt_mode 1` was slower (one long contig cannot be split) and is not offered. Needs a plsMD installed with the current `plasbench install-tools plsmd`, which patches the one line. Evidence: `docs/tool-inventory/evidence/2027-01-02_plsmd_blast_task_benchmark.tsv`.

### Documentation -- every environment variable the code reads is documented, and a test keeps it so
- `docs/ENVIRONMENT_VARIABLES.md` (new, linked from the README and from `docs/SETTINGS.md`) describes the 150 variables the code reads that are not settings of `config/config.sh`: the operating-system, CI and scheduler variables it reads, credentials and licences, the switches of a run, downloads, tool installs, Docker and cluster use, the command line and web app, and the test hooks. 106 of them were in no document before; the descriptions were written from the code that reads each.
- `test/test_environment_variables.py` fails when the code reads a variable that is in none of `config/config.sh`, `docs/SETTINGS.md` and the new page, and when the page names a variable nothing reads. It counts `os.environ`, `environ` and `env` reads and ignores `env["NAME"] = value`, which sets a variable for a child process.

### Fixed -- the Pfam fetch for the maintenance search survives a passing network fault
- `plasbench analysis maintenance-hmm fetch` stopped at the first HTTP error, so one answer of 404 from InterPro for PF06296 (a 404 on one day, 200 the next) left the maintenance search with no HMM file at all. A timeout or 404 is now tried three times. A family that still answers 404 on every try is skipped with a warning and listed under `unavailable` in `maintenance.sources.json`; any other error that lasts is raised, so a passing fault cannot silently shrink the search; when no family downloads, the fetch fails.
- With the twelve families fetched (from a machine that can reach EBI; WSL here could not), the maintenance search found partition and toxin-antitoxin families on the bins of all four trial isolates, where it was blank on every bin before.

### Documentation -- trial runs 2 and 3, and the OSF wording for the trial

- `docs/registration/trial-run-2-2026-12-29.md` records the two later runs of the four-isolate trial (28 to 30 December 2026): all four isolates assembled, 1 of 24 tool runs failed (gplas2's own "no plasmid" message, recorded as a failure because the trial's checkout lacks the later correction). `docs/registration/osf-trial-paragraph.md` is the corrected paragraph for the OSF form (the earlier wording said the second trial had not been run) with a table of what changed. The trial is still not clean; a fourth run on rebuilt environments and verified databases is needed before the registered run.

### Added -- more in the Bins view of the report

A bin's detail panel now draws its replicons as a network (listed co-resident pairs green, unlisted pairs of one type red as chimera candidates, any other pair grey and *unverified*, never compatible); each check's *rules* link carries its category's parameters; the provenance section shows which tools use which evidence and the SHA-256 of `scores.tsv` with the statement that the checks never read or change it; and the panel links to the plasmid maps, assembly graph, consensus tables and reconstruction levels where they exist. See [docs/BIN_SCORECARD.md](docs/BIN_SCORECARD.md).

### Added -- a command bar for the Reliability and models view

A bar over the view filters the table rows already on the page: free text, model state, and a query over column headers such as `stratum = all and heldout_units >= 200` (`= != < <= > >= ~` joined by `and`; a blank never passes a number test; `or` and `not` are refused with a reason, and nothing is evaluated as code). The filter is kept in the address, can be copied as a link, exported as JSON, and is announced as a `pb:filter` event. The Python grammar (`python/report_query.py`) and its JavaScript twin give the same answers on the same cases, and a browser test drives the bar. See [docs/REPORT_MODELS.md](docs/REPORT_MODELS.md).

### Added -- the charts of the evaluation-side models, in the existing report

The Reliability and models view now draws every model table as a card with its table, CSV and evidence chip: the reliability of the calibrated probability (isotonic curve and ten bins, joined to the truth label), error before and after calibration, precision by tier, observed against nominal conformal coverage, the reliability lower bound per unit, evidence families in sensitivity and false-positive space, the dependence between families, the feasible copy number of each molecule, ablation against the baseline and by genus, feature models against ridge, and registered against exact dissimilarity. A withheld model shows its reason and no chart; a blank is left out and counted. `config/model_report_wiring.tsv` now places every column of the fifteen model tables on a card. See [docs/REPORT_MODELS.md](docs/REPORT_MODELS.md).

### Added -- `plasbench analysis alignment-gate-audit`: why a tool's headline precision can read 1.000

- The first real plsMD run scored precision 1.000 and recall 0.203 although its four records total 154,188 bp. Cause: the scorer counts a predicted base only when its alignment passes the identity floor, and a row's identity is matches over block length including gap columns, so three alignments of plsMD's 110,942 bp record that cross large gaps (row identity 0.43 to 0.68, gap-compressed 0.9989 to 0.9999) were dropped whole; 79.4% of the prediction was unscored and the strict precision is 0.205. The new command prints, per tool, the bases lost to the gate and the truth bases a gap-compressed identity would cover (0.635 of the plasmid, against 0.203 scored). It is a diagnostic and changes no score; whether the scorer should change is left to the maintainer. Documented in `docs/METHODS.md` (known limitations) and tested in `test/test_alignment_gate_audit.py`.
- Database overlap checked for plsMD and HyAsP: PLSDB 2024_05_31_v2 has no copy of the isolate's plasmid (best relative 80.9% covered at 97.8%), so the results are not inflated by the isolate's own plasmid, only helped by relatives, which is what a reference-based tool uses. Evidence in `docs/tool-inventory/evidence/`.

### Added -- the "Reliability and models" view of the report

The existing report gets a view that shows what the evaluation-side models can say yet: a state chip per model, clusters or held-out units seen against the gate in `config/model_gates.tsv`, the reason a model is withheld, the cohort-run batch count, and a model-card browser with copyable input hashes. A page with no model output is unchanged byte for byte. `config/model_report_wiring.tsv` and `test/test_model_report_wiring.py` keep every column of the fifteen model tables and every card key wired to an element or an honest reason. See [docs/REPORT_MODELS.md](docs/REPORT_MODELS.md).

### Fixed -- the PLSDB download is pinned, and its .bz2 archive now unpacks

- The PLSDB 2024_05_31_v2 FASTA is pinned in `config/download_checksums.tsv` (Figshare URL `https://ndownloader.figshare.com/files/49859772`, SHA-256 of the decompressed FASTA `e654c106...587a`, 7,425,668,755 bytes, 72,556 records). Figshare publishes only an MD5 for the archive (`11e4e64f972e61f3183fd0af26163f2a`); a fresh download matched it, and its decompressed SHA-256 equals the hash recorded for the file the add-on runs used, so those runs used the published release. The PLSDB site's own `download_fasta` link is an HTML page.
- `env/download_plsdb.sh` unpacked only `.gz`, so the Figshare `.bz2` would have been refused as not FASTA; it now unpacks `.bz2` too, with a test. plsMD's BLAST was `blastn 2.13.0+`. Evidence: `docs/tool-inventory/evidence/2027-01-01_plsdb_2024_05_31_v2_checksums.tsv`.

### Added -- first real plsMD run, with its evidence kept

- plsMD was run for the first time on a real isolate (`ng_samn62266361`) against the full PLSDB 2024_05_31_v2 (7,425,668,755 bytes, 72,556 sequences; SHA-256 observed, not verified against a published value): 4 records, no false-positive records, length-weighted bin precision 1.000 (strict 0.205), recall 0.203, F1 0.337 (strict 0.204), CPRR 0/1, 13,234 s. One isolate; not a ranking. The score rows of all three add-on runs (HyAsP, gplasCC, plsMD) and plsMD's tool status are kept in `docs/tool-inventory/evidence/`, and `docs/tool-inventory/RUNS.md` has the three rows. The plasmid-overlap and the record-length-versus-recall questions raised by this run are answered in the entry above.

### Fixed -- gplasCC passed `general` to gplas, found by its first real run

- `tools.d/available/gplascc/species.py` read the model names from `gplas --speciesopts` by picking every word, so the note after `General (warning: ... needs >47GB of RAM)` produced a lower-case `general`, which gplas rejects. It now reads one name per line. The test uses the listing exactly as gplas 1.0.1 prints it. The adapter also warns when General is chosen on a computer with under 47 GB of RAM.
- The two add-ons ran on real isolates for the first time (HyAsP and gplasCC on `ng_samn62266361`); the manifests and `docs/PRIOR_WORK_ADOPTION.md` record the scores as one-isolate runs, the database sizes and the NCBI and Zenodo limits met on the way.
### Fixed

- The Flye, Medaka and short-read truth route no longer rejects a result only because pypolca wrote the contigs in a different order; a renamed, dropped or added contig is still refused. Found on the first real-isolate run, which is recorded, with its four attempts and why the route gave no reference, in `docs/SEQUENCING_FOR_TRUTH.md`.

### Added -- `plasbench peap pack` and `plasbench peap draw`, for the early access pilot

`plasbench peap pack --participant P03 --study pilot` zips the study's full `results/` and `logs/` folders, `study.json`, the participant's return files and a record of the computer into `peap_return_P03.zip`, so a return carries what is needed to study the faults. Text is redacted (secrets, e-mail, home folder, user name; addresses in logs; tables keep checksums and versions), columns that hold file paths are dropped and named, reads, assemblies, hidden files, links and oversized files are left out and named, and a manifest with every file's size and checksum is written inside. Nothing is uploaded. A return file carrying another participant's ID stops the pack. `plasbench peap draw` is the optional task T7: a reproducible personal draw of 3 to 10 isolates from a pool the owner supplies; a smaller number is the start of the larger list, no two participants share an isolate, and `public-v1` and any exclusion sheet are left out by sample, assembly, BioSample and BioProject. `issue_report.redact` gains `tables=True`, which keeps checksums and version strings. The pilot guide and the return specification describe both.

### Added -- the Bins view: every per-bin check output drawn in the report (no registered score or rank changes)
- A **Bins** page beside the Evidence atlas: a sortable, filterable table of all bins, an UpSet-style chart of flag combinations, flags by tool, mobility mix, GC-against-depth, and a detail drawer per bin (contig ring in length order labelled "not a genome map", length-weighted copy-number strip, every check with value, reason, evidence source and circularity, remaining scorecard columns, contig table). Rules-against-truth, threshold-sweep (with a slider that re-reads the stored sweep) and provenance sections. Hand-written SVG, no library, no network; a blank is "not measured", never zero. Deep links `#bins?bnbin=<sample>/<tool>/<bin>`.
- `benchmark.bin_scorecard.provenance.json` now records the versions of the programs the scorecard called (`tool_versions`; "not installed" when absent) and a `schema_version`.
- `config/bin_report_wiring.tsv` maps every column of the eight bin tables and every provenance key to the element that shows it; `test/test_bin_report_wiring.py` fails when one has none. New tests: `test_bin_charts.py`, `test_bins_view.py`, `test_bins_view_browser.py` (headless Chrome, skipped when no browser is found).
- The `bin_checks`, flag and validation cards of the Evidence atlas link to the view. Not drawn yet: the assembly subgraph and reference synteny of a bin, graph-walk order for the ring, a forest plot of flag rates, and an anonymise-ids option.

### Added -- PEFR real data: a fitted composition model that did not validate, and a long-read bridge check on real isolates
- Experimental and descriptive; changes no score. `pefr-training-data` fetches complete RefSeq genomes (never a cohort's assembly or BioSample) and writes the labels and a SHA-256 manifest the encoder trains on; `pefr-encoder train` now also holds out whole genera (a `group` column) and marks a model `validated` only if both held-out AUROCs reach 0.85, and fits faster (column dot products, same maths) with `--max-windows`. On 55 real genomes in 10 genera the model **did not validate** (AUROC 0.717 leaving isolates out, 0.630 or 0.610 leaving genera out), so none ships; `pefr_encoder_validated` is now `not_supported` in the claims ledger.
- `pefr-orthogonal-check` judges each long-read bridge against a closed assembly (repeat-aware contig placement). On two real trial isolates: 207 of 207 bridges join one molecule on a one-plasmid *Salmonella*; 447 of 526 judged bridges do on an eight-plasmid *E. coli* (first 300,000 reads) and 79 cross molecules. Real-isolate calibration and Hi-C are still not built on real data (no isolate has both reads and scored predictions; no suitable Hi-C isolate found). Tests: `test/test_pefr_real_data.py`.

### Fixed -- PLASMe's database and run fixes restored (they were undone by a merge)
- The four PLASMe fixes of #377 (no `-d` option to `PLASMe.py`, no `--database` option to `PLASMe_db.py`, `PLASMe_db.py` as an installed command, the Zenodo redirect), with the PLASMe recipe of the real-binary check and `test/test_plasme_wiring.py`, were removed again by the merge of #381, whose branch had been merged with an older main. They are restored from the merged #377; `test_plasme_wiring.py` is the guard that would have caught it, and it is registered in `test/run_tests.sh` and `test/shard_weights.tsv` again.
### Fixed -- the Evidence atlas filter, the CSV cap and three tests on main; added browser and 1,800-isolate tests (no registered score or rank changes)

(Also: the four Bins sections are placed in Detailed results, so main's layout and parity tests pass; the sample report is refreshed with the atlas and Bins views.)

A real-browser test of the atlas found that the tool highlight and the tool filter never reached the cards (the cards sit outside the `#atlas` wrapper the kit listened on), that Compact had no style, that the card grid forced a sideways scroll on a phone, and that marks labelled with a gene, sample or rule id were dimmed as if they were tools. All four are fixed; only names the filter bar lists are treated as tools. A card whose table is longer than its CSV cap now says so (`rows N of M` in the CSV, a note on the card) instead of saying the CSV holds every row.

New: `test/test_report_atlas_browser.py` (`PLASBENCH_BROWSER_TESTS=1`; Node 22+ and Chrome or Edge) and `test/test_report_atlas_stress.py` (1,800 isolates: build time, section and page size, isolate count, the cap notice). `test/atlas_fixture.py` holds the shared fixture builders.

Fixed on main: `test_registration_complete` (the three model cards `plan_analyses.py` writes are now classified, and each atlas card module has its own import line) and `test_shared_definitions` (`number` and the file hash now come from `plasbench_common`).

### Added -- the Evidence atlas: mobile-element and consensus tables drawn as linked, exportable cards (no registered score or rank changes)

A new report view, **Evidence atlas** (`#atlas`), draws 24 cards in two themes -- mobile elements and repeats, and consensus, bins and PEFR -- for tables the report had only listed in the file explorer: IS copy recovery and retention, resistance genes kept with their element, repeat complexity and resolution, the consensus contig tiers and evidence-family matrix, the decision rule that fixed each contig's tier, contig depth, the bin overlap between two tools, a fused method beside its parents (with a Bland-Altman view), the bin checks and scorecard validation, the PEFR decoy FDR, posterior margin, perturbation and walks, and the provenance of a consensus call. The truth, ranking, difficulty, utility, cost and assembly-graph tables are drawn by the separate *Evidence and robustness* view; the atlas does not repeat them, and `config/report_figures_explorer_only.tsv` records, for every other plan output, whether it is drawn there or left to the Artifact explorer.

The charts are hand-written SVG (matrices, bars, scatter, lines, alluvial, a layered provenance graph); no chart library and no network request, so the page opens from `file://`, prints and reads without JavaScript. The kit adds linked highlighting of a tool across every card, a filter bar, SVG / PNG / CSV export (the files carry the PlasBench and scoring version and the source table) and URL-hash state. Every card has an evidence chip (source table, producer, claim tier, exploratory or registered, and the isolate and cluster counts); a blank is never drawn as zero; a fused or consensus method is drawn as a derived arm; a table that was not written gives a "Not run" card with the reason. Each section stays inside a byte budget, checked with 900 rows per table.

`test/test_report_atlas_coverage.py` is the guard: the registry file mirrors the code, every card names a column contract and reads only the tables it declares, every plan output is drawn by a card, drawn in the Evidence and robustness view (checked against that view's source) or listed with a reason, and the decision-rule card matches the rule ids `consensus_tiers.py` can return. Guide: `docs/REPORT_ATLAS.md`.

### Added: evidence view in the HTML report (no registered score or rank changes)

- New section of the view: the assembly graph around one truth plasmid, drawn when a run holds assembly graphs.
- `tool_run_resources.tsv` gains `disk_read_mb`, `disk_written_mb` and `run_folder_kb` for each tool run.
- The evidence view draws the consensus calibration, latent-class and repeat-depth tables, and they are registered as report inputs.
- Failure causes now also tag `depth_dropout`, `graph_tip_truncation` and `database_bias_merge`, each only when its evidence files exist.
- Truth uncertainty gains two readings beside the registered score: repeat copies credited wherever placed, and the share of bases outside the truth plasmids that independent evidence supports.
- Two more sections of the view draw the ranking tables (probability of each rank, pairwise probabilities, paired differences against the equivalence margin, isolate difficulty) and the truth tables (ledger tiers, reviewer agreement, score ranges across truth readings, pair stability, boundary cases), one card per analysis track, each chart with its table. A group with too few independent study clusters is hatched and shows no rank, interval or verdict.
- Three more sections draw how far each plasmid was reconstructed and why not further, where resistance genes ended up, and whether distances and labels between plasmids survive; each plasmid links to the map viewer.
- Five more sections draw difficulty and generalisation, whether a tool's confidence can be used, the robustness experiments, cost, and the metric and tool records; the reads-only section charts the fusion audit and the posterior-graph calibration. Every table of the plan now has a panel.
- New table `benchmark.selective_prediction_curve.tsv`: the points of each tool's risk-coverage curve.
- The view's drawer traces a row to the truth file, prediction, alignment and run manifest; figures export as SVG, PNG or grey SVG and can be zoomed; the equivalence margin and the readings of contested replicons can be previewed without changing any verdict.
- New table `benchmark.epi_fidelity_pairs.tsv`.
- New table `benchmark.irt_rank_distribution.tsv`: the share of posterior draws in which each tool took each rank.
- The report has a new view, "Evidence and robustness", with an evidence board: what each plan analysis did in this run and why any was skipped, benchmark coverage by track and truth evidence tier, the claims ledger, and links from each row to its source table. Rows can be filtered and saved as CSV, with a record of what was shown.
- A run marked as a blind holdout (`PLASBENCH_HOLDOUT=1`, or a `HOLDOUT` file in the results) gets a report that holds no isolate-level truth.
- Fixed: every link into the report opened on the plasmid maps, because figures rewrote the address while being drawn. A figure now rewrites it only for its own section or once the reader has used it.

### Fixed: inputs of the plan analyses (no registered score or rank changes)

- Stage 6 passed no length filter to the failure-cause analysis, so `length_filter_dropout` could never be tagged; each tool's own minimum contig length is now passed where its setting is known.
- Stage 6 passed no payload to the correctness ladder, so the payload-weighted columns were always blank; replicon, mobility and resistance regions of the truth are now used.
- Mobility class agreement could never be computed: the pipeline writes relaxase features as `mob` and the analysis asked for `mobility`.
- `boundary-classes`, `boundary-stratum`, `truth-uncertainty` and `ledger-readings` now have their own rows in `benchmark.plan_analyses.tsv`, and are skipped, not run on an earlier table, when this run's truth ledger fails.
- Plan tables that name a tool gain a last column, `analysis_track`.
- The offline demo's predicted sequences were mostly padding that did not match its own alignments, so sequence-based analyses reported every plasmid missing. They now hold the sequence the alignments describe; demo scores are unchanged (they come from the alignments). The demo also gains a synthetic truth ledger, probability records and truth release dates.

### Changed -- documentation and AI index for the structural-evidence work; the settings page no longer shows another setting's comment

`docs/SEQUENCING_FOR_TRUTH.md` gains a step-by-step commands section and the result of the real-isolate run, including the three faults it found; `docs/METHODS.md` describes the linkage ladder and the locus slices; the sequencing guide is now in the AI help index. The generator of `docs/SETTINGS.md` carried a comment block over to every setting that followed it, so many settings (the ones added after the plsMD section among them) showed the wrong description; each setting now shows its own.

### Fixed -- the Flye route refuses a missing Medaka model or binary before it assembles (found by the real-isolate run)

`python/long_first_truth.py` checked the Medaka model and binary only at the polish step, so an Oxford Nanopore run without `--medaka-model` spent about 30 minutes in Flye and then refused. The check now runs first, and the test asserts that Flye was never started. The real-isolate refusal now takes seconds.
### Changed -- documentation and AI index for the structural-evidence work; the settings page no longer shows another setting's comment

`docs/SEQUENCING_FOR_TRUTH.md` gains a step-by-step commands section and the result of the real-isolate run, including the three faults it found; `docs/METHODS.md` describes the linkage ladder and the locus slices; the sequencing guide is now in the AI help index. The generator of `docs/SETTINGS.md` carried a comment block over to every setting that followed it, so many settings (the ones added after the plsMD section among them) showed the wrong description; each setting now shows its own.

### Fixed -- the Flye route refuses a missing Medaka model or binary before it assembles (found by the real-isolate run)

`python/long_first_truth.py` checked the Medaka model and binary only at the polish step, so an Oxford Nanopore run without `--medaka-model` spent about 30 minutes in Flye and then refused. The check now runs first, and the test asserts that Flye was never started. The real-isolate refusal now takes seconds.

### Fixed -- the per-bin check on bad input, and an undeclared download

- The per-bin check now stops on input that could silently give a wrong answer: an empty or headerless FASTA exits 1 with "no plasmid sequences were found", a repeated record id (which would have replaced the earlier sequence) and a missing `--plasmids`, `--assembly`, `--bins` or `--graph` path exit 2 with a message, and a bins table naming sequences that are not in the assembly warns with the count. `python/maintenance_hmm.py` declared its InterPro download as the `interpro` service in `config/network_services.tsv` and guards it with `net_require`. `test_bin_scorecard_extras.py` covers each.

### Fixed -- consensus configuration readers, and four tests that never ran
- The rules file, the families file and the locus-count file of the tool-agreement module are validated when read: out-of-range, non-finite or missing settings, duplicate tools, empty families, dependence rings and garbled counts are refused or read as not assessed, naming the cause (the command exits 2 with `error:`), instead of silently changing every tier or crashing. Audit notes in `docs/CONSENSUS.md`; tests added to `test/test_consensus_adversarial.py`.
- `test/run_tests.sh` passed four tests (`test_reader_migration`, `test_input_robustness`, `test_mutation_guard`, `test_plan_silos`) as arguments to `test_manual_analyses_docs.py`, so the suite never ran them and `test_shard_selection` failed on the mismatch; each now has its own `pb_run` line.
### Fixed -- the AMR linkage ladder never joined the read-support loci table (found by the real-isolate run)

`python/truth_amr_linkage.py` looked up each gene in the loci table with text coordinates after the loci had been turned into integers by the strict reader added in the hardening change, so every plasmid gene was reported as "not checked for spanning" and stopped at rung 3, even when clean reads spanned it. The key is now integer on both sides, and the command-line test checks the rung and reason of every gene against the direct call. On the real isolate SAMN50713113 the ladder now reaches rung 4 for dfrA17, aadA5, sul1, aph(4)-Ia and tet(A), and stops at rung 3 with `ambiguous_flank` for the genes whose flank repeats in the plasmid (consistency evidence only; nothing registered changes).

### Fixed -- three faults in PLASMe's database and run steps, found by trying to make its real-binary record
- `scripts/04_run_tools.sh` passed `-d "$PLASME_DB"` to `PLASMe.py`, which has no such option (it is commented out upstream, v1.1): every real PLASMe run would have stopped with an argument error. PLASMe reads `DB` in its working folder, so stage 4 now runs it in the tool's output folder with `DB` linked to `PLASME_DB`, and gives it an absolute input path.
- `env/download_plasme_db.sh` passed `--database` to `PLASMe_db.py`, which only has `--threads` and `--keep_zip` and builds its database next to its own script. The script now runs it there and moves the result to `PLASME_DB`, and it refuses to overwrite a leftover `DB` folder.
- `PLASMe_db.py` was not an installed command (only `PLASMe.py` was), so the download step could not start on a clean install; it is now one (`config/source_tools.json`).
- Zenodo now answers PLASMe's database address with a 301, and `PLASMe_db.py` fetches it with `curl` without `-L`, saving the 245-byte redirect page as `DB.zip`; the download script now fetches the archive itself, following redirects and resuming.
- `test/real_tools/check_real_tool.py` has a PLASMe recipe, and `test/test_plasme_wiring.py` keeps the four faults fixed. Not yet done: a real PLASMe run on the fixture (the 13.6 GB database was still downloading), so PLASMe is not `real_binary_checked`.

### Fixed -- PEFR hardening: faults found by testing the evidence-fusion commands against bad input
- Experimental and descriptive; changes no score. A value no measurement can be (NaN, infinity, a negative depth, a completeness above 1) is now `invalid_value` and counts as not measured (an infinity used to clear a "high is good" threshold); every PEFR command ends with one line and exit 2 on an unreadable input; a sample name from a table is never joined onto a path as `../x`; link overlaps (`77M`) are taken off when a walk is written (the sequence used to repeat them) and a walk that cannot be built correctly is not written; the cycle search has a work budget; a pairing is bridged only with at least 10 % of the reads entering a repeat from its entrance (a few chimeric long reads no longer lock a walk); the export no longer crashes on a switch with bridged pairings and writes a quoted Bandage CSV; the calibration gate cannot pass on one class and labels, weights and `--min-precision` are validated; the weights table gains a `gate` column; the encoder refuses a corrupt model and does not score its own training isolates; a garbled SAM or PAF line is skipped. `test/test_pefr_adversarial.py` (about 150 checks, plus mapping checks with minimap2) keeps each fixed; the k-mer solid cutoff follows the depth. Nothing here has been run on a real isolate.
- Measured on the synthetic 24-isolate panel (seed 7, `--perturb 6`, one run): held-out accuracy 0.787, calibration error 0.172 before and 0.066 after the temperature step, 0 isolates resolved with a shared repeat, 24 of 48 targets and 0 of 168 decoys pass at 0.5; mean p(plasmid) of true plasmids 0.552 falling to 0.122 at 10 % of the reads. Synthetic only; see the README.
### Changed -- hypotheses H8 to H10 confirmed by the owner

- The owner confirmed the wording and both 0.1 thresholds of H8, H9 and H10 on 2026-12-29. Their rows in `config/research_hypotheses.tsv` are now `confirmed` (they become `registered` only when a date and a registry link are recorded), the registration bundle no longer lists them as a blocker, and `docs/HYPOTHESES_REGISTRATION_DRAFT.md` now carries their statements, comparisons and decision rules. They are still not registered, so any outcome on data seen before registration stays exploratory. No score and no registered file (`config/prereg.tsv`) changes.

### Added -- PEFR stage 4: soft sequence evidence, Bayes factor, target-decoy table, perturbation arm, equivalence-class exports
- Experimental and descriptive; changes no score. K-mer completeness of the reads that map onto a prediction (circular by construction, said so; the solid-k-mer cutoff follows the k-mer depth because errors repeat by chance at high depth: a fixed cutoff of 2 read 0.23 against a true plasmid at about 160x) and GC consistency inside a bin (a guard row that can only contradict); the log10 Bayes factor for plasmid against the other four explanations in the posterior summary; `plasbench analysis pefr-posterior decoy-fdr` (target-decoy table on labelled predictions); `pefr-panel --perturb N` (the same predictions on thinner reads); `plasbench analysis pefr-export` (equivalence_classes.json and a Bandage CSV per isolate with a graph, stage 6 `RUN_PEFR_EXPORT`); `plasbench analysis pefr-inference` (the whole chain in one command). Not adopted from the fourth plan, on purpose: a required rep or partition gene, a heavy chromosome-marker penalty, completeness against the bin's own reads, and independent k-mer and depth factors. See README "Phase four" and docs/PEFR.md.
### Changed -- eight tools raised to real_binary_checked (smoke only)
- geNomad, gplas2_mob, gplas2_external, PlasmidHunter, RFPlasmid, PlaScope, PlasmidEC and plASgraph2 are now `real_binary_checked`: each has a committed passing record of a local run on one real isolate (E. coli EcPF14) and a row in `test/real_tools/records/REVIEWS.tsv` naming the reviewer and approver (29 Dec 2026, from the committed records, not from the workflow). Floors in `test/real_tools/expected.tsv` are smoke only.
- `python/real_record_review.py` (`status`, `record`) writes the review row and refuses when the newest record did not pass; `test_tool_validation_tiers.py` now requires a passing newest record AND a review row for every `real_binary_checked` tool.
- Not a validation of accuracy: one isolate, one run, local machine. The manual-only workflow jobs have not been run on a runner yet.

### Added -- the evaluation-side models in stage 6, and their table contracts

- `python/plan_analyses.py` now starts `consensus-calibration`, `latent-class-tools` and `repeat-depth` in stage 6 when `benchmark.consensus_contigs.tsv` (and, for the third, `benchmark.consensus_bins.tsv`) exist, and writes a skipped row with the reason when they do not. They never fail the run or change a score; on the 10 shipped isolates each one is written as withheld. `docs/PLAN_WIRING.md` is regenerated.
- Column contracts (`config/table_contracts.tsv`, append only) for the 15 tables the evaluation-side models write, and a test that fails if their columns change.
- Removed two unused `csv` imports from the per-bin scorecard files so the lint ratchet holds.

### Fixed -- hardening of the evaluation-side models after an adversarial review

A missing input file now stops every model analysis with exit 2 and a message, and writes nothing; before, it read as an empty table and came out as "withheld: too few clusters", so a typo in a path looked like a data-size problem. The shared toolkit (`python/calibration_tools.py`) now refuses NaN or infinite numbers, probabilities and labels outside [0, 1], negative weights, mismatched list lengths (`zip` used to drop the tail, and a shorter fold list could hide a leak in `assert_no_group_split`), zero bins and zero folds; a Platt or temperature fit that saw nothing, one class only, or ran into the end of its search range no longer says `converged`. Conformal reliability: a taxon group the calibration set never saw gets no bound from the pooled strata (`out_of_domain_uncalibrated`); a held-out set that shares a unit or a cluster with the calibration set, a duplicate unit, or a loss outside [0, 1] is refused; unreadable rows are counted in the card; a coverage claim needs the cluster gate as well as the unit gate. Latent-class error rates: only contigs voted on by at least three families enter the fit (one or two voters cannot identify anyone's error and used to push every sensitivity and specificity up), and the model is withheld when fewer than the vote gate of such contigs exist or when the families never disagree (agreement is not accuracy). Repeat multiplicity: a repeat whose molecule set has a missing, non-finite or non-positive depth, a repeated molecule name or no chromosome depth is withheld instead of answered from the molecules that happen to have a depth. Tier calibration: a repeated contig row is refused, an abbreviated genus (`E. coli`) is `unknown` so one spelling cannot be held out while the other trains, and `unknown` does not count as an organism toward the organism gate. Feature models: rows set aside are counted in the card, a repeated unit is refused, and rows without a group are withheld rather than treated as one group each. Exact dissimilarity: alpha outside [0, 1] or a zero budget is refused, and a capped exact value is an upper bound and no longer counts as a measured difference in the summary. Reference arm: a segment linked to itself is found as a one-segment cycle inside a larger component, a malformed or negative depth tag is no depth, a repeated segment name and contigs from another assembly fail loudly, and the cycle packing keeps at most 400 cycles and says so. Kits: the cohort name is validated before it enters a shell script, and a `--quick` reproduction run no longer reports `ALL PASSED` (a skipped step is not a reproduction). Model ablation: the interval behind `adds_value` is Bonferroni-adjusted for the number of arms compared (six unadjusted 95% tests flag a useless arm about one time in four) and uses 2000 resamples. New test: `test/test_models_adversarial.py`; each module's test file also gained its hostile-input cases.

### Added -- exact dissimilarity beside the registered value, a reference arm, a cohort run kit and a reproduction kit

- **`dissim_exact.py`** (`plasbench analysis dissim-exact`): the repeat-aware dissimilarity with the search split over independent components, written beside `bin_dissimilarity`, never replacing it. On the 53-isolate PlasEval cohort the registered search was capped on 2 of 212 pairs; the exact method finished one (difference 0.003) and reached its larger budget on the other. `docs/validation/dissim_exact_ecoli53.tsv`.
- **`tools.d/available/reference_arm`**: exact cycle packing in the assembly graph with a connected-components fallback; optional, off by default, never in scoring; unit-tested on planted graphs, not yet run on a real cohort.
- **`cohort_run_kit.py`** prepares (never runs) the independent-truth cohort; **`reproduction_kit.py`** is the one command an outside group runs to rebuild the analyses and compare them with `docs/reproduction_hashes.tsv`.

### Added -- evaluation-side models: shared toolkit and gates, tier calibration, latent-class error rates, repeat multiplicity, conformal reliability, feature-model comparison (M0 to M5)
- `plasbench analysis consensus-calibration` (M1): tier precision with cluster-bootstrap intervals, an evidence-score calibrator validated leaving one genus out with clusters shared with the held-out genus purged, and out-of-fold probabilities with `ambiguous` and `out_of_domain_uncalibrated` abstentions. Withheld (`too_few_clusters`) below the gates, which is where the shipped data sits.
- `plasbench analysis latent-class-tools` (M2): Dawid-Skene error rates of the independent evidence families from the votes alone, stated as conditional on contigs somebody flagged, with a pairwise dependence test, length-band shrinkage, a cluster-bootstrap interval and a check against truth where truth exists. Withheld below the cluster gate and below three families.
- `plasbench analysis repeat-depth` (M3b): every integer copy assignment of a repeat that its read depth supports, with a Huber slack, feasible ranges, relative likelihoods, an `underdetermined` flag for molecules of equal depth, `infeasible` and `work_limit_reached` statuses, an iterative-subtraction cross-check and a consistency check of a tool's own placement.
- `plasbench analysis conformal-confidence` (M4): an exact split-conformal reliability bound per Mondrian stratum (never capped when the quantile does not exist), backoff only to an ancestor that itself passes the unit and cluster gates, `out_of_domain_uncalibrated` when none does, and a held-out coverage audit that flags a stale stratum.
- `plasbench analysis feature-models` (M5): ridge baseline against naive Bayes and boosted stumps by leave-one-group-out AUC, a challenger adopted only when the interval of its improvement excludes zero, and cross-fitted Platt calibration of the out-of-fold probabilities. The Markov composition feature is listed as not built, with the reason.
- `plasbench analysis model-ablation` (M7): every evaluation-side layer against the simplest baseline on the same labelled contigs, with the worst genus and an `adds_value` verdict from a cluster-bootstrap interval; a layer that adds nothing is reported, not tuned. `test_models_neutrality.py` proves no scorer imports a layer and that running them changes no existing file.
- `python/calibration_tools.py`: Platt, temperature and isotonic calibration, Brier, reliability bins, ECE per stratum, deterministic cluster folds with a leakage check, a cluster bootstrap and the model-card writer, standard library only. `plasbench analysis calibration-simulation` reruns the simulation that sets the isotonic size gate (`docs/calibration_gate_simulation.tsv`; from 500 points up isotonic stays within 0.005 of Platt) or checks the gate file against it.
- `config/model_gates.tsv`: the numeric gates (clusters, organisms, ECE, conformal units, latent-class families), fixed before any real result. Nothing here changes a score, a rank or an endpoint; the shipped data is too small for any fitted model, so they report `withheld`.
### Added -- fused consensus methods, a derived arm, the report section and a replicon size table
- `consensus_k`, `consensus_k_rules` and `consensus_mob_gplas2` (python/consensus_fuse.py; `RUN_CONSENSUS_K`, `RUN_CONSENSUS_K_RULES`, `RUN_CONSENSUS_MOB_GPLAS2`, all 0 by default; `CONSENSUS_MIN_FAMILIES`, default 2) keep what independent evidence families agree on and write an ordinary prediction. A method that cannot apply (no recorded `gplas2_external` seed other than MOB-recon, one family only) is recorded as skipped with the reason, never as a zero score. Parents are the tools whose status says completed or reused.
- A derived arm: stage 5 scores a fused prediction into `scores.derived.tsv` and stage 4 records it in `tool_status.derived.tsv`; `scores.tsv` and `tool_status.tsv` never hold it, so no ranking, comparison or recommendation can see it (tested byte-identical with the arm on and off). `benchmark.derived_arm.tsv` (stage 6, `plasbench analysis derived-arm`) shows each beside its parents, the best-parent-per-isolate oracle (labelled) and the best baseline. Descriptive: no test, no rank. This replaces the plan's idea of marking them in the ranking code.
- `plasbench analysis classifier-for-gplas` turns a classifier's table (PlasmidEC) into gplas2's input and records the seed, so `gplas2_external` can be an independent pair with MOB-recon; the evidence families then count it as dependent on that seed for the isolate.
- `config/replicon_typical_size.tsv` and a size check in `benchmark.consensus_bins.tsv` (`size_family`, `size_range_bp`, `size_check`, appended). Wide ranges from the literature, not validated on a cohort; the size never changes a tier.
- The report has a **Tool agreement** section (tiers, contig table, diversity, bin diagnostics, the derived arm).
- `plasbench analysis consensus-evaluate` runs the fused methods on a finished run, on a copy, scores them with stage 5, checks no other score changed and writes the derived-arm table. First recorded use on the registration trial (`docs/validation/CONSENSUS.md`): three isolates scored, exploratory, no claim that a fused method beats its parents; `consensus_mob_gplas2` could not be evaluated (no independently seeded `gplas2_external`).

### Fixed -- found by testing the consensus module against bad input
- A bins file with a short or blank row gave a bin named `None` and crashed the tier tables; such a row is now skipped (`bin_agreement.read_bins`, shared by stage 5).
- `consensus_fuse` accepted an assembly with a repeated contig name and wrote the last sequence for it; it now refuses, and a sample name that is a path or a pattern is refused.
- A `nan` or `inf` score was averaged into the derived-arm table; only finite scores count. `derived_arm split` no longer crashes on an empty scores file.
- The agreement matrix (`bin_agreement matrix`) no longer lists a fused method, whose agreement with its own parents is not evidence.
- `consensus-evaluate` refuses an output folder inside (or equal to, or above) the run it reads, and keeps the real reason a method was skipped.
- The new settings (`RUN_CONSENSUS_EVIDENCE`, `RUN_CONSENSUS_K`, `RUN_CONSENSUS_K_RULES`, `RUN_CONSENSUS_MOB_GPLAS2`) and tools were missing from the workflow steps and the AI allow-list; added.
- A classifier whose `bins.tsv` held only a header was read as having predicted nothing even though its contigs were in its FASTA.


### Fixed -- gplas2_external now predicts on the graph copy without depth tags
- `run_gplas2_external` in `scripts/04_run_tools.sh` gave gplas the raw SPAdes graph, and gplas 1.1 stopped with "Error in contig names" for a table it accepts on the graph copy without the DP tags (found by the real-binary check). It now makes that copy, as `gplas2_mob` does, and uses the shared `gplas_predict_or_none` step, so a run with no usable plasmid seed is an empty prediction, not a failure. The record before the fix is kept; the record after it passes. `test_mob_to_gplas_classifier` follows the shared helper.

### Fixed -- the structural-evidence scripts against hostile and mistaken input
- Fed every new script empty, truncated, reversed, duplicated, binary and mismatched input (`test/test_structural_adversarial.py`, `test/test_long_first_truth_adversarial.py`). 43 tracebacks are now one `ERROR:` line naming the file and the row.
- Wrong numbers that were read quietly now stop the script: a long-read PAF with a row that cannot be read, with alignments past the end of a replicon or longer than their read, or made against another version of the reference (the target length differs from the truth table); a truncated alignment row in the gene-integrity check (it read as "gene not recovered"); a truth table with a zero, negative, text or duplicated length or id; a FASTQ whose quality line differs in length, lacks its `+` line or is cut off; a long-read file that does not exist. A gene listed twice is one gene.
- `python/plasbench_common.py` gains `read_guarded`, `require_columns`, `valid_intervals` and `read_truth_rows` for this.
- A sample's own `long_read_platform` now wins over `LONG_READ_PLATFORM`, which wins over `HYBRID_TRUTH_PLATFORM` (the order was reversed). A platform that is not `ont`, `hifi` or `clr` is recorded as invalid.
- Read support is labelled `independent_reads` when the sample sheet declares `truth_independent_of_long_reads=yes` (never for a truth built from those reads); before, nothing passed the flag and every isolate read "consistency only".

### Added -- platform lookup, truth-route install profile, locus slices
- `python/long_read_platform.py` asks ENA once for the platform and instrument model of the long-read run (`long_read_sra_run`) and keeps the answer in `data/<sample>/long_read_platform.json` (`LONG_READ_PLATFORM_LOOKUP`, on). A declared platform (sample sheet column `long_read_platform`, `LONG_READ_PLATFORM`, `HYBRID_TRUTH_PLATFORM`) always wins; ENA's `PACBIO_SMRT` is never read as HiFi; a declared value that disagrees with ENA is a conflict; the Medaka model is never taken from ENA. `python/long_read_facts.py` reads the kept answer (`--platform-json`), the truth route records where its platform came from (`platform_source`), and `validate-cohort` rejects a `long_read_platform` that is not `ont`, `hifi` or `clr`.
- `plasbench install-tools truth-route` installs bwa, Polypolish (0.6 or later) and pypolca in their own environment (registered in `config/tool_installers.tsv`, `config/install_proof.json` and the support-tools table). Flye still comes from the `long-read` profile and Medaka from the `trycycler` profile.
- `python/truth_locus_slices.py` (stage 2, `RUN_TRUTH_LOCUS_SLICES=1`) writes `data/<sample>/locus_slices/`: per locus the reads that touch it (classified as the spanning check classifies them) and their PAF lines, capped, with a manifest of regions and the command to cut the same region from a BAM. `python/truth_read_support.py` now shares its alignment loading and its read classification with it.

### Added -- measured structural evidence for truth references (advisory)
- `python/truth_read_support.py` (stage 2, `RUN_TRUTH_READ_SUPPORT=1`, needs `LONG_READS` and minimap2) measures from the long reads what the six declared reference fields only state: reads that cross the origin of each replicon (closure) and a duplicated end, reads that cover each insertion sequence or resistance gene plus 1000 bp of flank in one alignment (separating clean from chimeric reads, and reporting `ambiguous_flank` when the flank repeats elsewhere in the replicon), and the depth band against the chromosome. Output: `truth_read_support.tsv` and `truth_read_support_loci.tsv` with a four-level summary (`high`, `moderate`, `low`, `unresolved`; `not_assessed` when there is no evidence) and the counts and reason beside it. Reads that built the assembly give `consistency_only` evidence; `--independent-reads` is for a second library. Thresholds are provisional and live in `config/truth_read_support.tsv`, and each output records them. It changes no score, rank, tier, endpoint or cohort, and a test checks that nothing in scoring, ranking, selection or recommendation reads it.
- The report gets a "Structural evidence" part under Truth repeats and depth (`structural_evidence_html`): per replicon the level, closure, depth band and spanned loci with the reason, and the resistance-gene ladder; it says "not run" and why when no read-support table exists. New files are registered in `report_surfaces.py` and `config/report_inputs.tsv`. The reader of the new scripts is the shared comment-aware one.
- `python/amr_chromosomal_leak.py` (stage 5, `RUN_AMR_CHROMOSOMAL_LEAK=1`, needs the reference annotation) counts the opposite error to a misplaced plasmid gene: a chromosomal resistance gene that a tool reports as plasmid-borne (`<tool>.amr_chromosomal_leak.tsv`: `not_in_prediction`, `leaked_into_prediction` or `shared_record`; the rate is blank, never 0, when there is no chromosomal gene). It uses the scorer's own alignment filters and changes no score.
- `python/build_hybrid_truth.py --route flye-polish` (`HYBRID_TRUTH_ROUTE`, `HYBRID_TRUTH_PLATFORM`, `HYBRID_TRUTH_MEDAKA_MODEL`; `python/long_first_truth.py`): a long-read-first truth route, Flye (`--nano-hq` for ONT, `--pacbio-hifi` for HiFi), Medaka for ONT only with a model that must be named, then Polypolish (0.6 or later) and pypolca (careful); circularity comes from Flye's assembly_info.txt, a polisher that changes the contig set rejects the sample, and every tool, version and command is written to the provenance. `truth_provenance.py` reads the route: a long-read-first truth polished with the benchmark's short reads is `partially_independent`, a long-read-only one `independent`. The Unicycler route is unchanged and stays the default.
- `python/long_read_facts.py` (stage 2, `RUN_LONG_READ_FACTS=1`, `LONG_READ_PLATFORM`) writes `long_read_facts.tsv`: reads, N50, depth against the reference, and the platform with its source (declared, ENA, or unknown; a disagreement is `conflict`; ENA's PACBIO_SMRT is never turned into HiFi because it cannot tell HiFi from CLR). Depth floors (ONT 30x, HiFi 20x, short reads 50x) are working figures that flag a low depth for review; they never exclude an isolate. `build_hybrid_truth.py` now writes `circularity_manifest.tsv` beside `truth.tsv` for both routes.
- Two descriptive tool-side checks (stage 5, `RUN_STRUCTURAL_TOOL_CHECKS=1`), per tool and isolate: `python/amr_gene_integrity.py` reads the CIGAR of the alignment that covers each resistance gene copy and reports `intact`, `frameshift` (indels inside the gene that do not add up to a multiple of three) or `not_covered`, with a `frameshift_free_rate` that is blank, never 0, when no copy is covered; `python/circular_recovery.py` reports whether each truth plasmid came back as one record (at least 95% covered, no more than 1.05 times its length) and, for tools that write a `circular=` flag in the FASTA header, whether that record is flagged closed. A tool that writes no topology gets a blank, not a no. Neither changes a score or a rank.
- `docs/SEQUENCING_FOR_TRUTH.md`: how to sequence an isolate so its reference can carry a plasmid-linkage claim, and what PlasBench measures about a reference and what it takes on trust.
### Added -- PEFR stage 3: graph model, orthogonal evidence, encoder, conditional reconstruction

- PEFR stage 3 (experimental, descriptive, changes no score): the graph-level cycle model (switches, bridged pairings, locked and abstained walks) inside the audit; a fitted insert-size model for junctions; long-read bridges and Hi-C cohesion; conditional reconstruction that writes only locked walks bridged by long reads; a sequence-composition encoder trained and validated by leaving isolates out (no model shipped); temperature recalibration of the posterior and a `calibrate-real` command for real isolates. Commands `plasbench analysis pefr-structure` and `pefr-encoder`; stage 6 setting `RUN_PEFR_STRUCTURE`. On the synthetic panel the calibration gate passes (error 0.059 against a limit of 0.10) and no shared-repeat graph is called resolved; no real cohort has been run. See README "Phase three" and docs/PEFR.md.
### Changed -- the shared-definitions debt is paid; the feature freeze is lifted

- All 60 hand-rolled comment-skipping table readers now use `read_tsv_rows` in `python/plasbench_common.py`, and the copied helper bodies (JSON reader, number parsing, SHA-256, report assets, table writers, union-find, hash-chain check, WSL probe) now live in one place. The two ratchets in `test/test_shared_definitions.py` are at 0. No score changes: `test/test_reader_migration.py` replays 208 recorded outcomes of the old readers (comments, blank lines, short rows, header-only, empty and missing files) against the new code. Two deliberate differences: a byte-order mark is now stripped, and an indented `#` line is now skipped as a comment.
- Every command of the gold-standard plan now meets a missing, empty or unreadable input with one line (`error (<command>): ...`, exit code 2) instead of a Python traceback (`run_cli` in `python/plasbench_common.py`; `PLASBENCH_DEBUG=1` restores the traceback). `test/test_input_robustness.py` runs 29 commands on empty, binary and missing inputs and fails on a traceback or a silent failure.
- `test/test_mutation_guard.py` breaks 15 key decisions of 11 analyses on purpose (in a throwaway copy, never the real tree) and requires each analysis's own test to fail. It found eight decisions no test pinned down (boundary at the minimum cluster count, distance equal to the link threshold, containment equal to the minimum, interval touching zero, length equal to the tool minimum, a single chimeric candidate, Jaccard denominator, two points as a correlation or slope); each now has a test.
- `test/test_plan_silos.py` requires every registered analysis to have a wiring row, a line in docs/COMMANDS.md, a place in the AI help index and a working --help, and every wired one a capabilities row and a METHODS description. It found four gaps, now filled: capability rows for `amr-placement` and `leave-taxon-out`, and METHODS text for `simulate-stress` and `tool-complementarity`.
- The lint ratchet is lowered from 89 to 81 unused imports (main had drifted to 97); 16 plain unused imports were removed and the leftovers of the reader migration cleaned up. The two new readers from the PEFR stage 3 work (`truth_amr_linkage`, `truth_read_support`) use the shared reader.
- `docs/FEATURE_FREEZE.md`: the freeze was lifted by the owner on 29 December 2026 until further notice; the exit conditions stay listed as unmet, and new analyses stay labelled exploratory.

### Added -- PEFR stage 2: corrected depth, junction likelihoods, recurrence, the joint posterior and the synthetic panel
- `plasbench analysis pefr-evidence` (stage 6, `RUN_PEFR_EVIDENCE=1`) writes GC-corrected depth and copy-number classes (`benchmark.pefr_depth.tsv`), per-junction likelihoods and sequence masks from the reads (`benchmark.pefr_junctions.tsv`, `benchmark.pefr_masks.tsv`) and cross-isolate recurrence (`benchmark.pefr_cross_isolate.tsv`); the audit reads them through six new rules in `config/pefr_rules.tsv`.
- `plasbench analysis pefr-posterior` (stage 6, `RUN_PEFR_POSTERIOR=1`) scores five explanations of each prediction against each other (`config/pefr_hypotheses.tsv`) with an abstention; `calibrate` learns weights and measures held-out calibration and writes `benchmark.pefr_calibration.tsv` and `benchmark.pefr_weights.tsv`. Every probability is labelled uncalibrated.
- `plasbench analysis pefr-panel` builds a seeded synthetic repeat panel, runs the whole chain on it and a calibration run. The hidden-reference test adds `p_plasmid_single` as a metric. The review ledger test is repaired (line numbers moved; E31 reworded for the t-quantile power analysis, awaiting the reviewer). Formulas and deviations are in the README and `docs/PEFR.md`.

### Added -- six extensions of the per-bin biological check (experimental, descriptive; the freeze exception of 29 December)

- `plasbench analysis bin-scorecard-calibrate` sweeps `discordant_flag`, `low_window_flag`, `bimodal_ratio`, `kmer_collapsed_flag`, `kmer_excess_flag` and `fail_distinct_hits` over the cohort's values against the truth outcome each should predict and writes `benchmark.bin_scorecard_calibration.tsv` (the curve, with isolate-resampled intervals) and `benchmark.bin_scorecard_calibration_proposal.tsv` (one row per threshold). It is a proposal: the rules table is never edited, a value is suggested only with at least 5 isolates and 10 problem and 10 clean bins, and no cohort has been run through it, so the thresholds are still uncalibrated. Stage 6 runs it after the validation.
- The report's "Isolates without a reference" section now ends with **Per-bin check against the truth** for isolates that have one: how many bins of each truth outcome (clean, two plasmids in one bin, chromosome in the bin) got each summary, and each rule's sensitivity, specificity and positive predictive value, with "too few" where the interval is not defined. `plasbench demo` now runs the per-bin check, its validation and the threshold sweep, so the demo produces the tables and the panel. Descriptive; no score, rank or recommendation reads them.
- A pair of replicon types from `config/replicon_cooccurrence.tsv` is accepted only when seen on at least 20 plasmids and 10 % of the rarer type (22 of the 36 listed pairs; `OBSERVED_MIN_PLASMIDS`, `OBSERVED_MIN_SHARE`, written to the provenance file). The others stay unreviewed and are flagged. This is the maintainer's chosen bar instead of reading each pair, so no person has read the accepted pairs.
- `plasbench install-tools all` now includes plsMD (the PLSDB BLAST index is still a separate download). HyAsP and gplasCC stay opt-in through `--with-addons`.
- Documentation: `docs/PEFR.md` links to the per-bin check, `docs/USER_GUIDE.md` has a short entry with the standalone command, and the README's per-bin section says how it sits beside reconstruction and benchmarking.
- `config/replicon_cooccurrence.tsv`, counted by `plasbench analysis replicon-cooccurrence` from the MOB-suite database (23,240 plasmids, checksum in the header), is read beside the curated table: a pair of named replicon types seen on enough sequenced plasmids is no longer flagged `multiple_replicon_types_unreviewed`. It records what was seen, not a ruling on compatibility. The curated table's citations were checked against Crossref and the F-type pairs now cite Villa et al. 2010 (doi 10.1093/jac/dkq347); the earlier note that they were written from memory is replaced.
- Without a Bakta or Prokka table the maintenance check can use a Pfam family search (`plasbench analysis maintenance-hmm fetch` once, then prodigal and `hmmsearch --cut_ga`; twelve families in `config/maintenance_families.tsv`, each accession and name verified against the downloaded file). It is domain-level and says so in the evidence source; setup does not download the HMMs.
- Depth from long reads (`--long-reads`, `--long-preset`; stage 6 reads `data/<sample>/$LONG_READS_FILE` off the short-read track), up to `BIN_SCORECARD_LONG_READS` reads. The pair and k-mer checks stay blank with long reads.
- `kmer_collapsed_fraction` and `kmer_excess_fraction` per bin (short reads), from `reference_free_checks.kmer_metrics`, with flags at `kmer_collapsed_flag` and `kmer_excess_flag`; the structure check counts a k-mer result as measured. New column `depth_split_ratio` (the value the bimodal-depth rule thresholds) so the sweep can use it.
- CONJScan's plasmid models: `annotate_reference.py --conjscan-plasmids` runs the opt-in `conjscan` caller with `CONJScan/Plasmids` on every sequence and returns T4SS, MOB and decayed systems as `mpf`, `mob` and `dconj` features; the scorecard switches it on when MacSyFinder is installed. An earlier note called the CONJScan models chromosome-only; that was wrong. **Not yet run against a real MacSyFinder** (none is installed where this was built): tested against fake output only.

### Added -- per-bin biological check of predicted plasmids (experimental; the feature freeze is lifted until the next release)

- `plasbench analysis bin-scorecard` (stage 6, `RUN_BIN_SCORECARD`, and for any plasmid FASTA) says per bin whether its replicons, mobility genes, partition and toxin-antitoxin genes, chromosomal markers and copy-number spread make sense, as `ok`, `flag`, `fail` or `not_measured` with a reason and a summary of `no_flags`, `review`, `suspect` or `not_assessed`. No number, no score, no rank; thresholds in `config/bin_scorecard_rules.tsv` are uncalibrated.
- `plasbench analysis bin-scorecard-validate` examines each rule against the truth (sensitivity, specificity and positive predictive value for merged and contaminated bins, by size band, intervals resampled over isolates, a guard against truth labelled by the same markers).
- `benchmark.bin_scorecard_whatif.tsv`: approximate precision and recall of each tool's bins with and without the flagged bins, per isolate and pooled (not the scorer's figure).
- `annotate_reference.py --mob-extended` also keeps MOB-typer's mate-pair, oriT and mobility columns (off by default, so the reference annotation tables are unchanged).
- Fixed: `reference_free_evidence.py` read the annotation's provenance at the top level, but `annotate_reference.py` nests its callers under `callers`, so no caller was found and `replicon_loci`, `relaxase_loci`, `amr_loci` and `rrna_loci` of `benchmark.reference_free_evidence.tsv` were blank ("not_evaluated") on every real run, and the consensus table's `uncertain` flag for contigs carrying an AMR gene or insertion sequence never fired. The synthetic tests passed because they faked a flat provenance. Both readers now find the callers (regression test `test_reference_free_evidence.py`, which fails on the old code). **Affected results:** any reference-free evidence, consensus or evidence-fusion (PEFR) table written by a real run before this change; regenerate them (`plasbench analysis reference-free-evidence`, then `pefr-audit`). No score or rank reads them.
- Fixed: the "maintenance" protein category matched "para" and "parb" anywhere in a product name; it now matches exact gene symbols and whole words. Only the category column of the protein tables can differ; no score reads it.
- README section "Per-bin biological check", [docs/BIN_SCORECARD.md](docs/BIN_SCORECARD.md), `config/bin_scorecard_rules.tsv`, `config/replicon_compatibility.tsv`.

### Added -- do the tools repeat each other, and do they make different mistakes (first part of a consensus module)
- `plasbench analysis consensus-evidence` (stage 6, `RUN_CONSENSUS_EVIDENCE=1`, advisory) writes `benchmark.contig_manifest.tsv` (the shared assembly's contigs with sequence hashes and a by-hash check against the assembly graph), `benchmark.bin_overlap_edges.tsv` (each tool's bins matched to the others' by length-weighted overlap, never by name), `benchmark.tool_diversity.tsv` (Yule's Q, Cohen's kappa, plasmid bases only one tool found, union recall and intersection precision, with an interval resampled over isolates) and `benchmark.conflict_summary.json` (what was read, what was left out and why).
- `config/tool_families.tsv` puts every registered tool in an evidence family and says which ones repeat another's evidence (gplas2_mob on MOB-recon, PlasmidEC on RFPlasmid, PlaScope and Platon), so support is counted in independent families. `config/consensus_rules.tsv` fixes the thresholds. A new tool without a family row fails `test_consensus_evidence.py`.
- Graph-based tools name segments, not contigs (on a real SPAdes assembly: contigs `NODE_1_length_..`, graph segments `5`, `7`, gplas2 `S13723_KC:i:298044_`), so a name match would drop them. The module places each graph segment inside the contigs by sequence and projects such a tool onto the contigs; on the E. coli EcPF14 assembly 97.9 % of the graph's segment bases were found inside the contigs and gplas2_mob's bin landed on the plasmid contig. The older `benchmark.reference_free_consensus.tsv` reads names only and still leaves graph tools out on a real run (follow-up).
- Descriptive only: no score or rank changes. Per-contig tiers, the report panel and fused consensus methods (scored as a labelled derived arm) follow in later changes. Method and limits in docs/CONSENSUS.md and the README. The three new tables have column contracts; three claims were added to the ledger (two software_only, the family assignments untested).

### Added -- per-contig tiers and bin diagnostics (second part of a consensus module)
- `benchmark.consensus_contigs.tsv`: one row per contig any tool called plasmid, in isolates with two or more independent evidence families: families for and against, depth against the chromosome, MOB-recon replicon and relaxase, AMR and IS loci, a tier (1 supported, 2 uncertain, 3 conflict or likely chromosomal), the rule id and the reason. `benchmark.consensus_bins.tsv`: per bin, tier counts, best partner, and a diagnostic (`database_over_merge`, `graph_fragmentation`) with a suggested resolution that is never applied.
- Eight rules and seven thresholds in `config/consensus_rules.tsv`, fixed before any result. A dependent tool adds a family only when none of its parents could assess the isolate; `gplas2_external` never counts until its seed is recorded. Depth rules say `not assessed` rather than discard a contig without a depth.
- Fixed (first part): a classifier whose `pred_<tool>.bins.tsv` holds only a header was read as having predicted nothing, although its plasmid contigs are in `pred_<tool>.plasmid.fasta`; the FASTA is now read. Found by running the module on a real SPAdes isolate.
- Descriptive only: no score or rank changes. Not built: a typical-size table per replicon, the report panel and the fused methods.

### Added -- a manual-only workflow job for the eight tools checked locally so far
- `.github/workflows/real-tools.yml` has a new `extra_tools` input (default `false`). When a person starts the workflow with it set to `true`, two more jobs run: `fixture-extra` (real reads of E. coli EcPF14, SPAdes contigs and graph, the known plasmid NZ_CP054231.1 and pBR322) and `real-tool-extra` (one leg each for geNomad, gplas2_mob and gplas2_external, PlasmidHunter, RFPlasmid, PlaScope, plASgraph2 and PlasmidEC). They never run weekly or on a tag, and the release gate does not read them; the weekly matrix still covers MOB-recon, Platon and plasmidSPAdes only.
- These legs install each tool with `plasbench install-tools`, not from an environment lock, and the geNomad, PlaScope and plASgraph2 databases are not checksum-pinned; the job has not been run on a runner yet, so the first manual run is its test. A successful run can be reviewed and recorded with `python python/real_record_review.py record ... --workflow-run URL`.
- `test_real_tool_checks.py` checks that these jobs start only on request, that the weekly matrix is unchanged and that all eight tools have a leg.
### Added -- a guide to the analyses that stay commands

- `docs/MANUAL_ANALYSES.md` says what `arm-gap`, `digital-twin`, `adaptive-design`, `graph-eval`, `metamorphic-audit`, `defect-injection`, `simulate-stress`, `cite` and `claim-tiers` need that a single run does not hold, with the shape of each input table and templates under `docs/templates/` (a test runs the graph and outbreak templates through their commands). Documentation only.

### Added -- hypotheses H8 to H10 (proposed)

- `config/research_hypotheses.tsv` has three new rows, H8 to H10, with status `proposed`, and `plasbench analysis hypothesis-tests` judges them. The registration bundle lists them as hypotheses the owner has not confirmed, and must be regenerated before registration. Nothing registered changes.

### Added -- right-of-reply round (proposed policy)

- `plasbench analysis right-of-reply` runs a right-of-reply round for tool developers: per-tool packets, a hash-chained reply log, a deadline and a publication check. It is proposed policy and nothing in a release waits for it.

### Added -- optimal-transport distance (experimental)

- `plasbench analysis plasmid-transport` computes a matching-free distance between an isolate's truth plasmids and a tool's records by exact minimum-cost flow. Experimental and descriptive; no registered score or rank changes.

### Added -- lineage clusters inside the resampling (opt-in)

- `aggregate_results.py --cluster-file` (or `CLUSTER_FILE`) replaces the study clusters with the clusters in a file such as the plasmid lineages; without it nothing changes. `plasbench analysis cluster-sensitivity` shows both intervals side by side per tool.

### Added -- outbreak linkage

- `plasbench analysis outbreak-linkage` asks whether a distance threshold on a tool's reconstructed plasmids links the isolates of an outbreak the way the true plasmids do, per tool and against an oracle on the truth sequences. It needs an outbreak truth table (`docs/OUTBREAK_LINKAGE.md`). Descriptive; no registered score or rank changes.

### Added -- real-binary records for six short-read tools (awaiting review)
- `check_real_tool.py` has run recipes for PlasmidHunter, RFPlasmid, PlaScope, PlasmidEC, plASgraph2 and gplas2_external. Local runs on one real isolate: the first five pass and recover the whole known plasmid (and over-call, as `plasmid_share` shows); **gplas2_external fails**, because stage 4 runs `gplas predict` on the raw SPAdes graph, which gplas rejects for a table it accepts on the graph copy without depth tags. PLASMe, Plasmer and plsMD were not run (not installed or no database). No tool changes its level until a person reviews its record.
### Added -- the plan's analyses wired into stage 6

- Stage 6 now runs `plasbench analysis plan-analyses` (`RUN_PLAN_ANALYSES=0` skips it): every descriptive analysis of the gold-standard plan whose inputs the run holds, with `benchmark.plan_analyses.tsv` recording which ran, which were skipped and why, and which failed. The manual ones (second arm, candidate isolates, graph, tool re-runs, simulators) are listed with the reason by `plan_analyses.py --list`. No registered score changes.

### Added -- mixed strains and high copy numbers in the stress simulator

- `plasbench analysis simulate-stress` has a `mixed_strain` knob (a second strain whose chromosome and diverged copies of every other plasmid differ by the rate asked for; the other plasmids stay in the first strain only, a `--donors` plasmid in the second only; the manifest measures the realised divergence and counts the shared, first-only and second-only plasmids). `copy_number` is validated (positive and finite) and any value above 100 is allowed; the chromosome depth is lowered so no plasmid passes `--max-plasmid-depth` (default 3000x), keeping the ratio asked for, and the manifest says so. `mixed_strain` is harder as the value falls, as `similarity` is.

### Added -- digital twins

- `plasbench analysis digital-twin` builds a simulated twin of each real isolate (same reference and truth, reads at the isolate's measured depth and read length, plasmids at their measured copy numbers) so `arm-gap` can measure the real-versus-simulated gap per tool. What the simulator does not copy is listed. Twins are `truth_source=simulated`.

### Added -- scoring under each reading of the truth ledger

- `plasbench analysis ledger-readings` re-scores every tool, through the unchanged scorer and the registered alignment filters, under each reading of the replicons the truth ledger leaves contested, and writes a variants table that `truth-region` reads for the identification interval and pair stability. No registered score changes.

### Added -- adaptive cohort design

- `plasbench analysis adaptive-design` ranks candidate isolates for sequencing by the predicted score gap on the tool pairs still too close to call, preferring new clusters, and says whether the cohort would reach the minimum number of clusters. Candidates far from the existing isolates are marked `extrapolating`.

### Added -- interval calibration

- `plasbench analysis irt-calibration` simulates cohorts of 5, 10 and 20 clusters and reports how often the item-response 90% interval and the cluster-bootstrap interval cover the true tool ability. In the default setting the model covers 0.88 to 0.91 and the bootstrap 0.73 to 0.86, reproducing the under-coverage of finding 7 for the bootstrap; both under the model's own assumptions.

### Added -- citation block

- `plasbench analysis cite` prints the block a tool paper should cite: the release and DOI from `CITATION.cff`, the cohort lock, and, from a run manifest, the scoring version, data id and tool versions, flagging a run from another release or on another sheet than the lock. Text, BibTeX or JSON; a missing fact reads `not recorded`.

### Added -- deposition-date split

- `plasbench analysis deposition-split` compares per-plasmid recovery on genomes released before and after each tool's database release date (or one common cutoff), with the gap, counting undated samples apart. Descriptive; no score changes.

### Added -- replicon and mobility class agreement

- `plasbench analysis class-agreement` asks whether each reconstructed plasmid carries the replicon or mobility labels of the truth plasmid it matches, and whether a merge makes it carry another plasmid's label. Descriptive; no score changes.

### Added -- scored boundary stratum

- `plasbench analysis boundary-stratum` scores the replicons the headline leaves out, per tool and boundary class, beside the headline, counting a replicon with no per-plasmid row as `no_row` rather than a miss. Never part of the headline.

### Added -- skill over baseline

- `plasbench analysis baseline-skill` gives each tool's skill over the best trivial baseline sample by sample, (tool - best baseline) / (1 - best baseline), averaged by study with an interval from 5 clusters, and the share of samples above the baseline. Samples where a baseline is perfect are counted as having no headroom. Descriptive; the registered `beats_best_baseline` column and every score are unchanged.

### Fixed -- the two boundary-class tables are registered
- `benchmark.boundary_classes.tsv` and `benchmark.boundary_summary.tsv` (written by `boundary-classes`) were missing from `python/report_surfaces.py` and `config/report_inputs.tsv`, so `test_registration_complete` failed on main. Registered as `partly` (Artifact explorer; written by their own analysis, not stage 6).
### Added -- claim tiers

- `plasbench analysis claim-tiers` writes `docs/CLAIM_TIERS.md` from `config/claim_tiers.tsv` (the claim tier and evidence of each analysis the plan added) and, with `--check`, refuses structural support on k-mer or alignment evidence and an analysis without a tier.

### Added -- difficulty model

- `plasbench analysis difficulty-model` fits, per tool, how plasmid length, GC offset, repeat density and sharing predict recovery, checks it leave-one-sample-out, and marks it `advisory` only above an AUC of 0.65 with enough plasmids; otherwise `withheld`. Descriptive; no registered score changes.

### Added -- plasmid lineages

- `plasbench analysis plasmid-lineage` groups truth plasmids by shared k-mers and writes a weight per plasmid and a sample cluster file in the form the existing resampling reads, so near-copies of one backbone can be resampled as one unit. No registered score changes.

### Added -- truth uncertainty

- `plasbench analysis truth-uncertainty` scores each tool's recovery under every plausible reading of the contested truth replicons (from the truth ledger) and reports the point, confident-core, inside and outside scores, the lowest and highest, and for each pair the share of readings in which one tool scores above the other. A bound, not a probability. No registered score changes.

### Added -- correctness ladder

- `plasbench analysis ladder` gives each truth plasmid a level from L0 (detected) to L4 (exact circle, up to rotation and strand), a chimera or split class, and a payload-weighted recovery range. Rotating or reverse-complementing a perfect circle does not change anything. Descriptive; no registered score changes.

### Added -- real-binary records for geNomad and gplas2_mob (awaiting review)
- `test/real_tools/check_real_tool.py` can run geNomad (on a plasmid FASTA, with its database folder checked first) and gplas2_mob (the five steps of stage 4, from a SPAdes assembly graph, measured against the isolate's known plasmid with `--truth`). A local run of each passed and is committed as `test/real_tools/records/genomad.json` and `gplas2_mob.json`. The tools stay `adapter_tested` until a person reviews the records; the floors in `expected.tsv` are not set. See `docs/TOOL_COVERAGE.md`.
### Fixed -- suite failures on a machine that has used add-ons

- `test_evaluation_tasks.py` and `test_user_tool_multitask.py` now run against an empty home, because tools installed under `~/.plasbench/tools` join the capability registry and changed what "the shipped registry" and `all` meant (they failed on a machine with HyAsP and gplascc installed).
- `claims_ledger.py` and `test_runner_diagnostics.py` no longer pass `newline=` to `Path.write_text`, which Python 3.9 lacks; `test_benchmark_program.py` caught it.

### Fixed -- findings of the first trial run (28 December 2026; [record](docs/registration/trial-run-1-2026-12-28.md))

- **gplas2_mob: "no suitable plasmids" is a result, not a failure.** When none of the nodes MOB-recon labelled plasmid can start a walk, gplas stops with exit 1 and "There are no suitable plasmids to create the walks". Stage 4 recorded that as `failed`, so the run was left out of scoring and a recall of 0 never reached the ranking. It is now a completed run with an empty prediction, with the reason in `tool_status.tsv`; every other gplas failure still fails (`adapters/_gplas_predict.sh`, `adapters/adapt_gplas.sh`). **This can change a number in `scores.tsv`**: an isolate on which gplas2_mob ended this way now counts with recall 0 where it was left out. Earlier results made with the old rule were not re-examined; none has been registered.
- `opbi_run.sh trial` and `run` pass `--no-report-prompt`, so a run on a closed or unattended terminal finishes instead of waiting for "Open the report now?". Both warn when under 16 GB of memory is available.
- The trial record names the other findings (memory on a shared 12 GB machine; plasmidSPAdes at SPAdes' own limit, already fixed by the memory retry of #320; environments that differ from the locks; two unverified databases).
### Added -- smoke check

- `plasbench analysis smoke` runs `tools validate` for a named tool and the offline demo with PASS or FAIL per step, for a tool author to run before a pull request. It ranks nothing.

### Added -- reference-material validator

- `plasbench analysis validate-reference-materials` checks a reference-material truth table (required columns, topology, lengths, two independent technologies, no repeats) and lists each problem by row; disagreeing closures are kept as findings. Written from the documented schema, not from real data.

### Added -- blind release

- `plasbench analysis blind-release` releases only aggregate scores from a hidden-truth run, after checking the access log chain, the frozen tool version, the per-round submission cap, a minimum isolate count and a canary leak check; every refusal and release is logged. No hold-out is operating.

### Added -- benchmark definition export and data_version

- `plasbench analysis export-definition` writes a run as a plain JSON benchmark definition (datasets, methods, metrics, results). It is not validated against Omnibenchmark or OpenEBench.
- `run_manifest.json` gains `data_version` (an id for the sample sheet and truth tables scored, apart from the software version); `config/manifest_contract.tsv` lists it, so a run made by this version must carry it and an older run only warns.

### Added -- graph-native evaluation and oracle ceiling

- `plasbench analysis graph-eval` scores predicted bins on the assembly graph itself (node level and per-plasmid whole, merged, fragmented or missed, with link connectivity) and gives a tool-free ceiling per plasmid: the share of its length the graph represents, its connected pieces and the best single-molecule recovery. Experimental and descriptive; no score or rank changes.

### Added -- evidence-fusion audit (PEFR) for predictions without a reference (experimental; the feature freeze is lifted until the next release)

- `plasbench analysis pefr-audit` reads the reference-free evidence, the consensus table and, when the posterior-graph track ran, its switches, and says for each prediction and each of six claims (`sequence_supported`, `plasmid_derived`, `molecule_membership`, `structure_order`, `circular_closure`, `cargo_context`) whether the evidence supports, contradicts or leaves it open: a state (`supported`, `contradicted`, `prior_only`, `shared_only`, `neutral`, `not_measured`), never a number. Observations are grouped in evidence families so that mapping and k-mer support are one family and not two votes; annotation priors and agreement between tools cannot make a claim `supported` alone; contradicting evidence always counts. The rules are the table `config/pefr_rules.tsv` (experimental, uncalibrated; its SHA-256 is recorded with every result).
- Independence is stated twice and never overstated: `tool_uses_evidence` (yes, no, unknown; unknown is never read as independent) and `independent_support`, which is `yes` only for evidence from data other than the reads the assembly was built from (checking against those reads is labelled `internal_consistency`) and a tool that does not use it. `--independent-reads` declares a second library or long reads.
- The evidence table gains four isolate rows (`map_pairs_used`, `map_pairs_capped`, `kmer_pairs_used`, `kmer_pairs_capped`) so a read-based claim carries a read-cap caveat only when a check stopped at its cap (`reads_cap_unknown` for an older table).
- Six tables beside the evidence (`benchmark.pefr_claims.tsv`, `.pefr_identifiability.tsv`, `.pefr_alternatives.tsv`, `.pefr_next_steps.tsv`, `.pefr_ablation.tsv`, `.pefr_sensitivity.tsv`, registered as table contracts) and `benchmark.pefr.provenance.json`; a claim-by-claim block in the report section "Isolates without a reference"; identifiability (`resolved`, `supported_not_unique`, `not_identifiable`, `not_assessed`) from the posterior-graph switches, where an unsettled sampler is `not_assessed` and never `not_identifiable`; open alternatives (chromosomal segment, repeat-ambiguous path, fusion or chimeric join, integrated element, novel or unplaced sequence) with the observations behind each; next steps as one row per reason; and a sensitivity table that moves every threshold by 10 % (`--perturb`) and marks the states that flip (`threshold_stable`).
- `hidden_reference_validation.py` now adds each claim as a metric of category `pefr` (the state as an ordered score), so the claims meet the same registered test as every other reference-free metric; a claim stays a description until it is `validated` there. This adds rows to `benchmark.hidden_reference_validation.tsv`; no existing row changes.
- Adopts the corrections of the design: a circle is topology and not identity, replicon and partition genes are never required, depth is only ever used to contradict, a universal marker is a warning and not a verdict, agreement between tools is not an independent vote, and the reads that built the assembly do not validate it. Stage 6 runs it by default (`RUN_PEFR_AUDIT=0` skips it); it only reads tables stage 6 already wrote.
- The README section "Evidence-fusion audit (PEFR)" and `docs/PEFR.md` give the formulation as proposed, the version built, every difference and every part not built (joint posterior and learned weights, per-junction likelihoods, corrected depth, scored hypotheses, orthogonal evidence, a calibration run). `docs/PEFR.md` and `docs/POSTERIOR_GRAPH.md` are now in the AI help index. Two claims are added to the claims ledger (`pefr_audit_states` software only, `pefr_audit_calibration` untested).
- No scoring number, rank or `scores.tsv` column changes. On the one real isolate it was run on, four states flip when thresholds move by 10 % (two predictions with unsupported k-mer shares of 0.1003 and 0.0999 land in different states), which is why the rules are experimental. `test/test_pefr_audit.py` uses hand-built evidence whose answer is known.

### Added -- posterior-graph track: calibrated junctions, identifiability and abstention (second phase of the reference-free work; approved exception to the feature freeze, 29 December 2026)

- A tool can submit, for an assembly graph, a probability for every junction it considers and a mask of the switches it will not resolve (`plasbench.posterior_graph/1`, `python/posterior_graph.py`; `plasbench analysis posterior-graph-validate`). A junction is the pairing of one way in with one way out at a segment, on oriented nodes, so a shared repeat is visible where edge flow is not.
- `plasbench analysis posterior-graph-score` scores those files against a table of closed truth walks: Brier and expected calibration error of the junction probabilities, selective accuracy at 80 % coverage and the area under the risk-coverage curve, false certainty, locked recall and three abstention gates, each read in the strata `unique` and `repeat_ambiguous` (a segment the truth passes twice or more). It writes a stratified table, not a ranking. The three gate values (0.5, 0.5, 0.2) are **experimental and non-gating**: they are read from `config/posterior_graph_gates.tsv`, every row carries `gate_status = experimental`, and the command exits 0 unless `--enforce-gates` is given (exit 4), until a synthetic IS-swap panel and a clade/time holdout calibration have been run.
- `plasbench analysis flow-posterior` is a reference sampler: closed walks with integer copy numbers on the graph (flow conserved by construction), a negative-binomial depth term, an optional link term and an optional biology term, a complexity penalty, and merge and split moves that stay on the decompositions the depth cannot tell apart. It reports switch entropy under a likelihood-equivalence ensemble as well as under the posterior, because the parsimony prior can hide an ambiguity the data cannot resolve. Experimental; no tool is recommended by it.
- The README section "Posterior-graph track" and `docs/POSTERIOR_GRAPH.md` give the formulas as proposed, the version built, every difference and every part not built (sequence encoders, methylation and Hi-C channels, GC correction, parallel tempering, a chromosome walk). It builds on the reference-free checks of the previous entry, which are unchanged.
- Wired end to end: an opt-in stage-6 job (`RUN_POSTERIOR_GRAPH=1`, default off; settings `POSTERIOR_GRAPH_STEPS`, `_CHAINS`, `_MAX_BP`, `_TAU`, `_MAX_SEGMENTS`; `plasbench analysis posterior-graph-run`) reads `<data-dir>/<sample>/assembly_graph.gfa`, runs the reference sampler, validates and scores any `posterior_graph/*.json` files a tool left there (against `truth_walks.tsv` when present) and writes five tables (`benchmark.posterior_graph_status.tsv`, `.posterior_switches.tsv`, `.posterior_graph.tsv`, `.posterior_junctions.tsv`, `.posterior_plasmids.tsv`, registered as table contracts) and a switch block in the report. A bundle given to `plasbench submission` may carry a posterior file (`role: posterior_graph`, error code `SUB_POSTERIOR_GRAPH`). Six descriptive metrics are registered (`posterior_*`, not rankable, evidence unvalidated) and three claims in the claims ledger (software only or untested).
- Hardening: the sampler's `converged` flag now also requires the copy-number estimates of the chains to agree (a scale check had shown `converged: true` with two wrong copy numbers); a regression test fails under the old rule on 7 of 12 seeds. Degraded inputs (missing, empty or malformed GFA, no depth, bad options, truncated enumeration) end with a clear message and a defined exit code; a SPAdes 3 graph with `KC:i:` read counts and no `DP:f:` is read; a duplicate segment name is an error.
- No scoring number, rank or `scores.tsv` column changes, and no existing output changes; the pipeline stage is off by default. No result has been checked on a real isolate; `test/test_posterior_graph.py` uses a graph whose answer is known by construction.

### Added -- four more reference-free checks (descriptive; approved exception to the feature freeze, 28 December 2026)

- For isolates without a reference, `benchmark.reference_free_evidence.tsv` gains three categories (`python/reference_free_checks.py`): `read_mapping` (the isolate's own reads mapped back onto each predicted FASTA with minimap2: mean depth, uncovered share, spread of window depth, low-depth windows, discordant pairs), `kmer_support` (Merqury-style: unsupported k-mers, QV, collapsed and excess k-mers, against the prediction's own k-mers only) and `core_genes` (CheckM's universal marker HMMs on prodigal's proteins: markers, hits, records). A new table `benchmark.reference_free_consensus.tsv` says per contig how many of the tools that bin the isolate's own contigs placed it, and flags a contig only one tool placed that carries an AMR gene or an insertion sequence as `uncertain`. The report section "Isolates without a reference" shows both.
- Settings `REFERENCE_FREE_CHECKS` (on by default; off skips the three categories), `REFERENCE_FREE_MAP_MAX_PAIRS`, `REFERENCE_FREE_KMER_MAX_PAIRS` and `REFERENCE_FREE_CORE_HMM`. The hidden-reference test (`HIDDEN_REFERENCE_VALIDATION=on`) now includes the new metrics. None of it is a score or has been shown to track accuracy.
### Fixed -- the rank-posterior, equivalence, truth-region, metric-axiom and metamorphic tables are registered
- The tables written by `irt-rank`, `rank-equivalence`, `truth-region`, `metric-axioms` and `metamorphic-audit` were missing from `python/report_surfaces.py` and `config/report_inputs.tsv`, so `test_registration_complete` failed on main. The truth ledger, its agreement and variants tables and the defect-injection table (added since) are registered the same way. All twelve are now registered as `partly` (listed in the Artifact explorer; written by their own analysis, not by stage 6).
### Added -- tool cards

- `plasbench analysis tool-cards` joins the capability, installer and database registries into one row (and one markdown section) per tool. A value the registries do not hold is left empty, never guessed. Descriptive; no score changes.

### Added -- hold-out governance tools

- `plasbench analysis holdout` adds a hash-chained access log (`log-add`, `log-verify`), a canary leak check (`leak-check`) and a blind truth-audit packet generator (`audit-packet`), with the procedure in `docs/HOLDOUT_OPERATION.md`. No hold-out is operating; the steward and first hold-out set are owner decisions.

### Added -- epidemiological fidelity

- `plasbench analysis epi-fidelity` compares the pairwise k-mer distances among truth plasmids with those among their matched reconstructions (Spearman) and checks that each reconstructed plasmid is still nearest to its own truth plasmid. Unmatched plasmids are counted, not dropped. Descriptive; no score changes.

### Added -- cost estimate

- `plasbench analysis cost-estimate` prices the measured thread-hours per isolate with assumed dollar and carbon rates (`config/cost_assumptions.tsv`) and flags tools whose peak memory exceeds a laptop's. The rates are assumptions and say so. Descriptive; no score changes.

### Added -- failure causes

- `plasbench analysis failure-causes` tags each failing truth plasmid with inferred causes (length-filter dropout, chimeric join, fragmentation, duplicate calls, low-coverage recovery, or no cause inferred), each marked inferred. Descriptive; no score changes.

### Added -- boundary classes

- `plasbench analysis boundary-classes` sorts the replicons of the truth ledger into headline and boundary (chromid, integrated element, cointegrate, multimer, undecided), naming the reason for every exclusion and the share kept. Descriptive; no score changes.

### Added -- arm gap

- `plasbench analysis arm-gap` compares two `scores.tsv` files tool by tool (real against simulated reads, or one reference database against another) and reports the mean gap with a cluster bootstrap interval. A tool present in only one arm is listed as `arm_missing`. Descriptive; no score or rank changes.

### Added -- generalisation curve

- `plasbench analysis generalisation-curve` turns the PLSDB novelty alignment into a curve: per tool and distance band the recovered share, and the slope of recovery on distance. Descriptive; the known/related/novel table is unchanged.

### Added -- trivial baselines

- `plasbench analysis trivial-baseline` writes rule-based baseline predictions (none, all, short, low-GC) in the normal tool output format so the scorer scores them like a tool and the report can show skill over a baseline. They are reference rows only. No existing output changes.

### Added -- selective prediction

- `plasbench analysis selective-prediction` reports the log score, the risk-coverage area and the coverage at 95% and 99% precision for tools that emit scores. `score_plasmids.py` gained an optional `--records-out` (stage 5 passes it), which writes the per-record table the analysis reads; no existing output or score changes.

### Added -- measured accuracy of the repeat-aware collapse call
- `test/validation/validate_collapse.py` simulates plasmids with a known number of insertion sequence copies (1, 2, 3 or 5; 0 to 2 % divergence), assembles them with SPAdes and scores the repeat-aware call against exact matching on the contigs. Result in `docs/validation/REPEAT_COLLAPSE.md`: `potentially_collapsed` flagged none of 103 collapsed or broken repeats; "any copy not fully recovered" flagged 81 (79 %) with no false alarm in 27 resolved plasmids; the misses are diverged copies merged into one consensus. No score or existing table changes. New test `test_collapse_validation.py`.
### Added -- reproduction check

- `plasbench analysis reproduce-check --reference DIR --rebuilt DIR` compares rebuilt tables with the published ones (byte-identical, equal within tolerance ignoring run time, memory and timestamps, or the first differing row and column named; missing files named) and exits 1 on any difference. It changes nothing.

### Added -- defect injection

- `plasbench analysis defect-injection` builds merged, split, chimeric, dropped and contaminated copies of one assembly, runs a tool on each and reports per defect whether the damage stayed on the damaged contigs (`contained`) or changed the tool's answer on untouched contigs (`collateral`). Descriptive; no score or rank changes.

### Added -- truth evidence ledger

- `plasbench analysis truth-ledger` reads one row per reviewer decision, keeps the three questions (sequence present, plasmid status, topology) apart, tiers each replicon as confident, single technology, review or disagreement, lists the alternatives a scorer should try for the rest, and reports Cohen's kappa between reviewers. It describes the truth and changes no score or rank.

### Added -- claims ledger

- [docs/CLAIMS_LEDGER.md](docs/CLAIMS_LEDGER.md), written by `python/claims_ledger.py` from `config/claims_ledger.tsv`, lists what PlasBench may be read as claiming and how far each claim's evidence goes (validated, provisional, software only, untested, not supported, out of scope), with a checked link to the evidence. Nothing is marked validated.

### Added -- run attestation

- `plasbench analysis attest create|verify` hashes a run's input and output files into a SHA-256 chain with a root, and checks it later, naming missing, changed and (with `--strict`) unattested files. An optional shared-secret HMAC (`PLASBENCH_ATTEST_KEY`) authenticates the root between holders of the key; no public-key signature is attempted. No score or rank changes.

### Added -- practical equivalence and ties

- `plasbench analysis rank-equivalence` compares each pair of tools with a practical margin (default 0.05): equivalent (a declared tie), better, ahead, undecided or too few clusters, with win, tie and loss counts over clusters and the isolate-level mean beside the cluster-level mean, flagging when they disagree. Exploratory; no score or rank changes.

### Added -- rank posteriors with isolate difficulty

- `plasbench analysis irt-rank` fits an additive tool-and-isolate model with study effects by Gibbs sampling and writes, per tool, the probability of being best, the expected rank and a 90% rank interval, per pair the probability that A is above B, and per isolate its difficulty and informativeness. Exploratory and descriptive; groups with fewer than five clusters are marked. Calibration is tested by simulation. No score or rank changes.
### Added -- add-on tools at setup, and plsMD without Docker

- `plasbench check --with-addons NAME[,NAME]` (and the `SETUP_ADDONS` setting, empty by default) makes setup install the named add-on tools: any folder of `tools.d/available` (for example HyAsP and gplasCC) and plsMD. It puts each manifest on the search path, checks it and queues the same `install-tools` command; it installs only and switches nothing on for a run. A name that is not an add-on is refused with the reason. Test: `test_setup_addons.py`.
- `plasbench install-tools plsmd --yes` installs plsMD natively, with no Docker: its own conda environment, the plsMD scripts at one pinned revision (checked with `git rev-parse`), the two small databases of that revision with their sha256 recorded, the abricate and AMRFinderPlus data, and a `plsMD` command in the main environment. It used to be a manual step (exit 20). The PLSDB BLAST index is still a separate download. The registry, the install proof table and their tests are updated; `ppr-meta` is now the only manual profile.
- Fix: plsMD's processing step crashed (`'int' object has no attribute 'rstrip'`) when every contig id was a bare number, which is what Unicycler writes. Stage 4 now gives plsMD contig ids with a `contig_` prefix (the circular flag is kept; plsMD's output records are named after the sample, so no result changes). Test: `test_plsmd_stage.sh`.

### Added -- score interval and rank stability over plausible truths

- `plasbench analysis truth-region` reads the existing `benchmark.rank_robustness.tsv` and writes, per tool, the lowest and highest score over the alternative truth labellings and scoring settings (`benchmark.truth_region.tsv`) and, per pair, in how many of those variants A beats B with a `stable_a`, `stable_b` or `unstable` verdict (`benchmark.rank_stability_truth.tsv`). Descriptive: no score or rank changes.

### Added -- metric axioms

- `plasbench analysis metric-axioms` runs eight executable properties (label invariance, perfect is best, homogeneity, completeness, rag bag, unassigned and chromosome sequence cost something, correcting a minority piece never hurts) on the NMI, VI and ARI of the bin scorer and writes `benchmark.metric_axioms.tsv`; findings are in [docs/METRIC_AXIOMS.md](docs/METRIC_AXIOMS.md). One finding: all three metrics score a foreign piece identically whether it lands in a clean bin or a mixed bin. No score or rank changes.

### Added -- invariance and determinism audit

- `plasbench analysis metamorphic-audit` runs a tool on contig-reordered, strand-flipped, renamed and combined variants of one assembly, again on the original, and with another thread count, maps each answer back to the original contig names and reports per transform whether it is identical, differs in bins, differs in calls or did not run, with a stability score per tool (`benchmark.metamorphic.tsv`). It sits beside accuracy and changes no score or rank. Tested with stub tools that depend on order, names, strand, threads or chance.

### Added -- plan for a gold-standard benchmark

- [docs/GOLD_STANDARD_PLAN.md](docs/GOLD_STANDARD_PLAN.md) lists the work packages, their order and what is deliberately not done; the feature freeze records a dated exception for them; the located "Circling in on plasmids" study is recorded in the gap analysis and the sources in the external-evidence page. Documents only: no score, rank or run changes.

### Fixed -- a tool with nothing to install no longer needs conda

- `env/install_tools.sh` asked for conda, mamba or micromamba before it read the install plan, so `plasbench tools install` of a user tool with `method = none` failed on a computer without one, although there was nothing to install. The check is now made when a step needs a solver: a plan that makes an environment, and every built-in tool, still stop with the same message. `test_add_tool_e2e.py` checks both on a PATH with no solver.

The entries below are the content of the planned v0.6.4. Its draft release notes, with the one scoring change (version 3.0), the new measures and what is provisional, are in [docs/releases/v0.6.4.md](docs/releases/v0.6.4.md).

### Fixed -- the hidden-reference validation was written but never shown

- `benchmark.hidden_reference_validation.tsv` and its record are now in the report input and surface registries, and the report section "Isolates without a reference" shows the cohort status, the isolate and cluster counts, the metric statuses and what is validated, with downloads. A record that cannot be read is reported, never drawn as a pass. It is written only with `HIDDEN_REFERENCE_VALIDATION=on`, is descriptive and changes no score.

### Fixed -- a deeper review of the repeat-aware, retention and cost code

- `reference_repeat_groups` and the ambiguity table gave a copy with no similar sister an identity of 1.0 as if it had been compared; the identity columns are now blank for a group of one.
- `benchmark.cost_accuracy.tsv` has a new last column, `threads_assumed_runs`: the number of runs whose thread-hours rest on the assumed default thread count because stage 4 recorded none. Before, the assumption was silent.
- `test_which_tool_tracks_and_simulated.py` built error-profile rows without the chimeric-candidate count, which the 27 December follow-up (rows with a blank count are skipped) now correctly excludes; the fixture carries the count. Found when every test that names a changed module was run, not only the module's own.

### Fixed -- the power analysis used normal quantiles with 5 to 15 clusters

- `benchmark.power.tsv`: the minimum detectable difference and the clusters needed for a target now use Student's t quantiles with m - 1 degrees of freedom, not the normal quantile, which understated both when the cohort has few independent clusters (an earlier review's E31). With 10 clusters the minimum detectable difference rises by about 12 %; a comparison that was `distinguishable` only narrowly can become `not_distinguishable`. It is a planning aid and changes no score or rank; re-run stage 6 to refresh it.

### Removed -- the insertion sequence caller benchmark and standalone screening (outside the narrowed scope)

- `plasbench analysis is-detection`, `is-screen`, `is-db` and `curate-is-real`, their modules, tests, capability rows, window hints and documentation are removed. On 16 December 2026 the owner narrowed the insertion sequence work to judging how well the reconstruction tools preserve insertion sequences and mobile-element structure, and ruled out benchmarks of detection tools and standalone screening; these four commands were built before that and had stayed. Nothing the scored, census, `is-truth`, `is-retention` or repeat-aware path uses depended on them, and no score, rank or existing table changes. The callers (ISEScan, ISFinder BLAST, MobileElementFinder, IntegronFinder, CONJScan) remain as annotation infrastructure, and the census and `is-truth` record the database version and checksum. The code is in git history at `b60a5b14`. `docs/curated/is-real-v0/` is kept as a record, with a note that nothing reads it.

### Added -- LSF and HTCondor job scripts

- `plasbench hpc script --scheduler lsf|condor` now writes submit files for IBM Spectrum LSF (a `#BSUB` array, `bsub -w "done(ID)"` for the consolidate job, `--lsf-mem-unit`) and for HTCondor (a submit description with `queue batch from seq 1 N`, a DAGMan file, `condor_submit_dag`). Slurm, PBS and SGE are unchanged. Node sizes come from `lshosts` and `condor_status`. `hpc doctor` and `issue-report` name HTCondor jobs, and `_CONDOR_SCRATCH_DIR` is a scratch candidate. `docs/HPC.md` has a table of what is supported and what is not (AWS Batch, Google Cloud Batch, Kubernetes, Nextflow, Snakemake). **The LSF and HTCondor files are checked as text and with `bash -n`; they have not been run on an LSF cluster or an HTCondor pool.** `test_hpc_schedulers.py` is new.

### Added -- column contracts for the mobile element and repeat tables

- `config/table_contracts.tsv` now has append-only contracts (schema 1) for 33 descriptive tables: the 15 repeat-aware tables, the 11 retention tables, `truth_mge_features`, `arg_mge_links`, `mge_context`, `mge_provenance`, `reference_free_evidence`, `hidden_reference_validation` and `mge_handcheck`. Their headers come from the code's own field lists, and `test_table_contracts.py` fails when a column is renamed, removed or reordered. The census tables are not covered because their file names depend on the prefix given. No table's content changes.


### Added -- diagnosing a run on a cluster

- `test/run_tests.sh` prints a block at the top of every run that says where it ran (git commit and whether the checkout is clean, version, Python, computer, scheduler job and node, SSH session by variable name only, programs found and missing; `test/pb_env_header.sh`). `PB_KEEP_GOING=1` runs every test and lists all failures at the end (each test in its own session under a time limit, `PB_TEST_TIMEOUT`, 7200 s by default); `PB_ONLY` runs only the named tests; `PB_STATUS_FILE` writes one line per test; `PB_LOG_FILE` keeps the whole log. A failing test is now named with its exit code in an ordinary run too. Without these variables the runner behaves as before.
- `plasbench issue-report` has a **Cluster** section when it runs in a scheduler job, over SSH, with a module system or with Slurm, Apptainer or Singularity present: job id, partition, nodes, CPUs and memory, SSH (names only), loaded modules, tool versions, scratch folders, process limits and cgroup memory, and the file system type of the temporary and PlasBench folders.
- `docs/HPC_DIAGNOSTICS.md`: a checklist for a cluster report (get the fixed version, run the suite as a job, check the node and the tools, what to send back).
### Added -- a checklist for the release after v0.6.3

- `docs/RELEASE_CHECKLIST_NEXT.md`: the owner's decisions (number, feature freeze, pilot release, registered commit, Actions minutes), test evidence on `main` and on the cluster, the release gate, every file that carries the version, a local build and install check, the tag, the check of each publishing platform, the registration, and the Pilot Package files that name v0.6.3.
### Fixed -- two follow-ups to the review of the work since v0.6.3

- The plasmid error profile (`plasmid_diagnosis.py`) read a blank count of chimeric candidates as none, so a hand-built table could call a plasmid whole without the check having been made. Such a plasmid is now skipped, as one with an unreadable coverage already was. The tool's own tables always carry the count, so no earlier result changes.
- `report_mge_maps.py` had no direct test. `test_report_mge_maps.py` covers a locus across the origin, a blank never read as zero, the burden plot's hollow dot, star and escaping, and an empty section.

### Fixed -- review of the work since v0.6.3

- Repeat-aware models: the 95% interval of an effect now uses the t distribution on isolates - 1, the same one the p-value uses; it used 1.96, which was too narrow with few isolates. A plasmid whose predictor is blank (no length, so no density) is left out of the model and gets its own `not_available` density stratum, where it had been read as zero and put in `<10`. Tests in `test_repeat_aware_complexity.py`. These tables are descriptive; no score or rank changes.
- `HIDDEN_REFERENCE_VALIDATION` and `REFERENCE_FREE_EVIDENCE_SCOPE` are listed in `config/ai_settable.tsv` and `config/setting_options.tsv`, so the window offers their choices and the assistant may set them; they had been documented and read but not registered.

### Fixed -- reads whose quality scores were not kept

- SPAdes stopped with "Failed to determine offset" on reads whose quality characters do not show their encoding (an archive that kept no real scores writes `?` for every base). PlasBench now passes `--phred-offset 33` to SPAdes, Unicycler and plasmidSPAdes for such reads, and the failure diagnosis names the cause. Two isolates of the four-isolate trial failed this way.
- Short-read QC marks a sample WARN when every base has one quality score, because mean quality, Q20 and Q30 are then not measurements. `test_spades_phred_offset.sh`.

### Changed -- documents brought up to date with the project since v0.6.3

- The insertion sequence guide and the README list `is-truth`, `is-curate`, `mge-handcheck`, `import-integronfinder` and `import-conjscan`, and say what the two real-run hand checks showed and that they are provisional. The plan's status table says the census has finished (148 of 151 measured, go) and the hand check is done on two runs. `docs/ARCHITECTURE.md` has a row for the mobile element layer; `docs/HPC.md` says how to run the test suite on a cluster.

### Fixed -- a test failed over SSH

- `test/test_native_picker.py` inherited `SSH_CONNECTION` from the caller, so on a cluster login node the folder-picker routes answered "unavailable" and three checks failed (then `KeyError: 'id'`). The test now clears the SSH variables before its HTTP checks. Found by a full run of the suite on an HPC cluster.

### Changed -- what had been seen before registration

- `docs/REGISTRATION_PLAN.md` no longer says no result of the evaluation study had been seen: two of its isolates (the *E. coli* and a *Klebsiella*) have been run, and the mobile element checks on them, the finished census and the geNomad check of three REVIEW replicons are recorded. The second isolate's scores and status are in `docs/seen_before_registration/`.

### Added -- geNomad check of the three REVIEW replicons

- `cohorts/census/REVIEW_REPLICONS.md` now includes geNomad 1.12.0: all three are called plasmids (score 0.98) with no plasmid hallmark gene and no virus call. They stay `REVIEW`; no truth table changed.

### Added -- second-isolate hand check

- Hand check of mobile element outcomes on a second real isolate (*Klebsiella pneumoniae*, 11 tools): 25 of 30 agree on seed 12345 and 155 of 180 over six seeds, with the rules unchanged; every disagreement is unplaceable (pipeline) against broken or lost (check). Table and notes in `docs/curated/klebsiella-samn61880625-v0/`.

### Fixed -- findings of the independent review (December 2026)

- Every `read_tsv` reads a file saved with a byte-order mark and CRLF line ends like a plain one (14 of 15 comparable readers returned the first column name with the mark in it); the report builder's reader now names UTF-8 instead of the platform default.
- One shared `percentile` in `plasbench_common.py` replaces three equivalent copies, one of which raised `IndexError` on no values.
- `read_feature_rows` names the truth feature rows it leaves out (no integer start and end) on stderr instead of dropping them silently.
- The demo registration test says when an unregistered file is an untracked leftover. INSTALL names the supported platforms; the insertion sequence guide says the census families are ISEScan's.

### Documented -- status review against v0.6.3 (28 December 2026)

- Status pages checked against `main` (241 commits since v0.6.3) and corrected: the insertion sequence plan (census of 151 isolates done; the scripted hand check ran on two real isolates), the roadmap (phase 0 done except one test), the capability matrix (a duplicate "which tool for what" row marked not yet, though the section exists), the FAQ (status lines now name the release that shipped each item instead of "next release"), the December audit report (merged as #288) and a pointer from the 17 November audit page. The README feature list names repeats, mobile elements and `plasbench coverage`.

### Documented -- audit decisions

- The user guide states that a tool you added that exits 0 and writes nothing is recorded as skipped with the reason, while a built-in doing so is failed (audit item PB-013; behaviour unchanged, no score moves).

### Added -- census result files

- `cohorts/census/` keeps the small result files of the insertion sequence census of 151 isolates (feature tables, provenance, truth tables, sequence reports; 3 MB). Downloaded references and ISEScan working folders are not kept, and local paths in the provenance files were made relative.

### Fixed -- plasmidSPAdes was never given more memory when it stopped at its limit

Stage 4 started plasmidSPAdes with the memory budget already written into its arguments, so the retry that stage 3 uses for SPAdes could not change it: an isolate that needed 3.5 GB failed at 2 GB and was excluded from scoring. The command now reads its threads and memory as it starts, so a stop at SPAdes' own memory limit is retried once with more memory when it fits. Every other tool is retried unchanged. `test_stage4_plasmidspades_memory.sh`.

### Added -- repeat-aware and mobile-element-aware reconstruction evaluation

- New `plasbench analysis repeat-aware` (`python/repeat_aware.py`, stages `copies`, `fragmentation`, `arg`, `complexity`, `all`; stage 6 runs `all` as an advisory job, `RUN_REPEAT_AWARE`): identical IS copies grouped by sequence similarity and followed into each tool's records (collapse told from ambiguity), windows around IS compared with matched control windows, resistance gene recovery and gene-to-element linkage by 1/5/10 kb tier, a repeat profile per reference plasmid, repeat-resolution ambiguity, performance by repeat stratum with isolate-clustered intervals, exploratory models and Holm-adjusted paired comparisons.
- New report section `repeat-aware` (panels A to E) with denominators on every figure and exploratory flags. Standard library only. No existing table, score or rank changes; a shared bin is never counted as physical linkage.

### Changed -- insertion sequence limits narrowed

- `curate-is-real` accepts IS110, IS1111, IS200/IS605 and IS91 loci on a stricter full-length match (99%, 98% identity), marked `match_only`; they make no target site duplication.
- IS loci: calls from different callers that name different families but cover mostly the same bases (shorter at least 90% inside, overlap at least 0.50) are one locus; nests and adjacent copies stay separate.
- ICE and IME rows are extended to an attL/attR direct repeat when one is found (a candidate, labelled as such). No score or rank changes.

### Changed -- a copy covered by under 5 % is missed, not truncated
- `config/is_retention.tsv` has a new setting, `lost_below` (0.05): a copy whose best alignment chain covers less than 5 % of it is `missed`, no longer `truncated` (a 35 bp overlap of a 1.2 kb copy is not a recovered copy). On the 12-tool *E. coli* run 13 of 83 truncated copies became missed. The hand-check table was regenerated (30 of 30 agree on seed 12345; seeds 1 to 5 give 146 of 150); `mge-handcheck` no longer credits a record already placed by the prediction's own alignments a second time. The two composite transposons of 23 and 51 kb in the Klebsiella evidence log are dropped. See docs/MGE_HANDCHECK.md for the definitions and the open items (a second isolate, `person_agree`).

### Added -- a hand check of mobile element outcomes
- `python/mge_handcheck.py` (`plasbench analysis mge-handcheck`): a fixed-seed sample of about 30 recovery outcomes, judged again from the raw alignments without the pipeline's code, with `agree`, `note` and a blank `person_agree` column. On the 12-tool *E. coli* run: 29 of 30 agree. See docs/MGE_HANDCHECK.md. Rules for curating a caller's rows added to docs/MOBILE_ELEMENT_CURATION.md; evidence log of the Klebsiella trial isolate's 32 caller rows in docs/curated/klebsiella-trial-v0/.

### Added -- a person's review of the 14 curated composite transposons
- `python/is_curate.py apply-review` writes a person's review into the curated tables (`cohorts/curation/publication-v1/human_review.tsv`, written text in `docs/MOBILE_ELEMENT_REVIEW_2026-12-17.md`): 9 accepted (`reviewed`), 3 relabelled with the new element type `resistance_island` (`reviewed_changed`, moderate; scored for structure, not counted as composite transposons), 2 `reviewed_ambiguous` (confidence `uncertain`, outside headline figures). The report's structure view says which.
- A structure that MobileElementFinder lists twice is kept once (`import-mefinder`, `is-context`); hand check of the three element callers on the Klebsiella trial isolate recorded in `docs/INSERTION_SEQUENCE_PLAN.md`.

### Fixed
- `python/is_census.py` wrote the cohort card with `Path.write_text(newline=)`, which Python 3.9 lacks.

### Added -- element callers wired into stage 2

- `ANNOTATE_WITH_INTEGRONFINDER`, `ANNOTATE_WITH_MEFINDER` and `ANNOTATE_WITH_CONJSCAN` (all off by default, each a separate GPL-3 install you point to) write `truth_mobile_elements.tsv` with integrons, gene cassettes, composite and unit transposons, ICEs and IMEs, each marked as a caller's prediction, not curated truth. `plasbench analysis import-integronfinder` and `import-conjscan` convert existing output. A table holding a curated row is never overwritten. No score or rank changes.
- IS locus resolver: two calls that name the same family now merge at a reciprocal overlap of 0.50 (0.80 otherwise), so ragged-boundary loci are no longer counted twice; on four isolates 125 loci became 118. Generic labels (`new`, `ISNCY`) never use the looser rule.

### Added -- what tools keep of insertion sequences and mobile elements (phases 3 and 5 of the insertion sequence plan)

- `plasbench analysis is-retention` (also stage 6): for every IS copy of the reference plasmids, whether each tool returns it joined to its flanks, truncated or not at all; boundaries, bin placement, resistance gene linkage, recovery by family and paired tests. Settings in `config/is_retention.tsv`.
- `plasbench analysis is-context` (also stage 6): curated mobile elements and the genes beside each IS kept whole, broken or lost; IS families by replicon and mobility; elements shared with the chromosome. Curated elements go in `data/<sample>/truth_mobile_elements.tsv`.
- Report section "Where each tool kept or lost the mobile elements" (`python/report_mge_maps.py`): a linear comparison of the reference plasmid and each tool on shared coordinates (insertion sequence arrows by family, resistance genes, composite transposon brackets, a frame round each copy for its outcome), a clickable circular map and a per-tool view of each curated composite transposon (left copy, cargo, right copy). The burden plot now shows 95 % intervals and the copies and plasmids behind each point. Stage 6 writes `benchmark.mge_map_blocks.tsv` (where each tool's records lie on the reference plasmids) for it. A tool with no aligned record is labelled, not drawn as an empty success. Descriptive; it changes no score or rank.
- Stage 6 also writes the insertion sequence census of the run's own cohort (`benchmark.is_census.*`, `python/is_census.py`; refused, with a warning, when the sheet holds isolates of the registered study) and the report gains "Is this cohort enough for the mobile element results?" with the decision, counts and independent studies; unmeasured isolates are listed, never counted as zero. Elements written by the element callers (IntegronFinder, MobileElementFinder, CONJScan) are recorded as `caller_prediction`, moderate confidence at most, and shown as predictions, not curated truth.
- Recovery by stratum adds `is_family`: the IS families on each truth plasmid.
- README and User Guide gain a section on the insertion sequence commands and their limits.
- Fixed: the installation check did not know MobileElementFinder, an optional install you do yourself (INSTALL.md).
- Fixed: grouping an already grouped IS table lost the family name where both callers had found the element.
- Descriptive only; no score or rank changes. Not yet checked against real caller output.
- `plasbench analysis is-curate` and docs/MOBILE_ELEMENT_CURATION.md: written criteria and evidence for curating composite transposons; 14 IS26-like pseudo-compound transposons curated for the census genomes (pending human review, `cohorts/curation/publication-v1/`).
- Uncertain reference calls are counted apart from every headline IS figure; boundary summaries, recovery rates, paired linkage tests and run metadata added; annotations are recomputed once (parser revision 4).
- Mobile element benchmarking: a reference catalogue with confidence classes (`plasbench analysis is-truth`), resistance gene linkage, placement and stratified summaries, and a partially preserved outcome for transposons. The IS annotation now records strand and completeness. Exploratory: no score or rank changes.

### Added -- insertion sequences on the "About this cohort" card (phase 2 of the insertion sequence plan)

- The card (window and `plasbench cohorts info NAME`) shows how many of a cohort's plasmids carry insertion sequences, and a resistance gene near one, with the studies behind each count. The numbers come from `cohorts/<name>.is_census.json`, written by `python/is_census.py --cohort-card ... --cohort-sheet ...`; without that file the card says "not counted", never zero.

### Added -- optional add-ons and a tool coverage page

- Add-ons under `tools.d/available`, off the default path: SCAPP, Recycler, PlasClass, PlasmidFinder, mlplasmids, Deeplasmid, PlasFlow, Plasmid Extractor, PlasMAAG, PlasBin-HMF, the original gplas and plasmidID. Add one with `plasbench tools add tools.d/available/NAME`, then `plasbench install-tools NAME` and `plasbench run --tool NAME`. A recorded run means one isolate and shows the add-on works, not how good the tool is (`docs/tool-inventory/RUNS.md`).
- `docs/TOOL_COVERAGE.md` lists every tool PlasBench covers or tried, how far each has been checked, and why the others are not built. The README and User Guide carry the same tables.

### Fixed -- review of the changes since v0.6.3

- Report-card rows printed a literal `{tool}`. The assembly-size stratum read the reference's N50 instead of the isolate's.
- Four add-ons had no evidence-use rows. A stress-threshold baseline of exactly 0 gave two statuses (now `baseline_zero`). `scored_tool_status.py` crashed on a blank line. `build_capabilities.py` needed Python 3.10.
- The sample report in `docs/sample_report` predated the reads-only and "Which tool" sections.
- The original-gplas add-on could not read current SPAdes graphs (`DP:f:` before `KC:i:`).

### Added -- insertion sequence screening and a detection benchmark (phases 4 and 6 of the insertion sequence plan)

- `plasbench analysis is-screen` screens any set of plasmid FASTA files (loci, families, diversity, resistance gene neighbours, sharing), flags input that may be fragmented and needs no truth. `plasbench analysis is-db` records the version and checksums of a user's own element FASTA.
- `plasbench analysis is-detection` builds simulated truth (known elements inserted into backbones), runs ISEScan and ISFinder BLAST, scores detection by locus and writes its own report, which states that simulation is easier than nature. `assemble` and `lift` score detection on assemblies of simulated reads, `run-mefinder` adds MobileElementFinder, and a caller that ran and found nothing now scores recall 0 (a caller that failed is not scored). Real runs of ISEScan and MobileElementFinder on a small simulation found and fixed two bugs. A hand-curated real set is not done (needs an expert).
- Fixed on a real ISFinder run: the ISFinder FASTA names a record `NAME_FAMILY_GROUP` (for example `IS200C_IS200/IS605_IS200`), and the whole header was being stored as the element name. The name and the family are now split (11 of 5,970 names contain an underscore and are handled), so an ISFinder-only locus has a family; and the blastn version was recorded as `USAGE` (it wants `-version`). Annotations made with ISFinder before this are not reused (their recorded blastn version differs). No score or rank changes.
- Insertion sequence loci: calls that name the same family (ISEScan against the ISFinder header) are one locus from 50% overlap instead of 80%. Decided on real output: of 125 loci on four isolates, 7 had been counted twice. Cached annotations are rewritten (parser revision 4); `scores.tsv` and ranks are unchanged, IS strata and IS recovery counts can change for runs that had IS calling on (re-run stage 2 and stage 6).
- `docs/INSERTION_SEQUENCES.md`: one guide to every insertion sequence command (what to run, what it needs, what it writes, how to read it, the limits), linked from the README and the plan.
- `plasbench analysis curate-is-real`: real insertion sequences backed by a full-length match, inverted repeats and a target site duplication, as a truth folder for detection (limits written into the output). `is-detection holdout-isescan` and `run --isescan-models` hold a family out of ISEScan itself. `plasbench analysis import-mefinder` writes MobileElementFinder's composite and unit transposons as `truth_mobile_elements.tsv` for `is-context`. The window shows the arguments each insertion sequence analysis needs under the `analysis` form. No score or rank changes.
- `plasbench analysis mobile-context` (phase 5, the descriptive part): candidate composite transposons with the resistance genes between their flanking IS, resistance genes beside each IS, IS copies by replicon and MOB type, and elements shared with the chromosome. It scores no tool; a caller that did not run gives blanks. Tested by `test/test_mobile_context.py`.
- The "About this cohort" card (window and `plasbench cohorts info`) shows the insertion sequence census decision when `cohorts/<name>.is_census.summary.json` exists, and says the census has not been run when it does not. No score or rank changes.
- `plasbench analysis is-census` runs the phase 1 census. No score or rank changes. Tested by `test/test_is_detection.py`.

### Added -- `plasbench coverage`: which taxa the cohorts can speak for

- Counts isolates, independent-truth isolates and independent studies per species, genus, family (lineage from `config/taxon_lineage.tsv`) or phylum, and marks the taxa below 5 isolates with independent truth. Offline. `scores.tsv`, ranks and registered endpoints are unchanged.

### Added -- insertion sequences on the reference plasmids (phase 2 of the insertion sequence plan)

- When an IS caller ran, stage 6 writes `benchmark.is_content.tsv` (per truth plasmid: copies, families, repeated elements, elements also on the chromosome, resistance genes within 1 kb, callers and versions) and `benchmark.is_diversity.tsv` (family richness, Shannon and Simpson, all plasmids and per species; per plasmid only with at least 5 copies), and the report shows an "Insertion sequences" section. Unmeasured values are blank, never zero. Descriptive: no score or rank changes. Tested by `test/test_is_content.py`.

### Added -- insertion sequence census (phase 1 of the insertion sequence plan)

- `python/is_census.py` counts insertion sequences on the reference plasmids of a cohort: copies, families, repeated elements, elements also on the chromosome, resistance genes within 1 kb, studies per group, caller agreement, run time and a fixed sample of loci to check by hand. The go criterion was fixed first, in `config/is_census_criterion.tsv`. `scripts/is_census_annotate.sh` prepares the references and runs the callers; no tool is run. Isolates of the registered study are refused unless that foreknowledge is acknowledged. No score or rank changes. Tested by `test/test_is_census.py`.

### Fixed -- insertion sequences counted once per element, and kept when the protein table is scored

- One element called by both ISEScan (family, for example IS6) and ISFinder BLAST (element, for example IS26), or hit by several
  related ISFinder entries, was written to `truth_features.tsv` once per call: only identical coordinates and labels were merged.
  Calls are now grouped into one row per locus (`python/is_loci.py`: same sequence, reciprocal overlap at least 80%; nested and
  tandem copies stay separate). The row keeps ISEScan's coordinates, the best ISFinder name as `label`, ISEScan's family in the new
  `family` column, and every caller in `source`. A new `n_calls` column says how many calls it merges.
- With protein annotation on, feature preservation scored only the protein table, so whole insertion sequences had no recovery
  row (their transposase genes were counted as `mobile_element`). They are now read from `truth_features.tsv` as their own kind
  (`feature_preservation.py --extra-features`); the `all` row and NGOC are unchanged.
- Values affected, only for runs with an IS caller on: the `insertion_sequences` and `arg_context` strata of
  `benchmark.stratified.tsv` and the recommendations built on them, the `repeat_rich` scenario tag, `insertion_sequence` rows of
  `benchmark.feature_preservation.tsv` and, without protein annotation, its `all` row and the composite's feature-recovery part.
  `scores.tsv` and the ranks do not change. Action: re-run stage 2 (the annotation cache revision changed, so old annotations are
  not reused) and stages 5 and 6. Test: `test/test_is_loci.py`.

### Fixed -- whole-repository audit (December 2026)

Each fix has a regression test unless said otherwise. Findings, evidence and what is still open: [audit/2026-12/](audit/2026-12/).

**Fixes that can change numbers in existing results.** Re-running stages 5 and 6 (and stage 4 where a run is named) applies them. Apart from the three scoring decisions listed first, no scoring definition or ranking rule was changed.

- **Scoring version 3.0** ([docs/SCORING_CHANGES.md](docs/SCORING_CHANGES.md)). Query coverage (0.20) is now judged over all of a record's alignments to one reference sequence. A circular plasmid that started elsewhere than its reference lost the smaller piece, and with it recall.
- A failed run now counts as 0 in recommendations, as it already did on the leaderboard, so a tool can no longer be recommended for its successful runs only.
- Recommendation validation and the recommender evaluation now compare the tools of one task only (new column `task` in `benchmark.recommendation_validation.tsv`).

- A re-scored isolate could keep binning, complete-reconstruction and per-plasmid values from an earlier run (`lw_bin_f1` 1.0 on a row whose F1 is 0); the per-tool files are now removed before scoring.
- Running one sample, or a subset, replaced the status tables, so failed runs of other isolates (scored 0) left the ranking. Rows are now merged.
- A resumed run (`reused` results) counted every isolate as not completed, in isolate accounting and in cleanup.
- Rank stability (with the leave-one-study and leave-one-species tables) used other populations and ignored failures, so it could name a different leader than the leaderboard; reassembly tools now get stability rows.
- Strict scoring: an empty prediction is 0 on a plasmid-bearing isolate (was blank), and only headline isolates' failures count.
- Simulated and stress isolates no longer enter fallback or provisional rankings, recommendations or recommender training when real isolates exist.
- AMR placement: a binner that binned nothing no longer gets gene credit. PR AUC is blank, not 0, on plasmid-free isolates.
- A binning tool's infrastructure failure is now applied to every task row of a multi-task tool, and long-read failures keep their exit code, so neither is scored against the tool.
- Stale results that could be reused: long-read results after new reads or settings, contig labels after a truth-scheme change, predictions after a converter script changed, the reference of an accession the sheet no longer names, and a damaged prediction file. These are now rebuilt.
- Report: an undefined F1 is no longer shown or averaged as 0.
- Smaller descriptive tables: cost per thread-hour, stress thresholds, contig best-plasmid, AMR-placement context, record of truth technology.

**Stage scripts, tools and command line**

- A memory or thread retry is offered only when the change reaches the command, and starts from a clean output folder; stage 4 no longer reports adjustments from an earlier run.
- Stage 7 records exit codes and infrastructure failures, reuses a result only for the same reads and settings, and passes the MOB-suite database. `reconstruct` uses the configured Docker or Apptainer runtime.
- A user tool that writes an empty FASTA folder is refused rather than recorded as finding no plasmid; its environment may not take a built-in name; it is verified in its own environment; its thread count is what the cost table records.
- Extraction of a user tool's archive is hardened.
- Relative paths typed on the command line are resolved from the current folder. `python -m plasbench` returns the command's exit status. `--batch-size 0` and `--batch 0` are refused (they ran the whole cohort).
- Missing studies, sheets, databases and panel manifests are reported; impossible HPC resources are refused; `runs forget` accepts a deleted folder; `troubleshoot --log/--text` explains; `--write-script` refuses options it would drop.
- New options already used in the documentation: `import-contributed-cohort --all-members`, `resolve-contributed-cohort --allow-shared-bioproject --workers`, `validate-cohort --workers`.
- A submission intake that was killed no longer blocks the archive: the next one takes over its lock and removes its staging folder.
- Stage 6 writes the run manifest faster: tool versions are asked for several at a time (same contents).
- Archived submissions can be validated and scored; Python 3.9 works again for `build_capabilities.py`.

**Report**

- The side-by-side summary no longer prints `{tool}`; column sorting and plasmid-map links work; "Which tool, for what" keeps analysis tracks apart and labels simulated data as such; one-tool tasks claim no runner-up; the artifact explorer lists the run's own logs and data; recovery by plasmid type says it leaves failed runs out. Opening the report from disk no longer logs a script error for every download button. Neither the report nor the window scrolls sideways at phone width.

**Documentation and tests**

- METHODS now states the excluded contig labels, repeat handling and when gene co-localisation is blank. Documented `plasbench` commands are parsed by a test.

### Fixed -- SPAdes stopping at its own memory limit was not given more memory

When SPAdes ran into its `-m` limit it logged `mmap(2) failed. Reason: Cannot allocate memory`, which was read as the computer running out: only the threads were halved,
even with several GB free, and the isolate failed. The limit is now raised to 1.5 x when that fits in the free memory.

### Fixed -- cost per accuracy compared unlike sets of isolates

The cost table kept results that the ranking excludes for possible database overlap, silently dropped reused results (which have no runtime) and then compared tools measured on different isolates.
It now follows the same exclusion, counts both kinds of gap, and compares only tools measured on the same isolates. The per-tool "candidates per recovered plasmid" also no longer counts chimeric records that only touch a plasmid.

### Fixed -- stress thresholds scanned `similarity` backwards and scored every tool on F1

- `similarity` is how far the plasmid copy has diverged, so a LOWER value is harder; it was scanned upwards, which reports the hardest condition as the first failure when more than one falls below the level.
- The documented `stress-thresholds` command read every tool on F1 and left failed runs out. It now takes each tool's ranking metric from the run's leaderboard and the failures from `tool_status.tsv`, and says which metric in a new `metric` column.

### Fixed -- wording of the "Which tool, for what" section

- A diagnosis cell under 5 plasmids reads underpowered, a cost cell with no ratio reads not assessed, and tools with possible database overlap are named above the strata and failure tables.

### Fixed -- insertion sequences lost when isolates were annotated side by side or a run was resumed

ISEScan writes a list file into the current folder under a name that was the same for every isolate, so one isolate could delete another's and ISEScan failed there.
It now runs in the isolate's own work folder. Also, a resumed run now annotates an isolate again when a caller that was off is switched on, instead of reusing the old annotation.

### Fixed -- simulated short reads were far below the requested depth

- InSilicoSeq 2.0.1 sizes its work chunks from `--n_reads` (default 1,000,000) even with a coverage file, and keeps only as many chunks as there are CPUs, so every read pair past about 500,000 was silently dropped: a 5 Mb genome asked for 60x got about 29x and its plasmids almost nothing. This affected `truth_source=simulated` rows and the stress simulator. `simulate_reads.py` now allows more reads than the depths need, uses one worker, and fails when the reads written fall short of the depths asked. **Simulated reads made before this fix should be regenerated.** Found on the first real end-to-end stress run.
- Stress isolates: how to run them (`--local-inputs`) is now in `docs/COHORTS.md`.

### Fixed -- found by running the new tables on the real cohort 1 outputs

- The report section "Which tool, for what" read `benchmark.stratified.tsv` (the organism-level decision table) for the plasmid strata; the strata are in `benchmark.recovery_by_replicon.tsv`. The constructed test had used the wrong name too, so a test now ties every input name to what stage 6 writes.
- `cost_accuracy.py`: a tool that costs under 5 thread-seconds per isolate (runtimes are whole seconds) gets no accuracy-per-thread-hour ratio and the status `cost_below_resolution`; cohort 1's trivial baseline had shown 14,620 per thread-hour.

### Added -- report section "Which tool, for what"

- `python/report_which_tool.py` reads the stratified, error-profile, cost and (when run) stress tables together: performance by plasmid characteristic, how plasmids fail, accuracy per thread-hour, and where a tool breaks in a simulated condition. Every cell carries an evidence word and shape (measured, underpowered, simulated only, not assessed); there is no composite score, no best tool and no recommendation, and nothing reads the section. `test_report_which_tool.py`.

### Added -- stress simulation of plasmid biology, and simulated isolates kept out of the headline

- `python/simulate_stress.py` (`plasbench analysis simulate-stress`) builds isolates from one real reference with one condition changed (plasmid copy number, number of plasmids, similarity between plasmids, inserted repeats, chromosomal contamination) and records what was measured in the result; `python/stress_thresholds.py` (`stress-thresholds`) finds where each tool's endpoint falls below a share of the unchanged isolate, with a genome-resampled interval. Both are exploratory and read by no scorer.
- Fixed: `headline_design.Design.eligible` did not exclude `truth_source=simulated` isolates from the primary headline (only the report badge marked them). They are now excluded (`test_simulated_wall.py`). No registered cohort has simulated rows, so no registered result changes.
- `simulate_reads.py` can simulate each record at its own depth (`per_record`).

### Changed -- `docs/registration/opbi_run.sh` skips what is already in place

New read-only `status`. `setup` no longer recreates an environment that exists: it skips one that matches its lock, builds only a missing one, and stops (changing nothing) on one that differs or on a `plasbench` imported from another folder (`OPBI_RECREATE`, `OPBI_REPOINT`). `databases` downloads only a missing database and stops on one that cannot be shown to be the registered file (`OPBI_ACCEPT_UNVERIFIED_DB`). No score, rank or run changes. Tested by `test/test_opbi_run_script.sh`.

### Added -- long reads and web tools: guide, `init-local --long-reads`, roadmap

- `plasbench init-local --long-reads FILE [--truth-independent-of-long-reads]` places the long reads as `long_reads.fastq.gz` and, when asked, writes the sheet column that lets long-read and hybrid tools score the isolate. Nothing else changes: no score or rank is affected, and without the flag behaviour is as before.
- New guide `docs/LONG_READS_AND_WEB_TOOLS.md` (staging long reads, the independence decision, importing a web tool's results, and the rule to run it on PlasBench's own `contigs.fasta`, never the reference). The import warning is also in the manifest template, the window's *Add your own tool* help and `docs/ADDING_TOOLS.md`; the "files not used" notices name the new flag.
- `docs/ROADMAP_NEXT_VERSION.md`: the handover plan for the next version (independent truth, a ranked long-read track, import provenance and held-out ranking, a cross-track study).

### Added -- more strata for recovery

- `stratify_recovery.py` adds `insertion_sequences`, `arg_context` (ARG within 1 kb of an insertion sequence), `chromosome_shared` and `assembly_n50`; each only where what it needs was measured. Existing strata and columns are unchanged.

### Added -- one plasmid error profile across binners and sequence-writing tools

- `python/plasmid_diagnosis.py` writes `benchmark.plasmid_diagnosis.tsv` from the candidate-multiplicity table: per tool, the share of truth plasmids that were whole, fragmented, duplicated, chimeric or missed, with counts. Descriptive; read by no scorer, ranking or recommender.

### Added -- accuracy per thread-hour and a record of the machine

- `python/cost_accuracy.py` writes `benchmark.cost_accuracy.tsv`: the ranking metric per thread-hour with a study-clustered interval, median peak memory, and which tools another tool matches on accuracy, compute and memory. Failed runs score 0 and keep their compute. Descriptive; read by no scorer, ranking or recommender.
- `python/record_host.py` (run by stage 4) writes `results/run_hosts.tsv` (CPU model, cores, memory, OS; the host name is only hashed).

### Added -- a capability matrix and sourced comparison, so the public pages say what PlasBench measures

- `docs/CAPABILITIES.md` (generated from `config/capabilities.tsv`, checked by `test/test_capabilities.py`): one row per capability with the question it answers, command, output file, report section, defining document and test; capabilities that are not built are listed as `not_yet`.
- `docs/GAP_ANALYSIS.md`: a comparison with PlasEval, PlasmidToolBenchmarking and the Plassembler benchmark, every statement quoted from the project's own page with the link, and what was not read. The study described as from the Broad Institute could not be located and is credited with nothing.
- README top, OPBI site page, bio.tools description and EDAM operations, `codemeta.json` and `CITATION.cff` now name error diagnosis, repeat-aware scoring, stratification, resource profiling and the ladders. A cold read of the repository page, bio.tools and the OPBI site found none of these before the change.

### Added -- hidden-reference validation of the reference-free evidence (P3)

- The provenance file carries `cohort_status` (`no_scores`, `too_few_clusters`, `no_evidence`, `evaluated`) so an empty table is never read as a pass; the 10-isolate real cohort gives `too_few_clusters`.
- `python/hidden_reference_validation.py` tests offline whether any reference-free metric tracks bin F1 across tools within an isolate, with cluster resampling and a pre-registered discovery / held-out split. A metric is `validated` only if both halves agree; the small cohorts so far give `too_few_clusters`. Stage 6 runs it only with `HIDDEN_REFERENCE_VALIDATION=on` (default off); nothing reads its output.

### Added -- reads-only isolates in the HTML report; sourced "tool uses this evidence" declarations

- New report section "Isolates without a reference" (quality view): per-isolate coverage state with reasons, agreement between tools, and the other reference-free evidence. It is labelled as not a score.
- `config/tool_evidence_use.tsv` records, per tool and evidence kind, whether the tool's own method uses that evidence. `yes` and `no` need a quotation, link and date from the tool's documentation or paper; everything else is `unknown`, which is never read as independent.
- Fixed: the earlier built-in tool-name lists did not match the registered tool names, so no tool was ever flagged as using the same evidence. The unsupported claim that MOB-recon's bins are circular for markers is now `unknown` until its method is read.

### Fixed -- isolates without a reference (reads-only)

A row with a blank or `NA` `assembly_accession` (and no self-built truth) is reconstructed but never scored. Its runs no longer reach any scored analysis:

- Stage 6 stopped on a mixed sheet with `completed_without_score` as soon as a tool completed on a reads-only isolate.
- With that check overridden, or with only failed runs, they changed failure rates, runtime and memory figures, cost per recovered plasmid and the recommendation coverage (which counted every sheet row).
- A batch containing them was reported as partial.
- A sheet of only reads-only isolates ended at stage 6 as a failure; it now ends successfully and says why.

`benchmark.performance.tsv` reports their runs in two new columns (`n_reference_free_runs`, `reference_free_median_runtime_seconds`), and `isolate_accounting.tsv` gains `reference_status` (`available`, `not_provided`, `missing`).

### Added

- Reference-free evidence for reads-only isolates (`python/reference_free_evidence.py`, stage 6): `benchmark.reference_free_evidence.tsv` and its provenance file. Per isolate and tool it records how far the tools' bins disagree, how consistent read depth is within each bin, whether each bin is closed in the assembly graph, replicon, relaxase, AMR and rRNA loci on the predicted sequences, validated structural evidence and the isolate's own descriptors, each with its source and whether the tool itself uses that evidence. It is descriptive: not a score, blank where not measured, read by no scorer, ranking or recommender, and not yet validated against hidden references. `REFERENCE_FREE_EVIDENCE_SCOPE` (`reads_only`, `all`, `off`) controls it; it is also written for a sheet of only reads-only isolates.
- Evidence coverage for isolates without a reference: `within`, `partial` or `outside` the isolates the benchmark scored, with a reason for each of platform, organism, Gram group, assembly size, contig count, N50, GC and read depth (`python/evidence_coverage.py`). Stage 8 adds it to `selection_report.json`; stage 6 writes `benchmark.evidence_coverage.tsv` for reads-only rows. It says nothing about whether a reconstruction is correct.
- Replicon types of the 5,527 reference plasmids of the Evaluation Study sheet (MOB-typer 3.1.9; descriptive, no tool scored): [docs/evaluation_study_replicon_types](docs/evaluation_study_replicon_types/README.md), linked from the cohort page, the registration plan and the list of what was seen before registration. A test checks the tables against the sheet.

### Changed

- The WorkflowHub upload is its own workflow (`workflowhub-upload.yml`), called by the Release workflow and runnable by hand for any tag. It now prints WorkflowHub's answer instead of discarding it, so a refusal (the 0.6.3 upload returned HTTP 500) names its reason.

## [0.6.3] - 2026-12-06

### Added -- AMR truth curation (feature freeze exception of 5 December 2026)

- `plasbench amr-truth draft|compare|promote|check`: AMRFinderPlus, abricate NCBI and an optional local PGAP GFF compared locus by locus into a review table;
  tiers `draft`, `curated` and `curated_double` (two different named curators). Agreement between automated sources is not curation.
- An AMR truth store, `cohorts/amr_truth/` (empty). Stages 2 and 5 use an entry as `truth_amr.tsv` when accession and reference SHA-256 match and the tier is
  curated; your own file is never overwritten. `AMR_TRUTH_PICKUP=0` switches it off. The manifest and report state tier and curators.
- Fixed: AMR gene names with an apostrophe (`aac(6')-Ib`) were rejected by the AMR truth validator and left out of drafts. AMR tables only; no score or rank.
- `annotation_provenance.json` lists each source's AMR calls (`amr_calls`). No score or rank changes; with the empty store no result changes.
- Fixed: `derive-amr-truth` (and `DERIVE_AMR_TRUTH_DRAFT`) silently left out a gene when abricate made the identical call as AMRFinderPlus. It now reads the
  per-source calls; for an annotation made earlier it warns that genes may be missing. Drafts only; no score or rank.

### Fixed -- four tools failed on a real isolate (found by running every installed tool on one isolate)

- **gplas2 (MOB-seeded)** stopped with "MOB plasmid FASTA identifiers do not match graph nodes": gplas2 labels graph segments (SPAdes: `15`, `17`), MOB-recon had been run on
  contigs (`NODE_1_length_...`). It is now seeded by MOB-recon applied to the graph segments ([decision](docs/decisions/2026-12-06-gplas2-seed.md)). MOB-recon's own result is
  unchanged. With the default assembler the old behaviour failed on every isolate with a plasmid, and a failure scores zero.
- **gplas2 (MOB-seeded and external)** also failed at the last step: gplas 1.1 requires `-c predict`, and its classifier file must use the node names that `gplas -c extract` writes (`S15_DP:f:...`). PlasBench now extracts first and writes the seed in those names; the external-classifier check accepts them too. gplas 1.1 also cannot read the depth tag SPAdes 4 writes before the k-mer count (coverage NA, every node unbinned), so it is given a copy of the graph without DP tags.
- **PlasmidEC** failed because plasmidEC.sh 1.3 declares `-t` without a value, so a thread count made Centrifuge stop. PlasBench no longer passes it (PlasmidEC uses its own 8).
- **geNomad** ran out of memory in its MMseqs2 search on an 8 GB computer. `--splits` is now chosen from the memory available (`GENOMAD_SPLITS`, default `auto`); same hits.
- **RFPlasmid** needs CheckM's reference data. `install-tools rfplasmid --yes` now downloads it (288 MB, checksum verified); without it RFPlasmid is not started and the
  isolate is an infrastructure failure, not a zero.
- `install-tools NAME` for a tool you added now says when its database was not downloaded (without `--yes` nothing is) and how to get it; `docs/ADDING_TOOLS.md` says a relative database `path` is taken from the folder you run PlasBench in. `{db}` is now always passed to your command as an absolute path (a relative `path` passed the pre-flight check, then broke because the command runs in another folder). Before, the install said "Installed" and the first run failed with "database not found".
- **RFPlasmid** also failed on every isolate once CheckM was present: RFPlasmid 0.0.18 calls pandas' `str.split(sep, 1)`, which pandas 2 rejects. It now has its own conda environment with pandas below 2 (wrapper in the main environment, like MOB-suite); `install-tools rfplasmid --yes` creates it and fetches its model and CheckM's data. Checked on a real isolate: completed.
- The folder chooser (Browse) crashed on Python 3.11 when one of its quick places, such as a Windows profile seen from WSL, could not be read (`PermissionError`). An unreadable folder is now simply not listed.
- The registration bundle now includes the gplas2 decision record (`docs/decisions/2026-12-06-gplas2-seed.md`).
- `gplas2_external` without `GPLAS2_EXTERNAL_PREDICTIONS_DIR` now says so, instead of naming the file `/<sample>.tsv`.

### Fixed -- plASgraph2 predictions were silently empty

- plASgraph2 labels assembly-graph segments, but PlasBench looked the identifiers up in the contigs FASTA, found none and recorded a completed run with no
  plasmid sequence (recall 0). Sequences are now taken from the graph, and an identifier that cannot be found fails the run. **Any earlier plASgraph2 score
  from PlasBench is wrong: rerun it.**

### Fixed -- PlaScope could not run

- PlasBench passed `-a <assembler>` to `plaScope.sh`; PlaScope 1.3.1 has no such option, printed its usage and exited, so every PlaScope run was recorded as
  failed. The option is no longer passed. Results from other tools are unaffected.

### Fixed -- installing or running a tool from an activated environment

- `_CONDA_PYTHON_SYSCONFIGDATA_NAME`, exported by an activated environment, is no longer passed on to another environment's Python: `install-tools gplas2`
  failed in `pip install` because of it.

### Added -- finished tool results are reused when nothing that decides them changed

- A new PlasBench version number alone no longer reruns a tool: the result is reused when the tool, the command PlasBench runs, settings, database and inputs
  are unchanged (`REUSE_ACROSS_VERSIONS=0` restores the old rule). Results from earlier releases do not record the command and are rerun as before.
- `REUSE_FROM=<results folder>` brings matching results from another run. It is off by default; do not use it for a registered run.

### Added -- installing a tool sets up its database

- `install-tools PROFILE --yes` fetches the profile's managed database, with a free-space check; `PLASBENCH_SKIP_TOOL_DB=1` skips it. A tool you added may
  declare `[database] url` and `sha256` (verified before use). A user tool whose `{db}` is missing is an infrastructure failure, never started or scored.

### Fixed -- tool setup problems and lost AMR gene names

- AMRFinderPlus 3.x gene names were all read as `amr` (the 4.x column name was asked for first). Cached annotations are remade. AMR tables made with
  AMRFinderPlus 3.x by earlier releases name no gene; rankings and scores are unaffected.
- RFPlasmid or PlasmidHunter without their own database are an infrastructure failure (never scored); before, RFPlasmid was ranked with 0 and PlasmidHunter
  downloaded its database in the middle of a run, unverified. `install-tools` now fetches both with `--yes` (checksum for PlasmidHunter).
- Source-built installs no longer stop at "Confirm changes?" (mamba), and installer commands get no terminal to wait on.
- A PlaScope database installed as Centrifuge index files is no longer reported missing.

### Fixed -- no isolate leaves a run without being named

- Stage 1 records every isolate of the sheet: one its loop never handled is listed as not attempted, and the summary no longer reads as complete.
- After stages 1, 3, 4 and 5 the run checks that every isolate has an outcome and, once, runs the stage again for those without one (`STAGE_REPAIR=0` only
  reports them). Real failures are not retried by this check. No scientific setting changes.
- At the end every isolate is followed through the stages that ran; `isolate_accounting.tsv` names the stage that lost each one, and such a run ends
  "completed with warnings" (so it also fails under `PLASBENCH_FAIL_ON_WARNINGS=1`).
- A run stopped by a signal keeps the reason, and the next run reports it instead of saying it stopped without one.
### Fixed

- Hypothesis H2 is reported as not assessable, not as "not supported", when every reference already qualifies for the headline and there is therefore no
  filter to remove. No score or rank changes; no earlier committed result is affected.

## [0.6.2] - 2026-12-04
No release candidate: scoring (SCORING_VERSION 2.0) is unchanged and nothing has been registered yet. **The rule for naming a leader is stricter** (below):
no score, rank or interval changes, but a run whose leader is not separated on the strict score no longer names one.

### Changed

- Naming a leader now also requires the paired test on the strict score to separate it from the runner-up (decision of 4 December 2026).
- The strict paired test compares the two best real tools; a baseline can no longer take the place of one of them.
- The documentation names the submissions repository, `ubeffiong/plasbench-submissions`.

### Added

- Every completed run is offered for submission, optionally: `plasbench submission offer`, a *Submit...* button on each run in the window, a data protection
  notice, and the route that fits (a pull request when signed in to GitHub, otherwise Zenodo). Submissions now carry per-isolate run figures
  (`run_metrics.tsv`: wall time, memory, output size).
- Open Plasmid Benchmarking Initiative (proposed): programme documents and website. The leaderboard is built but not published: it appears only when every
  gate is met and only for submitters who consent from their own GitHub account (`docs/leaderboard/README.md`). Moderated expert reviews.
- Preparation of the first registered comparison: `docs/REGISTRATION_PLAN.md`, `docs/COHORT_RUN.md` with `docs/registration/opbi_run.sh`, four locked panels
  (`opbi-independent-classification`, `-binning`, `-reassembly`, `opbi-negative-controls`) and `docs/OUTSIDE_REBUILD.md`. Nothing is registered or run.
- Explicit linux-64 locks: `env/environment.lock.yml` now includes barrnap (every package already locked is unchanged), `env/mobsuite.lock.yml`,
  `env/environment.genomad.lock.yml` (core tool versions kept, libraries differ from the main lock), `env/gplas2.lock.yml` with `env/gplas2.pip.txt`, and
  the geNomad database 1.9 identified file by file in `env/genomad_db.files.sha256`.

### Fixed

- The real-tool check of plasmidSPAdes reads its isolate from NCBI SRA when ENA cannot be reached.
- Bioconda recipe: builds with conda-build and installs on any supported Python.

### Release tooling

- bio.tools and the Galaxy Tool Shed are updated automatically after a release (`.github/workflows/publish-platforms.yml`), and
  `python/sync_publishing_versions.py` now bumps the Galaxy version token.

## [0.6.1] - 2026-12-03
No release candidate: isolate scoring (SCORING_VERSION 2.0) and the registered settings are unchanged since 0.6.0. **Metagenomic numbers do change** (see
below and docs/SCORING_CHANGES.md): re-score earlier community results. The metagenomic track is experimental.

### Fixed -- console colours after a successful run
- A zero count (`0 failed`, `0 error(s)`, `0 warning(s)`) no longer paints a line red; such lines are green. The report's results table and its note are left plain.

### Changed -- parallelism sized to memory
- Stage 4 (the plasmid tools) now runs several isolates side by side when the memory the enabled tools need fits the free memory (`config/tool_memory.tsv`), with at least 4 threads each; plasmidSPAdes gets its share. `AUTO_PARALLEL_STAGE4=0` restores one isolate at a time. Results are unchanged; most tool figures are assumed (8 GB), not measured.
- With `--parallel-samples` (or `MAX_PARALLEL_SAMPLES`) and no memory budget of your own, the free memory is divided between the isolates; before, each was given the whole budget.
- `plasbench hpc script` takes the node size from the scheduler when `--cpus` and `--mem-gb` are not given (8 CPUs and 24 GB only when it cannot be asked).
- New guide: `docs/RESOURCES_AND_PARALLEL.md`.

### Fixed -- metagenomic track (numbers change; isolate results do not)
- The dashboard's script did not parse since v0.2.8: charts, tables, filters and CSV export were dead.
- A plasmid truth row with an empty `truth_bin_id` could score F1 1.0; it is now refused.
- A tool that found no plasmid (header-only table) aborted the whole run; it now scores.
- Predictions whose contig names match nothing scored 0 silently; the result is now marked failed with examples. Misnamed files are reported.
- Classification scoring was quadratic in the number of contigs.
- The bundled community sheets could not be scored; a `mock` without truth is now kept and unranked.
- BMock12 is labelled `mock`, not `verified`, and an interrupted decompression is rebuilt. Mobilome re-imports no longer duplicate rows; "device" no longer matches "ice".
- `run --mode meta` refuses isolate options instead of ignoring them; `--cohort` accepts sheet names; `--out-dir` is accepted; results show in Runs & reports.
- **Affected earlier results** (any `metagenomics.*` output made before this change): classification precision, recall and F1 now leave out contigs of unknown or
  unlabelled class and are blank, not 0, when undefined; reconstruction precision is blank when nothing was predicted; plasmid rows with empty names are refused.
  Bin precision, recall and F1 for fully labelled truth are unchanged. Re-score earlier community results.

### Added -- metagenomic track (feature-freeze exception of 2026-12-03; experimental)
- bp-weighted metrics, near-complete and medium-quality plasmid tiers, AMBER-style purity, completeness and ARI, plasmid MCC and average precision, false-positive rates.
- Missing and failed results per tool and community; intervals, paired tests, strata; no averaging across regimes or truth status. Registry
  `config/metagenomic_standards.tsv` and `docs/METAGENOMIC_STANDARDS.md`. Run manifest hashes all inputs and records code version, thresholds and hardware.
- `meta init-sheet`, `simulate`, `build-truth`, `compare`, `import-bioboxes`, `export-bioboxes`, `normalize-plasmids`, `bin-classifier`; geNomad normalizer.
- `run --mode meta --meta-tools ...`: assembly, truth, tools, scoring and report with resume and per-tool status. Several adapters have not been run on real data.
- PlasEval split/merge costs and dissimilarity, NMI, circularity claims checked against truth, depth and database-novelty strata, host evidence (never scored),
  `long_read_validated` truth tier, multisample coverage, long-read simulation, a checksum-pinned reference community, CAMISIM and reference-genome truth
  importers, `meta hpc-script`, a CWL scoring step, Docker with a locally built image (not run against an engine), adapter status registry.
- Validation and experiments: known-case and brute-force metric tests, truth evidence tiers, effect sizes, failure categories, tool profiles, scenario and stress
  designs, consensus, replay, cross-dataset comparison, scoring scaling, per-tool peak memory and versions, a disk check before assembly
  (`docs/METAGENOMIC_VALIDATION.md`).
- Checked: AMBER 2.0.8 agrees on purity, completeness and ARI; geNomad, its contig baseline, metaplasmidSPAdes, SCAPP, MetaBAT2, MEGAHIT and Flye
  ran on one simulated community each; PlasMAAG has not.
- Fixed: a failed step inside a tool (bash ignores errors there) was recorded as success with no plasmids; found by the first real MetaBAT2 run.
- Window: communities, tools, stages and sheet checking in the wizard; metagenomic runs in Runs & reports. Guides, symptom table and AI help updated.

### Added -- an About card for every cohort, and a command catalogue that covers every option
- `plasbench cohorts info NAME` now starts with an About card, and the window shows the same card under the cohort picker of New benchmark and at the top of the Cohorts page: why the cohort exists, where it came from, how and by whom its isolates were chosen, the evidence grade, whether the truth is independent of the reads, what it is and is not for, its limits, the selection rules and funnel, the publication it comes from and the panels that use it. The words are in `plasbench/cohort_notes.py`; every number is counted from the sheet and its lock. `test/test_cohort_about.py` fails when a sheet has no description.
- Generated guides: `docs/RUN_GUIDE.md` (every option of `plasbench run`, the stages, arrangements and checks), `docs/OPERATING_RUNS.md` (setup, checks and the life of a run for beginner to expert users, and the failure playbook) and `docs/TOOL_COMMANDS.md` (every tool: install, switch on, settings, what to do when it fails). `docs/COMMANDS.md` now gives every option a parse-checked usage line and lists every analysis and benchmark script with its own options.
- `plasbench update-tools`: see the installed version of every tool, and update tools with or without a new PlasBench release. By default it follows this release's specification; `--latest` takes newer upstream versions of the unpinned conda packages (results can differ). Nothing changes without `--yes`, and the previous package list is saved first. Pinned and source-built tools are only moved by a release.
- `plasbench hpc prestage` takes `--batch-size N` (download every batch, then a compute command that runs all batches and consolidates) and `--enable TOOL...` (install those tools and switch them on in the compute command).
- The AI help index now includes the operating guide, a short card for each benchmark cohort and the add-on tools (retrieval hit@3 on the held-out questions: 90%).

### Added -- AI help chat history
- Starting a new chat no longer loses the old one: the history button lists earlier chats, and any of them can be opened and continued, or deleted. Chats are kept until the window is closed; with "Remember chats" ticked they are kept in this browser (30 at most).

### Fixed
- AI help sign-in: a first sign-up that finished in the pop-up could still show "not signed in" until a second round, because the page stopped asking the server as soon as the pop-up looked closed (a sign-in site that isolates its page reports that early). The page now keeps asking until the server answers, and looks again when you return to the window.
- Add-on tools (gplasCC, HyAsP) are now visible: `plasbench tools list` names the ones not yet added, `docs/TOOL_COMMANDS.md` lists them, and the AI help knows them.
- The window no longer shows "Reconnected to PlasBench" every few seconds while a run is going: a 403 that is a route's own refusal (such as the Run status panel polling a folder it will not read) is no longer treated as an expired session.
- A run started from the window with `--cohort` or `--samples` and no `--study` now reports the study folder the command really uses (`<workspace>/<cohort>/results`) as its results folder; it used to name the legacy `results` folder, so the Run status panel polled a folder that holds no results.
- `proposed-independent-v1.sources` (an isolation-source table) is a supporting table, not a cohort: it is no longer offered in the window's cohort picker, `plasbench cohorts list` says `supporting`, and `plasbench run --cohort` refuses it with the reason instead of failing in stage 0.

## [0.6.0] - 2026-12-02

Release candidate first (`v0.6.0-rc1`), as docs/RELEASING.md asks for a release that changes a registered setting. Defaults that now differ from 0.5.8: a two-day wall-time budget per tool per isolate, the database-overlap exclusion on, the report's letter grade and weighted scorecard opt-in (`REPORT_COMPOSITES=1`), the composite table opt-in (`RUN_COMPOSITE_VIEW=1`), ISEScan opt-in. Scoring rules are `SCORING_VERSION` 2.0 (docs/SCORING_CHANGES.md).

### Changed -- one definition for species, size bands, the cluster rule, TSV reading and numbers (audit of unwired, siloed and duplicate code)
- `plasbench_common.py` now holds the one `species_name`, `size_band` (registered bands, plus the 20 kb split of the decision figures), `read_tsv_rows` / `tsv_reader` (comment and byte-order-mark handling), `sha256`, `number`, `finite_number`, `non_nan_number`, `fmt_cell`, `append_tsv_rows`, `linear_quantile` and `wilson_interval`; about 70 modules call them instead of their own copies. `resampling.MIN_SPECIES_CLUSTERS` (20, equal to `config/prereg.tsv`) is the default everywhere the 20-cluster rule was a literal. Scores and registered endpoints are unchanged.
- Behaviour that moved: the figure facets put a plasmid of exactly 50,000 bp in `>50kb` like the registered recovery table (it was `10-50kb`); every reader now also skips indented `#` lines and a leading byte-order mark. Cohort builders keep their bracket handling.
- Audit register gaps closed: MA-016 (a recall of 0 now raises "High F1, missed plasmids"), MA-025 (the reference evidence audit and `run_inputs` read `HEADLINE_INDEPENDENCE` / `HEADLINE_REFERENCE_INDEPENDENCE` through `headline_design.independence_setting`, like the leaderboard), MA-048 (the command line, the window and `config.sh` share one data-folder order, `roots.data_dir_value`), MA-049 (a commit in a runs repository no longer adds the program safety block).
- Registered five outputs stage 6 writes that no registry listed (`benchmark.candidate_features.tsv`, `.candidate_labels.tsv`, `.candidate_dataset.card.json`, and the two stand-alone HTML pages), and three tests that were never run (`test_demo_golden.py`, `test_report_fig_profile.py`, `test_manifest_contract.py`).
- New guard tests: `test_shared_definitions.py` (shared definitions agree; copied readers and helpers can only go down), `test_registration_complete.py` (every test registered and weighted, every named `benchmark.*` output classified, every module reached), `test_lint_ratchet.py` (unused imports and variables cannot grow), `test_audit_gap_fixes.py`.

### Changed -- ISEScan is opt-in; stage 6 skips scripts with absent inputs
- `ANNOTATE_WITH_ISESCAN` now defaults to `0` (it was 99% of reference annotation time and no score depends on it); `RUN_PROFILE=thorough` or `ANNOTATE_WITH_ISESCAN=1` turns it on. The other annotation callers are unchanged.
- `config/stage6_inputs.tsv`: a stage-6 script whose required input is absent is skipped and recorded `skipped` in `benchmark.stage6_timing.tsv`.
- The offline demo records stage timing, disk use and a run manifest; `config/manifest_contract.tsv` (append-only) is checked by `validate_outputs.py`; the report gains a performance-profile drawing; `test/golden/demo_leaderboard_core.tsv` pins the demo leaderboard.

### Added -- batches cannot repeat an isolate
- `plasbench run --batch-size` / `batches plan` refuse a sheet that lists a `sample_id` twice or leaves one empty, and `batches status` (and its `--json`) checks the batch sheets on disk: every isolate in exactly one batch, no sheet missing or edited.

### Added -- gplasCC (optional)
- `tools.d/available/gplascc`: manifest, model chooser (`species.py`) and adapter for gplasCC (plasmidCC classification plus gplas binning, pip package `gplas` 1.0.1, in its own environment). Off by default and not on the search path: `plasbench tools add tools.d/available/gplascc`. It is labelled a pipeline, runs beside `gplas2_mob` and `gplas2_external` (unchanged), and uses the General model, recorded in the log, for organisms without their own. Tested with stand-ins only; never run by PlasBench.

### Changed -- user tools need consent when new or changed (external review gap)
- Stage 4 stops before running a user tool whose manifest checksum or command is new or differs from the last one accepted for it (kept in
  `results/user_tools_accepted.json`: tool name, manifest sha256, command). `USER_TOOLS_ACCEPT_CHANGED=1` (`plasbench run --accept-tool-changes`) accepts and records
  it, so each version is asked about once. Non-interactive runs fail with the reason instead of running unreviewed code.

### Changed -- release gate and workflows (external review gaps)
- The gate requires `database.source_archive_evidence.verified`, a `plasbench_revision` equal to or an ancestor of the released commit (within 150 commits), and measured
  values at or above their floors. `plasmidspades` is marked smoke only (its 0.05 floor is not an accuracy standard); the gate output and docs say so.
- Tags with `-alpha`, `-beta` or `-rc` publish pre-releases and never `:latest`; the release body carries the gate result and every waiver in force; each release ships a
  CycloneDX-style SBOM from `python/make_sbom.py`; `zenodo-upload.yml` re-runs the gate. Build provenance attestation remains open (docs/RELEASES.md).

### Fixed -- run archive (external review gaps)
- `archive_run.py create` records the alignment filters the scores were made with in the archive manifest (from the run manifest, else the candidate set that
  reproduces the scores) plus the environment lock hash, tool and database identities as recorded, and the container digest. `rebuild` uses them: the shipped
  offline demo now rebuilds as reproduced=all (it was reproduced=19, different=10 with filters it never used).
- `rebuild` compares every column the scorers produce (numerically, not 13 columns as text), lists the columns written by other scorers that it cannot recompute,
  and re-runs the aggregation to compare `benchmark.leaderboard.tsv`, `benchmark.paired_comparisons.tsv` and `benchmark.species.tsv`.
- `verify` fails on files not listed in the manifest, removed manifest entries, and a manifest whose SHA-256 differs from `--manifest-sha256` or from the
  `<archive>.manifest.sha256` written by `create`; it reports `anchored` (digest given and matching) or `self-consistent only`. A rebuild fails when the score rows
  no longer match the runs the archive was made from.

### Fixed -- output validation and database pins (external review gaps)
- `validate_outputs.py` now checks recall = TP/(TP+FN), precision = TP/(TP+FP), F1 as the harmonic mean, non-negative integer counts, every column named
  `*recall*`, `*precision*`, `*f1*`, `*share*` or `*fraction*` in [0, 1] and MCC in [-1, 1]; a blank required count is an error.
- `PLASBENCH_FAIL_ON_INVALID_OUTPUT` now defaults to `1`: stage 6 stops on an impossible value. `0` continues, and the report then opens with a banner listing the
  invalid files (`report_surfaces.invalid_output_banner`; `build_html_report.py` is unchanged, the banner is added by `report_surfaces.inject`).
- `download_pin` matches a pin by Zenodo record id and file name (`?download=1`, `/record/` and `/records/`, `/api/records/ID/files/NAME/content` all match).
- `env/download_plascope_db.sh` downloads the pinned URL itself and verifies the checksum (it only printed instructions before); a user URL is checked by record id and file name.
- `env/download_mobsuite_db.sh` uses the pinned record when the installed mob_suite names another mirror (for example the 2020 record 3786915), and the `mob_init` fallback
  fails under `PLASBENCH_REQUIRE_CHECKSUMS=1` and otherwise warns that the archive is unverified.
- The Dockerfile's `GPLAS2_SHA256` defaults to the registry's gplas2 pin; the README's manual Platon download shows the `sha256sum -c` command.
- config/download_checksums.tsv and docs/RELEASES.md list the databases that stay unpinned and why (PLSDB, geNomad, PLASMe, Plassembler, Bakta, Plasmer, AMRFinderPlus); no hash was invented.

### Changed -- repository rule
- No AI assistant is listed as an author or co-author of a commit: the `commit-msg` hook removes such lines, CI checks pull requests, and CONTRIBUTING.md, AGENTS.md and CLAUDE.md state the rule.

### Framework review of 1 December 2026: what changed

- `decision_summary.py` (stage 6, `plasbench analysis decision-summary`) writes `benchmark.decision.md/.tsv` and `benchmark.performance_profile.tsv`: per task, the endpoint with interval, failures and their causes, spread over isolates (median, quartiles, lowest decile), the strict value, whether a leader is established or which tools tie, tools not beaten on endpoint, failures and runtime, recovery by plasmid size, the configuration that produced each result, developer-relationship declarations and the hardware.
- The alignment-filter sweeps now re-match the bins, so the length-weighted binning headline has its own `headline:<setting>` rows in `benchmark.rank_robustness.tsv`.
- Truth provenance gains `base_qv`, `reference_read_depth_x` and `reference_validated_by` (sheet columns `truth_base_qv`, `truth_long_read_depth_x`, `truth_validated_by`); they are recorded and never change a tier.
- Column contracts for five result tables (`config/table_contracts.tsv`, `python/table_contracts.py`): append only for new code, name-based and tolerant for older runs; checked by `validate_outputs.py`.
- Releases carry a CycloneDX bill of materials (`python/make_sbom.py`) and a signed build-provenance attestation; `docs/RELEASING.md` gains release candidates and how to withdraw a release.
- `python/registration_bundle.py` collects the registration documents into one reproducible zip and lists what still blocks registration (it submits nothing and decides nothing).
- Stage 6 records how long each Python script took (`benchmark.stage6_timing.tsv`); the manifest records the CPUs and memory the run could use.
- The weighted five-dimension composite is now opt-in (`RUN_COMPOSITE_VIEW=1`).
- CI: the Platon download test no longer fails against the pinned checksum (it now also proves the pin refuses another archive); the real-container tests run on one Python version, and retry once when the Docker engine times out; the lint gate also fails on repeated dictionary keys and redefinitions, and a type check covers the scoring and ranking modules.
- Fixed: a duplicated `profile` entry in `plasbench/ui_help.py`, a redefined import in `plasbench/cli.py` and `python/bin_agreement.py`.
- New tests: scorer properties on 250 random isolates (renaming, order, splitting, strand, monotonicity), a 500-isolate scale guard, silent-handler ratchet, release supply chain, table contracts, registration bundle, stage timing, headline sweep, decision summary.
- `CODE_OF_CONDUCT.md` and `codemeta.json` added.
### Claims and CI fixes
- README: each task is ranked on its own endpoint (classification: base F1; binning: length-weighted binning F1; reassembly: isolate-level CPRR); the "F1 ranks the tools" wording is gone. The title and package description no longer say "Reproducible, Evidence-Calibrated"; the protocol is described as self-frozen, not externally registered; tool counts say integrated, not evaluated. `test/test_review_documentation.py` guards these claims.
- `test/test_platon_db_download.sh` supplies its own checksum registry (`PLASBENCH_DOWNLOAD_CHECKSUMS`) and also proves a wrong-checksum archive is refused; `test/test_docker_runtime_e2e.py` has a configurable engine time budget (`PLASBENCH_E2E_ENGINE_BUDGET`, 90 s in CI) and retries a failed build once.
### Strict confirmation, run identity and RFPlasmid (gap fixes)

- A leader is named best only when strict scoring confirms it, everywhere: the report sentence and green tone, the stage-6 warning in the report, the recommendation note, `benchmark.recommendations.tsv` (new `strict_confirmation`), the per-species table (new `group_leader_confirmed_strict`) and the composite (`leader_strict_confirmation`: not assessed).
- `leader_confirmed_strict` has new values: `weak_strict` (only the weak strict form exists; the resolved strict metric is required, no silent fallback) and `unconfirmed (tie)`. New leaderboard columns `strict_significant_vs_runner_up` (the paired test on the strict endpoint) and `strict_note` (reassembly/CPRR: not assessable, with the reason). No registered score, rank or interval changes.
- VALUE-CHANGING: a leader that was `yes` on the weaker strict form is now `weak_strict`; a tie that was resolved alphabetically is now `unconfirmed (tie)`; `evidence_status.py` `leader_separated` therefore turns from yes to no for such groups.
- VALUE-CHANGING: `run_id` is derived from the score-table checksum, sample sheet and truth checksums, tool versions, database registry, pre-registration and a documented allow-list of scoring settings (`SCORING_SETTINGS`); not from `benchmark*` files on disk, THREADS, MEMORY_GB, paths or times. Earlier ids differ.
- `consolidate_results.py` refuses sources with different scoring major versions unless `--allow-mixed-scoring-versions` (then labelled PARTIAL, `scoring_version: mixed`), and computes the merged run's own `run_id` instead of copying a source's.
- VALUE-CHANGING: `RFPLASMID_UNSUPPORTED=skip|generic` (default `skip`): organisms without an RFPlasmid model are skipped with a recorded reason instead of running the Generic model; `generic` restores the old behaviour and records the model in the status reason and the leaderboard note.
- Tests: `test/test_strict_gaps.py` (the repeat-diagnostics MAPQ fix fails when the filter is restored).

### Owner decisions of 2 December 2026

- Copy-number-aware recall: `python/copy_number_recall.py` writes `benchmark.copy_number_recall.tsv` in stage 6.
- The default wall-time budget is 172800 s per tool per isolate (set `TOOL_TIMEOUT_SECONDS=` empty for no limit).
- The database-overlap exclusion is on by default; an empty screen no longer stops a run.
- `docs/HYPOTHESES_REGISTRATION_DRAFT.md` holds the text of H1 to H7 for the owner to confirm.

### Design and metrics follow-up

- The leaderboard has a `configuration_id` column (core table), printed beside the tool in the markdown leaderboard and the report's table (`python/tool_configuration.py`).
- Isolate-clustered intervals on the size and species grid; four size classes (under 10, 10 to 20, 20 to 50, over 50 kb).
- Truth provenance records circularity per plasmid (`circularity_by_replicon`, `circularity_recorded`).
- `config/metric_audit.tsv` records what the repository already checks for each metric; `docs/METRIC_REVIEW_BRIEF.md` is a reviewer's starting page. No metric is marked reviewed.
- Identity, mismatch and indel rates are shown only for tools that write sequence.
- The report's letter grade and weighted scorecard are opt-in (`REPORT_COMPOSITES=1`); the summary shows the components side by side.
- `scores.tsv` is also written as a core table and detail tables (`benchmark.scores.*`).
- The decision summary gives the disk each tool keeps per isolate; the evidence status applies the 20-cluster rule to reference groups.
- A table whose columns differ from its contract is a warning in a finished run (a hand-built or older table), and an error only in the test of what the code writes.

### Reporting, complementarity, panel cards and disk records

- New report section `fig-decision` ("Choosing a tool"): paired differences with intervals, endpoint against runtime with failure rate, recovery by plasmid size and species, plasmid outcomes per tool, and the evidence profile of the references; each repeated as numbers.
- `tool_complementarity.py` (stage 6): which tools recover which plasmids, which only one tool does, pair overlaps and the upper bounds of combining tools.
- `config/task_endpoints.tsv` is the one list of task endpoints; `headline_design.py` reads it and a test checks it against the metric registry.
- `docs/panel_cards/`: a generated dataset card per released panel (`python/panel_cards.py`).
- `results/disk_usage.tsv`: disk held at the start and end of each stage (`RECORD_DISK_USAGE=0` skips it).
- `benchmark.leaderboard.core.tsv` and `benchmark.leaderboard.detail.<group>.tsv` beside the unchanged full leaderboard (`config/leaderboard_groups.tsv`).
- The leaderboard table fold keeps nine supplementary metrics behind one switch.
- Tests: duplicate readers (ratchet), decision figures, complementarity, panel cards, disk usage, leaderboard split.

### Output checks, release safety and documentation

- Stage 6 checks that result values are possible (`benchmark.output_validation.tsv`, `plasbench analysis validate-outputs`).
- Releases run the whole CI suite as well as the release gate; actions are pinned by commit; CI fails on undefined Python names.
- Real-tool checks now have accuracy floors. User-tool commands and manifest checksums are printed before they run.
- New pages: quick start, architecture, settings tiers, compatibility, scoring changes, maintenance, external pilot, AMR curation, review status.

### Scoring: read this before comparing with earlier results

- **Fixed:** `score_bins.py` merged chromosome alignments of one bin across different chromosome sequences, so with two or
  more chromosomes overlapping coordinates were counted once. Chromosomal contamination was under-counted and
  length-weighted precision and F1 could be too high. Results on references with one chromosome are unchanged.
- **Added columns, registered endpoints unchanged:** `multimap_chromosome_bp`, `multimap_plasmid_bp`,
  `multimap_mixed_bp`, `noalignment_pred_bp`, `precision_resolved_lower`, `recall_resolved_lower`, `f1_resolved_lower`,
  `f1_resolved_upper`, `f1_resolved_strict` and `lw_bin_f1_resolved_lower`, `_upper`, `_strict`
  (`python/repeat_resolution.py`), validated on simulated truth. The all-placements alignment now uses `-c -N 50`.
- **Fixed:** `ambiguously_mapped_pred_bp` and `repeat_ambiguity_bp` applied the MAPQ filter to the all-placements
  alignment, which removed the multi-mappers they report. Values can now be non-zero, and the strict reference
  reconstruction label, which requires them to be zero, can change from yes to no.
- Leaderboard columns `strict_metric`, `strict_score`, `strict_rank`, `leader_confirmed_strict`; a separated leader is
  claimed only when strict scoring confirms it. Manifest fields `scoring_version` (2.0) and `run_id`.
- Leaderboard files are written as UTF-8 (on Windows they used the system code page).
- `RFPLASMID_SPECIES` now defaults to `auto`: the model follows each isolate's organism.
- **Fixed, affects the leakage screen:** the MOB-suite database was dated 2020-05-04 (record 3786915), but the pinned
  MOB-suite 3.1.9 downloads record 10304948 (v3.1.8, 2023-12-08). Truth genomes released between those dates were
  reported as released after the database. Re-run the database-overlap screen on results made with MOB-suite 3.1.x.

### Cohorts from published benchmarks

- `pub-connor2025` (487 isolates) and `pub-teixeira2025-selfbuild` (232 isolates), built by
  `python/build_literature_cohorts.py` from public metadata, with a per-candidate audit. Not yet verified with
  `validate-cohort --online` and no tool has been run on them.
- `python/reproduce_teixeira_reconstruction.py`: PlasBench's clustering code on the published predictions of Teixeira et
  al.; gplas2 ranks first in every variant, as published.

### Reproducibility and governance

- SHA-256 pins for the Platon, MOB-suite 3.1.8 and both PlaScope database archives.
- `plasbench analysis archive-run create|verify|rebuild`; `docs/PROTOCOL_REGISTRATION.md`; `docs/FEATURE_FREEZE.md`.

### Added: research question, evidence status and comparison with published benchmarks

- `docs/RESEARCH_QUESTION.md` and `config/research_hypotheses.tsv`: a testable question, seven proposed hypotheses with
  decision rules, and the claims that are and are not established.
- Stage 6 (`RUN_EVIDENCE_ANALYSES`, on by default) writes `benchmark.evidence_status.tsv/.md`,
  `benchmark.safeguard_ablation.tsv`, `benchmark.hypothesis_outcomes.tsv`, `benchmark.contig_clustering.tsv` and
  `benchmark.metric_family_agreement.tsv`. Also available as `plasbench analysis evidence-status`,
  `safeguard-ablation` and `contig-clustering` for finished runs. No score, rank or pre-registered value changes.
- Contig-level homogeneity, completeness and NMI as Teixeira et al. compute them (and length-weighted), with perfect
  plasmid counts and cluster-bootstrap intervals.
- `config/tool_config_provenance.tsv`: who chose each tool's configuration and whether its authors reviewed it.
- `docs/PRIOR_WORK_ADOPTION.md`: what was adopted from earlier benchmarks and which gaps remain.

### Fixed -- release review
- Batches: `--cleanup` no longer breaks the consolidated report; `--submit-profile` is refused with batches; a batch with a few unscored isolates counts as finished and the report is built and labelled PARTIAL; scored results of a batch that ended with an error are kept.
- Consolidation refuses to overwrite results it did not make.
- Cleanup: finished long-read and plasmidSPAdes results survive when their reads were removed; a newly enabled tool downloads the reads again; long reads you staged are never deleted; another run using the same data folder keeps its isolates.
- `run 4 5` keeps the long-read rows of the tool status table.
- Generated job scripts use absolute paths; `--set` with `--write-script` keeps its settings file; `hpc script` and the command dictionary work on Python 3.9.

### Changed -- the AI help and the new features
- It can guide setup, settings, sample-sheet preparation, filters, batches, storage and cluster use, open the Storage page and fill the filter and batch fields of New benchmark; everything that deletes or installs asks again.
- **Security:** a proposed command may no longer change settings (`--set`, `settings set`/`unset`), pass `--api-key`, use `--local-env`, abbreviate an option, follow a log, or publish a submission.

### Added -- command dictionary, recipes and cluster hooks
- **`plasbench commands [NAME] [--search TEXT]`** and `docs/COMMANDS.md`: every command with options, examples, exit codes, what to do when it fails and the matching troubleshooting steps; generated from the command line, so it cannot drift.
- **`docs/CLI_RECIPES.md`**: shell recipes on the result tables (failed runs, retry sheets, comparing runs, resubmitting batches), run by `test/test_cli_recipes.py`.
- Troubleshooting rows for cluster and headless failures (job arrays, compute nodes without internet, locks held by another node, batch consolidation, cleaned reads).
- Window: the Tools page lists the support tools, companions and databases.
- Run lock and in-progress marker record the computer and job; another node's run is judged by its heartbeat. Core and memory detection respect scheduler and cgroup limits. `PLASBENCH_FAIL_ON_WARNINGS=1` makes a run with failed tool runs exit 1.
- Fixed: `--local-inputs` runs stopped at stage 1 with "no sample downloaded successfully".

### Added

- Command-line twins of the window for headless and cluster use: `plasbench settings`, `setup` (alias `doctor`), `databases`, `study`, `workspace`, `runs`, `cohorts`, `computer`, `explain`, `troubleshoot`, and `plasbench run --set KEY=VALUE`. `docs/CLI_PARITY.md` maps every window page and action to a command; `docs/TROUBLESHOOTING.md` and `config/troubleshooting.tsv` (also in the AI help index) give symptom, diagnosis and fix. Settings are now saved atomically.
### Added -- running on an HPC cluster
- **`plasbench hpc doctor [--compute]`:** scheduler, the CPUs and memory this job may use (cgroup v1/v2 hierarchy, SLURM, PBS, SGE, LSF, affinity), scratch, home quota, file system types, network, conda, containers, databases, other-node locks and, for a cohort or sheet, whether every input is staged. Exit 0 or 3 with a numbered fix list; `--json`.
- **`plasbench hpc prestage`:** downloads inputs (stages 0 and 1), optionally tools and databases, on a node with internet; writes `<data-dir>/.prestaged.json` and prints the compute-node command.
- **`plasbench hpc script --scheduler slurm|pbs|sge`:** batch job arrays over `plasbench run --batch K` with a dependent `batches consolidate` job, conda activation, modules, offline settings, node-local `WORK_DIR`, time-limit signal handling and optional requeue. Submits only with `--submit`.
- **Apptainer / Singularity runtime:** `runtime use apptainer`, `runtime pull`, `runtime doctor`, `--runtime apptainer`; unprivileged, study folders bound at their own paths, secrets passed through the environment.
- **Headless commands:** `plasbench results show`, `plasbench logs` / `tail [--follow]`, `plasbench status --exit-code` and `status --all`. `open-report` now exits 2 and prints the path when no browser can be opened (no display, or `PLASBENCH_NO_BROWSER=1`).
- **`docs/HPC.md`**, `python/hpc_env.py`, `python/run_lock_host.py`. `WORK_DIR=auto` now treats Lustre, GPFS, BeeGFS, PanFS and similar as slow file systems and prefers the scheduler's node-local scratch.
- Fixed: the batch documentation named a non-existent `--cleanup-after-batch` option; the option is `--cleanup`.

### Added -- choose isolates by metadata
- **Metadata filters for `plasbench run` and `report`:** `--organism` (species, genus, `E. coli` abbreviation or `Kleb*` prefix), `--date-field`, `--date-from`, `--date-to` (YYYY, YYYY-MM, YYYY-MM-DD; partial dates mean the whole period; NCBI ranges and `missing` / `not collected` forms are read), `--region`, `--country`, `--source-category`, `--source-study`, `--technology`, `--where "COLUMN OP VALUE"` (`=` `!=` `>=` `<=` `>` `<` `~` `!~` `in` `not in`; numbers and dates compared as such) and `--include-missing`. Filters are ANDed, run before `--independent-truth-only` and `--max-isolates`, drop (and count) isolates with a missing value unless `--include-missing`, and stop with per-filter counts when nothing matches. The filtered copy keeps every kept line byte-for-byte, with a header comment and a `sheet_filter.json` record; the cohort file is never changed. Fields a sheet lacks (collection date, country, host, isolation source) are read from the cohort lock, so the filters work on `public-v4`. The engine (`plasbench/sheet_filter.py`: `load_sheet`, `filter_sheet`) is reusable.
- **`plasbench cohort-summary [--cohort NAME | --samples FILE] [--json]`:** oldest and latest of every date-like field, missing counts, and the top organisms, regions, countries, sources, studies and technologies.
- **`plasbench enrich-sheet --samples FILE [--out FILE] [--cache DIR]`:** adds assembly release date, BioSample collection date, country, host, isolation source and the SRA first-public date to a sheet that has none, through the shared NCBI client, with a resumable disk cache; offline-safe, refused cleanly when NCBI is unreachable, never changes its input. Declared in `config/network_services.tsv`.
- **Window:** a *Filter isolates* card in New benchmark (date range with the cohort's oldest and latest, organism / region / country / source lists with counts, condition rows, a live "N of M isolates match" from `GET/POST /api/sheet/preview`).
- Guide: `docs/FILTERS.md`; tests `test_sheet_filter.py`, `test_enrich_sheet.py`, `test_sheet_filter_ui.py`.
### Added -- batched runs
- **`--batch-size N`** (with `--batch K`, `--batches 2-4,7`, `--all-batches`, `--keep-going`, `--no-consolidate`, `--replan`) runs a large cohort in batches with a stable plan, atomic per-batch state, locks and crash recovery; **`plasbench batches plan|status|consolidate`** and `python/consolidate_results.py` merge the batches (and results from other computers with `--from`) into one results folder, leaderboard and report, labelled PARTIAL when batches are missing. Window: batch size field and a Batches panel. See `docs/BATCHES.md`.
### Added -- free disk space safely: `plasbench disk-usage`, `plasbench clean`, `run --cleanup`
- **`plasbench disk-usage`** (read-only) and **`plasbench clean`** (dry run by default; `--apply`, `--yes`, `--policy minimal|reads|aggressive` or `--what CATEGORIES`, `--samples`, `--batch`, `--even-if-incomplete`) delete files a finished isolate will not need again: downloaded and trimmed reads, assembler and tool work folders, download leftovers, old logs. The catalogue is `config/storage_catalogue.tsv`. Predictions, scores, truth, contigs, the reference, markers and reads you staged yourself are never deleted; incomplete isolates, links, junctions, other drives and wrong-looking roots are refused. Deletion is atomic per isolate (rename, tombstone `.plasbench_cleaned.json`, remove), resumable, tolerant of locked files, logged to `cleanup_log.tsv`, and exits non-zero on any error.
- **`run --cleanup POLICY`** cleans after the whole run succeeds; `plasbench.cleanup.run(root, data_dir, results_dir, policy, apply, samples)` is the function batches call. The window has a **Storage** page (typed byte-total confirmation) and "Free disk space after the run" in the run wizard.
- `python/cleanup_state.py` lets the pipeline tell removed reads from a failed download (hooks in `docs/dev/CLEANUP_SCRIPT_HOOKS.md`). Guide: `docs/CLEANUP.md`.
### Added -- support tools, companions and databases are visible
- **`config/support_tools.tsv`** is the one registry of the programs and databases PlasBench uses besides the scored tools (44 rows: NCBI Datasets, SRA Toolkit, fastp, SPAdes, minimap2, Mash, abricate, AMRFinderPlus, ISEScan, MultiQC, QUAST, runtimes, databases): purpose, stages, the setting that needs it, install route, verify command and what happens without it. **`python/support_tools.py`** and **`plasbench support-tools [list|status|show NAME|needs] [--json] [--kind K] [--stage N] [--missing]`** report what is installed here (version, where it lives, working or missing) without installing or using the network.
- **`plasbench install-tools list/plan`** now also lists the support tools that have an automatic installer; `multiqc` is a known profile. `plasbench check` mentions missing optional tools and databases that your settings use, without failing.
- **`run_manifest.json`** records `support_tools` (state and version), and the report's Run metadata lists the support tools used or missing and a "MultiQC companion" line (built, not installed or off).
- **Docs.** `docs/SUPPORT_TOOLS.md` and a README section "Support tools and companions", generated from the registry by `python/build_support_tools_doc.py --write` (a test fails when they drift); INSTALL.md and FAQ Q33a point to them; the AI help indexes the page and the registry rows.

### Fixed -- review findings in the scorers and adapters
- **Adapters fail on a missing required column.** `adapt_rfplasmid.sh`, `adapt_plasmidhunter.sh` and `adapt_plasgraph2.sh` used to skip every row when the header lacked a required column and exit 0 with an empty prediction (scored F1 = 0); they now exit non-zero (a failed run, not a skipped one). `adapt_genomad.sh` and `adapt_plasme.sh` (the column only feeds the optional scores) warn loudly instead. `adapt_plsmd.sh` accepts IUPAC letters.
- **gplas.** The per-bin `*_bin_*.fasta` files are used, and the combined `*plasmid*.fasta` only when there is no bin file (it no longer adds records a bin file already has). A run that wrote its result tables but no plasmid sequence is an empty prediction (F1 = 0 on a plasmid-bearing isolate); a run that wrote no result file at all is failed (`require_tool_output`).
- **`make_truth.py`** reads a single-line JSON array, a `{"reports": [...]}` wrapper and pretty-printed JSON (it used to fail or label everything REVIEW).
- **`bin_quality.py`** contamination is now query-side (the bin's bases aligning to the best plasmid over the bin's bases aligning to any truth sequence, clamped to 0-1), as documented; a repeat that aligns twice no longer counts as contamination. Target ranges are clipped to the truth length and a PAF target length that disagrees with the truth is an error (also in `alignment_accuracy.py`).
- **`compare_scoring_methods.py`** uses the scorer's F1 rule (a tool that claimed nothing while plasmid exists is F1 0, not blank). **`copy_number.py`** no longer takes log2 of a zero predicted copy number and looks contigs up through an index. **`score_plasmids.py`** applies `--min-contig-length` to the candidates PAF of the PR sweep too.
- **Contig layer and bin agreement.** `bin_agreement.py` now excludes the same four label categories as `contig_classification.py` (SHORT, AMBIGUOUS, CHIMERIC, UNPLACED; it used to leave out only AMBIGUOUS and CHIMERIC, so its `bestmatch_contigs_excluded` and the bins it scores can change for assemblies with UNPLACED or SHORT contigs). A prediction counts as assembly contigs only when more than half of its ids match an assembly contig (one stray matching id used to be enough). `merge` of both keys on (sample, tool, analysis track) when the shard was written with the new `--analysis-track`.
- **One interval union.** `contig_classification.py`, `bin_quality.py` and `baseline_predictors.py` use `plasbench_common.union_length`.
- **Composite score ties** share a rank (competition ranking) instead of being ordered by tool name. **`matching.py`** rejects NaN or infinite weights.
- **`adapters/SCORES.md`** documents `brier_score`, `expected_calibration_error` and `calibration_records` in `pr_summary.tsv`.

### Fixed -- names and feature fields from the data are escaped wherever the report writes HTML
- The evidence explorer (track and dot-plot selectors, tool and plasmid labels, bin flow, context features, protein table, alignment-block details) and the standalone explorer and enterprise views interpolated sample, tool, plasmid, record and feature fields into `innerHTML` unescaped; a name such as `<img onerror=...>` would have run in the report. Every such value now goes through `pbEsc`. `test/test_report_html_escaping.py` runs the explorer scripts in node against hostile names and checks the templates.

### Changed -- CI
- The test shards run with `REQUIRE_NO_SKIPS=1`, so a missing node, browser, minimap2 or demo fails the run instead of skipping silently. `REQUIRE_NO_SKIPS_EXCEPT` (a regex) names the skips that are expected on every machine (PlasEval cross-check, opt-in browser checks, WSL-only checks). The shell lint also covers `install.sh`, `update.sh`, `config/`, `recipes/` and `tools.d/`.
- `.gitignore` no longer re-includes `__pycache__/` under `test/`, `demo/`, `docs/` and the other directories it un-ignores.
- New tests for `report_post`, `long_read_support`, `review_candidate_cohort`, `validate_structural_evidence`, `write_operational_override_report` and `discover_design_cohort` (`test/test_small_modules.py`).

### Docs
- FAQ Q47-Q50 name the release that fixed each problem (v0.5.1) instead of "after v0.5.0 (next release)".

## [0.5.8] - 2026-11-27

Console colours by information type with a Colours menu; the AI help in its own drawer with a calmer pane; both right-hand drawers the same width; dropdowns for every setting with a known set of values; compact fingerprint, feature matrix and 3D landscape without overlap, and a sample report that matches a real run. Details are in the entries below.

### Changed -- the console shows programs' colours and colours lines by what they are (27 November 2026)
- **Why it ignored colour codes:** the window removed only the colour codes from job output (so a program's colours were thrown away), left other terminal codes in as debris (`[K`), printed a progress bar's every rewrite, and coloured whole lines by a guess per 256 KB piece (a line split between two pieces could get two colours); the Terminal tab's server removed every code.
- **Now:** colour codes are rendered as text styles (16, 256 and 24-bit, bold, dim, italic, underline; too-dark colours are lightened to stay readable), every other code is removed, a carriage return rewrites the line, an escape split across two reads is kept whole, and nothing in a log is parsed as HTML. Lines get a type from explicit signals first (the program's red / yellow / green, `ERROR:` / `WARNING:` / `NOTE:`, exit codes), then cautious patterns: errors and tracebacks red, warnings amber, successes green, notes blue, headings bold, details grey italic, output plain. Markers (cross, triangle, tick, dot) keep it readable without colour; all colours reach 4.5:1 contrast. **Colours** in the console header: Headers and status (default), Full by type, Off, with a legend. Copy, the new **Save** (the whole job output) and what is sent to the AI help are plain text. The console keeps the newest 50,000 lines of a very long log. `PLASBENCH_COLOR=0/1` is accepted beside never/always.
- Tests: `test_terminal_colour.py` (renderer under node: SGR, split escapes, CR, hostile input, classifier, plain text, 200,000 lines, contrast), `test_terminal_colour_browser.py` (real window, `PLASBENCH_BROWSER_TESTS=1`).

### Changed -- the side panel and the AI help are exactly as wide (27 November 2026)
- One width token (`--drw`, 430 px or 92% of a narrower screen) for both right-hand drawers and for the room the page keeps free for them, so swapping the side panel and the AI help moves nothing. The side panel was 248 px; its Studies, Jobs and Git content was checked at the new width in headless Edge at three window sizes.
### Fixed -- the tool fingerprint, the feature matrix and the 3D landscape are compact and no longer overlap (27 November 2026)
Presentation only: no number, rank or score changes.
- **Cause of the oversized fingerprint and the overlapping feature-matrix titles.** The tool fingerprint and the presence/absence matrix both used the class prefix `fp-` (`.fp-root`, `.fp-svg`, `.fp-main`, `.fp-panel`, ...), so each figure's style sheet restyled the other: the radar tiles were stretched to several times their size and overlapped, so a click or tap reached the tile under the pointer rather than the tile drawn there (16 of 20 probe points hit the wrong tile on the old sample report). The fingerprint now uses `fpr-`, every tile clips to its own box, and a test fails when two figure style sheets define the same class name.
- **Fingerprint.** About 150 px tiles in a grid (the figure is about half its former height), with S / M / L tile-size buttons; keyboard and touch work on the tile under the pointer at every size, scroll position, page zoom and device pixel ratio (checked in a real browser).
- **Feature matrix.** The group titles ("Replicon type", "Insertion sequences", ...) are drawn slanted in a header band of their own, so long titles and long feature lists never overlap each other, the labels or the rows; the footnote is no longer cut off; on a phone the matrix scrolls sideways instead of shrinking to unreadable text.
- **3D landscape ("Accuracy, completeness and structural fidelity").** Starts compact (the setup panel closed, the chart at most 300 px high) with a Larger view button for the full-size chart; the setup panel opens as before.
- **Sample report and real runs.** The demo now runs the same advisory jobs as stage 5/6 (candidate multiplicity, ranking stability, reference-evidence audit) and passes the cohort QC flags, so the sample report shows the compact multiplicity section, ranking stability and reference evidence instead of "Not run" notes. `test/test_report_parity.py` builds a report with the pipeline's own argument list from `results_real_cohort1` and fails when its sections, their order or headings diverge from the sample for any reason other than missing optional inputs (each missing section must be listed under "Not run in this run" with its reason); the one opt-in difference is the interactive cohort dashboard (`REPORT_EMBED_DASHBOARD=1`).

### Changed -- dropdowns for every setting with a known set of values (27 November 2026)
- One registry (`config/setting_options.tsv`, `python/setting_options.py`) holds the options of 33 settings; Settings, the workflow rows and wizard, and the command forms draw the same dropdown
  with each option's meaning beside it. Keyword-plus-number or folder settings (`READ_DEPTH_CAP_X`, `WORK_DIR`, `DOWNLOAD_TMP_DIR`) are combos. A saved value outside the list is shown as
  `Custom: <value>` and kept. The server refuses a new value outside the list. `MULTIQC_REPORT` in the assistant's allow-list is now `auto|on|off`. Audit: `docs/qa/UI_ENUM_FIELDS.md`.
### Changed -- a calmer AI help pane, in its own drawer (27 November 2026)
- **Its own drawer.** The AI help is no longer a tab of the side panel: the AI help button opens it in the same right-hand slot, in place of the side panel, and Panel brings the side panel back (one drawer at a time). Hiding keeps everything (conversation, draft, scroll, folder, cards, a running answer); a dot on the button says something arrived. Escape and the close button close it; an old link to the AI tab opens it; the window remembers which drawer was open.
- **One place for each fact.** Sources are one folded line per answer (full titles, duplicates merged, clickable `[n]`); the "can't see your files" promise is one line with an (i); quick actions, the folder and its remember option are one fold-out; Brief and Remember chats have an (i) saying what they cost and where a chat is stored; the usage lines become one small indicator ("48 left", amber at 5 or fewer, red at none) whose (i) holds them; tokens and model of an answer are in an (i). Command cards are unchanged (pinned by a test). Nothing was removed: `test_ai_pane_tidy.py` checks every former string and control. Details in docs/qa/AI_UI_REVIEW.md.

## [0.5.7] - 2026-11-25

Faster, calmer runs; a resumable ENA-first downloader with `READ_DEPTH_CAP_X`; per-caller annotation switches and installs; an AI help that prepares isolates, checks sample sheets and troubleshoots runs; interactive report sections; publishing files for Galaxy, bio.tools, WorkflowHub and F1000Research. Details are in the entries below.

### Docs -- the AI help can explain the faster-runs settings (25 November 2026)
- docs/AI_CAPABILITIES.md gains a section on `AUTO_PARALLEL`, `ASSEMBLY_SLOT_GB`, the local working copy (`WORK_DIR`), `PIPELINE_OVERLAP`, the one retry of annotation callers, the run profiles and the console's *Jump to latest*; 11 new held-out gold questions (8/11 found in the top 3 before the section, 11/11 after, no longer strictly held out once fixed with them in view; in-sample 56/56).

### Changed -- runs use the machine better: local working copy for stages 3-4, AUTO_PARALLEL, opt-in stage overlap (25 November 2026)
- **Local working copy (stages 3 and 4).** On a slow data or results folder (a Windows drive seen from WSL, NTFS/exFAT, a network share; `python/work_dir.py`), SPAdes now reads a local copy of the trimmed reads (copied once, times kept) as well as writing in the local folder; in stage 4 the tools that write a folder of files (mob_recon, platon, plasmidSPAdes, geNomad, PLASMe, RFPlasmid, PlasmidHunter, Plasmer, PlaScope) work in a local per-isolate folder that is copied back whole when the tool ends, and plasmidSPAdes reads local reads. Leftovers of a dead run are removed; `WORK_DIR=data` turns it off. Results are byte-identical (`test/test_stage3_scratch.sh`, `test/test_stage4_local_work.sh`); the reuse fingerprint is unchanged, so finished tools are still reused. fastp stays in place: on one small isolate it was not slower on the 9p drive (6.3 s ext4, 3.6 s 9p), and moving it would change the command fastp records.
- **`AUTO_PARALLEL=1` (default).** When you have not set `MAX_PARALLEL_SAMPLES`, stage 2 (truth and reference annotation) and stage 5 (scoring) run several isolates at once sized to the CPUs and free memory, with the threads divided (on 6 CPUs and 6.9 GB: stage 2 two isolates x 3 threads, stage 5 three x 2); assembly stays at one isolate unless two assemblies fit in memory (the learned need, else `ASSEMBLY_SLOT_GB`, default 8); stage 4 is unchanged. `plasbench run` prints the plan; an explicit `MAX_PARALLEL_SAMPLES` or `THREADS` is used as set. A parallel stage 5 equals a sequential one byte for byte (`test/test_auto_parallel.sh`, 70 files); `test/test_parallel_plan.py` checks that no plan asks for more threads than CPUs. Speed-up not measured on a real cohort.
- **`PIPELINE_OVERLAP=1` (opt-in, default 0).** Stage 2 starts for an isolate as soon as this run's stage 1 has downloaded it, one isolate at a time at low priority with its own status files, while stage 1 continues; stage 2 then runs as always and reuses that work, so its files are byte-identical to stage 2 alone (`test/test_pipeline_overlap.sh`). Stopping the run stops it; a failure in it never stops the run. Not measured on a real run.

### Changed -- the AI help sets up your isolates through PlasBench's own intake, checks sample sheets, and troubleshoots runs (24 November 2026)
Evidence: on one folder (EC02 with `_1/_2` reads; KP01 with Illumina `KP01_S1_L001_R1_001` reads and `KP01.fna`, two sequences) the AI pane's own set-up named the second isolate `KP01_S1_L001`, ignored the reference (reads-only sheet, no organism, no truth, so it could not be scored), skipped uncompressed reads and ran none of the intake's checks, while `plasbench intake scan` named it `KP01`, matched `KP01.fna` confidently, read the organism, drafted the truth table with one `REVIEW` sequence and warned about the reference size.
- **One planner.** `python/intake.py` gains `plan_stage` (what `stage` will do: each file copied, joined, compressed or decompressed, from where to where, the truth table it drafts, and the sample sheet as it will be, checked with `validate_sheet_text`), and `stage` now executes exactly that plan. `plasbench intake stage --dry-run` prints it; `--reference ID=FILE` says which FASTA is an isolate's reference when two could be. A sample id that Windows reserves for a device (`CON`, `NUL`, ...) is refused; names that suggest community samples get a note pointing to the metagenomics route.
- **Set up my isolates from a folder** (AI pane): the intake runs on the chosen folder (every file proved inside the folder before it is opened; links, hidden and device names refused and listed; folders over the scan limits refused), the destination is chosen from a closed list (PlasBench's data folder or a study's own data folder), and a review card shows per isolate the reads, the reference and how sure the match is, the organism, the truth status and the warnings, plus the sheet diff and the equivalent `plasbench intake stage` command. Two candidate references become a question, `REVIEW` sequences a labelling form. Stage re-plans on the server and refuses a plan that differs from the reviewed one, never replaces a file, keeps an undo journal, then shows the quick test, offers Fix, and ends with the `plasbench run` card. The pane's own duplicate planner (`ai_flows.suggest_setup`) is removed.
- **`plasbench run --local-inputs`** with a sheet of your own isolates (no curated columns) sets `REQUIRE_CURATED_METADATA=0` itself; a curated sheet is still checked in full and an explicit setting wins.
- **Check my sample sheet**: `plasbench intake check` on a sheet of your own isolates, with Fix and labelling.
- **Why did my run fail?**: `plasbench diagnose --json` (confirmed like any command), then a redacted digest of at most 700 tokens (stage, isolate, step, exit code in words, cause codes from the failure signatures and the assembler, Docker and intake diagnoses, evidence lines, log tail) shown in full before Send, with Resume and the safe next steps as cards (allow-listed setting changes, `plasbench check --yes`, `plasbench net`, a `--profile fast` re-run). **Where is my run?** answers from `plasbench status` without a model.
- **Knowledge index**: 58 held-out gold questions (pasted errors, console tails, stuck runs, skipped isolates, intake rule codes, profiles); held-out top-3 retrieval 52/58 before the fixes, 58/58 after (no longer strictly held out once fixed with them in view); in-sample 56/56. Each failure signature is its own chunk, and `config/run_profiles.tsv` and the `plasbench status` hint texts are indexed. docs/AI_CAPABILITIES.md describes the optional switches, the run profiles and the settings that change how a run uses the computer.
- Tests: `test_ai_intake.py` (every intake case on temporary folders; the AI plan equals `plasbench intake stage --dry-run`, staging gives the same files and sheet, `plasbench intake check` passes after labelling; hostile and device names, links, scan limits, destinations), `test_ai_intake_routes.py` (the flow over HTTP with the stub provider, the share and digest budgets, injection through a FASTA header and a log tail).

### Changed -- download follow-up: ENA 403, measured connection budget (24 November 2026)
- **HTTP 403 from ENA is a throttle, not fatal.** ENA answered a plain ranged request with 403 Forbidden once and with 206 seconds later; the downloader now waits, lowers its connection budget and retries like for 429/503 (404, 410, 401 and 400 stay fatal).
- **Connection budget, measured again** (24 November 2026, real ENA, SRR36114699 mate 1, 24 MiB Range reads, 8 s per run, 3 runs each, from WSL ext4, the machine idle, `nice -n 19`; the link was slow at that time, so only the ratios mean anything): 1 connection 0.03 to 0.05 MB/s (mean 0.04), 8 connections 0.27 to 0.44 (mean 0.35), 16 connections 0.36 to 0.63 (mean 0.49); 16 was above 8 in every pair of runs, and 2 of the 16-connection runs had one connection error (8: none). The default `ENA_MAX_CONNECTIONS=16` stays; the downloader lowers it by itself when ENA pushes back.
- The log line interval is documented in `python/fetch_ena_reads.py` (the unused `ENA_PROGRESS_SECONDS` is gone).

### Fixed -- the console jumped back to the last output while you were reading (24 November 2026)
- **Scroll.** The console scrolled itself to the end on every update while *Follow* was on, which it was by default and stayed on when you scrolled up. It now follows new output only while you are at the bottom: scroll up and it stays where you are (the button reads *Jump to latest*), scroll back down or press the button and it follows again; a new job starts following. The Terminal tab follows only near the bottom too, except that a command you just typed is always shown. Checked by `test/test_console_scroll.py` (the page's own functions run under node against a simulated scroll box); not looked at in a browser.

### Fixed -- slow and fragile read downloads: resumable chunks, a local scratch folder, honest progress, ENA first (22 November 2026)
Evidence: a real run on a WSL2 laptop (data folder on a Windows drive, 9p) took 4 h 18 min for four downloads (10.2 GB). The 9.5 GB read set reached "9.5 of 9.5 GB", then every figure dropped to 0 and a single stream restarted from byte 0 at 0.5 MB/s for 2.5 hours; the SRA Toolkit failed with `Failed to create TLS stream` for about 53 s on every isolate; the failed attempt's log was overwritten by the second attempt.
- **Resumable chunked downloader** (`python/ena_download.py`). Files are fetched in 32 MiB chunks (`ENA_CHUNK_MIB`) by a bounded worker pool with HTTP Range. A failed chunk is retried alone (exponential back-off with jitter, resuming inside the chunk), a connection silent for 45 s (`ENA_STALL_SECONDS`) is abandoned, every response is checked (206 and Content-Range start, end and total), `Retry-After` on 429/503 is honoured and lowers the connection budget for the rest of the run, and a changed remote file (size, ETag, Last-Modified) restarts cleanly. Finished chunks are recorded atomically in `<file>.part.state`, so a later attempt, a later `plasbench run` or a crashed process resumes and requests only the missing chunks. A failed chunk never discards finished ones; only a changed remote file, a state that does not match the file, or a wrong final MD5 delete data (a wrong MD5 is logged, saying that ENA publishes only a whole-file checksum so no chunk can be blamed, then fetched again once). A server that ignores Range is read as one stream.
- **aria2c is opt-in** (`ENA_USE_ARIA2=1`), with `--continue=true`, retries and timeouts, re-run on a non-zero exit, and its partial file never deleted; the built-in downloader is the default because its progress is exact and it keeps to the connection budget.
- **Download and verify on a fast disk, then move.** When the data folder is on a slow mount (9p, drvfs, NTFS, exFAT, FUSE, network) the `.part` files and the MD5 check live under `~/.plasbench/downloads/<study>` (`DOWNLOAD_TMP_DIR`; `data` turns it off; never a memory-backed folder; free space checked), and the verified file is moved (rename, or copy + fsync + size check + atomic rename). Final files are 0644 from the downloader; the preserved copies are now 0444 instead of `chmod a-w`, which turned 0755 (what a Windows drive reports) into `r-xr-xr-x`.
- **Honest progress.** Bytes actually received, a quiet log (the first line, then at most one short line per 10% and per 5 minutes, plus a line when something changes: a retried chunk, a stall, a lower connection budget, a restart, the checksum step; the 9.5 GB isolate used to print about 200 near-identical lines) and the live detail (`SRR36114699: 3.2 of 9.5 GB (34%), 3.4 MB/s now, 3.1 MB/s average, about 31 min left`, `stalled` after a minute without bytes, never decreasing unless the file changed) in `results/download_progress.json`, shown by `plasbench status`. Every ENA attempt is appended to `logs/<sample>.ena.log` under a numbered header. Stage 1 ends with one summary line (bytes, time, MB/s, isolates via ENA and via the SRA Toolkit, retries, resumes).
- **ENA first.** `READ_SOURCE=auto` fetches from ENA first (no `.sra` file, no FASTQ conversion, about a third of the temporary disk) and uses the SRA Toolkit only when ENA has no paired FASTQ for the run or fails after its retries. `READ_SOURCE=ena` is now ENA only (it used to fall through to prefetch). The prefetch failure history is kept in `~/.plasbench/prefetch_history.json` (entries expire after 24 h, ignored for another PlasBench or sra-tools version), so a known-broken toolkit is not retried on every isolate of every run; `PREFETCH_FAIL_LIMIT` still decides. The TLS failure is explained once per run in plain words (`python/download_diagnosis.py`).
- **Connections.** `ENA_MAX_CONNECTIONS` (default 16, hard maximum 24) is the total shared fairly by the two mates; `ENA_DOWNLOAD_CONNECTIONS` caps each file (now empty by default). `MAX_PARALLEL_DOWNLOADS` (default 1) is the stage 1 concurrency; `MAX_PARALLEL_SAMPLES` now governs stages 2 to 5. New `plasbench net-bench` measures 1, 4, 8 and 16 connections from small Range reads and recommends a total.
- **No isolate is skipped for its size.** The message that pushed people to skip or remove an isolate is replaced by what PlasBench does. `MAX_RUN_DOWNLOAD_GB` stays only as an opt-in limit you set (blank by default).
- **Read-depth cap** (`READ_DEPTH_CAP_X`, `plasbench run --read-depth-cap off|N`, default 150, recorded for the study). For a short paired Illumina run deeper than the cap, only the first read pairs of both mates that give that depth over the reference are downloaded (a prefix of each gzip file, cut at a complete record, recompressed deterministically); the estimate printed before the download uses the capped sizes. The prefix has no whole-file MD5: record structure, equal pair counts and pairing of the first and last read names are checked instead, and the provenance JSON, the run manifest and the report's Run metadata say that the reads were capped, that the prefix is not a random sample, and that scoring does not use read depth. `off` (also `0`, `none`, `false`) downloads whole files exactly as before. Reads already on disk are handled across runs: a capped prefix is fetched again when the cap is off or higher, whole files are never deleted or shrunk when a cap is set.
- **Small fixes.** The runs list said "Stage 3 of 8: Truth" while the log said stage 2; it now says "Stage 2: Truth (step 3 of 8)".
- Tests: `test_ena_download.py`, `test_depth_cap.py`, `test_read_depth_cap_state.py`, `test_download_scratch.py`, `test_prefetch_history_and_diagnosis.py`, `test_net_bench.py`, `test_download_status.py`, `test_stage1_downloads.sh`, and a fake ENA with fault injection (`test/ena_range_server.py`). Changed deliberately: `test_fetch_ena_parallel.py` (rewritten for chunks), `test_fetch_ena_reads.py` (resumed responses carry Content-Range; a single-end run exits 4), `test_download_gate_and_prefetch.sh` (ENA first), `test_estimate_ena_sizes.py`, `test_run_status.py`, `test_webui_stall_activity.py`.
### Fixed -- "No new output for 35 minutes" shown beside "newest log written 41 s ago" (22 November 2026)
- **One signal, not two.** The "No new output" banner counted only what the run printed on the console, and the *Check activity* probe looked only at the results and data folders, so a run whose tools write to their own logs (SPAdes, ISEScan, a download) in the study's `logs/` folder or in the local working folder (`~/.plasbench/scratch`) was reported as idle while the Run status panel showed a log written seconds ago. A quiet console is now called `working_quiet` ("Working (console quiet)") when a tool log changed in the last 3 minutes or the run's processes use at least half a core; it is called stalled only when the console, the tool logs and the processes are all quiet. *Check activity* also looks in the study's logs and the working and download folders and says why it thinks the run is working.

### Changed -- annotation limits, retries after a sleep, calmer window (24 November 2026)
- Annotation callers: limits scale with oversubscription and never count sleep; a caller that times out is retried once, alone, with twice the time before it is recorded `timed_out` (both attempts in the reason when it fails again).
- `retry_network`: a failure during a recorded sleep does not use an attempt; stage 4's `TOOL_TIMEOUT_SECONDS` counts awake time only (`awake_timeout`).
- Window: one state vocabulary, one stage numbering scheme, no restated "All N stages done", "Run info" instead of a second "Details", run-profile selector in the wizard and Settings.

### Added -- faster, honest runs: profile-run, sleep handling, ISEScan scope, run profiles (22 November 2026)
- `plasbench profile-run`: per-stage, per-step and per-isolate time, the annotation callers' times, sleeps and the five biggest costs with suggestions; the first measured profile of a real 5-isolate laptop run is in `docs/PERFORMANCE_AUDIT.md` (ISEScan was 99% of reference annotation).
- `KEEP_AWAKE` (default 1): the run asks the OS not to sleep while it is active and lets go when it ends or dies (Windows and WSL through `SetThreadExecutionState`, systemd-inhibit, caffeinate); sleep that still happens is recorded as `system_suspend`, left out of elapsed times, slow-step notes, "no new output" figures and the annotation callers' time limits (a real run lost three callers' results to wall-clock limits), and shown plainly by `plasbench status`. Steps now carry `awake_seconds`.
- `ISESCAN_SCOPE=plasmids` (default): ISEScan searches only the truth plasmids; the chromosome is recorded as not searched ("not evaluated (chromosome not searched)", never zero); the annotation cache never mixes scopes. Plasmid results are unchanged. The callers' thread shares add up closer to the machine's size.
- Run profiles `fast`, `standard`, `thorough` (`plasbench run --profile`, `RUN_PROFILE`, `config/run_profiles.tsv`), recorded in the manifest and the report; the leaderboard, scoring and truth-label evidence are the same in every profile.
- Status and the window show CPU as cores busy ("about 4.8 of 6 CPU cores busy (79% of this computer)") and memory in GB above 1 GB; the JSON keeps `cpu_percent` and gains `cores_busy`, `cpu_cores`, `cpu_share_of_computer`.
- Changed deliberately: `test_annotation_parallel.py` (ISEScan no longer gets every thread), `test_run_status.py` (CPU text), `config/step_typical.tsv` and the annotation typical times (re-based on measurements). Not done, designed with measured numbers in `docs/PERFORMANCE_AUDIT.md`: local working copy for stages 3-4, adaptive parallelism, stage overlap.

### Added -- AI help: hardening review, a folder you choose, file plans, window actions, guided flows (21 November 2026)
- **Review.** The reply parser had a quadratic pattern (60,000 spaces took 36 s and froze the window's thread): fixed, with fuzz and size tests. A stream that ended without a finish was shown as complete: it is now marked cut and the pane offers Continue. A service line is capped at 1 MB and an answer at 8 MB. The key file is written with a unique temporary name and retried on Windows (six concurrent writers used to fail). A command with a lookalike or invisible character is refused. A GET from another origin is refused on every AI route. See `docs/AI_HELP.md` (threat model) and `docs/qa/AI_UI_REVIEW.md`.
- **The assistant never opens your files.** If you choose a folder, PlasBench itself reads names, sizes and the first lines, shows you what it found and sends a summary only when you press Share. Folder content is treated as hostile data.
- **File plans.** `mkdir`, `copy`, `move`, `write_sheet`, `patch_sheet` only, inside the chosen folder, with a dry run, a diff for sheets, a sheet check before Apply, a journal, rollback, cancel and Undo.
- **Window actions** (`pb-ui`): go, setting (only the keys listed in `config/ai_settable.tsv`, never the assistant's own, secret, path or scoring-decision settings), prefill, open, install, runtime, flow; each validated by the server and done through the window's existing functions.
- **Guided flows that work without a model**: set up a run from my folder, fix my sample sheet, install the tools I need, add my own tool, why did my last run fail?
- **Retrieval.** `docs/AI_CAPABILITIES.md` (what PlasBench and the assistant can and cannot do) is delivered by retrieval for navigation, setup and file questions, so the permanent prompt stays at about 540 tokens. Off-topic questions send no excerpt. The gold set is now 51 in-sample plus 78 held-out questions.
### Fixed -- compiled Python cache files were tracked in git (21 November 2026)
- 14 `__pycache__/*.pyc` files were committed although `.gitignore` lists them, so every test run modified tracked files. They are untracked (nothing else changes).

### Fixed -- finished tools were re-run because the memory budget changed (21 November 2026)
- **Stage 4 reuse.** The check that decides whether a tool's earlier result can be reused counted every `<TOOL>_*` setting except `_THREADS`, including `<TOOL>_MEMORY_GB`, whose default is computed from the memory that is free when the run starts. On a resume the budget could differ by a gigabyte, the tool was judged "changed" and run again, for no scientific reason (and `test_tool_result_fingerprint.sh` failed now and then on CI for the same reason). `_MEMORY_GB` is now left out like `_THREADS`; any other changed setting, a new tool version, new inputs or new reads still re-run the tool.

### Changed -- AI help: declaration, questions, general knowledge, no usage cap (21 November 2026)
- **Declaration.** The first-use notice, a line that stays under the chat, `plasbench ask` and the model's own instructions now say that the assistant cannot see your files (FASTQ, FASTA, sheets, results, logs, databases, settings), only the documentation and what you send.
- **It asks.** When a missing fact decides the answer it asks one short question with quick-reply buttons (a button only sends text; nothing runs). The question is kept in the chat history it is sent next.
- **General knowledge.** Closely related questions (plasmids, sequencing, resistance genes, conda, Docker, WSL) may be answered from the model's own knowledge, marked "General knowledge:"; PlasBench facts still come only from the documentation and it must not invent commands or options.
- **No usage cap.** `AI_DAILY_TOKEN_CAP` now defaults to 0 (none; it was 200,000) and answers may use 2,000 tokens (600 in Brief; it was 700 and 300); an answer cut by the model's length limit offers **Continue**. The system prompt grew from about 410 to about 480 tokens for the new behaviour. The providers' own limits still apply.

### Added -- AI help: ask about PlasBench in the side panel, with commands you can run (21 November 2026)
- **An assistant that answers from PlasBench's own material.** The new **AI help** tab of the side panel (top-bar button, Alt+Shift+H) and `plasbench ask` search a compact index of the guides, FAQ, workflow stages 0-8, tool table, Settings, metric and window help, the whole command line (built from the parser), failure signatures and exit codes (`plasbench/data/ai_kb.json.gz`, built by `python/build_ai_kb.py`, shipped as package data, kept current by a test) and answer with cited sources. Retrieval is BM25 with exact-command, error-string, synonym and misspelling handling: 51 of 51 gold questions find an acceptable source in the top three. About 1,570 tokens per question (410 fixed, about 1,400 of excerpts), answers capped at 700 tokens (300 in Brief).
- **Free models only, native sign-in.** Providers: OpenRouter (free models, sign-in in a small pop-up with OAuth PKCE; no key is pasted), Hugging Face (public PKCE app, client id from `AI_HF_CLIENT_ID`) and a model on your own computer (Ollama, LM Studio: nothing leaves the computer). A model is offered or called only when its price fields are all zero in the provider's live list, re-checked at request time; routers that can pick a paid model are never used; a limit falls back to the next free model only. The key is stored in `~/.plasbench/ai/` (mode 0600) and never appears in a response, log, job, manifest or issue report. A notice is shown before the first question (what is sent, to whom, the free-model logging caveat, how to sign out).
- **Commands you can run, safely.** A suggested command is a card with where to run it (PlasBench's Terminal tab, Windows PowerShell, Ubuntu (WSL) terminal) and buttons Run in PlasBench (only when it is one plain `plasbench` command that the real parser accepts; it goes through the usual confirmation and Jobs, with one more confirmation for install, upgrade and stop), Copy and Open Terminal tab. Nothing runs by itself; text in excerpts or command output is data; a model's format slips are shown as plain text and never become buttons. After a run, Send result sends the last 40 lines with folders, user name, e-mail addresses, keys and IP addresses removed, only when you press it.
- Settings `AI_HELP_ENABLED`, `AI_PROVIDER`, `AI_MODEL`, `AI_DAILY_TOKEN_CAP`, `AI_BRIEF`, `AI_FREE_FALLBACK`, `AI_HF_CLIENT_ID`, `AI_HF_USE_CREDITS`, `AI_LOCAL_BASE`; network table rows for OpenRouter and Hugging Face; `plasbench ask` and `plasbench ai status|signout`; `docs/AI_HELP.md` (including the providers considered and why the others were not built), a USER_GUIDE section, FAQ Q77, a SECURITY.md note; `.gitignore` keeps local credential files out.
- Tests (stub servers, no real service): `test_ai_kb.py`, `test_ai_prompt.py`, `test_ai_actions.py`, `test_ai_providers.py`, `test_ai_routes.py`, `test_ai_cli.py`, `test_ai_secrets_guard.py`, `test_ai_ui_browser.py` (real browser, `PLASBENCH_BROWSER_TESTS=1`). Not verified here: a real OpenRouter or Hugging Face sign-in, a real model's answer, real free-tier limits.

### Changed -- the report's metric tables open as a chart per question, and the multiplicity charts are compact (21 November 2026)
Presentation only: no number, rank, threshold or score changes, and every metric is still in the report.
- **Visual summary first.** Each leaderboard, graded-recovery, scoring-additions, contig-layer, outcome, sequence-accuracy, bin-quality, performance, composite, feature and gene-order table now opens as a compact chart grouped by plain-language question ("How accurate are the bases?", "How many plasmids come back whole?", "How well are contigs grouped?"): one numbered dot per tool on one axis per metric, a ring and a star on the best, a whisker for the interval, run-outcome counts and not-assessed metrics as plain values, and the alignment error shares as one stacked bar per tool. A *Chart* / *Heatmap* switch shows the same rows as rank-shaded cells. The full grid (sort, find tool, heatmap, collapse groups, CSV) is kept under **All N metrics**; it stays open when JavaScript is off and when printing.
- **Drill-down.** Click a mark, a metric or a tool chip to open a drawer under the chart: the exact value, interval, n, evidence tier, direction and definition, the isolates behind it (best to worst, outliers flagged, linked to their rows), the same metric for every tool, and a link into the full table row. Tool chips filter (tick or untick); keys: arrows move between marks, Enter opens, Escape closes. Hover or focus shows the value, interval, n and rank.
- **Honesty kept.** A metric that was not assessed is a hatched dash with the reason, never zero and never placed or shaded; a row with no direction, fewer than two assessed tools, or all tools tied is not ranked and says why with one information mark instead of a repeated sentence; one tool alone is drawn on a fixed scale with "only one tool assessed, so no ranking"; ties share a rank; the direction arrows and the best-in-row star stay visible. The chips show the rank the leaderboard gives, or a labelled mean rank where the table has none.
- **Shorter.** The table legend is one line and each row's "not shaded" note is an icon with a tooltip. The metric-by-tool tables take about half the height they did.
- **Reconstruction multiplicity.** The two 760-px charts are replaced by one fixed-height row per tool (where the predicted sequence went, best single candidate against all candidates combined, and what happened to each reference plasmid); a tool opens into its per-plasmid table and its tracks (each closed, height-limited). The earlier charts and the table are kept under *Full-size charts* and *All values*.
- Tests: `test/test_compare_summary.py` (node view-model tests, the honesty rules, the summary's numbers equal the grid's and the original table's cells on the demo report, compact multiplicity).

### Fixed -- the documents said no real-data run exists (21 November 2026)
- **FAQ Q22 and the statements that rest on it** (FAQ, Scientific Guide, implementation catalogue) said "No" to "Has any of this been run on real data?". A real run exists: `results_real_cohort1` (PlasBench 0.2.3, 10 public isolates, three real tools and a baseline, 40 score rows). The answer now says what it shows and what it cannot: it works on real reads, it cannot rank tools (one Tier-2 reference, run-level tables only), and a run large enough to rank is still the largest open item. Dated reviews and audits (`INDEPENDENT_REVIEW`, `EXTERNAL_REVIEW_LOG`, `QA_RESULT`, `audit/`) are left as the records they are.

### Added -- every annotation tool can be installed and switched on or off from the Workflow (21 November 2026)
- **One switch per caller.** `ANNOTATE_WITH_MOB_TYPER`, `ANNOTATE_WITH_ABRICATE`, `ANNOTATE_WITH_AMRFINDER`, `ANNOTATE_WITH_ISESCAN` and `ANNOTATE_WITH_BARRNAP` (default on; they only matter while `RUN_REFERENCE_ANNOTATION=1`). A caller switched off is not run and is recorded as not evaluated with the switch named, never as "no feature found"; an annotation made with fewer callers is never reused from the cache of one made with all of them.
- **Workflow.** Five new rows under *Annotate the reference* (switch, install state, Install button), and install state with an Install button on the cards of QUAST, MultiQC, protein annotation (Bakta) and difficulty features (samtools, deadends). The Install button opens the usual consent dialog. *Install all enabled tools* and the offer before a run now include these tools when their switch is on (an *auto* switch is left alone). Checked by `test/test_support_tools.py`, `test/test_annotation_parallel.py` and the existing UI tests; not looked at in a browser.

### Added -- publishing files for Galaxy, bio.tools, Bioconda / BioContainers, WorkflowHub and F1000Research (21 November 2026)
- **What each platform needs, checked.** `docs/publishing/README.md` says per platform what is ready, what was verified and what only the maintainer can do (an account, a token, a submission, a DOI); nothing was submitted. BioBuntu documents no way to add a third-party tool, so nothing was prepared for it.
- **bio.tools.** `docs/publishing/biotools.json`, validated against the official biotoolsSchema; its EDAM terms were looked up in the current EDAM release.
- **WorkflowHub.** A CWL workflow of the align, score and aggregate steps (`workflows/cwl/`) that ran end to end in containers on the synthetic isolate, and `python/make_workflow_crate.py`, which builds the Workflow RO-Crate (`dist/plasbench-score.crate.zip`).
- **Bioconda.** `recipes/bioconda/meta.yaml` is now v0.5.6 with the release archive's real SHA-256 (it was at 0.1.5 with a placeholder); the out-of-date template was removed.
- **F1000Research.** A draft Software Tool Article (`docs/publishing/f1000research-software-tool-article.md`) with every claim traced to the repository and the author-only items marked.
- **Fixed: the container's entry points could not find the pipeline** unless started in `/opt/plasbench` (found by running the CWL workflow in the v0.5.6 image): the `Dockerfile` now sets `PLASBENCH_HOME`. **Fixed: `.zenodo.json`** named the licence `GPL-3.0-only`, which Zenodo's vocabulary does not know (its id is `gpl-3.0-only`); the cohort deposit workflow's `CC-BY-4.0` became `cc-by-4.0` likewise.
- **Kept in step.** `test/test_publishing.py` and `python/sync_publishing_versions.py` keep the versions in these files in step with each release; `docs/RELEASING.md` lists the steps.

### Added -- the annotation tools in the tools setup (21 November 2026)
- **Tools page.** The window's Tools page listed only the core tools, so abricate, AMRFinderPlus, ISEScan, barrnap and MOB-typer (all called by the default reference-annotation stage) could not be installed from it. They now appear under *Annotation tools* with an Install button (`install-tools reference-annotation`, `utilities` or `mobsuite`); AMRFinderPlus shows "installed, but its database is missing" when `amrfinder` is on PATH without its database. samtools, and the optional QUAST, MultiQC, Bakta, Prokka and deadends (no package exists: the manual steps are in INSTALL.md) appear under *Optional tools*.

### Changed -- the page tabs stay in view (21 November 2026)
- **Window.** The strip of page tabs under the top bar (the open page and any documents opened from it) is now fixed while the page scrolls, instead of scrolling away; the other sticky panels (the run form's side column, the command list) start below it. Checked statically and by the existing UI tests; not looked at in a browser.

## [0.5.6] - 2026-11-21
Summary. Nothing in this release changes a score, a ranking or a threshold. Fixes and additions since 0.5.5, all described in the entries below:
- **Window stability.** The false "older than the page" banner (the page's own check was rewritten by the server), the pop-up that repeated every few seconds, and duplicate app windows are fixed; a stale window with an old key no longer gets 403 while the cookie holds the new one.
- **Docker and tools.** Docker engine health checks and error diagnosis; tool installs into the persistent extras with writable-prefix checks; the annotation callers (abricate, AMRFinderPlus and its database, ISEScan with `fastcluster<1.3`) are installed by the first-time setup.
- **Runs.** One failed isolate no longer stops the others, a lost sample list in the stage loops is fixed, SPAdes memory messages are read and retried once at the stated need, and a general resource-adaptation layer (`AUTO_RESOURCES`, on by default) handles memory, threads, scratch space and open files. `plasbench status` shows the real stage and step.
- **Stopping and reporting.** `plasbench stop` and a "Stop all PlasBench on this computer" choice in the Quit dialog (closing the window still changes nothing; `wsl --shutdown` is opt-in), issue reporting (`plasbench issue-report`, GitHub forms, SUPPORT.md) and a private security-reporting route.
- **One memory-retry policy.** Stage 3 memory retries are decided by one engine (`fit_memory` lowers a budget larger than the free memory; kills no longer raise it); the scratch folder is never memory-backed; a Python `MemoryError` rule no longer matches Java's `OutOfMemoryError`.

### Changed -- one memory-retry policy for stage 3 (21 November 2026)
- **One policy, not three.** Stage 3 had two memory-retry policies (an older generic one in `python/preflight_resources.py` that halved threads under an 80% cap, and the response engine) and a third unused copy of the same arithmetic in `python/assembler_diagnosis.py`. The older plan and the unused copy are removed; the response engine (`python/resource_adapt.py`) decides every stage 3 memory retry.
- **New response `fit_memory`.** When a tool was killed or refused memory (exit 137, `bad_alloc`, ENOMEM, Python `MemoryError`) and its budget is larger than the memory free now, the budget is lowered to 85% of what is free (min 2 GB). For those causes the budget is no longer RAISED (a bigger budget cannot help a kill); a tool that stops at its own limit (SPAdes `-m`, samtools sort, Java heap) still gets a raise. One change per attempt, each at most once, at most two adjustments per isolate: an isolate that keeps running out of memory gets two or three attempts (first run, a lower budget only when the budget is above the free memory, then halved threads), then is skipped with the reason and the others continue.
- **Scratch folder never on tmpfs.** `WORK_DIR=auto` no longer picks a memory-backed folder (a container's tmpfs home in Docker mode) as the scratch folder: it would take RAM from the assembler and count against the container's memory limit; the data folder is used and the reason is logged.
- **Fixed.** The Python `MemoryError` signature also matched Java's `OutOfMemoryError` (it now matches the Java heap rule). Removed the unused `memory_need_plan` and `--format need-plan`, the `preflight_resources.py retry-plan` command and `--min-fraction`.

### Fixed -- a long run that looked stuck for hours: lost isolates, an unread SPAdes message, a wasted ISEScan (21 November 2026)
- **Why only some isolates were handled.** In a real run stage 1 planned 134 downloads and handled 3, and stage 3 handled 1 of 3 isolates and then said `no sample produced an assembly`. A command inside each stage's `while read` loop (a helper that starts `powershell.exe`, a download or assembly tool) could read the loop's own standard input, which is the sample list, and the remaining isolates vanished without a trace. Every stage loop (1, 2, 3, 4, 5, 7) now reads the list on its own descriptor, the resource helpers get `stdin=/dev/null`, and stage 3 records any isolate no step reached as `not attempted`.
- **One isolate never stops the others.** A memory, read or tool failure is recorded for that isolate and the stage goes on ("complete WITH WARNINGS: 2 of 3 assembled"); only computer-level causes stop the stage, and each isolate not reached is recorded `not attempted (stopped early: <cause>)`. `no sample produced an assembly` is reached only after every isolate was attempted, and lists each with its cause.
- **SPAdes memory.** New rule `spades_needs_memory` reads `You need approx. X GB of free RAM`: ONE retry with `-m` = ceil(X x 1.15) when that fits in 85% of the memory available now (cgroup and WSL aware), else ceil(X) when that fits in 92%, else a stop for that isolate with the exact need and what is free; the budget is never lowered when SPAdes asks for more. Footer lines (citation, thanks, where to report) are never evidence; an unknown cause shows the `ERROR` lines.
- **Default budget.** Computed from MB: 85% of the memory available now minus 512 MB, rounded down, 2 to 64 GB, cgroup-aware, so 6.9 GB available gives 5 GB (it gave 4); an explicit `MEMORY_GB` still wins; setup prints the rule.
- **Intelligent resources (`AUTO_RESOURCES=1`, default; `0` restores fixed behaviour).** A general adaptation layer, with the failure signatures as data: `config/resource_signatures.tsv` (17 signatures, each labelled real or sample wording) and `python/resource_adapt.py`. A recognised failure (a stated need such as `You need approx. X GB of free RAM`, bad_alloc, Cannot allocate memory, MemoryError, exit 137/-9, Java heap, samtools sort, Too many open files, No space left on device in a temp folder, thread limit, exit 124) gets ONE safe response from an ordered ladder with preconditions checked against what is free now: raise the memory budget (need x 1.15 + 0.5 GB when it fits in 85% of the free memory, else the need rounded up when it fits in 92%), halve threads (only for tools flagged as scaling with threads), move the work folder to a roomier disk, raise `ulimit -n` to at most the hard limit, extend a timeout once and only when the tool shows progress, else skip that isolate with the exact need and what is free (`needs 5.2 GB, 3.8 GB are free; close programs or raise WSL memory in C:\Users\<you>\.wslconfig (memory=8GB) then wsl --shutdown`) while the other isolates continue. Each response is tried at most once per tool, isolate and cause, at most `RESOURCE_MAX_ATTEMPTS` (default 2) per tool and isolate, each as one plain log line and a `resource_adjust` event shown by `plasbench status` and the window. The need is remembered per isolate in `results/resource_profile.tsv` (reads checksum; a changed read set invalidates it), so a resume starts at the right budget with no failing attempt; an estimate from learned rows needs at least 5 and is labelled estimated. Scientific parameters are never changed; `--only-assembler` is only tried with `ASSEMBLER_ALLOW_ONLY_ASSEMBLER=1` (default off) and recorded as mode `only-assembler`. `run_manifest.json` gets a `resources` section (final memory, threads, mode, attempts, every adjustment) shown in the report's run metadata; `assembly_status.tsv` gains `memory_gb_used`, `needed_gb`, `attempts`, `assembly_mode`. Wiring: stage 3 SPAdes (client of the engine), `run_adaptive TOOL ISOLATE -- COMMAND` in `scripts/lib.sh`, used by every stage 4 tool run (exit-code and log-based signatures; changes reach a command through THREADS, MEMORY_GB, PB_MEMORY_MB, TMPDIR, PB_ULIMIT_N, TOOL_TIMEOUT_SECONDS, JAVA_TOOL_OPTIONS, so a command whose arguments are already expanded benefits only from TMPDIR, ulimit, timeout and Java options). Not yet covered: stage 1 helpers (fasterq-dump --temp), stage 2 annotation callers (they have their own limits), stage 5/6 Python helpers (MemoryError), Unicycler and plasmidSPAdes as engine clients (they share the SPAdes message but only stage 3 SPAdes retries), thread halving in stage 4 (tool arguments carry the thread count). docs/RESOURCE_ADAPTATION.md is generated from the table.
- **Annotation callers.** `python/tool_readiness.py` probes AMRFinderPlus (`--database_version`), abricate (`--list`) and ISEScan (its clustering step) in `plasbench check` and before annotating; a not-ready caller is skipped in seconds with the fix. Root cause of the 663 s ISEScan failure: fastcluster 1.3.0 (built for NumPy 2) beside NumPy 1.26.4; the reference-annotation profile now pins `fastcluster<1.3` and runs `amrfinder -u`. Per-caller limits (`ANNOTATION_TIMEOUT_SECONDS`, default max(300 s, 150 s per Mbp), ISEScan three times; 0 or off disables) stop a hung caller's process group and record `timed_out`; every failure says why in one line (the end of stderr); failed or timed-out annotations are not cached; a caller past twice its typical time is flagged (typical times are labelled estimates).
- **`plasbench status` and the window panel.** Stages 2 and 3 now write `stage_start`/`stage_end`, every per-isolate step writes `sample_start`/`sample_end` with a step name, and the status takes the latest event of any kind (older logs: the stage after the last finished one), shows elapsed against typical, `slow_step` events and a partial-assembly line.
- **Slow-step watchdog.** `config/step_typical.tsv` and `STEP_SLOW_FACTOR` (default 3): one note and a `slow_step` event past that multiple of a command's typical time; nothing is stopped. SPAdes heartbeats name its phase.
- **Scratch work folder.** `WORK_DIR=auto` (default): when the data folder is on a slow mount (9p/drvfs, NTFS, exFAT, network, FUSE) SPAdes runs under `~/.plasbench/scratch/<study>` and only the results are moved back atomically; leftovers of a crash are removed; `WORK_DIR=data` turns it off. Measured file-system cost: 2000 tiny files, create 16.4 s on a 9p Windows drive against 0.059 s on ext4.
- **Warnings.** Stages 2 and 3 print one summary line for isolates not downloaded yet instead of one warning per row.
- **Tests changed on purpose.** `test_stage3_failure_diagnosis.sh` case 3 (out of memory twice) now expects each isolate to get two attempts and the stage to continue (it expected a stop with exit 5); `test_run_status.py` expects the step label of the running command ("SPAdes assembly") instead of the raw step name; `test_disk_guard.sh` expects `not attempted (stopped early: disk_space)`. New: `test_resource_adapt.py`, `test_stage3_continues.sh`, `test_stage3_scratch.sh`, `test_slow_step_and_aggregation.sh`, `test_run_status_stages.py`, `test_work_dir.py`, `test_annotation_timeouts_and_readiness.py`.

### Added -- Stop everything: `plasbench stop`, "Stop all PlasBench on this computer" in the Quit dialog and an opt-in `wsl --shutdown` (project lead request, 21 November 2026)
- **`plasbench stop [--all] [--runs] [--windows] [--dry-run] [--yes] [--json] [--wsl-shutdown]`** (`plasbench/stopall.py`): ends every PlasBench window server of this user on this computer that PlasBench itself recorded (`~/.plasbench/ui/server.json`, `servers/*.json`, other UI homes). Each target is verified before it is signalled (live pid, a `plasbench` + `ui` command line, a start time that agrees with the record: a reused pid is skipped and its record removed), asked politely first (the quit route, keeping runs going), then terminated (Windows: `taskkill` without `/F`), and killed only after the grace period (default 10 s) if the same verified process is still there. A program holding a PlasBench port (wslrelay, Docker, anything else) is reported and left alone; never a kill by port number or name pattern; no sudo, other users' processes are never touched, and the command never signals itself. Runs and jobs keep going and are listed unless `--runs` (detached jobs through their recorded groups, terminal-started runs through their run locks, each re-verified; `stopped_by_user` recorded; finished work is kept). `--windows` closes only browser windows carrying a PlasBench server address and the PlasBench app-window profile. `--dry-run` prints what would end and what is skipped and changes nothing; the real command prints the same list and asks (`--yes` skips). Exit 0 / 3 (something could not be ended) / 2 (usage); the `--json` shape is documented in `plasbench/stopall.py`. Every stop is logged to `~/.plasbench/ui/stop.log` and `sessions.jsonl`. Backends are injectable (Linux /proc, macOS ps, Windows PowerShell + taskkill, the Windows side from WSL through interop).
- **Window.** The Quit dialogs gain "Stop all PlasBench on this computer..." (the existing choices and defaults are unchanged). It shows what will end, what keeps going, what is left alone, a red switch "Also stop N running runs/jobs" (off by default, with the consequences) and a button that names the choice ("Stop 2 servers", "Stop 2 servers and 3 runs"). `POST /api/stop/plan` (token, loopback, read-only) returns the plan with a single-use plan id valid for two minutes; `POST /api/stop/run` needs that id, so a reload, a prefetch, a double submit or a stale tab can never stop anything. The server answers first, then stops the others and itself; other servers' windows show "PlasBench has stopped" (the server marks its answers `X-PlasBench-Stopping`). The stale-session bar gets a Stop all... button that shows `plasbench stop --all` with a Copy button.
- **Opt-in `wsl --shutdown`** (only inside WSL, with Windows interop; never the default): "Quit and restart WSL" in the dialog and `plasbench stop --wsl-shutdown --yes`. It lists what it ends (all WSL distributions from `wsl.exe -l -v`, the Docker Desktop engine, every WSL terminal, the runs, this window), is blocked while runs are active unless they are also stopped, needs a typed `SHUT DOWN WSL` and a second danger button, records `wsl_shutdown`, stops the servers and runs first and then launches `wsl --shutdown` from Windows, detached and delayed by 3 s. The real `wsl --shutdown` is never executed by the tests (a fake launcher records the argv).
- **Closing the window is unchanged.** No unload/pagehide handler or beacon exists; window pings stay informational; the server never exits or cancels jobs because no window is open. Guarded by tests.
- **Docs.** USER_GUIDE "Stopping PlasBench: closing the window, Quit, Quit everything, `plasbench stop`" and a troubleshooting entry "Too many windows or servers", FAQ Q66b, README commands row.
- **Tests.** `test/test_stop_all.py`: fake process table with an injected clock (escalation order and grace), pid reuse, ports held by other programs, stale records, runs and jobs, hostile `--windows` command lines, backends, the WSL option (hidden, disabled, blocked, order of operations, fake launcher), CLI flags and exit codes, the routes (token, loopback, read-only plan, plan id replay and expiry, answer before stop), simulated window close against a real in-process server with a fake job, static checks and node tests of the dialog's pure functions, and a real integration test with two real servers, a dummy listener and a fake job.

### Added -- How to report an issue, GitHub issue forms and `plasbench issue-report` (project lead request, 21 November 2026)
- **README "Reporting an issue"** (mirrored in INSTALL.md, the User Guide troubleshooting, the FAQ (Q73), CONTRIBUTING.md and the window's Guides page): where to report, search first, one problem per issue, a title formula, and a checklist of what to send with copy-paste commands for Linux, WSL, Windows PowerShell, macOS, Docker mode and the window: the exact command, the complete error text (how to copy it from each terminal, `2>&1 | tee plasbench-error.log` and its pitfalls, paste or attach), versions, the run's diagnostics commands, which study files to attach, what never to share and a redaction one-liner, a fillable template and three good-versus-poor examples.
- **Issue forms on GitHub** (`.github/ISSUE_TEMPLATE/`): `bug_report.yml` (required: what happened, expected, steps, command, complete error output, version, environment, install method, diagnostics, checklist), `feature_request.yml`, `question.yml`, and `config.yml` with `blank_issues_enabled: false` (every report arrives through a form; Question is the escape hatch) and contact links to the README section, `SUPPORT.md` and `SECURITY.md`. New `SUPPORT.md` and `.github/PULL_REQUEST_TEMPLATE.md`. The forms appear on GitHub once this is on the default branch.
- **`plasbench issue-report`**: one redacted Markdown block (version, install record, computer, WSL/Docker/conda/Python versions, window and installed copies, tools on PATH, free disk, settings changed in `config/local.env`, the latest study's run status, the last N lines (default 60) of the newest run log and of each failed assembler or tool log with the classifier verdict). Read-only, offline unless `--net`, allow-listed environment only, secrets/e-mail/IP/user name/host name removed, capped at 200 KB. Options `--study`, `--out`, `--include-logs`, `--net`, `--hostname`, `--open`, `--title`.
- **Window**: More > Report an issue (also on the Guides page): opens the issue chooser and shows the redacted diagnostics (`GET /api/issue-report`, token-protected, loopback only, one at a time) in a dialog with a Copy button.
- **SECURITY.md** now says what to do when GitHub's private vulnerability reporting is not switched on (it is off for this repository at the time of writing).
- **Tests.** `test/test_issue_report.py`: a redaction table of secret shapes, the environment allow-list, size cap, read-only guarantee, missing docker/conda/wsl, a failing-assembler study, `--out` and exit codes, `--open` URL length, the window route and page, README/forms field parity, YAML validity and link targets.

### Fixed -- the window is unstable: false "program files changed" banner and a "reopen this window" pop-up that keeps coming back (reported on WSL2 with the Edge app window, 0.5.5)
- **False banner (root cause).** `plasbench/data/ui.html` tested the server's api level with `/^__API_LEVEL__$/.test(...)`. `webui.page()` replaces `__API_LEVEL__` with a plain text replace over the WHOLE file, so on a correct server the served code was `/^2$/.test("2")`, which is true: "this server is older than the page" on every load. Restart window and `wsl --shutdown` could never help, and the banner invited more restarts. The check is now `!/^[0-9]+$/.test(...)`. The substitution moved to `windowlife.render_page()`, with an allow-list of where each placeholder may appear.
- **Why CI passed.** Every test of the helper ran on the unreplaced source (node on the pure block, string checks on the file); the served-page test only asserted that no placeholder was left. `test/test_window_stability.py` now renders the page through the real server, asserts the substituted values appear only on the lines that carry a placeholder, and executes the SERVED `serverTooOld` with node (false with the server's meta, true with the raw placeholder). An opt-in real-browser test (`test/test_window_stability_browser.py`, `PLASBENCH_BROWSER_TESTS=1`) loads the window from a real server and asserts no banner.
- **Repeating pop-up (root cause).** `token_ok()` used the header or `?t=` key first and the cookie only when neither was present. After a restart on the same port an older window still open kept sending its old key while the browser's cookie held the new one: refused (403) for ever, and "Trying automatically" reused the same old key. Now ANY presented credential that matches is accepted (header, `?t=` or the port's cookie, each compared in constant time). The cookie stays HttpOnly and SameSite=Strict, and the Host check and the same-origin check on every POST are unchanged, so this is no weaker than accepting the cookie when no header is sent, which the server always did.
- **The page.** A refused key is checked once with a cheap protected route, then without the key header: cookie valid means a silent reload of the bare address (the dead key is dropped, never reused); key and cookie both refused shows ONE persistent non-modal bar ("This window belongs to an older PlasBench session": Close this window / Open the current window / Check again) and stops polling. "PlasBench is not responding" is one dialog created once, with backoff 3 s to 60 s and automatic retries stopped after 10 minutes (Retry now restarts them). Unreachable, key refused and recovered are separate states, each tested under node with a fake fetch.
- **One window.** Each window pings `POST /api/window-ping` (random id) every 10 s; `plasbench ui` and the desktop icon bring the open window to the front ("PlasBench is already open: ...", PowerShell AppActivate from WSL, wmctrl/xdotool on Linux) instead of opening another, and open one only when none is alive. The token-free, rate-limited (once per 10 s), same-origin-only `POST /api/reopen` opens THIS server's own window for a window that lost its key. Restart window keeps the window and the same port: the replacement waits for the old server to release it (it used to hop 8770, 8771, 8770).
- **Diagnostics.** `plasbench ui-state` lists every PlasBench server on the computer (port, pid, version, start time, windows alive; keys never shown), anything else listening on those ports, and warns about extra servers or windows. The stale banner's Details now show what was compared (the page's api level and the server's `api_level`).
- **After upgrading.** Close every PlasBench window, run `plasbench upgrade`, then `plasbench ui` once and `plasbench ui-state`. Docs: USER_GUIDE troubleshooting, FAQ Q66c. Tests: `test/test_window_stability.py`, `test/test_window_stability_browser.py`; `test_ui_connection.py` and `test_stale_false_positive.py` were updated deliberately (probe delays 3 s to 60 s, the wording of the refused-key state, the placeholder now lives in windowlife.py).

### Fixed -- Docker engine failures: stop instead of building for hours (project lead request, 21 November 2026)
- **The failure.** On a production server `plasbench check --yes` in Docker mode pulled the image, got `failed to extract layer ... unpigz: skipping: <stdin>: corrupted -- incomplete deflate data`, classified it as *unknown* and started a local build that ran into `write .../meta.db: read-only file system`; Docker Desktop's own dialog said `dockerd configuration error ... daemon.json is invalid ... fork/exec /usr/local/bin/dockerd: no such file or directory`. The root cause on that machine could not be inspected: PlasBench now diagnoses from the messages.
- **No more wrong fallback.** A local build is offered only when the pull failed because the image is genuinely unavailable (`manifest unknown`/`not found`/`repository does not exist`, `denied`/`unauthorized` for a not-yet-public image with the login hint, a platform mismatch where building natively is the fix). After an engine, disk, storage, corruption, network or unknown error PlasBench stops with the diagnosis and builds nothing.
- **`python/docker_diagnosis.py`.** A table-driven classifier (stdlib, Python 3.9, modelled on `assembler_diagnosis.py`): `diagnose(text, context)` returns cause, confidence, evidence lines, advice, copyable commands, last-resort steps with their consequences, `retryable`, `engine_unhealthy`, `build_ok` and the environment (Docker Desktop on Windows/WSL 2 or macOS, Linux Engine, rootless). It covers corrupted layers, read-only file systems, no space or inodes, a damaged Docker Desktop (`dockerd` missing), the engine not running or not permitted, registry limits, access and manifest errors, TLS (proxy CA, clock), proxy/DNS/network, storage-driver/containerd errors, cgroups, BuildKit (exit 137, ResourceExhausted), platform/QEMU and WSL failures; an unrecognised message is `unknown`, confidence low, with the last 15 lines. Commands that delete or move data are never in the command list and are never run.
- **Engine health pre-flight** (`plasbench/docker_health.py`) before any pull, build or container start: `docker version`, `docker info` (root dir, storage driver, proxies), free space where Docker keeps its data (warn below 10 GB, stop below 2 GB; a build is estimated from the Dockerfile) and a write test (`docker volume create` / `rm`, no network). About 15 seconds, each step with its own timeout, cached 30 s; `PLASBENCH_DOCKER_HEALTH=off` skips it. An unhealthy engine stops the command before any pull or build (exit 20 when only you can fix it).
- **Pull retries.** Retryable failures (network, a layer cut short, TLS handshake) are retried `PLASBENCH_DOCKER_PULL_RETRIES` times (default 2) with growing pauses (`PLASBENCH_DOCKER_PULL_BACKOFF`); the diagnosis is recorded in `run_events.jsonl` and the job result.
- **`plasbench runtime doctor`** (`--json`; exit 0 healthy, 3 problems, 2 usage): PASS/FAIL/NOTE per check with evidence, the environment, versions, root directory, free space, storage driver, the proxies Docker uses and a numbered plan. The Environment card gains **Run health check** (a bounded, token-protected `POST /api/runtime/health`, remembered 30 s; `GET` returns the last result only; nothing runs on page load) with copy buttons for the commands. `runtime check` gains an engine-health step; `runtime use docker` prints a health note.
- **Docs.** INSTALL.md "Docker troubleshooting" (error text, meaning, safe steps per environment), USER_GUIDE "Docker health", FAQ Q72. Tests: `test/test_docker_diagnosis.py`, `test/test_docker_health.py` (a scripted fake `docker`, also as a real executable on PATH on Linux), and the real-Docker end-to-end test now runs `runtime doctor` and the volume write test against the CI runner's engine.

### Added -- Windows shells in the Terminal tab, from a WSL window (project lead request, 21 November 2026)
- **Terminal shell list.** On a window running inside WSL the Terminal now offers, besides the Ubuntu shell (labelled with the distribution, e.g. "Ubuntu-24.04 (Bash)", still the default): **Windows PowerShell** (`pwsh.exe` when installed), **Windows Command Prompt (cmd)** and **Git Bash (Windows)**; greyed with the reason when WSL interop is off. A native Windows window gains **Command Prompt (cmd)** (order: each Ubuntu, Git Bash, PowerShell, cmd). Linux and macOS are unchanged (login shell, `pwsh`). The list is probed once in the background (`loadcache`), never on page load.
- **Running them.** The folder is translated with `wslpath -w` (an Ubuntu folder is a `\wsl.localhost` path; Command Prompt enters it with `pushd`, with a one-time notice); `plasbench` is a shim in each shell that calls back into Ubuntu (`wsl.exe -e`; a temporary `plasbench.cmd` removed after each command); PowerShell commands travel as `-EncodedCommand`, Command Prompt gets a raw command line; output is read as UTF-8, UTF-16 or the old code page, with terminal escape codes removed; a timeout or cancel stops the Windows process tree with `taskkill.exe /T /F`; each shell has its own history and prompt.
- **Fixed.** PowerShell single-quote escaping now also doubles the typographic quotes PowerShell treats as quotes; a PowerShell command run from a WSL window returns the exit code of a failed program.
- **Tests and docs.** `test/test_terminal_shells.py` (table-driven lists, hostile quoting, shims, kill path, decoding, page); user guide "The Terminal tab: which shells, and why"; FAQ Q71.

### Fixed
- **Fixed: the window could terminate itself.** Cancelling a job record that names the window's own process id (or its own process group) signalled that process; `Jobs._kill` and `kill_group` now never signal their own process or group. This was the cause of `test_job_survival.py` being killed with exit 143 once in a while in CI (a test-only record naming the test's own pid reached the shared job index through a background save, and the final tidy-up cancelled it); the test now uses a helper process for that record and asserts that no signal is sent to its own process or group.

### Fixed -- tool installs in Docker mode (production failure, 21 November 2026)
- **Installs go to the extras folder, never into the image.** `plasbench check --yes` / `install-tools` in a container solved into `/opt/conda/envs/plasbench`, which the host user cannot write: `Could not open lockfile ... conda-meta.lock`, `Permission denied` while unlinking packages, and a failed `mv` of the MOB-suite database. Now one overlay environment is created fresh (own solve, no inherited pins) at `<extras>/envs/extras`, with `MAMBA_ROOT_PREFIX`, `CONDA_PKGS_DIRS` and `CONDA_ENVS_PATH` inside the extras folder; PATH in every container is `extras/bin`, the image's tools, then the extras environment. Source-pinned installs build under the extras folder too.
- **Fail fast on a read-only prefix.** Before any solver runs, a prefix or package cache that cannot be written stops the install within a second with one message (the path it tried to write, and the fix); `python/install_diagnosis.py` classifies the solver's permission errors in the style of `assembler_diagnosis.py`. A failed profile no longer cascades: the rest of a list (and `check --yes`) is not attempted against the same prefix, `check --yes` installs each profile at most once per invocation ("not retrying X"), prints a summary (OK / FAILED / MANUAL) and exits 1 when a requested install failed. The useless ERR-trap line about `return "$rc"` is replaced by a message naming the profile.
- **MOB-suite database.** It is never moved out of a read-only folder; inside a container it is used from the mounted database folder through `-d`, the check reports `[ok]` only when all four files exist, and a swallowed `mv` error can no longer be followed by `[ok]`.
- **Heartbeats never fail the command they watch.** `proc_stats` returned 127 when the image had no `ps`, which aborted `install_tools.sh` under `set -e`; it now falls back to `/proc`, says "process figures unavailable" when it has nothing, and the image installs `procps-ng`.
- **Container noise.** Inside a container the WSL notes and the "could not measure the Windows drive" warning are not printed; the container's cgroup limits are reported with where to change them (Docker Desktop Settings > Resources); the Docker line of `plasbench check` no longer suggests installing Docker inside a container. The pull/build heartbeat prints once a minute, not twice.
- **Tests.** `test/test_docker_extras.sh`, `test/test_docker_extras.py` and `test/test_docker_extras_e2e.py` (real Docker in CI: a root-owned environment, a non-root user, the real `install-tools jq`, a second container, the image's conda-meta unchanged; the pre-fix failure is demonstrated).

### Added -- an installing toast (project lead request, 20 November 2026)
- **Installation in progress, on every page.** While any install, pull, build or update runs (`install-tools`, `tools install`, `install-conda`, `runtime pull|build`, `check --yes` for tools and databases, `upgrade`) a card in the toast area shows what is installing, the elapsed time and the latest log line, with **View log**, **Cancel** (a designed confirm dialog) and **Hide** (a chip with a spinner and a count in the top bar). It appears the moment the button is clicked and is drawn from the job list, so it survives a reload, a second window and a server restart. It turns to *Waiting for you*, *Consent needed*, *Manual step needed*, *Stalled?*, *Failed* (stays until dismissed) or *Done* (about 8 s), combines concurrent installs into one card, and a *Finished while you were away* note appears once for installs that ended while the window was closed.
- **Server.** `plasbench/jobs_labels.py` is the one place that decides which jobs are installs; `/api/jobs` entries gain `is_install`, `install_label`, `install_tools`, `install_kind`, `last_line` and `installed_version` (additive). `test/test_install_toast.py` covers it; `test/test_install_toast_browser.py` runs it in a real browser (opt-in).

### Added -- update PlasBench from the window, and install from a downloaded release file (project lead request, 20 November 2026)
- **Updates card** (Set up this computer; a dot on the top bar's More button opens it). **Check for updates** shows the installed and latest version, the release date, the first lines of the release notes (plain text) and whether the release is an upgrade, the same or older (an older release is never offered silently); the answer is cached with the time it was checked. A background check runs when the window starts and at most once a day (a thread, never on the page-load path), only with the new setting `UPDATE_CHECK=auto` (default; `off` stops it) and never with `PLASBENCH_OFFLINE=1`; only GitHub's public release list is asked.
- **Download and install** (a consent dialog lists the version change, the file and its size, the source, the checksum check, the folder, what is kept and the restart) runs `plasbench upgrade` as a job with a live log and six announced phases, then offers **Restart window** (the stale-window machinery). It is refused while a run or job is active unless the person chooses **Update anyway**, and never while another update runs. Failures are classified (offline, checksum, disk, permission, conda, wrong file, lock) with the next step and whether anything was changed.
- **Install from a file I already downloaded** (native Browse or a pasted path; `plasbench-<version>.tar.gz`, `.sha256` beside it used when present) runs `plasbench upgrade --archive FILE`; no internet.
- **`plasbench upgrade` gains** `--check-only`, `--version X.Y.Z`, `--archive FILE` and `--rollback`. update.sh verifies the checksum, the archive's file names (nothing outside `plasbench-<version>/`) and that the content is the version in the file name before replacing anything; downloads use https only from github.com, with a size limit (`PLASBENCH_UPDATE_MAX_MB`, 1024); a lock allows one update at a time; it checks free disk space first; it saves the replaced release in `.plasbench-rollback/` so `--rollback` can go back.
- **Routes** (token-protected): `GET /api/updates`, `POST /api/updates/check`, `POST /api/updates/archive`, `POST /api/updates/install`. The old `GET /api/update-check` remains.
- **Docs.** README and INSTALL.md: "I already downloaded the release file" (where to get the file and its checksum, checking it on Linux, WSL and Windows PowerShell, `install_latest.sh --archive`, offline notes, upgrading later, errors); the user guide's "Updating PlasBench from the window"; FAQ Q70. `test/test_readme_install_paths.py` keeps the README command identical to the installer's usage text.
- **Tests.** `test/test_updates.py` (a fake GitHub: newer, same, older, malformed, rate-limited, offline; plans, refusals, phases, failure classes, routes, page) and `test/test_upgrade_e2e.sh` (update.sh with fake release tarballs: `--check-only`, `--archive`, `--rollback`, `--version`, and refusals that leave every installed file unchanged). Not verified: a real release download from the window, a real browser, a real WSL or conda upgrade.

### Fixed

- Docker "Permission needed" told the truth about the window's own process: after `sudo usermod -aG docker $USER` the already-running window still gets `permission denied` on `/var/run/docker.sock` (a process keeps the groups it started with). PlasBench now compares the account's groups (`/etc/group`) with this process's and reports a distinct state `permission_group_not_applied` ("You are in the docker group, but this window started before that, so it cannot use it yet. Restart the window from a terminal where the group applies (newgrp docker, then plasbench ui) or run wsl --shutdown in Windows PowerShell and reopen Ubuntu.") with a **Restart window** button; the restart relaunches through `sg docker -c "exec ..."` (each word shell-quoted) only when needed, and falls back to the manual instructions without `sg`. Users who are not yet members keep the plain "add yourself to the group" state.
- `plasbench install-tools docker` no longer reports *Docker state: Not installed* right after winget installed Docker Desktop, and no longer waits 90 seconds for an engine that cannot answer until Docker Desktop is started. New states told apart from the Windows side (also from WSL 2): `installed_windows_not_running`, `desktop_running_engine_down`, `engine_up_wsl_integration_off`; *Not installed* is left for when nothing is found. Right after the install it says *Docker Desktop was installed on Windows (version X). It is not running yet.* and exits 20 at once; it polls the engine (default 90 s, `--wait SECONDS`) only where Docker Desktop is running, with a progress line every 10 s.

### Added

- `plasbench install-tools docker --start` starts Docker Desktop (`powershell.exe -NoProfile -Command Start-Process -FilePath '<Docker Desktop.exe>'`, an argument list) and polls the engine; `--open-integration` opens Docker Desktop's WSL integration settings and checks every 5 s for up to 3 min. PlasBench never accepts the licence, never edits Docker Desktop's settings and never clicks in its window.
- Read-only Windows-side evidence: `Docker Desktop.exe` / `docker.exe` files, `tasklist.exe`, `winget list`, `docker.exe info` and `settings-store.json` (`IntegratedWslDistros`, licence record). `plasbench runtime check`, `plasbench check` and the window use the same detector.
- The Tools page Docker card shows the four stages as a checklist (hover for the evidence) and one primary button for the next action (Install Docker, Start Docker Desktop, Open WSL integration settings, I enabled it, Re-check); the Environment card offers the same Start and Open actions.

### CI
- **CI: layer cache, sharded tests, cancelled superseded runs.** The container job caches its Docker layers in the GitHub Actions cache (scope `ci-container`, `mode=max`), so the conda layers are rebuilt only when the lock files change. The test suite runs as four parallel shards per Python version (`PB_SHARD=i PB_SHARDS=4 bash test/run_tests.sh`; weights in `test/shard_weights.tsv`, proved to cover every test exactly once by `test/test_shard_selection.py`); shellcheck runs once, and install, demo, compileall, build and twine run in a `checks (3.x)` job. The check names `test (3.9)`, `test (3.11)`, `test (3.13)` and `container` are kept: each `test (3.x)` is an aggregate that passes only if all four shards and the checks job of that version passed. A new push to a pull request cancels that PR's older CI run; runs on main are never cancelled. `release.yml` is unchanged (its image build stays uncached so a release is built from scratch).
- **CI: faster suite.** Three download tests no longer wait out real retry backoffs (`NETWORK_RETRY_DELAY_SECONDS=0` in `test_download_parallel.sh` and `test_simulated_download_stage.sh`, `PLASBENCH_RETRY_SLEEP=0` and the new `ENA_RETRY_DELAY_SECONDS=0` in `test_download_gate_and_prefetch.sh`; the first two knobs already existed, `ENA_RETRY_DELAY_SECONDS` (default 15, the wait before ENA retry n is n times it) is new in `python/fetch_ena_reads.py` and changes nothing by default, and the retry counts the tests assert are unchanged), which cut about 420 s of the suite; the suite now runs as five shards per Python version.

## [0.5.5] - 2026-11-20
Summary. Nothing in this release changes a score, a ranking or a threshold. Three groups of changes:
- **Docker.** Install Docker from the tools setup (`plasbench install-tools docker`, and a Docker card in the window): it detects the computer and the Docker state and installs with `winget` (Windows, and WSL 2 through the Windows side) or `brew` (macOS) only after consent; everything else (the Docker Desktop licence, first launch, WSL integration, the sudo script for Linux) is handed to you with a copyable step, and PlasBench never runs sudo. Choose where the tools run on *Set up this computer*: Conda (default) or Docker (`plasbench runtime status|use|check|pull|build`, `plasbench run --runtime`). The image is pulled, or built locally from the Dockerfile after consent; missing tools and databases are installed into persistent storage mounted into every container; every folder is mounted at the same absolute path; the runtime, image and Docker version are recorded in the manifest and the report. Limits: the per-run wizard choice of runtime is not wired (use `--runtime` on the command line), a derived image for `--with-tools` is not implemented, and the time and size of building the image and of databases are not measured.
- **Runs.** The resource pre-flight no longer blocks a run that can start: an honest probe of Ubuntu's virtual disk under WSL with its evidence, a sampled read-size estimate, only the working set blocks a start, a whole cohort larger than the free space is a warning with a `--max-isolates` suggestion, and a rolling disk guard stops the run cleanly before each isolate that no longer fits so the same command resumes.
- **Window.** A quieter window: explanations moved from the pages to the green ? help (hover, keyboard focus or tap), while warnings, errors, states and required decisions stay visible; page heads follow one pattern; the left list follows the workflow order; the top bar is slimmer, with Help, Reload and the theme in a More menu; on a phone there is no sideways scrolling and touch targets are 40 px. A test checks that all controls are kept and keeps a word budget per page. The explanations are summarised in USER_GUIDE "The window at a glance" and FAQ Q20e.
- **Window: a cleaner, quieter UI before release.** Explanations moved off the pages into the green **?** tooltips (hover, keyboard focus or tap; Escape closes; kept on screen); the text lives in `plasbench/ui_help.py` (`PAGE`, sent as `page_help`). Pages show a title, one line of purpose and the controls; warnings, errors, states and required decisions stay visible. The left list follows the workflow (Set up, Benchmark, Results, Tools & rules, Advanced, Settings & help); the top bar keeps Panel, the internet indicator, Console and Quit, with Help, Reload and the theme in a More menu; the phone layout no longer scrolls sideways and touch targets are 40 px. `test/test_ui_cleanup.py` keeps a word budget per page, checks that every help id exists and that no control was lost; `test/test_ui_cleanup_browser.py` (opt-in) checks the tooltip on hover, focus and tap in a real browser. See docs/USER_GUIDE.md "The window at a glance" and FAQ Q20e.
- **Docker in the tools setup.** `plasbench install-tools docker [--yes] [--dry-run] [--hello-world]` and a *Docker* card in the window (Tools page, Workflow view under *Check and install*, and *Install Docker first* in the folder chooser and Settings when *Run in Docker instead* is not available). It detects the computer (native Windows, WSL 2, macOS, Linux by package manager, inside a container) and the Docker state (not installed, daemon stopped, permission needed, WSL integration off, Docker Desktop not running, ready) with a precise diagnosis and next step. Where a user-level process may, it installs: `winget install -e --id Docker.DockerDesktop` (Windows, and WSL 2 through the Windows side) or `brew install --cask docker-desktop` (macOS), only after consent, and the operating system shows its own approval prompt. Everything else is handed to the user: the Docker Desktop licence (PlasBench cannot accept it), first launch, WSL integration, and a copyable sudo script per distro family from docs.docker.com with a signing-key check for Linux and Docker Engine inside WSL. PlasBench never runs sudo, never takes an administrator password and never pipes a script to a shell. Exit codes: 0 verified working, 20 handed to you (shown as *Waiting for you to finish in ...* with a **Re-check** button), 21 consent needed, 1 failed. The verified version and context are recorded for `plasbench check` and the run manifest (`container_engine`); `scripts/docker_run.sh` prints the same diagnosis when Docker is not ready. New netcheck services `winget` and `brew`. Tests: `test/test_docker_setup.py`, `test/test_docker_install.sh`. See INSTALL.md, "Installing Docker".

### Added -- choose where the tools run: Conda or Docker (project lead request, 20 November 2026)
- **Environment card.** Set up this computer has an Environment card at the top: Conda or Docker, the state of each (conda environment and tool counts; Docker not installed, stopped, permission needed, WSL integration off or ready, the image, its size and version match), what each means, and the buttons Use Docker (a consent dialog that lists the image, the mounts and that conda stays), Use Conda, Pull / update the image, Build the image, Test Docker setup, Make everything ready and Install Docker first. Docker is disabled with the reason, never hidden; the run wizard has the per-run choice. Routes: GET /api/runtime, POST /api/runtime/use, test, pull, ready (the pull, build and ready actions are jobs, gated on the internet).
- **Settings and command.** PLASBENCH_RUNTIME (conda or docker), PLASBENCH_DOCKER_IMAGE (default: the published image of this version, never latest), PLASBENCH_DOCKER_PULL (missing, always, never), PLASBENCH_DOCKER_EXTRA; `plasbench run --runtime docker|conda`; `plasbench runtime status|use|check|pull|build`.
- **How it works.** The window stays on the computer. In Docker mode `run`, `report`, `check`, `install-tools` and `tools install` start `docker run --rm` (plasbench/docker_runtime.py; arguments only, no shell strings) with every needed folder mounted at the same absolute path (native Windows maps D:\x to /mnt/d/x; UNC shares are refused), `--user` so files are not root-owned, CPU and memory limits, a container named plasbench-<job id> that Cancel stops, and the container's exit code returned unchanged. Conda mode is unchanged.
- **Build the image when it is missing.** Present locally, else pulled, else built from the Dockerfile after consent (`plasbench runtime build [--yes] [--rebuild]`), with a log, a heartbeat, a classified failure (disk, name lookup, registry, platform, failing step) and a version check after the build. Building needs the internet, several GB and a long time (not measured).
- **Tools and databases in Docker mode.** Missing tools and databases are installed inside a container into a persistent folder mounted into every container (the image is never changed) and put on PATH; databases use the shared database folder. Manual steps stay exit 20.
- **Honest records.** The study record and run_manifest.json record the runtime, image, whether it was pulled or built here, the Docker version, the mounts and the extra tools; the report's Run metadata says where the tools ran.
- **Tests.** test/test_docker_runtime.py (fake Docker) and test/test_docker_runtime_e2e.py (real Docker in CI: a real build, identical-path mounts, ownership, persistent extras, exit codes, cancel; prints n/a where Docker cannot be used).
- **Limits.** Real bioconda installs inside the container are exercised only with a fake tool; the Windows and WSL2 paths are tested with fakes.

### Fixed -- the new resource check blocked a run that could start (project lead report, 20 November 2026)
- **What happened.** `plasbench run --cohort public-v4 ...` (7,227 isolates, no `--max-isolates`) under WSL stopped in stage 0 with exit 6: "only 1519.6 GB is free ... 21897.8 GB estimated" and "the drive holding Ubuntu's virtual disk (C:) has only 0.3 GB free", under a headline "NOT ENOUGH RESOURCES" that read as a memory verdict (memory was fine: 7.0 GB available, 5 GB budget). The whole-cohort figure came from a typical isolate (3 GB x 7,227) because no reads were on disk yet, and a figure that only a long run could ever reach was treated as a block.
- **Policy.** Only what cannot even START is a block: the working set (peak per isolate x isolates in flight) must fit. A whole cohort that will not fit is a warning: "this run will fill the drive after about N isolates", with a `--max-isolates` to use. A rolling guard before each isolate's download (stage 1) and assembly (stage 3) stops the run cleanly with exit 6 when the next isolate no longer fits plus a reserve (`PLASBENCH_DISK_RESERVE_GB`, default 5); finished isolates are kept and the same command resumes. `PLASBENCH_SKIP_DISK_CHECK=1` turns the check and the guard off.
- **Better estimate.** Reads sizes come, in order, from the reads on disk, the cohort lock's base counts, the mean of up to 20 isolates whose size ENA reports (cached in the study folder, stage 0 only), else a typical 0.3 GB read set, printed as "NOT measured" with low confidence. Peak and kept (reads, trimmed reads and the assembler folder stay on disk) are separate figures; the factors (8x working files, 3x assembler folder) are assumptions and are printed as such.
- **Ubuntu's virtual disk, with evidence.** The Windows drive under Ubuntu's disk is found for the distribution this process runs in (exact `WSL_DISTRO_NAME`, never docker-desktop) and its free BYTES are read; any lookup or parse problem gives "unknown", never a number. The message prints the distribution, the ext4.vhdx path, the volume and the bytes, and the command to check it yourself (`powershell.exe -NoProfile -Command "(Get-PSDrive C).Free/1GB"`); `plasbench picker-check` and `python3 python/preflight_resources.py vdisk` print the same. What blocks depends on where the folders are: on a mounted Windows drive only a 2 GB floor (`PLASBENCH_VDISK_MIN_GB`) blocks and under 10 GB warns; on Ubuntu's own disk that drive's free space is the limit. A `/mnt/<x>` folder that is not a real mount is named as Ubuntu's own disk, with the mount command (never run for you).
- **Honest message.** One block: headline (cannot start / can start), Measured, Needed (working set vs whole cohort, measured vs estimated, the assumption) and the three most useful next steps; the memory and thread rules that were applied are printed ("memory: 5 GB assembler budget <= 7.0 GB available: ok").
- **Changed on purpose from PR #128's tests.** The estimate adds 0.33 GB per isolate for the reference, raw reads and results; "under twice the estimate" is no longer a warning (replaced by the working-set and whole-run rules); a whole cohort over the free space is a warning, not FAIL; the Windows-drive message now reads "the Windows drive C: holding Ubuntu's virtual disk"; the memory warning now starts "memory:" and names MEMORY_GB.
- **Not verified here.** The WSL probes could not be run against a real WSL; the recorded outputs in `test/test_preflight_resources.py` are written from knowledge of the formats.

## [0.5.4] - 2026-11-20
Summary. Nothing in this release changes a score, a ranking or a threshold.
- **Window.** The folder window now opens under WSL: `powershell.exe` is found by absolute path when PATH does not have it, the dialog script travels as a short unpacker or a file instead of a very long command line, there are fallbacks when Windows PowerShell is restricted, the window is brought to the front, and the page is told when it opened. When it cannot open, the page says why and offers the built-in browser. `plasbench picker-check` and Settings > Test the folder window show each step. In Docker, Browse uses the built-in browser rooted at the mounted folders and *Add another folder* writes the `docker run -v` command; *Run in Docker instead* shows a copyable command only (it does not start anything).
- **Install and update.** The older-version banner appears only when the loaded code really differs (content hashes of the loaded modules); two installs of PlasBench are named, with the fix command; Details shows the evidence and the banner can be dismissed for a server run. `plasbench ui` replaces an older running window. `plasbench upgrade` verifies the installed copy, repairs it, and exits 4 with the command if it cannot. New `plasbench ui-state`. The PlasBench folder is found from outside it (`~/.plasbench/install.json` and others), and an optional `~/.local/bin/plasbench` launcher is written.

### Fixed -- Browse did not open the folder window under WSL, and nothing said why (project lead report, 19 November 2026)
- **Why it failed.** The dialog script was about 11,000 characters and went through `powershell.exe` as a 29,000-character `-EncodedCommand`, within a few percent of the Windows command-line limit (32,767) and
  far above the 8,191 that some launchers stop at; `powershell.exe` was found only on PATH (WSL with `appendWindowsPath=false`, a conda environment or `interop` switched off found nothing and gave a bare "not found");
  a PowerShell that could not run `Add-Type` (company policy, Constrained Language Mode) ended in a blank error; the owner window sat at -32000, and a window started from WSL could open behind the browser;
  the page waited with "Waiting for the folder window..." and could not tell a window that was starting from one that never would. Each of these is now handled and reported.
- **Command line.** The script travels as a short ASCII unpacker (about 5,400 characters), else a `.ps1` file in the Windows temp folder, else on standard input; a script file keeps unicode and spaces.
- **Finding PowerShell.** The override, PATH, `/mnt/c/Windows/System32/WindowsPowerShell/v1.0`, `pwsh.exe`, any `/mnt/<drive>/Windows`, and `%SystemRoot%` asked of `cmd.exe`; `/etc/wsl.conf` and
  `/proc/sys/fs/binfmt_misc/WSLInterop` are read, and the reason names exactly what was found.
- **Fallbacks.** Explorer-style dialog, then `FolderBrowserDialog`, then `Shell.Application`, then a clear error that makes the page offer the built-in browser; a locked-down PowerShell is named as such.
- **In front.** A top-most invisible owner centred on the screen, the Alt-key and thread-input trick, `SetForegroundWindow`, a flashing taskbar button as the last resort; the script says `PB_OPENED` when the window exists.
- **The page never does nothing.** No "opened" signal within 8 seconds, an error, a lost server or an unknown job opens a dialog with the reason, **Why?**, **Copy diagnostics**, **Keep waiting** and
  **Use the built-in browser**; the built-in browser shows the reason with Why? as well; an unavailable window is looked at again after 15 seconds so a fix needs no reload.
- **Loopback rule.** Loopback, and under WSL2 the Windows host a localhost-forwarded browser can be seen as (the VM's default gateway); a Docker bridge address is not accepted.

### Added -- `plasbench picker-check`, Test the folder window, and Docker (same report)
- **`plasbench picker-check`** (`--interactive`, `--seconds`, `--json`) and Settings > **Test the folder window**: PASS or FAIL per step with the exact error (environment, WSL interop, which `powershell.exe`, a
  minimal script, `Add-Type`, the route the script takes, the older windows, the real window opened and closed after two seconds, front or flashing, the Windows-to-Linux path), ending with what Browse will do.
- **Docker.** Detected from `PLASBENCH_IN_DOCKER`, `/.dockerenv`, cgroup v1 and v2: no desktop folder window by nature, so Browse is the built-in browser rooted at the mounts read from
  `/proc/self/mountinfo` with a banner that other folders are not visible, and **Add another folder** writes the `docker run -v` / compose snippet (Windows, WSL, spaces and unicode handled, a UNC share refused),
  never run. From a window on the computer, **Run in Docker instead** is offered only when `docker info` answers (background probe) and `scripts/docker_run.sh` exists; it shows and copies the command and
  starts nothing (the window listens on 127.0.0.1 only and the image's command is the command line). `scripts/docker_run.sh` takes `PLASBENCH_DATA_DIR`.
- **Tests.** `test/test_picker_diagnostics.py` (about 180 checks; WSL and Docker with fakes; on Windows the real PowerShell route, the temp-file and stdin routes, and a real folder window found with UI Automation,
  closed with WM_CLOSE and reported as cancelled) and `test/test_picker_ui_browser.py` (opt-in, real browser: unavailable, Docker, and on Windows the real window).
### Fixed -- the "older version than the page" banner no longer cries wolf
- **Stale means the loaded code really differs.** The window judged itself by the size and mtime of every `plasbench/*.py`; a touched file with the same content, a module it never imported, a cache or a copy made by a sync tool counted. It now records a SHA-256 of each module it has imported and compares content (cached by size and mtime), plus the version in the package it runs from. `ui.html` is no longer part of it; the page carries an api level (`meta plasbench-api-level`), and a server that leaves that placeholder unreplaced is certainly older than the page.
- **Two installs are told apart from a stale window.** A copy in the plasbench environment (`pip install --no-deps .`) next to a different version in the PlasBench folder is reported as `two_installs` with the install command: Restart window cannot fix it, so it is not offered. `GET /api/server-state` gains `kind`, `running_version/path`, `project_root_version/path`, `changed_modules`, `fix_command`, `server {pid, port, started_at}`, `api_level`.
- **A second `plasbench ui` (or the icon) replaces a window older than the command** instead of reusing it (which brought the same old window, and its banner, straight back); runs keep going. Restart now starts the package folder the old server ran from, not whatever `-m plasbench` finds in the current folder.
- **Banner.** Shown only when the server says stale; Details carries versions, paths, pid and port and the changed modules with truncated hashes; "Dismiss for this server run" is keyed by start time, pid and kind.
- **`plasbench upgrade` verifies the install** (the Python's `plasbench` against the folder's version), repairs an old installed copy with `pip install --no-deps`, and records the folder. Cause inferred from the code (not reproduced on the reporter's WSL machine): an older installed copy or window left running after an upgrade.

### Added -- `plasbench ui-state`, finding the PlasBench folder from anywhere, a launcher
- `plasbench ui-state [--json]` prints the evidence behind the banner (running version and folder, every copy of `plasbench` on `sys.path` and in the conda environments next to this Python, `pip` metadata, the PlasBench folder and how it was found, install record, the running window's state).
- The PlasBench folder is found from `--project-root`, `PLASBENCH_HOME`, the current folder or a parent, `~/.plasbench/install.json`, the folder the program was imported from, then `~/PlasBench`; the one used is named when it is not the current folder, and a missing folder gives a short error with three fixes instead of the command list.
- `install.sh` and `plasbench upgrade` write `~/.local/bin/plasbench` (marker comment, never over a foreign file, `PLASBENCH_NO_LAUNCHER=1` to skip) so `plasbench` works outside the conda environment.
- New `plasbench/roots.py`; tests: `test/test_stale_false_positive.py`.

## [0.5.3] - 2026-11-19
Summary. Nothing in this release changes a score, a ranking or a threshold.
- **Window.** Every Browse button opens the computer's own folder window (Explorer on Windows and WSL, Finder, zenity/kdialog/yad) with the built-in browser as fallback; a window that is older than the files on disk shows a banner with Restart window and Reload page (clear cache).
- **Tools.** Missing tools install automatically, with consent, from pinned commits in isolated environments; exit 20 (manual step) and 21 (consent needed) are information, never an error; every install profile is proved on a clean Linux runner in CI; add-your-tool is tested end to end, with a new `plasbench tools remove NAME` and fixes found on the way.
- **Runs.** Stage 3 says why an assembler failed and stops early when the cause belongs to the machine; a resource check runs before stages 0, 2 and 3; finished reference annotations are cached.
- **Stage 3 says why an assembly failed, and the run says it too.** A production run (`public-v4`, WSL) stopped with "SPAdes failed ... see logs/<sample>.spades.log" three seconds after each assembly began, and nothing said why. New `python/assembler_diagnosis.py` reads the assembler's log and names the cause (disk full, out of memory, SPAdes memory limit, too many threads, illegal instruction, segmentation fault, a broken Python or distutils, truncated or corrupt reads, mismatched mates, k-mer longer than the reads, empty reads, missing or read-only files, a stale output folder, a missing tool, a network failure, or "not recognised" with the last 15 lines: never guessed), with its evidence line, confidence and advice. Stage 3 prints one block per failed isolate, records `cause` and `advice` as two new columns at the end of `assembly_status.tsv` (old readers and old files still work), emits `assembly_failed` run events, and stops at the first isolate (exit code 5, the rest recorded as "not attempted") when the cause belongs to the computer and would repeat for every isolate. Out of memory is retried once with fewer threads and a budget that fits the free memory (`ASSEMBLER_AUTO_RETRY=0` turns it off); a stale output folder of that isolate is removed and retried once; damaged reads are re-verified and given the exact re-download command; never more than one retry. `plasbench status` / `diagnose` and the window's run panel show the cause and advice.
- **Resource check before stages 0, 2 and 3.** New `python/preflight_resources.py`: free disk on the study, data and temporary folders against an estimate (printed as one) of what the isolates still to do will write, and under WSL the Windows drive holding Ubuntu's virtual disk; memory against the assembler budget; `THREADS` above the CPUs the process may really use (affinity, container quota, WSL processors) is lowered to them with the decision printed (`CAP_THREADS_TO_CPUS=0` keeps it); writable folders; cloud-synced and `/mnt` folders flagged. One compact "Resources check: ok / warnings" block in stage 0; too little disk stops with exit code 6 (`PLASBENCH_SKIP_DISK_CHECK=1` overrides).
- **Stage 2 annotation.** Finished reference annotations are kept in `ANNOTATION_CACHE_DIR` (default `<data>/.annotation_cache`), keyed by the reference's SHA-256 and the callers' versions and databases, and reused by a later study of the same isolate; the table is byte-identical to a fresh one and the provenance file says it was reused. A line per annotation caller says when it finished and which are still running. Nothing that is computed changed.

### Added -- every tool install is proved on Linux, and the add-your-tool path is tested end to end (project lead request, 19 November 2026)
- **Tool installation proof.** `.github/workflows/tool-install-proof.yml` (weekly, and on request; never on a pull request) installs every profile of `env/install_tools.sh` on a clean Linux runner with the project's own commands (`env/bootstrap_conda.sh`, then `plasbench install-tools PROFILE --yes`), runs each profile's verification (`config/install_proof.json` plus the registry's `verify_command`), uploads a JSON result per profile and one table of all of them. A profile that cannot be installed automatically (plsmd, ppr-meta) must exit 20 with its reason and is shown as expected-manual. A second job runs the installed tools on a real plasmid through stages 3 to 6 (`test/real_run_smoke.sh`). `docs/TOOL_INSTALL_AUDIT.md` has a *CI proof* column with the run and date.
- **What the proof found and fixed.** gplas2 installed but `gplas` could not import its package (upstream ships no `__init__.py`; the wrapper now sets `PYTHONPATH`); PLASMe's PyTorch libraries need an executable stack that recent glibc refuses (the installer clears that flag, as `execstack -c` does); Nextflow used the runner's own `JAVA_HOME` instead of the environment's Java (the wrapper sets it); the registry verified `RFPlasmid` and `python plasbin_flow.py`, which are not the commands the tools install, and bioconda's old `gplas` installs `gplas.sh`.
- **Add your own tool, tested end to end.** `test/test_add_tool_e2e.sh` and `.py` run the whole user path against the real code with tiny fake tools: every task and format, `format = auto` (ambiguity is an error), several formats, local copy and link, https URLs served from a local server (right, wrong and missing sha256; http, file and credential URLs; zip-slip; symlink escape; size cap; a decompression bomb), a git source at a pinned commit, script, conda, pip and none installs with a fake conda, the command line, the window routes, and stages 4, 5 and 6 on a small cohort.
- **`plasbench tools remove NAME`**, the window's *Remove* button and `POST /api/usertools/remove` delete a tool you added (never a built-in or a shipped example).

### Fixed -- found by the new add-your-tool tests
- `plasbench tools add` of the folder that already is the installed copy deleted it and then failed; it is now a no-op, and a copy is staged and swapped in so a failed copy keeps the old tool.
- Stage 0 reported a url/local tool whose source was never fetched as `[ok]`; it is now `[MISS]` with the install command (`user_tools.py source-status`). Stage 4 now prints a warning when it skips such a tool, not only a status row.
- **Window updated while open.** The server records its version and program files when it starts; `GET /api/server-state` (key required, cached, starts nothing) says whether the files on disk are newer. The page shows a banner with **Restart window**, **Reload page (clear cache)** and Why?, turns any `no such API: X` into "This window is running an older version of PlasBench than the page" (the original under Details), and compares its own version (`plasbench-page-version`) with the server's at once. `POST /api/server/restart` starts a replacement server and then lets the old one exit like Quit and keep running; runs are detached and are not touched. Where a restart is refused the dialog gives the manual steps. The page is served `no-cache` with an ETag; `/api` stays `no-store`.

- **Browse opens the computer's own folder window.** Every Browse / Choose a folder button now opens the real Explorer-style dialog (Windows, and WSL through `powershell.exe`; Finder on macOS; zenity, kdialog or yad on Linux) with every drive, USB stick and network location, and the chosen folder is converted for Ubuntu (`D:\x` to `/mnt/d/x`) and checked. Routes `/api/native-picker/{capabilities,open,status,cancel,front}` (token and loopback only, one dialog at a time, a timeout or Cancel kills the process); `plasbench/native_picker.py`. Where no desktop window exists the page says why and uses the built-in browser. Open in Explorer sits next to every path field, and pasted Explorer paths (Copy as path, the address bar, `file:///`, `This PC\Data (D:)\x`) are cleaned.
- **Built-in folder browser.** Lists every Windows drive (USB, network, not mounted, no disk) with its real size and free space from Windows and a Copy button for the exact `mount -t drvfs` command; fixes the false capacity (an empty `/mnt/e` folder reported Ubuntu's own virtual disk); adds Desktop, Documents, Downloads, recent folders, Back, Forward, Refresh, filter, sort, hidden files and keyboard keys. The computer card and the chooser read one drive list.

### Fixed -- tools are installed when you run, exit 20 is not an error (project lead report, 19 November 2026)
- **Exit 20 and 21 are information everywhere.** `plasbench install-tools gplas2 --yes` ended with "ERROR: the command stopped: failed with exit code 20". Every wrapper (the window's job console and state, the terminal page, `scripts/lib.sh`'s error trap and `explain_exit`) now treats 20 (a manual step, nothing failed) and new 21 (consent needed, nothing changed) as information, whatever command returned them. `test/test_exit20_wrappers.py` runs a fake command returning each code through every wrapper.
- **Tools install automatically, with consent.** New `python/source_install.py` and `config/source_tools.json` install gplas2 (1.1.0), PLASMe (v1.1), plASgraph2 (v1.0.0), PlasmidEC (1.3.1, the last release with the options PlasBench passes), PlasBin-flow (v1.1) and the Mobilome Annotation Pipeline (v5.0.3 with Nextflow 25.04.8) from an exact commit (tag resolved to a SHA, both recorded; `git rev-parse` must match) into their own environment, run the tool's verification command (gplas2: `gplas --help` must list `-P`), and write a provenance record read by `plasbench check` and the run manifest. The first install shows repository, revision, size and licence and needs `--yes`; a failure leaves nothing half installed and a working install is kept; a second run says it is already installed at the pinned revision; a changed pin upgrades. plsMD and PPR-Meta stay manual with the verified reason, evidence and a recipe in the registry.
- **`plasbench check` and `run` install what is missing, then carry on.** Stage 0 installs missing enabled tools with `--yes`, `INSTALL_MISSING_TOOLS=1` (`plasbench run --install-missing-tools`) or a `y` at a terminal, puts the new environment on PATH and re-checks in the same process (it used to exit 1 and ask for a new shell). With no terminal and no consent it stops before any sample work, naming every missing tool and the exact command. A missing gplas2 now installs gplas2, not bioconda's gplas 0.6.1, which has no `-P`. Stage 4 records a missing tool as `skipped` with the reason and the install command, after one notice naming all of them.
- **Window.** Install and Update buttons per tool (Tools page and Workflow cards), **Install all enabled tools** with one consent dialog, a progress strip, an offer to install missing enabled tools before a run, the installed revision beside each tool, and *Manual step needed* / *Consent needed* shown as their own states, not Failed. `install-tools` accepts a comma list.
- `docs/TOOL_INSTALL_AUDIT.md` (generated) lists every tool with how it is installed, pin, source, size, time estimate, verification and status. New `gitlab` network service. New tests: `test_source_install.sh`, `test_tool_install_registry.py`, `test_exit20_wrappers.py`.

## [0.5.2] - 2026-11-19
Summary. Nothing in this release changes a score, a ranking or a threshold.
- **Install and computer.** `plasbench install-tools` exits 20 ("manual step needed", nothing failed) for profiles PlasBench never installs for you; settings carry ranges that the window checks; the This-computer card shows CPUs, memory, limits, the Windows host behind WSL and every drive; the Version control page's description is a tooltip. Built-in, manual, dry-run and inspection install profiles need no internet: the command-line pre-flight, the window's gating and `/api/net/status` (`offline_install`) agree.
- **Window load and storage.** The window is drawn from a cache (`plasbench/loadcache.py`): tools answer at once with `pending` while the PATH probe finishes, the schema and long lists are cached and gzipped (`docs/WINDOW_PERFORMANCE.md`). The connection check, the workflow chain and the Windows-host probe are off the load path too, and the tests count that.
- **Report figures.** Redesigned fingerprint (radar), synteny view and a smaller precision-recall plot.

### Fixed -- install-tools, the "This computer" card, scoring-setting ranges, version-control note (project lead report, 18 November 2026)
- **`plasbench install-tools gplas2 --yes` is not an error.** gplas2, PLASMe, plASgraph2, plsMD, PPR-Meta, the Mobilome Annotation Pipeline, PlasBin-flow and PlasmidEC are installed by hand; their profiles exited 2 (or 1), and the window then printed "a command was given a wrong option or a missing file". They now print the reason and the exact steps and exit **20** (`manual step needed; nothing failed`). `plasbin_flow`, `plasmidec` and `baseline` used to fall through to a conda package of that name; `baseline` (built in) now exits 0 with "nothing to install". A misspelt profile (`plasmidhuter`) exits 2 and names the nearest profiles. Manual profiles are recognised before conda is looked for, so they no longer report "install conda first". `exitcodes.explain` gives exit 2 of `install-tools` its own text (an unknown name or a wrong option), and `scripts/00_setup.sh` does not count 20 as a failure. New `--dry-run` reports what a profile is with no conda and no network. In the window a job ending in 20 reads **Manual step needed** (amber), with its steps in the console, not Failed. Tests: `test/test_install_outcomes.py`.
- **"This computer" resources and drives.** The card showed only `os.cpu_count()` and the installed memory of the Linux virtual machine under WSL. It now shows CPU model, physical and logical cores, memory total and available now, swap, the limits in force (cgroup memory and CPU, CPU affinity, `.wslconfig`), the Windows host behind WSL (through PowerShell, with a wmic fallback), and what a benchmark will use. A new **Drives** table lists every mounted drive with label, mount point, Windows letter, filesystem, used and free space, type, read-only, plugged-in state, the drive holding the data folder, workspace and current study, and the existing slow-drive and cloud-sync warnings; a Windows drive plugged in but not mounted in Ubuntu shows the `mount -t drvfs` hint (never run); **Refresh** marks newly plugged drives and lists removed ones. A failing probe reads "unknown". `plasbench/computer_info.py`, `GET /api/computer`; tests use sample Linux, WSL, macOS and Windows output (`test/test_computer_info.py`).
- **Range of every numeric scoring setting.** The Scoring decisions page and the Settings page show each numeric setting's type, minimum, maximum, unit and default as a small label and in the tooltip, with number inputs carrying min, max and step (and a slider where both bounds are enforced) and an inline red message outside the range. One table, `config/setting_ranges.tsv`, written from what the code refuses (the decision validator and the scorers' own checks; "no maximum enforced" where the code accepts anything). The settings save refuses an out-of-range value with a plain sentence and never rejects a value that is already saved. Tests: `test/test_setting_ranges.py`.
- **Version control page.** The descriptive paragraph is now the help tooltip beside the heading (`ui_help.WIZARD["git_page"]`).
### Changed -- the window loads fast: the Tools filters, Set up and the run lists no longer wait (project lead report, 18 November 2026)
- **Measured first.** On the project's WSL machine (data on a `/mnt` drive) the Tools page waited about 9 s for `/api/tools` (a PATH search per tool through every Windows folder on PATH), Set up about 4 s for `/api/env`, and every settings call re-parsed `config/config.sh` a dozen times. The before/after table is in `docs/WINDOW_PERFORMANCE.md`.
- **What changed (no behaviour change, no new files on disk).** New `plasbench/loadcache.py`: registry, settings, cohort, doc and per-run rows are remembered until the file they were built from changes (mtime and size); PATH, conda and docker probes are remembered for 30 s and refreshed in the background (stale-while-revalidate); the Tools page draws from the cache at once and shows `checking...` per tool until its probe answers; the schema is built once and the page and JSON are gzip-compressed; the caches are filled at start-up in a background thread; the Tools filter is debounced and writes its table once. Check again / an install / a settings save asks for a fresh probe.
- **No SQLite.** The data the window reads is small, plain text by design (git-tracked, hand-edited, diffable), the delays came from repeated parsing, subprocess and PATH probes, directory walks and client rendering (profile in the docs), a WAL database is unsafe on `/mnt`, OneDrive and cloud folders, and detached runners already share `jobs.json` through a working lock. The docs say when this would be reconsidered.
- **Tests.** `test/test_window_load.py` counts spawns, `shutil.which` calls and file opens on the second call of each load-path route (none), checks invalidation and gzip, and runs `test/tool_filter_perf.js` (150 tools, one DOM write, five keystrokes one render) when node is installed.
### Changed -- three report figures made compact and interactive (project lead request, 19 November 2026)
- **Tool fingerprint** (`python/report_fig_fingerprint.py`, `assets/report/fig_fingerprint_*.html`). One 150 px radar per tool in a grid on one shared 0-1 scale (was one 560 x 470 radar with every tool overlaid), with a code key for the seven axes. Hover or focus shows each dimension, the rank and n; click, Enter or Space opens the side panel with every dimension, its meaning and limits from the registry, the spread across isolates, the per-isolate table and a link to the leaderboard row; arrow keys move between tiles, Escape closes; Compare overlays up to three tools. The numbers table stays in a fold; print shows the tiles. Axes and the not-available rule are unchanged.
- **Precision-recall** (`fig_pr_*`). The figure was already interactive; it is now about half the height (viewBox 640 x 330, at most about 320 px tall, was 760 x 640) with a narrower panel (340 px, was 430). Scores and curves are unchanged.
- **Synteny ribbons** (`python/report_fig_synteny.py`, `assets/report/fig_synteny_*.html`). One comparison (sample, plasmid, tool) at a time, chosen with selectors, at most 200 px tall (was every tool stacked, about 700 px): truth plasmid on top with a kb ruler, scale bar and annotated features, the tool's records below on the same scale, smooth bands that twist only for a reverse block (blue and hatched). Tooltips, a side panel with the alignment table and the plasmid-map link, drag and Ctrl+wheel zoom with `+`, `-`, `0` and arrows, a static fold per comparison for print. The old stacked drawing is kept as `report_synteny.inject_legacy`. Nothing that is scored changed.
### Added -- rebuilding a report's figures from an old or published run: `plasbench check-results`, `plasbench regenerate-visuals`, and report inputs that stay in the results folder
- **Why.** The synteny ribbons, plasmid maps, presence/absence matrix, plasmid-level facets, fingerprints and QC panel read per-sample files (`<sample>/visualization/alignment_blocks.json`, the truth feature and AMR tables, `short_read_qc.tsv`). A results folder that kept only the top-level `benchmark.*` tables, such as `results_real_cohort1` (PlasBench 0.2.3), showed them all as "Not available in this run".
- **`docs/REPORT_INPUTS.md`, generated from `config/report_inputs.tsv`** (`python/report_inputs.py`): one row for every file the report reads, with the stage and script that write it, what a fresh run needs for it, the cheaper inputs it can be rebuilt from, the `--only` key that rebuilds it, and the report sections that read it. `test/test_report_inputs.py` fails when a file the report reads is not in the table or a writer named there does not exist.
- **`plasbench check-results RESULTS_DIR`** says which report sections can draw and, for those that cannot, which required files are absent and whether each can be regenerated from what is present. **`plasbench regenerate-visuals RESULTS_DIR`** (alias `rebuild-report`; `--data-dir`, `--samples`/`--cohort`, `--only truth,paf,alignments,truth-features,qc,keep`, `--predictions-dir`, `--dry-run`, `--yes`, `--force`, `--report`, `--json`; `python/regenerate_visuals.py`) rebuilds them in place by calling the scripts the stages call with the run's recorded settings, so the files are byte-identical to a fresh run on the same inputs (tested). It never overwrites an existing file without `--force`, never rewrites `scores.tsv` or a `benchmark.*` table (`--only scores` only explains how to score again), and verifies predictions supplied with `--predictions-dir` against the run's `scores.tsv` rows (record count and total length) or the kept prediction summary before using them. Exit 0: nothing is left missing; 3: something is; 2: bad arguments. Old layouts are read as found: a folder with no per-sample folders, a pre-0.2 manifest and legacy `<tool>.paf` names are each named in the output.
- **Honest provenance.** Everything it writes is recorded in `<results>/regenerated_inputs.json` (file, kind, time, PlasBench version, tool versions, SHA-256 of every input and of their combination), and the report's Run metadata then says "These files were regenerated after the run" (`python/report_regenerated.py`).
- **Report inputs now stay in the results folder** (`KEEP_REPORT_INPUTS=1` by default, `KEEP_REPORT_INPUTS_MAX_KB=2048` per sample; `python/keep_report_inputs.py`, called at the end of stage 5): the truth tables that lived only in the data folder (`truth.tsv`, `truth_features.tsv`, `truth_amr.tsv`, `truth_circular.tsv`, `truth_proteins.tsv`, repeat tables), a `<tool>.prediction_summary.tsv` (record, length, sequence hash; no sequences) per tool and a `report_inputs.json` manifest. Reads, assemblies and reference FASTAs are never copied. A results folder copied to another machine can rebuild its alignment blocks and report. The run manifest now also records `VISUALIZATION_MAX_BLOCKS_PER_TOOL`, `VISUALIZATION_MAX_NUCLEOTIDE_ALIGNMENT_BP`, `ANNOTATION_AMR_DB` and the two `KEEP_REPORT_INPUTS` settings, so a rebuild uses the run's own values.
- **Cohort 1.** `docs/COHORT1_REBUILD_STATUS.md` lists, for `results_real_cohort1` and every other `results_*` folder in the repository, what is available, what was regenerated and what is still needed.

## [0.5.1] - 2026-11-18
Summary. Nothing in this release changes a score, a ranking or a threshold.
- **GitHub sign-in and actions.** Sign in from the window (device flow through the GitHub CLI) and run GitHub actions from the Version control page.
- **Connectivity checks.** One internet check for everything online (`plasbench net`, `config/network_services.tsv`), used by the command line, the scripts and the window, so being offline is said plainly instead of timing out.
- **Add-your-tool (multi-task, sources, outputs).** One tool can do several tasks; tools can come from a URL, a local folder or a small uploaded script; a tool can describe several outputs, and the Check panel says which output serves which task.
- **Folder scan for isolates.** `plasbench scan-isolates FOLDER` and the window's Scan a folder find each isolate's reads and reference in one mixed folder (`plasbench intake scan/stage` stay).
- **Report visuals.** The short-read QC panel, QUAST-style comparison tables with a heatmap, facet heatmaps, and the presence matrix.
- **Optional MultiQC.** A companion report (`MULTIQC_REPORT`, `plasbench install-tools multiqc`) that never fails a run.
- **Also:** workflow steps (what each optional step adds), and a fix for the Guides page freezing on a `#####` heading.

### Fixed -- opening a guide froze the window
- **The Guides page hung on the README.** The window's Markdown converter knew headings only up to level 4. A `##### ...` line (README line 2168) matched no rule and the paragraph rule refused to take a line starting with `#`, so the loop never advanced and the page stopped responding. The converter now knows levels 1 to 6, every pass must consume a line, and a stuck pass takes the line as plain text, so no input can loop. `test/test_ui_markdown.py` runs the real converter in Node on the exact line that hung, on odd inputs, on 3000 random Markdown-looking documents and on all 36 guides in the repository (each converts in well under a second; the README now takes about 30 ms).
### Added -- one internet check for everything online, and `plasbench net` (no more silent timeouts when offline)
- **`plasbench/netcheck.py`** with `config/network_services.tsv` (service, label, probe address, `used_by`, advice) as the single source of truth: `check()` probes services in parallel (DNS, then TLS and a HEAD request; nothing is downloaded) and tells no network, broken DNS (with the WSL advice), one service down, and sign-in page or certificate problems apart; `require()` raises `NoInternet` with a one-sentence message. `PLASBENCH_OFFLINE=1` refuses every online-only action; `PLASBENCH_ASSUME_ONLINE=1` skips probing; `PLASBENCH_ONLINE_TIMEOUT` sets the wait.
- **`plasbench net [--service NAME] [--json]`**, and a pre-flight for `upgrade`, `install-tools`, `validate-cohort --online`, `discover-cohort`, `discover-design-cohort`, `resolve-contributed-cohort`, `collect-truth-provenance`, `curate-cohort`, `prepare-contribution`, `build-publication-cohorts` and `tools add URL`.
- **`require_internet`** in `scripts/lib.sh`, called before the work in stage 1 (only for what must be fetched: nothing is demanded when the files are on disk or with `--local-inputs`), `update.sh`, `install_latest.sh`, `env/` installers and database downloads, and `scripts/00_setup.sh`. The python/ network scripts check first and explain failures in a sentence. The ENA size lookup in the download estimate is skipped with a note when offline.
- **`test/test_network_declared.py`** fails when a file uses the network without being declared in the catalogue and guarded; new tests `test_netcheck.py` and `test_require_internet.sh`.
### Added -- one tool, several tasks; tools from a URL or a local folder; several output types and `format = auto`
- **Several tasks.** `[tool] task = classification, binning_reconstruction`: the command runs once per sample and each task is a registry row of its own (`<name>` for the first, `<name>__<task>` for the others), converted from the same output, `completed`/`reused` on its own, listed in each task's leaderboard as `<display name> (<task>)` and never ranked across tasks. A derivation table decides what each task can be made from (bins -> classification; labels -> binning only as a flagged one-bin-per-plasmid-contig; a plasmid FASTA -> sequence reassembly only; an adapter -> the tasks in `adapter_tasks`); a task that cannot be produced is a validation error naming the fix. One-task, one-format manifests keep validating and running unchanged.
- **Where the tool comes from.** `[install] method = url` (https only; `sha256` verified when given and loudly missing when not; archive, git or file; size cap, timeout, resumable; archives extracted with path-traversal, symlink, device-file and size guards; `build_command`) and `method = local` (a file or folder, copied with a recorded checksum or linked). `{src}` in `[run] command`. Every install is recorded in `download_provenance.jsonl` and `run_manifest.json` (`user_tools`), and the source is part of the result fingerprint.
- **Several output types and `format = auto`.** `[output] format = contig_bins, contig_labels` with one `[output.<format>]` section each, or `format = auto` with `candidates`: each file or folder is recognised by content (FASTA, folder of FASTA, bins table, labels/probability table; comma, tab or semicolon, `#` headers), the best output is chosen per task by a documented priority, and an ambiguous or unrecognisable output is an error listing what was seen. The choice is recorded per sample.
- `plasbench tools new --task --source --url --sha256 --local-path --output-format`; `tools validate` prints the per-task derivation and the source; new worked examples in `tools.d/examples/` (multi-task, url, local, auto-detect); `python/user_tools.py` exposes `parse_text`, `validate_text`, `TASKS`, `FORMATS`, `INSTALL_METHODS`, `TASK_HELP`, `FORMAT_HELP`, `SOURCE_HELP` for the window's form. Tests: `test_user_tool_detect.py`, `test_user_tool_source.py`, `test_user_tool_multitask.py`, `test_user_tool_multitask_stage.sh`.

### Added -- Add your own tool: several tasks, several sources, several outputs (window)
- **Task is a multi-select.** A reusable, accessible dropdown (button with chips, popup listbox with checkboxes, `aria-multiselectable`, arrows / Home / End / Space / Escape, type-ahead, closes on an outside click, theme and phone-width aware, no library). The first task is the primary one (tagged, reorderable); the form writes `task = a, b`. Beside each task the Check result shows `native`, `derived from <output>` or `not possible: <reason>` (selectable, so the reason can be read).
- **Source selector.** Already installed, package manager (conda or pip), download from a URL (https only, checked as you type; optional SHA-256 with a warning when empty; kind; git ref; build command), a file or folder on this computer (Choose file / Choose folder through the existing chooser, which lists every drive; link or copy; build command), or your own install script. A visible warning that PlasBench runs code you download or point to. Small scripts and adapters (up to 5 MB) can also be uploaded: new token-protected route `usertools/upload` stores them in the tool's own folder under the manifest folder name and refuses paths, names with separators or `..`, binary content and files over the cap.
- **Outputs are rows.** Add or remove outputs, each with its format, its path and only the keys that format needs; or Detect automatically with candidate patterns. Serialised as a plain `[output]`, `format = a, b` with `[output.<format>]` sections, or `format = auto` + `candidates`. The Check panel shows a per-task derivation table, a source summary, warnings, and which output serves which task; problems appear inline with the fix.
- **Tools page and wizard** show one chip per task and, for your own tools, the source (url, local, conda, pip, installed) and the pinned SHA-256 or `not pinned`. Tooltips for every new control (`ui_help.USERTOOL`), an updated *How it works* guide and two more worked examples (a binner that is also a classifier; a tool downloaded from a URL).
- Until the backend (`python/user_tools.py`: `validate_text`, `TASK_HELP`, `FORMAT_HELP`, `SOURCE_HELP`) is merged the window falls back to the single-task check and to built-in help sentences (marked `TODO(backend)`). Tests: `test/test_ut_multi_task_ui.py` (form model under node, rendered markup, upload route over HTTP) and additions to `test/test_ui_help.py`.
### Added -- `plasbench scan-isolates`: point at one folder and PlasBench finds each isolate's reads and reference (18 November 2026)
- **One folder is enough.** `plasbench scan-isolates FOLDER [--json] [--max-depth N] [--write-sheet SHEET] [--data-dir D] [--link ...] [--yes]` walks a folder tree (symbolic-link loops, hidden, `.git`, `results`, `logs`, cloud-only and unreadable files are skipped and counted, never raised), pairs FASTQ reads by many naming styles (`_R1`, `_1`, `.1`, `_R1_001`, SRA, Illumina lanes listed and flagged, never merged silently), tells reference genomes from reads and from assembler output (`contigs.fasta`, SPAdes/Unicycler folders are never a reference), ranks candidate references with stated reasons, and reports every ambiguity or missing piece as an issue. Exit 0 when every isolate is complete, 3 when some need attention. Scanning never modifies the folder. `--write-sheet` places the complete isolates in-process through the same function as `init-local`.
- **In the window**, *Your own isolates > Scan a folder*: folder chooser, progress with a Cancel button, a review table with a tick box per isolate, drop-downs to change the reference or read pair from the alternatives, issue badges, a *Why these files* tooltip and *Add selected isolates* (designed dialogs only). Routes `POST /api/isolates/scan`, `GET /api/isolates/scan/status`, `POST /api/isolates/scan/cancel`, `POST /api/isolates/add` need the token; only files the scan itself listed can be chosen.
- Tests: `test/test_isolate_scan.py`, `test/test_isolate_scan_ui.py`. Guide: docs/USER_GUIDE.md, 'Add isolates from a folder'; FAQ Q59.

### Added -- optional MultiQC companion and a note on MultiQC versus the built-in QC panel (18 November 2026)
- **Correction.** MultiQC was not used anywhere: QC is fastp plus `python/short_read_qc.py`. The report's QC panel is PlasBench's own, modelled on MultiQC's layout. Real MultiQC is now an optional companion.
- **Install.** `plasbench install-tools multiqc` (`env/install_tools.sh multiqc`): its own isolated, pinned environment (`multiqc=1.25.2`, conda-forge and bioconda), not in `environment.yml`, the lock or the `all` loop. `scripts/00_setup.sh` checks it as optional (warns, never fails). Declared in `test/test_install_wiring.py` with profile and check routes (not env or lock, on purpose: isolated and optional).
- **Step.** `python/run_multiqc.py`, called by stage 6 before the report is built: `MULTIQC_REPORT=auto|on|off` (default auto: only when `multiqc` is on PATH; on warns when it is missing) and `MULTIQC_TIMEOUT_SECONDS` (600), both in `config/config.sh` with an explanation so the window's Settings shows them. It runs `multiqc` over every sample's `fastp.json` and each QUAST folder into `results/multiqc/` (`multiqc_report.html`, data and `multiqc_run.json`). It always exits 0: a missing multiqc, no inputs, a timeout or a failure is a warning event in `run_events.jsonl` and a note in the panel.
- **Panel.** A collapsible "MultiQC or the built-in panel? What to know" box at the top of the QC panel (open in the PDF), and a "Full MultiQC report" link when the report exists (relative, or the name without a link when far from the page, as in the file tree; never embedded: size, offline, version drift), a failure note, or how to get it (`plasbench install-tools multiqc`). One shared text (`python/multiqc_note.py`) is also the help of the `MULTIQC_REPORT` setting and `ui_help.REPORT_NOTES["qc"]` for the window's report and QC area.
- Docs: USER_GUIDE section "MultiQC and the built-in QC panel: which to use", FAQ Q33a, INSTALL. Tests: `test/test_run_multiqc.py`. Not run against a real MultiQC install.
### Added -- the short-read QC panel: a MultiQC-style, interactive view of read quality and assembly selection (18 November 2026)
- **Why.** A reviewer asked how read quality was assessed and how reads and assemblies were selected. The report's Short-read QC and Assembly selection sections were plain tables, and for the offline demo and for `results_real_cohort1` they said "Not run", so the reviewer never saw them.
- **`python/report_readqc_panel.py`.** A left section list (General statistics, Sequence counts, Read quality, Read length, GC content, Duplication, Adapter content, Decisions and reasons, Thresholds and policy, Assembly selection). General statistics keeps the per-sample inline bars and adds the toolbar: Copy table, Configure columns (show, hide, reorder; kept in the page only), Scatter plot (any two columns, a point per sample shaped and coloured by decision, hover and click), Violin plot (any column split by decision) and Export as CSV. Distribution plots of every metric with the warn and reject limits drawn as lines. Clicking a sample (a row or a point) opens a side panel, as in the plasmid viewer, with its full QC record: each metric as a gauge against its threshold with the reason it passed, warned or was rejected, the integrity checks, whether it was excluded or flagged, and its assembly selection outcome. Keyboard and screen-reader support (real buttons, a toolbar and tab-like list with ARIA labels, Escape closes the panel, shapes as well as colours), dark theme and phone-width rules.
- **What the reviewer asked** box, with links to the evidence on the page: how read quality was assessed; the thresholds, their status (frozen or provisional, the file hash, and whether it matches the hash recorded in the QC table); what was excluded and why; whether flagged samples change the conclusion (mean F1 per tool with and without them when `scores.tsv` is beside the table, otherwise "Not computed" and why); and how the assembly was selected. Nothing is claimed without data behind it.
- **Assembly selection** is a QUAST-style comparison with a Show heatmap checkbox (Worst-Median-Best shading, off or on; print keeps it), the chosen assembly starred and outlined, and the policy and reason stated. The panel's Assembly selection entry summarises it and links to it.
- **Print and PDF.** Every sub-section is written out statically, so the PDF export (and a browser without JavaScript) shows all of them stacked, open, with the per-sample records; the toolbar, section list and side panel are hidden in print. The earlier table stays as a collapsed "All values" fold; nothing was removed.
- **Not measured in this run.** A run without `short_read_qc.tsv` or `assembly_candidates.tsv` (for example `results_real_cohort1`, made by PlasBench 0.2.3) shows what is missing and the exact command (`SHORT_READ_QC_MODE=report plasbench run --cohort <cohort file>`, or `python python/qc_pilot.py`), never an empty or invented panel.
- **The offline demo shows it, honestly.** `python/make_demo_readqc.py` (called by `test/run_demo.sh`) writes SYNTHETIC `short_read_qc.tsv`, `short_read_qc_status.tsv` and `assembly_candidates.tsv` for the six demo isolates from fixed figures (deterministic; 3 PASS, 2 WARN, 1 REJECT; the decisions follow from the figures by `short_read_qc.decide` and the shipped thresholds) with a `short_read_qc.provenance.json` marker; the panel says "Synthetic" twice. It refuses, writing nothing, unless every sample in the sheet is marked synthetic, and never replaces a QC table it did not write.
- Tests: `test/test_report_readqc_panel.py` (builders, gauges, absent and empty states, escaping, print markers, the demo and `results_real_cohort1` builds), `test/test_make_demo_readqc.py`, `test/test_readqc_panel_js.py` (pure helpers under node, and a syntax check of the page script). Help text, the data-inventory entry for the provenance file and FAQ Q33 updated. The page script's interactive behaviour was not exercised in a browser.
### Added -- the comparison table: metric-by-tool tables become interactive grids with a side panel (the project lead's request, 18 November 2026)
- **A reusable component** (`python/report_compare_table.py`, `python/report_compare_apply.py`, `assets/report/compare_table_{style,core,ui}.html`). Metrics are rows (grouped under the headings the report already uses), tools are columns. Each row is shaded Worst (red), Median (white), Best (blue) **by rank among the tools assessed in that row, never by raw value**, so one extreme value cannot hide the rest; tied tools share a rank. Direction (higher or lower is better) comes from the metric registry and the scorecard; a metric whose direction is not defined is not shaded and says "direction not defined". A row with fewer than two assessed tools, or in which every tool ties, is not shaded and says why. Missing and "not assessed" cells are hatched, never shaded and never zero.
- **Controls:** a "Show heatmap" checkbox, collapsible metric groups, a tool filter, sorting of tools by mean rank or by one metric, re-ordering by a drag handle or the arrow keys on it, a "best in row" star, a CSV download, and a definition tooltip on every metric name (definition, direction, unit, source table and column). Keyboard use follows the ARIA grid pattern (arrow keys, Home and End, Enter or Space to open, Escape to close); dark theme; at phone width the grid scrolls with the metric column fixed.
- **A side panel**, as in the plasmid viewer. Click a cell: the value, its rank in the row, n, the interval, the per-isolate values as a strip with quartile box (outliers marked), the isolates ranked best to worst with links to their rows in the score table, and the same metric for the other tools. Click a metric name: its definition and where it comes from (registry id, evidence, limits). Click a tool: its profile across every metric.
- **Applied to eleven tables, each kept in a closed "Table" fold** (nothing removed): the leaderboard (per track and task), graded plasmid recovery, MCC / F2 / F0.5 / abstention, per-plasmid outcomes, the contig layer, bin quality tiers, sequence accuracy, feature preservation, gene-order conservation (NGOC), computational performance and the five-dimension composite. The text in a comparison cell is the text of the table cell (the same strings are passed to both). One component per track and task: tools of different tracks are never ranked together.
- **Print and PDF.** The static grid is complete without JavaScript: shading is kept (and forced on while printing), the panel and toolbar are left out and the original table prints open.
- **Help.** A green ? on every comparison table (`compare-table` in `python/report_help_text.py`); the help step now also lists buttons a component places itself. The condense step leaves a comparison grid alone. `python/report_surfaces.py` rows for the converted tables say they are comparison tables.
- **Tests.** `test/test_report_compare_table.py`: ranking, direction, ties, missing and "not assessed", escaping, panel data against table text, print markers, empty states, the toolbar / checkbox / panel / ARIA, the JavaScript ranking and shading functions against the Python mirror (node), and builds of the demo report and of `results_real_cohort1`.
### Added -- two interactive figures that replace reading tables: facet heatmaps by stratum and a clustered feature matrix (18 November 2026)
- **`fig-facets` (Figures, `python/report_fig_facets.py`).** Small-multiple heatmaps after the profiler-benchmark layout: columns are tools (the same order in every panel, from the leaderboard), rows are conditions nested in blocks, one panel per metric, one shared 0 to 1 colour bar. You pick the block and row strata from what the data record (species, sequencing-depth band, reference tier, source study, sample origin, Gram group, plasmid content, plasmids in the truth; with per-sample folders also plasmid size, replicon type, MOB type, AMR carriage, circular truth), the metrics (precision, recall, F1, CPRR, plasmid recall; recovered, CPRR correct, completeness at plasmid level), the unit (isolates or plasmids) and the track. The cell shows its n. **A cell with fewer than 3 units (adjustable) is hatched and flagged "too few"**, never shaded as a result; a combination with no unit is a dashed blank, never zero. Click a cell (or Enter on it; arrow keys move) to open the side panel: n, value, interval, a strip plot and every isolate or plasmid in the cell with its values, linked to the plasmid map. Means carry their range (labelled as a range); CPRR and recovered share are pooled over plasmids with a Wilson interval (not cluster-aware, labelled). Download CSV; a complete static SVG is the no-JavaScript and print version; the table of every cell is a collapsed fold.
- **`fig-presence` (Figures, `python/report_fig_presence.py`).** A clustered presence/absence matrix of the truth plasmids: rows clustered on the feature profile by a deterministic pure-Python average-linkage (Jaccard) clustering with its dendrogram, annotation tracks (species, source study, reference tier, size band, replicon), feature blocks from the annotation tables (replicon, MOB, AMR gene class or gene, insertion sequences and any protein class the table holds; only blocks the data contain) and a prevalence bar with n above every feature. **Hatched means not annotated, which is not the same as absent**; nothing is inferred. A tool selector overlays the real outcome per plasmid (recovered = counted correct by CPRR, partly recovered, missed). Order rows by any annotation, switch AMR classes and genes. Click a plasmid row for its facts, features, per-tool outcomes and a link to its circular map; click a feature column for prevalence by group and the recovery of the plasmids that carry it, per tool, with a Wilson interval. Static SVG for print; the table of every plasmid is a collapsed fold.
- Both degrade to `Not available in this run: <what is missing>` (listed in Run metadata when the section would hold only that notice). Dark theme, phone width, keyboard operation and ARIA labels are built in; none of it has been checked in a browser yet.
- Registered in `report_figures.py`, `report_layout.py`, `report_wiring.py`, `report_help_text.py` (green ?) and `report_surfaces.py` (`truth_features.tsv` and `truth_amr.tsv` are now shown by the matrix). Tests: `test/test_report_fig_facets.py`, `test/test_report_fig_presence.py`, `test/test_report_fig_visuals_js.py` (node, with a fake DOM), `test/test_report_fig_visuals_build.py` (demo and cohort-1 builds).
### Added -- the workflow at a glance: steps, what each tool adds, and a clearer On / Off (19 November 2026)
- **A Workflow view on Tools and on New benchmark.** The run is drawn as one ordered chain (check, download, truth, assemble, run the tools, score, aggregate and report, long-read tools, operational reconstruction, and the metagenomics track). Each tool or optional step is a switch with a one-line description, badges for what it needs (a database, the internet, an earlier step, an input such as long reads), and its added time, memory and disk. *Workflow | List* toggles between it and the existing list; both change the same setting (the saved setting on Tools, the per-run choice on New benchmark), so they stay in sync. Under each step, *What can I add here?* lists the optional items that are off with their cost; an *Enabled extras* strip shows what you added.
- **A live estimate, honestly labelled.** The bar at the top totals the selection per isolate or per 10 isolates and says *estimated*. Time and disk add up, memory is the largest single tool, one-off database downloads are separate. Each figure is *measured* (the 10 real isolates in `results_real_cohort1`: assembly, MOB-recon, Platon, plasmidSPAdes, coverage baseline), *documented* (README or config.sh: 630 MB disk per isolate, the 2.9 GB and 2.7 GB databases, the 32 GB floor Plasmer documents) or *not measured*, which is listed and never counted as zero (the total then says *at least*).
- **Dependencies.** Turning on something that needs an earlier step that is off offers to turn it on as well (gplas2 needs MOB-recon, evidence-based truth labels need the reference annotation); turning off a step others need warns first. Designed dialogs, no browser prompts.
- **One chain, one test.** `config/workflow_steps.tsv` and `plasbench/workflow_steps.py` are the single source; `GET /api/workflow` serves the chain with the current settings, defaults and estimates. `test/test_workflow_steps.py` fails when a tool in the registry or a stage script is not in a step, when a setting key or command-line flag does not exist, or when a default disagrees with `config/config.sh`; `test/test_workflow_ui.py` runs the page's arithmetic under node against the Python one.
- **Off no longer looks like On.** On is green with a tick, Off is plum with a cross and a dashed outline (and the word), both with enough contrast in light and dark (at least 4.5:1). The same colours now show on the switches, the on/default/off buttons of New benchmark, the on/off text on the Tools page and flag selects on Settings. An item at its default shows its default state's colour; an item changed from its default carries a *changed* tag. Help marks, warnings and errors keep their colours.

### Added -- a logging pipeline across the workflow, and `plasbench status` / `diagnose` (a run that sat silent for hours, 18 November 2026)
- **Why it was silent.** Stage 3 ran fastp and SPAdes as plain commands writing to their own logs, and the "still working" heartbeat existed only for the stage-4 tools (and wrote to `/dev/tty` or into the tool's own log, so it never reached a run log). A 9.5 GB isolate could sit there for hours with no line in the run log.
- **Heartbeats everywhere.** `run_with_heartbeat` now covers fastp, SPAdes, Unicycler and the alternative assemblers, and its line carries elapsed time, CPU and memory of the command and what it started, the machine's memory/swap/disk, and how long ago its own log changed with that log's last line. It writes to the run's console (a saved descriptor) so it reaches the run log and the terminal, never the tool's log. It warns below 300 MB of free memory and when a command is idle (almost no CPU, no log output for ten minutes).
- **`results/run_events.jsonl`.** One JSON line per stage start and end, isolate step, command start and end (exit code, seconds), download and assembly and tool result, heartbeat and warning (`run_event` in `scripts/lib.sh`; valid JSON for any value; no environment or commands).
- **`logs/run_<time>.log`.** The run's whole console output is kept in the study (newest 20, `LOG_RETENTION_RUNS`; `logs/run.latest.log`; `RUN_CONSOLE_LOG=0` off), closed and waited for at exit so the last lines are never lost.
- **`plasbench status` and `plasbench diagnose`** (`python/run_status.py`; `--study`, `--results-dir`, `--json`, `--watch`): state (running, finished, stopped: cut off), stage/isolate/step and how long, progress, processes, machine, newest log, and hints that each show their evidence (huge read set, low memory, swap, low disk, a cut-off run).
### Added -- downloads you can follow, and sizes you can see first (field use, 18 November 2026)
- **Progress in the run log.** While reads download, stage 1 logs a line every `DOWNLOAD_PROGRESS_SECONDS` (60) such as `SRR123: mate 1 74.7%, mate 2 66.2% (7.1 of 9.5 GB)` (`python/download_progress.py`, reading aria2's control file: the `.part` file is preallocated at full size, so its size is not progress). A long download no longer looks stalled.
- **Read sizes before and during the download.** Stage 1 asks ENA for each run's exact size, logs it, warns above `WARN_RUN_DOWNLOAD_GB` (5), and skips an isolate above `MAX_RUN_DOWNLOAD_GB` (recorded as failed with the reason). The estimate printed first uses ENA sizes when there is no lock file and names the largest read set; it uses decimal GB like the download log.
- **The SRA Toolkit failing on every isolate no longer costs a minute each.** After `PREFETCH_FAIL_LIMIT` (2) isolates in a row where `prefetch` failed and ENA worked, stage 1 goes to ENA first for the rest of the run; the log shows the toolkit's own last line as the reason (it showed the retry wrapper's message before). `READ_SOURCE=sra` never skips it.
- Settings added to `config/config.sh`, so they appear in the window's Settings page with their explanations: `MAX_RUN_DOWNLOAD_GB`, `WARN_RUN_DOWNLOAD_GB`, `PREFETCH_FAIL_LIMIT`, `DOWNLOAD_PROGRESS_SECONDS`, `ENA_DOWNLOAD_CONNECTIONS`, `DOWNLOAD_CONFIRM`, `ENA_SIZE_LOOKUP`, and the 0.5.0 run-health settings (`ALLOW_ALL_TOOLS_FAILED`, `MIN_FREE_DISK_GB`, `PLASBENCH_SUBPROCESS_TIMEOUT_SECONDS`, the lock heartbeat and stale limits, `PLASBENCH_REQUIRE_CHECKSUMS`, `ALLOW_INCONSISTENT_RUNS`, `ALLOW_INPUT_MISMATCH`, `SHARED_MIN_FRACTION`, `SHARED_MIN_SAMPLES`, `RUN_TRUTH_EXCLUSION_SENSITIVITY`). `ENA_PORTAL_URL` points the lookup at a mirror.
### Fixed -- a file that is not a cohort, and a help screen that crashed
- **The report's file explorer could write the machine's folder names into the page.** A file in a folder far from the report (a logs folder elsewhere) was linked through a chain of `../` ending in the builder's home path. Such files are now listed by name, without a link, and say why; a log one level up (the study layout) is still linked. It surfaced when a run's console log made the logs folder non-empty during the AU-018 test on CI.
- **Cancelling a run a moment after it started left it in `cancelling`** for the whole 60-second startup grace period, because a runner with no heartbeat yet was assumed to be starting even when its process was already gone. A runner whose process has exited is no longer "starting"; the cancel completes at once (found by the cancelled-job persistence test on Linux).
- **`plasbench run --cohort accepted_accessions` failed with one identical error per isolate.** The accession ledger is not a benchmark sheet. The command now stops once, before a study folder exists, says what the file is and names real cohorts; `--samples` with the ledger is refused the same way; unknown-cohort messages list only files a run can use (a minimal sheet is never refused: stage 0 owns the curation rule, which config/local.env can switch off); stage 0 prints the first three bad rows and a count (`plasbench/sheetcheck.py`).
- **`plasbench run --help` crashed** (`TypeError: %o format`): a help string said `15% of the cohort`, which argparse reads as a format code. A test now formats the help of all 59 parsers.
- The help of `--no-report-prompt` and `--open-report` now says what they do and that `--no-report-prompt` changes nothing about the run.

### Added
- **The window explains every setup field.** An (i) button next to each field of the New benchmark wizard, the All commands forms and the Settings page opens (on hover, keyboard focus or tap; Escape closes it) the field's meaning, one line per option, its default, its command-line flag and setting name, and when to leave it empty. The text is written once in `plasbench/ui_help.py` and sent by `/api/schema` and `/api/settings`, so the page has none of its own.
- **New benchmark, step Options:** a checkbox "Open the report in my browser when the run finishes" (`--open-report`; `--no-report-prompt` stays on, so the run never stops to ask), and a "Downloads and reliability" card that sends READ_SOURCE, MAX_RUN_DOWNLOAD_GB, WARN_RUN_DOWNLOAD_GB, PREFETCH_FAIL_LIMIT, TOOL_TIMEOUT_SECONDS, ALLOW_ALL_TOOLS_FAILED, NETWORK_RETRIES and ENA_DOWNLOAD_CONNECTIONS with the run. They show in the review command (`KEY=value plasbench run ...`) and in the Jobs list; a saved script cannot carry them. The Settings page gains a "Reliability and downloads" group.
- **A quiet run is explained.** The "stalled" state now reads "No new output for N minutes. This is often normal while reads download or a tool assembles. Closing this window does NOT stop the run.", with **Check activity** (`GET /api/jobs/<id>/activity`: the files written most recently in the results and data folders, walk capped at 2000 entries or 2 s, symlinks not followed) and **Cancel**; when files are being written the chip reads "Working (quiet log)".
- **Designed dialogs everywhere.** The browser's alert / confirm / prompt boxes are gone: one accessible dialog (role=dialog, focus trap, Escape cancels, Enter presses the default button, the safe button is the default for destructive questions, optional type-the-name confirmation) asks every question. Cancelling a run shows its label, command, start time and stage, and says finished work is kept.
- **Delete run folder.** The Runs page separates **Remove from list** (the files stay) from **Delete folder...**, which removes a study's results folder, or a listed folder that holds PlasBench results, after showing what goes and asking for the folder's name. It refuses the program folder, the workspace, studies, the home folder, roots, symlinks and any run that is going (`POST /api/runs/delete`).
- **Workspace folder tree.** The Workspace page shows the workspace as a lazy tree with a breadcrumb bar, a path box, keyboard navigation and a right-click menu (open folder, open report, open in terminal here, copy path, properties, manage study, delete run folder). `GET /api/fs/list` and `GET /api/fs/properties` are confined to the workspace and never follow symlinks.
- **Where downloaded data goes, per run.** `run --keep-data-in-study` keeps the reads in `<study>/data` (git-ignored, deleted with the study); `run --data-dir` is remembered per study; a later run of the same study reuses the recorded folder. Manage study gains "Delete downloaded data only". The wizard has a "Where to keep downloaded reads and assemblies" card.
- **A study anywhere.** `run --study-location PARENT_DIR`, the window's Location choices and "Add an existing study folder..." keep a study outside the workspace; a hidden registry (ignored by git) finds it by name, and a disconnected drive is listed as "not available" instead of failing.
- **Choose a folder shows the PC.** The chooser has Quick places and This PC (in Ubuntu also the Windows drives from /mnt), a breadcrumb, a path box that accepts Windows and `\\wsl.localhost` paths, New folder, and the folder check (free space, sync-folder and slow-drive warnings); an unmounted drive gets the exact mount command to run.

### Fixed
- **Open folder** no longer fails with "No such file or directory" where `xdg-open` is missing (WSL): it uses explorer / open / wslview / explorer.exe with `wslpath -w` / xdg-open / gio / kde-open / gnome-open, and when none exists the window shows the path with a Copy button.

- **A cancelled job stays in the Jobs list.** The saved job list is read-merged-written under an exclusive lock (a lock file with a stale-lock timeout; Windows, POSIX and WSL), deletions are written down so they stay deleted in every window, each job has a `<id>.meta.json` written at launch and at every change so the list is rebuilt from the job folder if the index is lost or behind, and failed / interrupted / cancelled jobs are kept until deleted or older than `PLASBENCH_JOB_RETENTION_DAYS` (default 180, 0 = for ever). Runs started in the Terminal or a shell appear under Runs and reports, read-only and marked "started outside the window".
- **The folder trees no longer refresh under your hands.** The Workspace folder tree is rendered once and patched by key (expansion, selection, scroll and focus are kept); a slow 25 s signature check updates only changed rows and is suspended while a dialog or menu is open, the pointer is over the tree or focus is in it. The side panel's study tree is patched instead of rebuilt every 15 s, and the Runs list, Jobs table, job selector and tables are redrawn only when their content changed.
- **Run status panel.** Ongoing runs on the Runs page and the stalled-run panel show what the run is doing now (stage, isolate, step, how long), CPU and memory of its processes, the computer's free memory, swap and disk, progress counts, the newest log with its age, and plain-words hints with their evidence, from `GET /api/runs/status` (same confinement as the other run routes, cached 3 s, never an error: a failure is `{"state": "no-run"}`). It refreshes every 5 s only while visible and not while a dialog or menu is open; the stalled chip shows the first hint. Buttons: Refresh, Copy diagnosis, Open the console log, Open run_events.jsonl.
- The wizard's Downloads and reliability card has "Keep a console log of the run in the study (logs/run_*.log)" (default on; `RUN_CONSOLE_LOG=0` when unchecked) and a field for `LOG_RETENTION_RUNS` (default 20).
- **Sign in to GitHub in a pop-up.** The Version control page signs in with GitHub's device flow through the GitHub CLI: a dialog shows the one-time code, the address opens in a pop-up window of the page (opened in the click itself, so blockers allow it, with a fallback Open button), the window polls every 2 s and closes the pop-up on success, and runs `gh auth setup-git`. Cancel and a 15-minute limit stop the process; without `gh` the window shows the install command and offers a personal-access-token sign-in over standard input. The page never sees a token. Routes: `POST /api/github/signin/start|cancel|token`, `GET /api/github/signin/status`, `POST /api/github/signout`, `GET /api/github/account`.
- **GitHub actions in the window.** Create a repository on GitHub, clone from GitHub, branches (switch, push, delete local and remote), pull requests (create, list, view with checks, reviews, mergeability, files and comments, check out, ready, close, reopen, comment, merge with method, delete branch or auto-merge), checks and re-run of failed runs, issues, releases and tags, through `gh` (`POST /api/github/op`); a merge with failing checks or conflicts needs a confirmed risk; no force-push; failures in plain sentences.
- **Internet awareness.** An Online / Limited / DNS problem / Offline indicator in the top bar, every control that needs the internet marked `data-needs` and switched off with the reason (re-checked at the click), and server routes that answer 503 `{error: offline, service, state, advice}` for jobs that need an unreachable service. Offline never blocks local work; a run whose reads are already on disk still starts. (`plasbench/netgate.py` codes against the connectivity layer `plasbench/netcheck.py` and works without it.)
### Changed
- `POST /api/jobs` accepts `env` only for UPPER_SNAKE names that are Settings keys of `config/config.sh` or the download names above (not PATH, LD_PRELOAD and the like), with one-line values under 200 characters; anything else is a 400.
- The accession ledger `cohorts/accepted_accessions.tsv` is marked `ledger` and no longer offered as a cohort; the Quit dialog says in one sentence what each choice does.

## [0.5.0] - 2026-11-18
Scores change in this release (NMI/VI/ARI, AMR placement and gene recovery, empty-bin precision, truth provenance labels, interval clipping): see [docs/releases/v0.5.0.md](docs/releases/v0.5.0.md) before comparing with a v0.4.1 result. It fixes the 53 findings of the independent audit of 17 November 2026 (42 fixed, 10 partial, 1 not fixed; per finding in [docs/AUDIT_2026_11_17_STATUS.md](docs/AUDIT_2026_11_17_STATUS.md)), adds public-v4, frozen QC thresholds, the interval decision, study management in the working directory and the truth-exclusion sensitivity, and ships a real-data evaluation (`results_real_cohort1/`, 10 isolates, three real tools). The full-suite QA result is in [docs/QA_RESULT_2026_11_18.md](docs/QA_RESULT_2026_11_18.md).

### Added -- audit follow-up (AU-021, AU-022, AU-045, AU-051)
- **Shared readers (AU-021).** `plasbench_common.read_fasta_records`, `iter_paf`, `read_table` and `paf_identity` are the one validated reader set: a duplicate FASTA id or an empty header is an error, a malformed PAF row is dropped, counted and warned about once, a zero-length block has identity 0.0 everywhere (`build_enterprise_view` used 1.0). `score_plasmids`, `contig_classification`, `make_truth`, `score_bins`, `score_amr_placement` and `build_enterprise_view` use them; scores on valid input are unchanged (`test/test_shared_readers.py`). Other readers in the repository are not yet moved.
- **Guard tests (AU-022).** `test/test_guard_mutants.py` covers the synthetic/real refusal, the commit secret scan and the TP clamp; each was checked by hand mutation.
- **Test honesty (AU-045).** The evidence-ledger test checks the enclosing definition and asserts the cited behaviour for 21 rows; `test_scoring_adversarial.py` labels known-optimism pins and asserts the corrected expectation beside them. Ledger line numbers for E1-E7 and E12 corrected.
- **Readers, bins and ledger (AU-021, AU-045, AU-048).** Twelve more modules read PAF or FASTA through the shared readers (`score_plasmids`, `score_bins`, `alignment_accuracy`, `bin_quality`, `feature_preservation`, `copy_number`, `long_read_support`, `call_structural_variants`, `scorable_truth`, `contig_crosscheck`, `validate_structural_evidence`, `compare_runs`) with unchanged scores; `score_bins` skips secondary alignments and refuses a target length that disagrees with the truth, as the base scorer does; the evidence-ledger test now asserts behaviour for 46 of 49 rows.
- **With and without the truth exclusion (AU-051).** `python/truth_exclusion_sensitivity.py` writes `benchmark.truth_exclusion_sensitivity.tsv` (stage 6, report Truth labels tab, `plasbench truth-exclusion-sensitivity`): base-level F1 under the NCBI labels and the evidence labels, rank and top-tool change, and the change for tools that share a database with the truth markers.
- **Run lock heartbeat (AU-009).** The lock holder touches `.run.lock.heartbeat` every 5 s; a lock whose heartbeat is older than `PLASBENCH_LOCK_STALE_SECONDS` (60) is stale even when its pid is alive, which covers pid reuse; the window's `lock_holder` applies the same rule (`test/test_run_lock_heartbeat.sh`).
- **Tool timeout preset (AU-010).** `PLASBENCH_TOOL_TIMEOUT_PRESET=generous` sets `TOOL_TIMEOUT_SECONDS=172800` (opt-in; the default stays no limit) and stage 4 says at the start when no limit is set (`test/test_tool_timeout_preset.sh`).
- **Download pin (AU-026).** The gplas2 source archive is pinned in `config/download_checksums.tsv` (fetched and hashed 2026-11-17); the databases over ~300 MB are not pinned.
- **Reconstruction headlines with and without the truth exclusion (AU-051).** `truth_exclusion_sensitivity.py --rescore-reconstruction` (stage 6) re-scores the binning F1 and CPRR under both truths from the stage-5 files (`test/test_truth_exclusion_reconstruction.py`).

### Fixed -- the 17 November 2026 independent audit (53 findings; see `audit-2026-11-17/` register)
- **Scores.** NMI, VI and ARI now penalise a plasmid no bin covers (unassigned bases are singleton clusters; AU-003). An AMR gene on a record in no bin is `unassigned_contig`, not `correct_plasmid` (AU-004). Contig F1 shows its excluded share and is marked not comparable with base F1 (AU-020). A sample with no provenance record is no longer assumed identity-valid (AU-029).
- **Truth provenance.** `classify_method` reads `OXFORD_NANOPORE`, `IlluminaMiSeq`, misspelt Unicycler, HGAP and the Illumina polishers (Polypolish, Pilon, ...); public-v4 and the negative controls are relabelled with `python/relabel_cohort_provenance.py` and their lock hashes updated (AU-005, AU-006, AU-014). `validate-cohort` warns where `truth_technology` and the assembly-method strategy contradict (AU-027).
- **Report.** Runs completed never exceeds 100%; contamination is FP/(TP+FP) as labelled; summary tiles count tools across tasks and show failed and skipped separately; the validity table and the leaderboard share one independent-unit count; run metadata shows version, databases, container and settings; input validation refuses a mismatched leaderboard and scores; small or empty shared-sample sets are flagged; a Tier 1-unreachable banner (AU-007, 012, 013, 015-019, 028).
- **Workflow.** Per-run temp folders and a run lock; adapters fail with "no output from <tool>" when only a log was written; process-group cancel and orphan recovery; `stalled` and `completed_with_warnings` job states; stage 4 exits 4 when every tool failed; stage 8 uses only current predictions; retries start clean; per-run thread counts and `stage_timing.tsv`; helper timeouts; atomic table writes (AU-001, 008-011, 030-033, 035, 044, 049).
- **Web window and security.** Run reports are served under a sandboxing CSP and bundle import refuses unlisted members; terminal commands are redacted before logging; the commit secret scan covers all text files up to 5 MB; database downloads record or verify a SHA-256; zip-bomb and reserved-name checks; `config/local.env` is owner-only and NCBI keys go in a POST body; new window controls and one task vocabulary (AU-002, 024-026, 036-041).
- **Housekeeping.** Seven unused functions removed (AU-043); documentation counts corrected (AU-042); review-ledger line pins updated.
- **Follow-up to the audit (partial items).** The five Popen pipelines (seqtk, filtlong, badread, the streamed decompressor, minimap2 | samtools) are bounded by `PLASBENCH_SUBPROCESS_TIMEOUT_SECONDS` and kill the producer (AU-044). Stage 4 checks each prediction FASTA and marks a malformed one failed at once, and pre-flights the PlaScope, plsMD, Plasmer and MOB-suite databases as it already did for Platon, geNomad and PLASMe (AU-035). `PLASBENCH_TIME_BIN` points stage 4 at another GNU time, which is how the blank-memory note is now tested (AU-033). The stale-lock handling of the run lock is serialised by a mkdir guard (AU-009). `config/download_checksums.tsv` is a registry of download checksums that `verify_or_record_download` reads; `PLASBENCH_REQUIRE_CHECKSUMS=1` refuses an unpinned download; the Dockerfile takes an optional `GPLAS2_SHA256` (AU-026; no value is pinned yet because none could be verified offline). The window explains a rank, words an exit-0 run with failed tools as 'completed with warnings' in the toast, shows a `retrying` state, and the commit page has a Copy patch button that uses `git/show` (AU-041, AU-010, AU-039).
- **Not fixed or only partly fixed:** see `docs/AUDIT_2026_11_17_STATUS.md`.

### Added -- thresholds frozen from real data; studies managed in the working directory
- **Short-read QC thresholds are frozen** (`docs/THRESHOLD_FREEZE.md`, file hash `0727af448900`): all ten rows `frozen`, set from a real-read pilot (`python/qc_pilot.py`, the first read pairs of 40 real public-v4 runs, `docs/validation/short_read_qc_pilot.tsv`; 20 of 60 could not be fetched, with reasons) and the ENA read counts of 7,129 runs. One change before freezing: `adapter_fraction` has no reject limit (stage 3 trims adapters; a good run had 66%). `gc_deviation` is frozen but inert and not backed by the pilot. The assembly QC limits (8.5 Mb, GC spread 0.12) are frozen unchanged with their evidence (0 of 3,428 genomes of 11 clinical species exceed 8.5 Mb; 361 of 3,799 other-taxa genomes do). Not frozen, with reasons: `MIN_ASSEMBLY_ADEQUACY` and the candidate-multiplicity limits.
- **`git init` lives in the working directory.** One repository for all studies, with a managed ignore block that reaches into every study (sample data, reads and tmp at any depth); a study that already has its own repository keeps it and is left out. Initialising inside a study is refused with an explanation. The Git page and side panel offer "Working directory: all studies" first.
- **Study management** (`plasbench/study_manage.py`, Workspace page -> Manage): notes and tags, rename, copy, archive and restore, delete with the files and bytes shown and the study's name typed back (blocked while a run uses the study), export and import of zip bundles with a manifest, schema version and checksums (import refuses path traversal, oversized bundles, damaged files and bundles from a newer PlasBench). Adopts the ideas of GenoSuv's working folder; rename, copy, archive and bundles go beyond it.
- Stale issues #1 to #4 (test entries) closed; 96 merged remote branches deleted (four unmerged ones kept as `archive/*` tags).

### Added -- the interval decision, and the negative-control search tools
- **Interval decision (pre-registered): `interval_method_stratified` = `bootstrap_t`.** For a species-balanced (stratified) mean the studentised cluster bootstrap is now the default (`PLASBENCH_CI_METHOD_STRATIFIED`): in the full simulation it is at least as good as the cluster-robust t in every stratified design and about 6 points better with one dominant species (0.94 against 0.88, which turns that design from below nominal to consistent with 95%). The unstratified interval stays `cluster_t`, and the dominant-study percentile rule still applies first. Recorded in `config/prereg_decisions.tsv` (decided by Claude as an expert, delegated by the project owner), the lock refreshed (70 decisions), and the committed simulation results re-run (every other column reproduced).
- `discover_ncbi_cohort.py --negative-controls` gained a bulk single-sequence filter (a plasmid-bearing genome has at least two sequences) and `--refseq` / `--hybrid-sequencing` to narrow the search: 22 of 1,500 *E. coli* candidates survive it. The plasmid-free cohort itself is `negative-controls-v1` from the same day's `discover_plasmid_free.py` (#114); an independent live search here found the same kind of isolates (*S. aureus* 24, *E. coli* 6, *K. pneumoniae* 2 candidates) and was not merged as a second cohort.

### Fixed -- the P0 items from the independent audit (`audit/`)
- **Zero-plasmid isolates in the binning scores.** `bin_f1`, `bin_precision`, `bin_recall` and `lw_bin_precision/recall/f1` (and the strict F1) are now blank, not `0.0000`, on an isolate with no true plasmid, as `docs/METHODS.md` already said and `score_plasmids.py` already did. Precision is a real 0.0 when something was binned there. Isolates that DO have plasmid are unchanged (a tool that bins nothing there still scores 0). Effect: negative-control isolates no longer enter a binner's mean as a forced zero.
- **Padded bins are now visible in the robustness analysis.** `lw_bin_f1_strict` (which charges sequence a tool put in a bin that aligns nowhere) is a `metric:lw_bin_f1_strict` row of the rank-robustness table. The pre-registered headline (`lw_bin_f1`, CPRR) is unchanged.
- **A stage no longer looks successful when a sample's job crashed.** Stages 4 and 5 now detect a per-sample job that died (previously a bare `wait` hid it and no row was written), finish and keep the other samples, then fail naming the crashed samples. `ALLOW_CRASHED_SAMPLE_JOBS=1` continues with a warning instead.
- **A tool that exits 0 and writes nothing is `failed`, not `completed`.** For mob_recon, Platon, plasmidSPAdes, geNomad, PLASMe, RFPlasmid, PlasmidHunter and Plasmer, the adapter now runs only if the tool left a file in its output directory; before, a silent crash was recorded as "no plasmids found".
- **Ctrl+C, TERM and HUP stop the tool.** The stage scripts now stop their child processes (TERM, then KILL after 5 s) instead of leaving the tool running with nothing watching it.
- **A laptop that sleeps no longer duplicates a run.** The window's job watcher keeps watching an `interrupted` run and puts it back to `running` when the runner's heartbeat returns, and Resume is refused while the original runner is alive.
- **Window: names containing an apostrophe, quote or backslash no longer break buttons.** Values placed in inline handlers and `data-run` attributes are now escaped for the context they are used in (`jsq`/`dattr` in `plasbench/data/ui.html`). Tests: `test_webui_inline_handlers.py`, `test_zero_plasmid_bin_scoring.py`, `test_job_sleep_resume.py`, `test_stage_failure_visibility.sh`.

### Added -- the remaining gaps from the literature review
- **PLSDB novelty** (`python/plsdb_novelty.py`, `plasbench analysis plsdb-novelty`; stage 6 when `PLSDB_FASTA` exists, `RUN_PLSDB_NOVELTY`): each truth plasmid is classed known, related or novel by the best PLSDB record (minimap2 asm20; thresholds `NOVELTY_*` in the settings), recovery is compared across the classes per tool with the gap to known and a study-clustered interval, and the class is a driver in the regression below. New report section "Novelty against PLSDB". Novel means no substantial relative in the PLSDB release used; the release provenance is shown. `database_containment.containment` gained an alignment preset argument.
- **Performance drivers** (`python/performance_drivers.py`, `plasbench analysis performance-drivers`; stage 6, `RUN_PERFORMANCE_DRIVERS`): one model per tool of per-plasmid recovery on plasmid size, repeat content, replicon family, resistance genes, species, read depth, recent/older arm and PLSDB novelty, with cluster-robust intervals (studies as clusters, t on studies - 1 degrees of freedom), a status that survives a correction for the number of terms, each driver's share of the explained variance, and "not estimable" with the reason for a tool with fewer than 30 plasmids or 5 studies. New report section "Performance drivers". Associations, not causes.
- **Plasmid-free negative controls** (`cohorts/negative-controls-v1.tsv` + lock, `python/discover_plasmid_free.py`): 136 RefSeq complete genomes with a single replicon, a long-read truth and a paired Illumina run, 12 species, 88 BioProjects, verified online. `validate-cohort` accepts a row marked `control_type=plasmid_free` only when its assembly declares no plasmid replicon. A single-replicon assembly shows the submitter deposited no plasmid, not that the strain has none; stated on every row.

### Added -- PlasmidEC as a benchmarked tool
- `plasmidec` (opt-in: `RUN_PLASMIDEC=1`, `plasbench run --plasmidec on`): the majority-vote ensemble of RFPlasmid, PlaScope and Platon (Paganini et al.; Teixeira et al. 2025 found it among the strongest detectors). `adapters/adapt_plasmidec.sh` takes its own `plasmid_contigs.fasta` as the hard call and fails, instead of reporting an empty prediction, when `ensemble_output.csv` is missing; `run_plasmidec()` maps each organism to its eight supported species and skips any other with a recorded reason. Registered in the capability, installer and database-release tables; tested on stand-in output and a stand-in launcher (the real tool was not run). Its published Teixeira outcomes now have a PlasBench counterpart in `compare-published`.
### Changed -- production readiness
- Fixed the scheduled **Real tools** workflow, whose Platon and plasmidSPAdes jobs failed on the fixture, not on the tools: Platon cannot train its gene finder on a 4 kb plasmid (`ORF prediction failed!`), so the check passes `--meta`; wgsim writes one constant quality character, from which SPAdes cannot infer the PHRED offset (`Failed to determine offset!`), so the workflow gives the simulated reads varied qualities. The production commands in `scripts/04_run_tools.sh` are unchanged. Whether the two now pass is confirmed by a manual run of the workflow (see the pull request).
- CI now runs the whole test suite on Python 3.9, 3.11 and 3.13 (`requires-python` is `>=3.9`; only 3.11 was tested). The first 3.9 run found a real bug: `Path.write_text(..., newline=)` exists only from Python 3.10, so saving settings or a tool from the window, writing a sample sheet, and the pre-registration editor all failed on 3.9; 13 calls now use `open(..., newline=)`. The test job is pinned to `ubuntu-24.04` because `ubuntu-latest` (26.04) has no Python 3.9 build.
- Added `SECURITY.md` (private reporting, supported versions, what is in scope) and `.github/dependabot.yml` (weekly GitHub Actions and monthly Docker base-image updates, each as a CI-tested pull request).
### Added -- fixes from the independent verification
- **The real-data run is in the repository**: `benchmark.report_cohort1` is renamed `results_real_cohort1` (10 isolates, PlasBench 0.2.3, three real tools) with a README saying what it supports and what it does not. The verification document had wrongly said no real-data result existed.
- **Binning: unaligned sequence is now counted beside the headline.** `score_bins.py --pred-fasta` writes `bin_unaligned_bp`, `bin_unaligned_fraction`, `lw_bin_precision_strict` and `lw_bin_f1_strict`; the leaderboard gains `mean_lw_bin_f1_strict` and `mean_bin_unaligned_fraction`. A bin padded with contigs that align nowhere scored a perfect headline; it now shows a low strict score. The headline definition is unchanged.
- **The run tables are checked before ranking** (`python/run_consistency.py`): duplicate runs, completed runs with no score and no recorded failure, scores with no status (errors); samples outside the sheet (a warning). Aggregation stops with a message unless `ALLOW_INCONSISTENT_RUNS=1`, and then the report carries a banner. A malformed or truncated `scores.tsv` stops with the file, line and value instead of a traceback.
- **Synthetic data stays out of real reports** (`python/data_nature.py`): a run that mixes `sample_origin = synthetic` samples with real ones is refused by aggregation and by the report builder; an all-synthetic report carries a "Demonstration data" banner.
- The weekly real-tool check now fails a tool that calls nothing as plasmid; `test_reference_groups.py` is registered; six optional demo analyses no longer end in `|| true`; the Galaxy wrapper pin follows `pyproject.toml` with a drift test.

### Added -- independent verification of the earlier audits
- `docs/INDEPENDENT_VERIFICATION.md` challenges the first audit, the second-review response and the performance audit on `main` at `17c9936`, classifying each finding and recording what was run versus read. New findings: bins padded with sequence that aligns nowhere keep a perfect binning score (verified with seven constructed cases); the report accepts missing, stale or duplicate runs without an error; the weekly real-tool check has a pass floor of 0; one test is registered nowhere. Intervals under-cover a nominal 95% (81-94% in simulation). Verdict: ready for a pilot and external review, not yet citable as evidence that one tool beats another.
- Fixed: the documented command `plasbench plaseval-replication` does not exist; it is `plasbench analysis plaseval-replication` (README-level docs, FAQ, replication guide).

### Changed -- the real-tool check uses real reads for plasmidSPAdes and measures recovery
- plasmidSPAdes is now checked on **real reads** of a known isolate (SRR11905452, *E. coli* EcPF14, first 600,000 pairs; the plasmid is NZ_CP054231.1, 7,154 bp; `cohorts/public-v1.tsv` `upec_ecpf14`), because it picks plasmids by copy number against a chromosome and called nothing on synthetic or lone-plasmid reads. MOB-suite and Platon keep the pBR322 fixture.
- New measure **`plasmid_recovered`**: the fraction of the plasmid's 31-mers (either strand) found in what the tool called plasmid. The existing share compares sizes only. It exposed that plasmidSPAdes, which called 50 kb (share 7.0), returned **0.099** of the real plasmid; MOB-suite and Platon return 1.0. A tool recovering none of the plasmid fails; `expected.tsv` has a `min_recovered` column (mob_recon 0.9, platon 0.9, plasmidspades 0.05, set from the 2026-11-17 run as a regression guard, not as a standard of performance).
- The summary table gains `plasmid_recovered` and `expected_min_recovered` (appended).
### Added -- the verification items that were left open
- **Independent-truth runs:** `plasbench run --independent-truth-only` runs only the isolates whose truth is independent of the benchmark's reads (1,099 of the 7,227 in `public-v4`); with `--max-isolates N` the N is a balanced selection of those. The cohort file and its lock are unchanged.
- **Negative controls:** `plasbench discover-cohort --negative-controls` (and `discover_ncbi_cohort.py --negative-controls`) looks for complete genomes whose record declares no plasmid, paired with an Illumina run, as candidates for plasmid-free isolates. None has been added to a cohort yet: the live discovery and a curator's check are still to do.
- **Intervals:** `resampling.stratified_bootstrap_t_ci` gives the studentised cluster bootstrap a species-stratified form (it used to fall back to `cluster_t` whenever the ranking was species-balanced), and the full simulation now measures it. The default method is unchanged (see `docs/STATS_VALIDATION.md`).
- **Curation grade:** the report's cohort filter is now labelled *Curation grade* (with an explanation), and the README says what `truth_quality_tier` means and what it does and does not do.

### Added -- publication cohorts and comparison with a paper's outcomes
- `cohorts/pub-plsmd-novel.tsv` (68), `pub-plsmd-filtered.tsv` (63), `pub-mobsuite.tsv` (95), `pub-teixeira2025.tsv` (5) and the mixed `publication-v1.tsv` (168 isolates, each once): the isolates of the published benchmarks (plsMD 2026, MOB-suite 2018, Teixeira 2025), each verified by `validate-cohort --online` and locked, tier B, with `truth_match` (the assembly's plasmids against the plasmids the paper used: 291 of 294 rows exact), `paper_run_used` and `published_studies`. Every one of the 531 candidates is accounted for in `cohorts/candidates/publication_cohort_audit.tsv`; 245 of Teixeira's 250 need a rebuilt hybrid truth (list shipped), the others lack a deposited complete assembly or a recorded long-read platform.
- `plasbench build-publication-cohorts` (`python/build_publication_cohorts.py`): builds them from the candidate ledgers, `public-v4` and NCBI resolution, checking the truth plasmids by accession and taking the nucleotide records, assembly method and sequencing platform from NCBI.
- `cohorts/published/`: the papers' own outcomes in long format with a metadata file each (source URL, SHA-256, definitions, metric map, caveats): plsMD's per-plasmid recall for plsMD, MOB-suite and gplas (copied; the filtered set's mean plsMD recall is 93.07 percent, as the paper reports) and Teixeira's published contig calls for 13 tools, from which per-isolate precision, recall and F1 are computed and labelled as computed. `plasbench analysis build-published-outcomes` rebuilds them.
- `plasbench compare-published` (`python/compare_published.py`; stage 6 runs it when the sample sheet holds published isolates, `RUN_PUBLISHED_COMPARISON`): PlasBench's results beside the paper's, matched by BioSample (accessions compared without version or RefSeq prefix), studies never pooled, a published value PlasBench could not match counted as "published only", never zero. Per tool: pairs, published and PlasBench means, difference, correlation, share within tolerance and a verdict; per study, the agreement of the tool order. The report gets a "Comparison with published outcomes" section and the window's cohort details show how each publication cohort was built and the command to compare. See `docs/PUBLICATION_COMPARISON.md`.

### Fixed
- `validate-cohort --online` rejected a run whose SRA experiment holds several runs ("could not retrieve run-info row"); it now takes the requested run's row. Some candidates left out of `public-v4` as failed lookups may be affected: re-run `resolve-contributed-cohort`.

### Added -- run only the first N isolates, and the cohort Selection report
- `plasbench run --max-isolates N` (any N; *How many isolates* in New benchmark) runs a balanced N isolates of a cohort or sample sheet: species take turns, recent and older alternate, long-read-first truths first, one isolate per study before a second (`plasbench_common.balanced_order`); `--isolate-order file` takes the first N rows instead. The cohort file is untouched and a copy with the chosen rows is used (`plasbench/sheet_limit.py`). `public-v4` is written in this order (`balance_rank`).
- The window's **Cohorts** page has a **Selection report** pop-up for a cohort built from the candidate pool: where the genomes came from, the criteria, available / passed / selected, why the others failed, a per-species table and the sequence information of the selected genomes. It reads `cohorts/<name>.selection.json`, written by `plasbench selection-report` (`python/build_selection_report.py`) from the importer's and resolver's output.

### Added -- public-v4 and the read-QC pre-check (contributed pool, verified at NCBI)
- `cohorts/public-v4.tsv` (+ lock, selection report, per-candidate audit): every genome of the contributed pool that verified at NCBI, 7,227 isolates of 943 species from 1,818 BioProjects, all tier B, all re-verified by `validate-cohort --online`. 1,539 recent (public from 2025-01-01) and 5,688 older; 3,552 long-read-first, 2,522 short-read-first, 1,153 unclassified truths; 98 are the first balanced selection (`panel_subset=core`). Written in balanced order, so `plasbench run --max-isolates N` runs a fair miniature. About 5 TB of reads for the whole panel; no tool has been run on it. The design is recorded in `docs/COHORTS.md` and `cohorts/README.md`. The accession ledger now covers it.
- `plasbench resolve-contributed-cohort` (`python/resolve_contributed_cohort.py`): verifies candidates at NCBI, replaces the pool's umbrella BioProject with the real one, picks the best SRA run, and runs the pre-download read-QC check (depth, read pairs, read length from SRA run-info, graded against `config/short_read_qc_thresholds.tsv`). It cannot see base quality or pair integrity: stage 3's `short_read_qc.py` still decides on the downloaded reads.
- `plasbench import-contributed-cohort --arm` labels a selection so two runs can be combined; `validate_cohort.run_metadata` also returns `spots` and `avg_length`.

### Added -- literature and public-data review: AMR regions, synteny ribbons, publication cohorts (16 November 2026)
- `python/report_amr_regions.py`: interactive AMR regions view (truth resistance regions with mobile context, a lane per tool with per-gene placement and flank coverage, a verdict per region, a funnel of where resistance information is lost); report section *AMR regions*.
- `python/report_synteny.py`: interactive synteny ribbons (order and orientation of each tool's records on a truth plasmid, identity shading, strand and identity filters, details panel); report section *Synteny ribbons*.
- Candidate cohorts adopted from publications: plsMD filtered (80 isolates, 244 plasmids), plsMD novel (68, 269), MOB-suite benchmark (133, 377), with supplement tables, ENA run metadata and a Teixeira ground-truth summary (`cohorts/candidates/PUBLICATION_COHORTS.md`, `python/build_publication_cohort_candidates.py`). Candidates only: assemblies are not resolved.
- FAQ Q43, external review log entry R10. Phylogeny, clustering and relatedness figures were not adopted (outside the benchmark).

### Added -- your own isolates: a template, a folder scan, a quick test, and a plain way out of every error
- **`plasbench intake`** (`python/intake.py`) and a rebuilt **Your own isolates** page. `template local|cohort|truth` writes a sheet to fill in with the rules written at the top (downloadable in the window); `scan FOLDER...` finds isolates under the folders you name (read pairs by `_1/_2`, `_R1/_R2`, Illumina lane names; lanes joined; the isolate named from the file or the folder), matches each reference FASTA to its isolate by name or folder **with a stated confidence**, and gives one FASTA to several isolates to none; `stage` places the files with the same code as `init-local` (now one shared function), compresses uncompressed reads, joins lanes, writes the sheet with a guessed organism and `NA` for reads-only isolates; `check` is the quick test.
- **The quick test** opens every file the way a run will: FASTQ validity, mates in step, short-read length, reference readable / DNA / unique names / not a draft, truth table against the reference, and **reads versus reference by 21-mer containment**, which catches a reference from a different strain or species that no file name or format check can see (80% or more passes, 30-80% warns, less fails).
- **Every error has a code, plain steps and a guide section** (`docs/INPUT_GUIDE.md`, one section per code; a test keeps the codes and the guide in step). **`check --fix`** (the window's *Fix what can be fixed*) repairs what has one right answer: a `.gz` that is plain text, differently named read files (copies; originals kept), a missing truth table (drafted), wrong capitals / stray spaces / Windows line endings in a truth table, missing reference sequences (added as `REVIEW`), the template's example row. It never decides plasmid or chromosome. **Label sequences** in the window is the one decision left to the person.
- Fixed: an empty `assembly_accession` (the documented reads-only row) shifted the read prefix into the accession column in every stage, because bash `read` collapses empty tab fields; `read_samples` now yields `NA`, which the stages already treat as "no reference", and the README example uses `NA`.
- Tests: `test/test_intake.py` (templates, scan layouts, staging, the wrong-organism reference, every repair, guide coverage) and `test/test_intake_ui_browser.py` (a real Chrome through the whole page; `PLASBENCH_BROWSER_TESTS=1`).

### Added -- 215-question reviewer assessment: ranking stability, assembler sensitivity, reference evidence audit (16 November 2026)
- `python/ranking_stability.py` (stage 6, `RUN_RANKING_STABILITY`): leave-one-study-out, leave-one-species-out and equal-study-weighted rankings, the largest study's share, Kendall tau and a verdict; `benchmark.study_sensitivity.tsv`, `.species_sensitivity.tsv`, `.ranking_stability.tsv`; report section *Ranking stability*.
- `python/assembler_sensitivity.py`: re-ranks the tools across runs that differ only in the assembly and says whether the leader depends on it; optional standalone HTML.
- `python/reference_evidence_audit.py` (stage 6, `RUN_REFERENCE_EVIDENCE_AUDIT`): one row per isolate with tier, independence, evidence recorded, flags and a strong / usable with caveats / weak status with reasons; report section *Reference evidence*.
- `docs/REVIEWER_ASSESSMENT_MATRIX.md` and `.tsv`: all 215 questions with component, status, evidence and what is still needed (a self-assessment, not independent review); FAQ section K (Q36 to Q42); external review log entry R9.
- Descriptive only: none of these change a score or a ranking.
- `docs/IMPLEMENTATION_CATALOGUE.md`: one document listing everything PlasBench implements (22 capabilities with what, why, files, settings, outputs, report sections, tests and limits; the pipeline stages; every tool, module, registered output, run switch and merged change; what is not implemented). Sections 5 to 9 are generated by `python/build_implementation_catalogue.py` and checked by `test/test_implementation_catalogue.py`.

### Changed -- the pre-registered scoring decisions are confirmed, recorded, and changeable in a controlled way
- The project owner confirmed all 29 `proposed` pre-registered decisions as proposed (16 November 2026): the task endpoints, `headline_independence`, `headline_min_clusters`, `interval_method`, `dominant_study_share`, `tool_timeout_seconds`, the truth-audit sizes, the scorecard weights and bands, `map_max_bp` and `amr_flank_bp`. None is `proposed` or `TO_FIX` now; the plan is no longer a draft.
- **The tool time limit is no limit, by decision.** `tool_timeout_seconds = 7200` (two hours) was proposed and confirmed with the rest, and the check that compares every decision with the program's default showed the program still ran with no limit. The project owner then decided that two hours is not realistic: the limit applies per tool per isolate, slow tools and large isolates take many hours, a pipeline with many tools and inputs can run for days, and a timeout scores the tool zero, which biases the ranking. The decision was changed to no limit through the new change flow (`unset` in `prereg.tsv`, blank in `TOOL_TIMEOUT_SECONDS`; both are in `config/prereg_decisions.tsv`). Set a generous limit only to stop a truly stuck run. A new test compares every decision that is a setting with its program default so a decision and the program cannot drift apart.
- **A decision record**: `config/prereg_decisions.tsv` (date, parameter, confirmed or changed, old and new value, who, why), seeded with the 29 confirmations. **Plain-language text** for every decision: `config/prereg_plain.tsv` (what it decides, what changes if it is changed, what kind of value it takes).
- **A way to change a decision**: `plasbench analysis prereg list | show | history | confirm | set | lock | check | doc` (`python/prereg_admin.py`), and a **Scoring decisions** page in the window (search, topics, status, every decision in plain words, **Change** with a required reason and name, the decision record, **Lock the decisions**, and a flag when a setting on this computer departs from the decision). A change edits exactly one row of `prereg.tsv`, records itself, sets this computer's setting, warns that earlier and later results are not comparable, and makes the lock stale. A decision built into the scoring code, or a scorecard table, cannot be changed from here: the page says why.
- `docs/PREREGISTRATION.md` is rewritten as a plain-language guide (what it is, what was decided, how to look, how to change, the lock, questions); its table of all decisions is generated from the data and tested. Tests: `test_prereg_admin.py`.

### Added -- a configurable leakage screen
- `LEAKAGE_CUTOFF_POLICY` (`per_tool` default, or `fixed_date` with `LEAKAGE_CUTOFF_DATE`) and `LEAKAGE_DATE_BASIS` (`earliest_public` default, `assembly`, `read`) in `config/config.sh`, so they appear in `plasbench ui` Settings; `python/flag_database_overlap.py` and stage 6 use them, `benchmark.database_overlap.tsv` gains `date_basis` and `cutoff_policy` columns, the manifest records them, and the report states the policy above the overlap counts. Defaults reproduce the earlier behaviour for sheets without `first_read_year`.

### Fixed -- the window disconnecting at random, and the icon that did nothing
- **Random "PlasBench disconnected".** The window's server listened with the standard backlog of 5, and the page opens many connections at once; on Windows a connection that finds the backlog full is refused outright, which the page took for a dead server (measured: 39 of 1,800 concurrent requests refused). The server now listens with a backlog of 256, speaks HTTP/1.1 keep-alive (one connection carries many requests), ignores clients that vanish mid-request, closes a refused POST's connection so an unread body cannot corrupt the next request, survives an error in its accept loop, and answers a repeated POST with the first run's response (`X-PlasBench-Req`), so a retried "start the benchmark" can never start it twice. The page retries a network failure quietly with backoff before it says anything, stands its pollers down while the connection is down, and reconnects by itself (probes grow from 2 s to 10 s, and run at once on wake, network return and tab focus).
- **The Retry button works.** It used to reload the page, which does nothing useful when the server is down. It now runs a real check (is the server answering? is this window's key still valid?), says honestly what it found ("Still not reachable, attempt 3, trying again in 5 s"), reconnects without a reload when PlasBench is back, and when PlasBench was restarted (new key) says the window must be reopened instead of pretending a retry can help.
- **The icon that did nothing, however often it was clicked.** The window is a Chrome or Edge window with a PlasBench-only profile; a stale lock in that profile (a browser that crashed, or a process id that was reused) makes the browser hand the URL to a browser that is not there and exit silently, and PlasBench never checked that a window appeared. Now stale profile locks are cleared first; the launch is verified (the server records when a window last loaded the page, shown in `/healthz`); a launch that produced no window is retried with a fresh profile and then in the default browser, without a second click, and if nothing works the message says so and gives the address. A server record left by a crash is recognised as stale (nothing answers, or a different server answers), two quick clicks start one server, and the launcher script reports a failed start with a notification and the log path instead of vanishing.
- **"This address needs the session key".** Three causes, three fixes. (1) The key cookie was shared by every PlasBench port on 127.0.0.1, so two PlasBench servers (or a stale one) overwrote each other's key and a reload of the other failed: the cookie is now named for the port and kept for 30 days, so a restarted browser keeps its key while the server runs. (2) A reload of the same tab lost the key even though the tab still held it in its own session storage: the explanation page now uses that once and reopens the window (the key is never in the page itself, and a stale key cannot loop). (3) The page was a dead end: it now says plainly what happened and the three ways back in (click the icon again, `plasbench ui`, the printed link). The key rule is unchanged: another program or user on the machine still cannot open PlasBench from the bare address.
- **Closing the terminal no longer stops PlasBench.** `plasbench ui` ignores SIGHUP (Quit in the window and Ctrl+C still stop it), so a closed terminal can no longer take the server, and with it the window, away.
- Tests: `test_ui_connection.py` (real server: burst, keep-alive, request replay, aborted clients), `test_app_launch.py` (stale locks, the verified ladder, stale records, the launch lock), and `test_ui_connection_browser.py` (a real browser with the network cut; `PLASBENCH_BROWSER_TESTS=1`).

### Added -- the contributed RefSeq/SRA candidate pool and a seeded, cluster-aware importer
- `cohorts/candidates/contributed-refseq-sra/`: 8,812 RefSeq Complete Genome / SRA pairs (and their 24,606 plasmids) from a collaborator, stored gzipped with SHA-256 pins and a `SOURCE.md` that lists what it does and does not establish.
- `plasbench import-contributed-cohort` (`python/import_contributed_cohort.py`): long-read-first, one isolate per read-BioProject cluster (the pool's `bioproject` column is the RefSeq umbrella on every row), seeded and order-independent, with a reason for every rejected row, `--released-after/--released-before` and a `--date-basis` (`assembly`, `read`, `earliest_public`). Output is unverified until `validate-cohort --online`.
- `plasbench_common.leakage_release_date` / `parse_iso_date`: the one definition of "when did this genome become public", for the importer and, next, the leakage screen.

### Added -- PlasEval cohort result, confirmable by any user (16 November 2026)
- The 53-isolate comparison with the original PlasEval program finished: 211 of 212 pairs compared, 210 agree within 0.001, 0 disagree, 1 capped-search upper bound (0.003), 1 original timeout. The original's answers are kept in `cohorts/plaseval_ecoli53/original_reference.tsv`; `python/plaseval_replication.py` compares with them when no PlasEval checkout is installed and says so on the page, so any user who re-runs the cohort can confirm the result in the HTML. Finished page: `cohorts/plaseval_ecoli53/replication_report.html`.

### Added -- reviewer questions: short-read QC gate, assembly selection policy, candidate multiplicity (16 November 2026)
- **Short-read QC gate** (`python/short_read_qc.py`, stage 3, `config/short_read_qc_thresholds.tsv`): measures each raw read pair before assembly (integrity, read pairs, depth, quality, read length, GC, N, adapters, duplicates, pair synchrony) and decides PASS, WARN or REJECT with the reason. `SHORT_READ_QC_MODE`: `report` (default) flags and excludes only an integrity failure, `enforce` also excludes a threshold REJECT (status `rejected`, not assembled, tools skipped as "short-read QC rejected", never scored as a tool failure), `off`. Thresholds are provisional until frozen on pilot data; their hash is written to every QC row. Outputs `short_read_qc.tsv` and `short_read_qc_status.tsv`.
- **Assembly selection** (`python/assembly_selection.py`, stage 3): every candidate assembly is measured (contigs, N50, L50, length, GC, optional read support via minimap2) and kept in `assembly_candidates.tsv`; a declared policy (`ASSEMBLY_SELECTION_POLICY`: `fixed` or `quality`) chooses from assembly-side evidence only, never the truth or a score; nothing is substituted silently when no candidate is eligible. `ASSEMBLY_SELECTION_MODE` `report` (default) / `enforce` / `off`; `ASSEMBLY_ALSO` runs alternative assemblers.
- **Candidate multiplicity** (`python/candidate_multiplicity.py`, stages 5 and 6): every predicted record is accounted for; per truth plasmid the best-candidate coverage, the combined (union) coverage and the redundancy; per candidate primary, complementary fragment, redundant, chimeric, off-target or unmapped. Descriptive: it never changes a score. Tables `benchmark.candidate_multiplicity.tsv`, `benchmark.candidates.tsv`, `benchmark.candidate_intervals.tsv`.
- **Three report dashboards** (`python/report_reviewers.py`): a MultiQC-style read-QC table with a cohort summary, a QUAST-style assembly comparison (worst to best per row, selected assembly marked) and Alvis-style candidate tracks with a coverage strip.
- `docs/EXTERNAL_REVIEW_LOG.md`: every review received, what was asked, how it was answered and what validated it, with human reviewers, AI-assisted reviews and automated validation kept apart; `test/test_external_review_log.py` keeps its references real. FAQ section J (Q32 to Q35).
- Provisional and open: the QC, size, read-support and candidate limits must be frozen before the main benchmark; running every tool on every alternative assembly, taxonomic contamination screening and a real-cohort run of the multiplicity analysis are not done.

### Added -- the PlasEval-paper cohort, binning error-profile charts, and a comparison gate against the original program
- `cohorts/plaseval-ecoli53.tsv`: the 53 *E. coli* isolates of the PlasEval paper (accessions from its `Ecoli_samples.csv`), with the paper's published ground truth and tool bins (MOB-recon, HyAsP, gplas2, PlasBin-flow) in `cohorts/plaseval_ecoli53/bins` (CC BY 4.0, credited). Schema-validated; the online NCBI check has not been run. Reference tier 3 (Unicycler hybrid on the same reads): a replication panel, not a headline one.
- `plasbench analysis plaseval-replication` scores the paper's bins with PlasBench and writes tables and an HTML page; with the original program found it runs it on the same pairs. PlasBench alone, on the real bins: mean dissimilarity 0.253 (MOB-recon), 0.316 (gplas2), 0.370 (PlasBin-flow), 0.479 (HyAsP) at alpha 0.5. Not yet compared with the original on these bins.
- `python/report_fig_binerrors.py`, in the report's Bin agreement section: error profile by tool (extra, missing, over-merged, fragmented), tool-by-part grid, precision against recall per tool, F1 against agreement with the truth, error composition per isolate, isolate-by-tool grid, tool-agreement matrix, a length-exponent stability table, and a reading list computed from the data (which error dominates, tools with the same F1 but different errors, whether the order depends on the exponent, capped searches). Pure SVG, colour-blind-safe, descriptive only.
- `python/plaseval_gate.py` and `RUN_PLASEVAL_GATE` (`auto` by default, `on`, `off`): stage 6 runs the original PlasEval program on the bins stage 5 exported and compares dissimilarity and best-match precision, recall and F1. Verdicts PASS, FAIL, PARTIAL, NOT_RUN, NO_DATA in `benchmark.plaseval_gate.json` and the report; `on` stops the run when the original is missing or disagrees; a capped PlasBench search is an upper bound, never below the original. The original is found through `PLASEVAL_SRC` or `~/.local/share/plasbench/tools/PlasEval`; it is never bundled (no licence).
- The repeat-aware search is faster: costs are kept incrementally and the cheapest pairing is tried first. On the paper's real bins the search time fell from about 97 s to 35 s and the capped searches from four to two, with the 59-case agreement with the original unchanged.
- `docs/PLASEVAL_REPLICATION.md`: what ships, what has been measured, and the commands to run the comparison on a computer that can.

### Changed -- third review (registry, intervals, documentation)
- `tool_capabilities.derived_task()` is strict: a reassembler is never derived to be a classifier (the old fallback did that for a reassembler with `binning_capable=no`), contradictory rows are errors, and a derived task is reported on stderr. The shipped registry declares `evaluation_task` for every tool; `test_registry_tasks.py` pins it (plasmidSPAdes is `sequence_reassembly`).
- Percentile fallback for dominated cohorts: when one study holds more than 30% of the observations (`PLASBENCH_DOMINANT_SHARE`, `PLASBENCH_DOMINANT_FALLBACK`), the leaderboard and paired intervals use the percentile cluster bootstrap instead of cluster t. New leaderboard columns `max_cluster_share`, `dominant_study` (appended after `ci_method`; `ci_method` now records the method actually used); a Headline design table of study structure. A new full simulation (committed in `docs/stats_validation/`) measures the rule: dominant-study coverage rises from 64-79% to 87-91%; the statistics stay provisional.
- `PLASBENCH_CI_METHOD`, `PLASBENCH_DOMINANT_SHARE`, `PLASBENCH_DOMINANT_FALLBACK` and `HEADLINE_REFERENCE_INDEPENDENCE` are now recorded in the run manifest (the first and last were missing).
- Documentation: the Methods document no longer describes the retired track-specific CPRR endpoint or the three-class independence names; the guide lists `public-v3`; `test_docs_consistency.py` checks tasks, endpoints, independence classes, cohorts, the interval defaults and the proposed pre-registration rows against the code.
- AMR placement: a regression fixture shows that agreement of the replicon type does not make a placement correct.

### Added -- repeat-aware PlasEval dissimilarity, checked against the original program
- `bin_agreement.py` now pairs the copies of a contig that sits in several bins, as PlasEval does (a maximal matching per repeat family, the lowest total dissimilarity found by branch and bound; every copy counts in the normaliser). `--repeats drop` keeps the earlier first-copy behaviour; `DISSIMILARITY_REPEATS` and `DISSIMILARITY_MAX_CALLS` configure it. A search that reaches the cap keeps the best pairing found and is marked `capped` in the new `dissim_repeat_search` column; `dissim_repeat_families` counts the repeat families.
- `scores.tsv` also records the dissimilarity at length exponent 0 and 1 (`bin_dissimilarity_alpha0`, `bin_dissimilarity_alpha1`) beside the configured alpha (default 0.5), so a reader can see whether a verdict depends on how contig length is weighted.
- `test/test_plaseval_crosscheck.py` now compares the dissimilarity in every case, including hand-built and seeded random cases with repeated contigs. Run on Linux against `github.com/acme92/PlasEval` (commit 8238356) it agreed on all 59 cases, 44 with repeated contigs. It still only runs when `PLASEVAL_SRC` points at a PlasEval checkout.

### Added
- **Run sessions: a run is never lost, and you can see, resume and open every one.** Runs started from `plasbench ui` now run under a detached runner (`plasbench/jobrunner.py`) that keeps the run's pid, a heartbeat and its exit code beside its log, so a run survives the window closing, a lost connection, the terminal being closed or **Quit and keep running**, and a new window finds it again (before, every "running" job was relabelled "interrupted" on restart and could not be followed). *Runs & reports* gains **Run sessions**: Ongoing (stage, isolate and percentage progress parsed from the log, Follow progress, Cancel), Needs attention (failed, interrupted, cancelled: **Resume** re-runs the same command and reuses finished work), Completed (Open report, Run again), with details, a badge and a one-time notice for runs that stopped unseen, and `#runs/attention` deep links. A lost connection now shows a retrying banner instead of a dead end; the full-screen notice appears after 45 s and says runs are not lost. Quit asks whether to keep runs going or stop them. Answers to a run's question reach it from a new window. New API routes `run-sessions` and `jobs/<id>/resume`; `shutdown` takes `keep`. Tests: `test_job_survival.py`, `test_webui.py`.
- **A persistent "benchmarking is running" toast in the window.** Starting a benchmark (or the demo) from `plasbench ui` shows an animated toast (spinner, sweeping bar, live elapsed time) the moment the button is clicked. It lives in the page shell, so it stays while you move between pages, is restored when the window is reloaded, says "Cancelling…" during a cancel, goes away when the run ends (the done or failed message follows) and opens the console when clicked. Reduced-motion settings are respected.
- **Check for updates in the window** (Setup, Maintenance): asks GitHub whether a newer release exists, only when pressed, and offers a confirmed one-click upgrade. `plasbench --help` and the README upgrade section now also cover the offline `--archive` install, `plasbench ui --tab` and `plasbench desktop-icon`.

## [0.4.1] - 2026-11-16

A fixes-only release: first-run problems reported from two Windows/WSL machines. Scores and rankings are unchanged from v0.4.0.

### Fixed -- first install and first launch
- **The desktop icon did nothing.** The launcher ran with `set -u`, and conda's own activate scripts (gcc and others) read variables they never set, so the shell exited with `SYS_SYSROOT: unbound variable` before the window started. `set -u` is now relaxed only around activation (`scripts/plasbench_launcher.sh`), with a regression test that fails without the fix.
- **`plasbench install-tools all` failed on a small PC.** The Trycycler environment (Trycycler, Flye and Medaka's PyTorch stack) is a very large solve and was killed for memory (exit 137), which failed the whole install although every other tool had installed. The base profiles (core, assembly, mobsuite, reconstruction) are still required; any other tool that cannot install is listed with how to retry, and `all` exits 0. A kill explains how to give WSL more memory (`.wslconfig`), and a warning appears before the Trycycler solve when under about 8 GB is free.
- `env/install_tools.sh` was stored as non-executable in git although its `all` loop re-invokes it; a plain git checkout failed every profile with "Permission denied". It is now executable.
- **A failed download now says why.** `scripts/install_latest.sh` reports curl's status; for a DNS failure ("Could not resolve host", common in WSL2 and behind VPNs) it says the network is the problem and gives the fixes. The new `--archive FILE` option installs a release file already on disk with no network, checking the `.sha256` beside it. README troubleshooting has a row for it.

### Fixed -- the window and the browser
- The PlasBench window opens in its own browser profile with extensions, sync and notifications off, or in a private window when no separate profile can be made; it never uses the everyday profile (`plasbench/appwindow.py`). PlasBench's page loads nothing from the internet, so unrelated advertising pages that open alongside it come from the browser or the computer, not from PlasBench.
- The "session key" page now says the key is new at every start, so an old tab or bookmark stops working, and how to get the full link again.

### Changed -- sample-level data stays out of git
- A study repository's managed `.gitignore` now ignores per-sample sub-folders (`results/*/`), `data/`, `reads/`, `assembly/`, `predictions*/`, `metadata/`, `clinical/` and files named for patient, clinical or line-list data, and more sequence and variant formats. The commit scan blocks the same files if forced in and blocks more direct-identifier columns (patient id, medical record number, NHS number, ward, bed number). A study repository made with the older block is upgraded the next time the block is ensured. Files already committed stay tracked until `git rm --cached`.
- The program repository's own `.gitignore` keeps sample-level sequence, alignment and metadata files untracked.

### Added
- `docs/INDEPENDENT_REVIEW.md`: an independent scientific review of PlasBench with an evidence ledger checked by `test/test_independent_review_ledger.py`.
- The README links the step-by-step lab guide from the top and its section links are fixed.
- `test/test_install_wiring.py` fails when the code calls an external tool no install route declares; mash, samtools, barrnap and the annotation callers are now wired into `install-tools` profiles and the setup check.

## [0.4.0] - 2026-11-15

### Added -- complete statistics simulation study, results by number of studies
- `simulate_validation.py` now simulates dominant and heavy studies, within-study correlation, missing outputs, resource failures (per isolate and whole studies), a dominant species (stratified functions) and Holm over many comparisons; results are summarised by number of independent studies (`benchmark.stats_validation_by_studies.tsv`) with a status that stays provisional unless a full run supports it. `--workers` runs scenarios in parallel.
- Full run (86 rows, all three interval methods) committed in `docs/stats_validation/` and written up in `docs/STATS_VALIDATION.md`: tests and Holm are calibrated; cluster-t (the default) covers 94-96% with balanced or moderately unbalanced studies but only 64-79% with a dominant study or two heavy studies; the percentile bootstrap under-covers elsewhere. The statistics stay provisional.

### Changed -- reference independence is its own classification (review of the reference standard)
- `truth_provenance.py` records two separate things per reference: `reference_quality` (validated / partially validated / provisional, the tier) and `evaluation_independence` (independent / partially independent / dependent / unknown, with `independence_reason`). Appended columns; the tier stays.
- The primary analysis needs a reference that is within `HEADLINE_MAX_REFERENCE_TIER` AND independent (`HEADLINE_INDEPENDENCE`, default `independent`), from at least `HEADLINE_MIN_CLUSTERS` independent clusters counted over the qualifying references only. Dependent and unknown references never enter it. Before, a tier-2 reference polished with the benchmark's own reads counted as primary; it is now partially independent and a sensitivity analysis. The pre-registration row `headline_independence` is marked proposed.
- Sensitivity populations: sensitivity 1 adds partially independent references, sensitivity 2 is every reference (`independent_references_only` and `independent_or_partial_references` cohort variants in the rank-sensitivity table; `benchmark.reference_independence.tsv`; per-class table and the two columns in the report's Headline design tab). README and the Scientific guide state the full rule.

### Fixed -- AMR placement forced one record per plasmid on classifiers
- `score_amr_placement.py` matched every tool's records to plasmids one-to-one, so a classifier that reported two contigs of one plasmid had the second contig marked wrong. It now takes `--task` (the registry's `evaluation_task`; stage 5 and the demo pass it): binners stay one-to-one; classifiers and reassemblers attribute each record to the plasmid it overlaps most.
- AMR-PRR and the pairs-kept-together figure are blank for classifiers (no plasmid-level reconstruction claim); the report says "not applicable (classifier)" and explains the rule. New columns `evaluation_task` and `attribution` (appended). Regression test `test/test_amr_placement_by_task.py`: one plasmid, two resistance genes on two contigs.

### Fixed -- classification, binning and reassembly were conflated (review of the task logic)
- The task of a tool was decided by `binning_capable` alone, so every tool that was not binning-capable was a classifier even when it reassembles plasmid sequences (plasmidSPAdes, and the demo's `spades_like`), while Plassembler, Hybracter and plsmd, which also reassemble, shared one reconstruction track with the binners. `config/tool_capabilities.tsv` now has an explicit `evaluation_task` column (`classification`, `binning_reconstruction`, `sequence_reassembly`) and the ranking code reads it (`headline_design.Design`, `tool_capabilities.evaluation_task`); `binning_capable` only says whether the output is a set of per-plasmid units that the bin metrics can score (yes for binning and reassembly, no for classification) and the registry reader refuses a row where the two disagree. A registry without the column keeps its old answers, telling a reassembler from a binner.
- Each task has its own pre-registered primary endpoint on every input track: base F1 (classification), length-weighted binning F1 (binning reconstruction), isolate-level CPRR (sequence reassembly). The track-specific exception that sent long-read and hybrid binners to CPRR is gone. `config/prereg.tsv`: `primary_endpoint` revised and `primary_endpoint_long_read` replaced by `primary_endpoint_reassembly`, both marked *proposed* until you confirm them (they were *fixed*).
- plasmidSPAdes and the demo's reassembler are now bin-scored (each reassembled record is its own bin, as `adapt_plasmidspades.sh` writes it), so they get a CPRR; the leaderboard shows three task groups.
- Recommendations are made for one task: `select_operational_method.py --task` takes `binning_reconstruction` (the default, as before minus the reassemblers), `sequence_reassembly`, `classification`, `all`, or the old `reconstruction` (= binning).
- A user tool's manifest states `task = binning_reconstruction`, `sequence_reassembly` or `classification`; the old `task = reconstruction` still means binning. The setup window lists and filters the three tasks. Results written before the split (task `reconstruction`) still render, labelled as older. `test/test_evaluation_tasks.py` is new.

### Release summary

A feature release that also changes how tools are scored and ranked: **scores and rankings from v0.4.0 are not
directly comparable with v0.3.0 or earlier**. New: the correct plasmid reconstruction rate (CPRR) with SV-PRR and
AMR plasmid context, the burden of unverified predicted sequence, a metric registry and evaluation ladder, more truth
audits, a structured evidence record per reference, real-binary checks, database provenance and validation tiers,
new report figures, a three-way recommender comparison, study folders, and a window that reuses what is already
installed. Changed: permutation tests need six independent units, the primary analysis is reported unavailable
instead of silently falling back, the recommendation model uses truth-free features only, and (after the second
external review) tools are ranked in the task their output declares, references polished with the benchmark's own
reads leave the primary analysis, intervals use a cluster-robust t method chosen by simulation, and AMR placement no
longer penalises tools that do not bin. See the [release notes](docs/releases/v0.4.0.md) and
[docs/reviews/SECOND_REVIEW_RESPONSE.md](docs/reviews/SECOND_REVIEW_RESPONSE.md). Compare: [v0.3.0...v0.4.0](https://github.com/ubeffiong/plasbench/compare/v0.3.0...v0.4.0).

### Changed -- the second external review (P0 and P1)
- **Evaluation task per tool.** `config/tool_capabilities.tsv` declares `evaluation_task` (`binning_reconstruction`, `sequence_reassembly`, `classification`) and `output_unit` from each tool's output contract. A tool without bins was ranked as a contig classifier, so plasmidSPAdes shared a leaderboard with Platon; it now has a reassembly track ranked by base-level sequence-recovery F1. User manifests accept `task = reassembly`; an older registry falls back to `binning_capable`. Each metric in `config/metrics.tsv` lists the tasks it can score. Leaderboards say what their ranking metric measures (binning F1 is grouping, not complete reconstruction).
- **Reference independence beside reference quality.** `truth_provenance.py` writes `reference_independence` and `reference_group`. By default (`HEADLINE_REFERENCE_INDEPENDENCE=independent`, pre-registered as proposed) a tier 2 reference polished with the benchmark's own reads is a dependent reference: it leaves the primary analysis and appears in the new `benchmark.reference_independence.tsv` (mean, rank and their change from the independent group), shown in the report. The headline design records the composition. `any` restores the tier-only rule.
- **Intervals chosen by simulation.** The percentile cluster bootstrap under-covers with few studies. `resampling.py` adds a cluster-robust t interval (CR1, t on G−1 df, stratified form) and a studentized cluster bootstrap; `simulate_validation.py` measures all three, plus stratified scenarios and the Holm family-wise error. The leaderboard and comparison intervals use `PLASBENCH_CI_METHOD` (default `cluster_t`), recorded in every output.
- **Effect before significance.** Paired comparisons gain `effect_status` and `testable`; equivalence needs an interval (`not_assessed` without one), so a small difference with no interval is no longer called equal performance.
- **AMR placement for tools that do not bin** is contig attribution: several records may come from one plasmid, so one-to-one matching no longer penalises a classifier. It is sequence attribution, not reconstruction; AMR-PRR and pairs kept together stay unavailable for such tools.
- **Recommender validation.** Isolate, study, clonal-group, study-and-clonal and species holdouts (`benchmark.recommender_holdouts.tsv`); two taxonomy-aware nearest-neighbour arms; robust scaling, a missingness penalty, abstention outside the training range, per-recommendation uncertainty (`benchmark.recommender_knn.tsv`), sensitivity to K, scaling and each feature, and feature correlation. An arm is enabled only when it adds value under the strictest holdout. The ridge model needs that evidence and calibrated out-of-study intervals before it is activated.
- **Pre-registration, scorecard, documents.** A new `unavailable` status resolves the A4/C2 bands (no truth variant set; nothing invented); nothing is `TO_FIX`. The scorecard orders tools on the metrics every tool has. The Scientific Guide names 0.4.0 (`test_doc_versions.py` keeps versions in step); the first independent review is labelled historical.

### Changed -- the window shows and reuses what is already installed
- Database paths in the New benchmark wizard and the command forms are an optional fold, *Use a different database
  copy*, closed unless one is filled in. Each field shows whether the database is installed and where; an empty
  field uses the installed copy, resolved like `config/config.sh` does: an explicit setting, then the machine-wide
  store (`PLASBENCH_DB_DIR`, default `~/.plasbench/databases`), then a copy under `DATA_DIR/db`. Databases are
  downloaded once per computer and reused by every benchmark.
- Settings shows what a shell-code default means on this computer (the resolved path, with *Installed* or *Not
  installed yet*), and the data, results and log folder fields say what leaving them empty does.
  `test/test_webui_databases.py` covers it.

### Fixed -- smaller findings of the end-to-end review
- The ranked CPRR registry row pointed at the pooled rate (`cprr`); the ranking metric is the per-isolate CPRR, so it now points at `cprr_isolate_mean`. `test_metric_registry.py` now cross-checks the registry against the scorecard for source and column (it checked only the id sets), so the two cannot drift apart.
- `test_tool_validation_tiers.py` accepted any record file containing the tool's name and the text 'pass' (so 'bypass' counted); it now needs a row for the tool whose status is exactly `pass`. The real-binary checker catches a tool timeout and still writes its summary row. `database_registry` in the manifest survives a malformed registry row. The documentation says that 'recorded' means recorded in the registry, not that this run used that database.
- The recommendation evidence panel said 'Expected performance' for the cohort's in-sample mean F1 and did not say that the recommender evaluation had found no gain from recommending per isolate; it now says 'Observed performance (this cohort)' and names the verdict.
- The radar and the complexity figure repeated colours after eight tools; the ninth and later tools now differ by line dash or marker shape. The maps' legends say what they leave out (genes across the origin, identity from the 300 longest blocks in the viewer). `plasbench analysis` lists `characterise-dataset`, `truth-marker-overlap` and `database-provenance`, which could not be re-run standalone.
- The new settings are in the Scientific guide's settings tables and the README (they were in prose only).

### Fixed -- AMR context follows CPRR's identity rule and never mistakes a draft for curated truth (end-to-end review)
- AMR-PRR used the CPRR table's identity-inclusive verdict for every isolate; on isolates whose truth was polished with the benchmark's own reads it now uses the verdict without the identity criterion, like CPRR (`collect --truth-provenance`, new gene-copy column `plasmid_cprr_correct_no_identity`).
- The scorer read `truth_amr.tsv` by filename only, so `cp truth_amr.draft.tsv truth_amr.tsv` made auto-derived rows count as curated despite the promotion gate. Each gene copy now carries its `truth_evidence_tier`, a warning is printed, the summary counts `draft_truth_copies`, and the report shows an *Uncurated truth* caution above the AMR table. The report text no longer hard-codes '1 kb' for the flank: it names `AMR_FLANK_BP`.

### Fixed -- the burden columns (end-to-end review)
- `ambiguously_mapped_pred_bp` was written as 0 when the ambiguity alignment was not made (`REPORT_MAPPING_AMBIGUITY=0`, or the secondary alignment failed), so the leaderboard showed 0.0% 'multi-mapped' for bases nobody checked. It is now blank (an empty alignment file is still a real 0), so the leaderboard shows blank, the perfect-recovery label stays 'not assessed' instead of being awarded, and the drill-down treats a blank as 0 only for its sums.
- The metric was described as bases 'with an alternative placement' in the registry, glossary, heatmap and report, but it counts mapped bases that align to BOTH a plasmid and a chromosome; the report header also used predicted bases as its denominator while the code divides by mapped bases. All texts now say what is counted (the heatmap column is *Plasmid+chromosome share*), and the burden shares need all three parts (mapped, unmapped, off-truth) or are blank instead of silently shrinking the denominator.

### Fixed -- SV-PRR now follows CPRR's identity rule (end-to-end review)
- SV-PRR used the CPRR table's `correct` (identity criterion included) for every isolate, while the leaderboard's CPRR drops the identity criterion on isolates whose truth was polished with the benchmark's own reads; on those isolates SV-PRR fell below CPRR for a reason that had nothing to do with structure, and the two were printed side by side. The structural step now writes `sv_prr_correct_without_identity` too, and the aggregation chooses per isolate by the same rule as CPRR (`headline_design.cprr_counts`). Because structural calling can fail for an isolate that CPRR still includes, the leaderboard gains `sv_prr_isolates` and `cprr_on_sv_isolates` (CPRR over exactly the isolates SV-PRR covers), and the leaderboard line and the report cell print that comparison instead of an unmatched pair.

### Fixed -- the recommender comparison's verdict rule (end-to-end review)
- An arm 'added value' on any positive gain, however small, counting a study of one isolate like a study of fifty. It now needs a mean-regret drop of at least 0.01 (`MIN_IMPROVEMENT`), a majority of at least three studies that each have two or more held-out isolates, and, for the feature-conditioned arm, at least half of the held-out isolates actually placed by their neighbours (`MIN_FEATURE_SHARE`). With no dataset features at all the arm silently equalled the single best and read 'no better'; it is now 'not assessed' with the reason, and `recommender_arms.tsv` gains `n_feature_based` and `share_feature_based` (shown as *Placed by neighbours*). The arms table now has a Not-run state when the file is absent.

### Added -- the missing half of plan A9 (end-to-end review)
- Rank sensitivity gains the `audit_clean_only` cohort variant: the ranking with isolates the truth-label audit flagged anything in left out, using the same `audit_sample` function and size thresholds as the audit table (the plan asked for sensitivity with and without exclusion; only the audit existed). `multi_replicon_plasmid` is documented as the noisiest flag. A malformed `tool_database_pattern` in `config/truth_marker_databases.tsv` now stops with a message naming the marker instead of a traceback.

### Fixed -- rank sensitivity (end-to-end review)
- The scoring-setting sweeps re-score base-level F1, and the docstring called F1 the leaderboard's ranking; it now says what the sweeps cover (base level) and where the fragility of the reconstruction headline is read (`metric:lw_bin_f1`, `cprr@t`). The `cprr@t` rows were compared with a literal 0.95 and labelled pre-registered even when `CPRR_MIN_COVERAGE`/`CPRR_MIN_SHARE` were set differently: the baseline is now the configured threshold, and no sweep is written when the configuration is not on the grid. A setting variant equal to the configured setting (`min_length=500` with `MIN_ALIGNMENT_LENGTH=500`) is skipped instead of repeating the baseline, and a baseline that silently fell back to another truth scheme now warns.

### Fixed -- the primary analysis and the settings behind it (end-to-end review)
- The primary analysis was 'available' with a single tier-1/2 isolate, which has no interval and no test. It now needs references from at least `HEADLINE_MIN_CLUSTERS` (default 5) independent clusters; below that it is unavailable with the reason named. `HEADLINE_MAX_REFERENCE_TIER`, `HEADLINE_MIN_CLUSTERS` and `ALLOW_PRIMARY_FALLBACK` now have pre-registration rows (they could be changed in the environment unnoticed) and are defined in `config/config.sh`.
- `run_manifest.json` now records `RUN_STATS_VALIDATION`, `STATS_VALIDATION_MODE`, `CHROMID_MIN_BP`, `LARGE_PLASMID_BP`, `AMR_FLANK_BP`, `RUN_RANK_SENSITIVITY`, `ALLOW_PRIMARY_FALLBACK` and `HEADLINE_MIN_CLUSTERS`, so a run that changed a headline, a flag or an AMR number can be reproduced from its manifest. `RUN_RANK_SENSITIVITY` was only defaulted inside a stage script, so the setup window and `local.env` could not show it; it is now in `config/config.sh`, with a comment for every new setting.

### Fixed -- statistics (end-to-end review)
- A NaN difference gave a permutation p-value of about 1e-4 (`abs(x) >= nan` is false for every permutation) while the table called it exact; a NaN now gives no p-value and no interval (`not_estimated`) in the paired, stratified, bootstrap and ratio-bootstrap functions, and `permutation_method` says `not_estimated` with it. The literal 5 minimums are now the named constants.
- `underpowered` could never fire (a floor of at least 0.03125 is never above 0.05) and ignored that significance is judged after Holm over all comparisons. It now uses the smallest Holm-adjusted p a comparison can reach, m times its floor, written as the new last column `holm_min_attainable_p` of `benchmark.paired_comparisons.tsv`; the report's note says it. Stale 'five units / five shared samples' texts now say six independent units for a test.

### Fixed -- the recommender's 'truth-free' assembly features came from the reference (end-to-end review)
- `assembly_stats.tsv` is measured on the REFERENCE (stage 2): its contig count is the number of replicons and its size includes the true plasmids, so GC, N50, contig count and size were truth-derived while documented as the isolate's own assembly. An operational isolate has no such file, so those features were imputed at prediction time. They are now measured on the isolate's own contigs (`data/<sample>/contigs.fasta`) and named `input_gc_percent`, `input_n50`, `input_contig_count`, `input_assembly_size_bp`; the reference-derived names are forbidden (`TRUTH_DERIVED_FIELDS`), so a model fitted on them is refused at load and must be refitted (`plasbench` says which feature). `recommendation_model.TRUTH_FREE_FEATURES` is now an allowlist that `fit_feature_spec` asserts, in addition to the forbidden list. `select_unknown_sample.py` gains `--assembly` (contigs FASTA). The dataset-characterisation table, the feature-conditioned arm and the complexity figure use the same truth-free columns, and a test checks that no truth-free column is read from a reference-derived file. `compute_assembly_stats.scan_fasta` counts bases with `str.count` (same numbers, several times faster).

### Changed -- integration audit (plan F)
- `test/test_integration_audit.py` checks, in one place, what the release added against what it must be wired to: every CLI command is in the setup window's categories and documented in the README; every config setting a pre-registration row names exists in `config/config.sh`; every figure has help text, a layout label and a place in the Figures order; every glossary term used by the registry exists; every new report feature is in the feature manifest; `plasbench ui` lists every command (it is generated from the parser).
- Gaps the audit found and this release fixes: `promote-amr-truth` was missing from the window's categories; `collect-truth-provenance`, `discover-design-cohort` and `candidate-dataset` were in no documentation; `AMR_FLANK_BP` had a pre-registration row but no `config/config.sh` setting; the new report features had no feature-manifest rows.

### Added -- real-binary checks, database provenance and tool validation tiers (plan E1-E3)
- **E1** `.github/workflows/real-tools.yml` (weekly and on request, never on a pull request) runs the REAL MOB-suite, Platon and plasmidSPAdes on a known plasmid and passes the output through the real adapters (`test/real_tools/check_real_tool.py`): exit codes, the adapter contract, contig naming (every predicted record and bin member must be a contig of the input, for tools whose output is a subset of it), the bins table, a missing database named before the tool runs, and a known-output floor (`test/real_tools/expected.tsv`, 0 = recorded, not yet enforced, until the first reviewed run). `test/test_real_tool_checks.py` tests all of it offline against stand-in output through the real adapters. Not run here: the real binaries; the first scheduled run will be their first test.
- **E2** `config/tool_database_releases.tsv` gains `database_version`, `source_url`, `database_checksum_sha256` (versions and sources only where the registry already named them; every checksum is blank until filled from a real download). `python/database_provenance.py` computes the provenance status (recorded, partly, unrecorded, not applicable), writes `benchmark.database_provenance.tsv` (stage 6), records the registries in `run_manifest.json` (`database_registry`) and prints a checksum of a database file or folder. The report shows *Tool and database provenance* in *Truth plasmids in tool databases*.
- **E3** `config/tool_capabilities.tsv` gains `validation_status` (real_binary_checked, adapter_tested, untested, not_applicable) and `validation_evidence`. `test/test_tool_validation_tiers.py` checks every claim against its evidence file and fails when a tool is added at the untested tier without being acknowledged, so no adapter ships unvalidated by accident (plassembler is the one acknowledged). The tier is shown beside the database in the report. `adapters/REGISTRY.md` documents the tiers and the interface a tool must meet.

### Added -- AMR plasmid context and a gated truth-promotion step (plan B4)
- `score_amr_placement.py` adds, beside the placement and never ranking a tool: **flank context** (share of the 1 kb either side of a recovered copy that the same record covers), **co-localisation** (recovered copies on one plasmid kept in the same bin) and **AMR-PRR** (plasmids with a curated AMR copy whose copies are all on the right plasmid and that were reconstructed correctly; `amr_complete_rate` is the same without the CPRR condition). New gene-copy columns `flank_covered`, `plasmid_cprr_correct`; new summary columns `n_amr_plasmids`, `amr_complete_rate`, `amr_prr`, `n_pairs`, `n_colocalised_pairs`, `colocalisation_rate`, `flank_context_rate`. Stage 5 passes `--cprr`; `AMR_FLANK_BP` sets the flank (pre-registration row `amr_flank_bp`, proposed).
- `python/promote_amr_truth.py` (`plasbench promote-amr-truth`): turns a reviewed `truth_amr.draft.tsv` into `truth_amr.tsv` only with `--reviewed-by`, `--confirm-reviewed` and the real `--database-version`; it validates the result, records reviewer, date and the draft's checksum, and refuses to overwrite without `--force`. `validate_amr_truth.py` now exposes `validate()` (same checks and messages).
- Report: five new columns in *AMR genes on the right plasmid*, registry rows, glossary terms and help text; without curated truth the section still says Not run.

### Added -- figures: complexity, outcome matrix, recommendation evidence, map identity and resistance brackets, TP/FP encodings (plan D3-D7)
- **D3** new figure `fig-complexity` (*Figures*): per analysis track, base F1 of each tool on each isolate against the isolate characteristics of `benchmark.dataset_features.tsv` (plasmids in the truth, largest repeat fraction, contigs, read depth), each marked as knowable without a reference or needing it; Spearman correlation per tool only with at least five isolates and some spread, otherwise 'not computed'.
- **D4** the plasmid matrix gains, under each track's coverage table, an outcome table (perfect, partial, fragmented, merged, fragmented and merged, missed; a tool that wrote no bins is 'not assessable', not a miss).
- **D5** the *Recommendations* section gains an evidence panel (`report_recommend_evidence.py`): expected performance, independent studies, reference quality, dataset similarity and whether choosing by similar isolates beat the single best, uncertainty, and the reason when nothing is recommended or the headline is provisional.
- **D6** the circular plasmid maps (static and the interactive viewer, kept in parity by `test/test_map_rings.py`) shade each tool ring's covered stretch by alignment identity (four blue bands) and bracket resistance regions (truth resistance genes within 5 kb) outside the scale; legends updated; the viewer payload gains `rz`. The viewer holds at most 300 blocks per tool and plasmid, so its identity can differ slightly from the static map when blocks were omitted.
- **D7** the 3D landscape can size and colour points by true-positive or false-positive bases (new run fields `tp_bp`, `fp_bp`), reading it as a true/false-positive scatter of the runs; no new 3D code.

### Added -- a radar fingerprint of each tool (plan D2)
- New figure `fig-radar` (*Figures*, beside the tool heatmap): one radar per analysis track, one polygon per tool, seven axes (accuracy F1, recovery, CPRR, SV-PRR, verified sequence = 1 - unmapped share, runtime score, reliability). It is a view over the heatmap's own data (`report_fig_radar.py` calls `report_fig_heatmap.build`, which is now kept for the report), validates its axes against `config/metrics.tsv`, skips an axis that is not available instead of drawing 0, and carries the numbers in a table. Help text, glossary term, layout, wiring and `test/test_report_fig_radar.py`.

### Added -- the numeric tool x metric heatmap carries the new metrics (plan D1)
- *Performance of every tool across every metric* (figure `fig-heatmap`, one block per analysis track, numbers in the cells) gains five leaderboard columns: SV-PRR, the unmapped, off-truth and multi-mapped predicted-base shares and the precision gap. The shares and the gap are marked lower-is-better (colour flipped); every column has a per-isolate drill-down derived from `scores.tsv`, and a blank stays 'not available', never 0. No new figure code: the existing heatmap reads the leaderboard.

### Added -- three-way recommender comparison (plan C2)
- `evaluate_recommender.py` now also compares, over the same leave-one-study-out folds, the single best tool, the organism recommender and a **feature-conditioned** arm (the best tool among the five most similar training isolates by the truth-free dataset features; a reference-derived column is refused). `benchmark.recommender_arms.tsv` reports per arm: regret, top-1 and near-optimal rates, improvement over the single best, the studies in which it beat it, calibration (error and bias), abstention and the regret when it would answer. An arm adds value only when it beats the single best on average and in most of at least three studies; the verdict JSON gains `arms` and `feature_conditioned_enabled`. The existing recommender outputs are unchanged. The arms table is in the *Recommendations* evaluation detail; `test/test_recommender_arms.py` is new.

### Added -- a dataset-characterisation table (plan C1)
- `python/characterise_dataset.py` composes the per-isolate measurements the pipeline already makes (assembly stats, read depth and quality, repeat content of the truth, difficulty signals, organism and Gram group) into `benchmark.dataset_features.tsv`; it measures nothing itself. Every column is marked truth-free (knowable for an isolate with no reference) or truth-derived (benchmark only); a value not measured is blank, never 0. `test/test_dataset_features.py` checks the truth-free columns never include a field the recommender forbids.
- Stage 6 builds it (an advisory job) and the report shows it as *Dataset characteristics* in the *Isolate difficulty* tab, with each column's basis in its header; file-explorer entry, help text and glossary term.

### Added -- SV-PRR, CPRR with the structural calls beside it (plan B3)
- `call_structural_variants.py` now counts, per tool and isolate, the CPRR-correct plasmids that no structural call touches (`sv_prr_correct` / `sv_prr_plasmids` in `structural_summary.tsv`); `merge_bin_metrics.py` carries them into `scores.tsv`; the leaderboard gains `sv_prr`, `sv_prr_correct`, `sv_prr_plasmids` (appended last). CPRR itself, its definition and every rank are unchanged; SV-PRR is reported, never ranked, and as unvalidated as the calls (no read or graph support).
- Report: the CPRR cell of the leaderboard shows SV-PRR; a glossary term, a registry row, a pre-registration row (`sv_prr_use`) and column groups in the explorer. `test/test_sv_prr.py` is new.

### Added -- the burden of unverified predicted sequence reaches the leaderboard and the report (review, plan B2)
- `score_plasmids.py` already wrote `unmapped_pred_bp`, `off_truth_pred_bp`, `mapped_pred_bp` and `ambiguously_mapped_pred_bp`, but the aggregation dropped them. The leaderboard gains (appended last, pooled over the isolates): `total_predicted_bp`, `total_unmapped_pred_bp`, `total_off_truth_pred_bp`, `total_ambiguous_pred_bp`, `unmapped_fraction`, `off_truth_fraction`, `ambiguous_fraction` (the multi-mapping burden) and `precision_gap` (permissive minus strict precision). A column the scores do not carry is blank, never 0. The ambiguity alignment is already on by default (`REPORT_MAPPING_AMBIGUITY=1`).
- Report: four columns in *Ranking confidence* (unmapped, off-truth, alternative placement, precision gap), four registry rows (`config/metrics.tsv`), a leaderboard column group in the file explorer, a glossary term and help text. `test/test_burden_columns.py` is new.

### Added -- a metric registry and the evaluation ladder (plan B1)
- `config/metrics.tsv` and `python/metric_registry.py`: every metric with its ladder rung (detection, sequence recovery, binning, sequence reconstruction, biological validity; computational efficiency beside it), the tool types it applies to, its inputs, whether it ranks tools, its evidence grade (published definition / defined by PlasBench / unvalidated estimate / not available), the table and column that hold it, its scorecard id and where it is shown. The glossary keeps the wording of each definition (no second copy); the registry is the metadata, cross-checked by tests.
- Report: the *Classification and reconstruction metrics* section carries the registry-driven **reconstruction evaluation ladder** and states its gaps (no ranked metric on the sequence-recovery or biological-validity rungs; nothing on biological validity rests on a published definition); the glossary table gains *Ladder rung* and *Use* columns; a help entry and a glossary term. `test/test_metric_registry.py` (validation, glossary, scorecard and endpoint cross-checks) and `test/test_metric_wiring.py` (the demo's leaderboard and scores columns, the report sections, the glossary, the ladder and the docs) are new.

### Added -- more truth audits (review H3, plan A9)
- `python/audit_truth_labels.py` adds a `flags` column (the `finding` column is unchanged): `integrated_plasmid_candidate`, `chromid_candidate`, `secondary_chromosome`, `large_plasmid`, `multi_replicon_plasmid`, `marker_free_plasmid`, `multimer_<k>x` (from `truth.corrections.tsv`) and `collapsed_repeat_candidate` / `low_depth_region` (from the depth-anomaly summary). The size thresholds are `CHROMID_MIN_BP` (350 kb) and `LARGE_PLASMID_BP` (500 kb), config variables and pre-registered as proposed.
- `python/detect_dimers.py` detects higher multimers (up to 6 tandem copies): a new `copies` column, a collapse keeps the first 1/k, and a tetramer is reported as 4, not 2.
- `python/truth_marker_overlap.py` writes `benchmark.truth_marker_overlap.tsv` from `config/truth_marker_databases.tsv` and `config/tool_database_releases.tsv`: which tools share a database with the evidence that labelled the truth (`yes` / `possible` / `no` / `unknown`; MOB-suite tools share the MOB-typing evidence). A name-level screen.
- Report: the *Truth labels* tab gets a Flags column, flagged-only rows and a *Marker databases shared with benchmarked tools* table (with a Not run state); help text, a glossary term, a file-explorer entry and feature-manifest rows. Stage 6 and the demo run the new steps. `test/test_truth_audits.py` is new.

### Changed -- the ranking-sensitivity analysis covers the headline endpoints and the alignment length (review C6 / H1, plan A8)
- `python/rank_sensitivity.py` adds: a minimum-alignment-length sweep (`min_length=100`, `min_length=500`; the pre-registered value is 200); the headline short-read endpoint (`metric:lw_bin_f1`) and the 50% recovery band (`metric:plasmid_recall_ge50`) as alternative rankings; and CPRR re-ranked at coverage/bin-share thresholds 0.80, 0.90, 0.95 and 0.99 (`cprr@...`, read from `benchmark.cprr_threshold_sweep.tsv`; compared with the pre-registered 0.95 ranking). The table gains a last column `compared_with` (the F1 `baseline`, or `cprr@0.95`), and the report's *Filter and metric sensitivity* table shows it. Existing columns and variants are unchanged. `test/test_rank_sensitivity.py` is extended.

### Fixed -- a run never stops silently
- **Every way a stage can stop is reported on the console, in red, and in `logs/run_errors.log`.**
  - A command failing under `set -e` without a message of its own now prints which script stopped, the command, the
    exit code and what it usually means. Before, the stage just ended.
  - A stage stopped by a signal says so: Ctrl+C, a closed terminal, Cancel in the window, or SIGTERM from the system.
  - A stage killed outright by SIGKILL, which is what the out-of-memory killer sends and cannot be caught, is
    reported by `run_all.sh`: `the run stopped in stage 3 (03_assemble.sh): killed (SIGKILL): usually out of memory,
    or WSL or the system ended it`. `run_all.sh` used to end without a word when a stage failed.
- **A run cut off with no chance to report** (WSL or the computer stopping) is reported by the next run: `the
  previous run stopped before it finished ... (started <time>, stage 3 ...)`, with a note that finished work is reused.
- **The `plasbench` command** explains a death by signal when the pipeline itself was killed. **The window**
  appends to the job's console how and why the command stopped, for example `killed (SIGKILL): usually out of
  memory`, so a failed job never ends on a blank line.

### Changed -- the sample report link is at the top of the README
- A link to open the sample HTML report (online preview; a relative path for a clone) now sits directly under the README title, not only in the report section. GitHub removes `target="_blank"` from README links, so the link says to Ctrl/Cmd-click or middle-click to open it in a new tab. `test/test_sample_report.py` keeps it there.

### Added -- statistics validated by simulation (review C4 / C6, plan A7)
- `python/simulate_validation.py` (also `plasbench analysis simulate-validation`) simulates paired differences with study effects, correlated isolates, unequal study sizes and missing observations and runs the real `resampling.bootstrap_ci` and `resampling.paired_permutation_pvalue` on them, writing `benchmark.stats_validation.tsv`: interval coverage (nominal 95%) with its standard error, the rejection rate at 0.05 (type-I error at effect 0, power above it), how often each could be estimated, the test method and a verdict that never rounds a shortfall up. `smoke` mode (100 replicates, seconds, indicative) and `full` mode (1,000 replicates and the production resampling counts, minutes) share one seed. Stage 6 runs it when `RUN_STATS_VALIDATION=1` (`STATS_VALIDATION_MODE`); the demo runs smoke mode. The report gets a *Statistical validation (simulation)* tab under Sensitivity, power and reproducibility (with an explicit Not run state), a help entry, a glossary term and a file-explorer entry. **First finding:** the percentile cluster bootstrap under-covers with few studies (coverage roughly 0.85 to 0.94 across the smoke scenarios, mostly below 0.95), so its intervals are optimistic for cohorts of that size; the sign-flip test kept type-I error near 0.05. `test/test_simulate_validation.py` covers the generator, the verdicts, the command, the report section and the wiring.

### Changed -- permutation tests need six independent units and are exact for small designs (review C4, plan A6)
- `python/resampling.py`: named thresholds `MIN_CLUSTERS_CI` (5), `MIN_CLUSTERS_TEST` (6) and `EXACT_MAX_UNITS` (12). A sign-flip test with five units can never report p below 0.0625, so it is no longer reported (six units give 0.03125). Up to 12 independent units every sign pattern is enumerated (an exact p-value in integer arithmetic, no random numbers; the stratified test enumerates the macro-mean the same way); above 12 the Monte Carlo estimate is unchanged, with the same random stream. `permutation_method` and `permutation_floor` expose which applies and the smallest attainable p. Bootstrap intervals still need five units.
- `benchmark.paired_comparisons.tsv` gains `permutation_method` (exact / monte_carlo / not_estimated), `min_attainable_p` and `p_status` (ok / underpowered / not_estimated), appended last. The report's paired-comparison table gets a *Permutation test* column ("exact, smallest attainable p 0.03125", "underpowered: cannot reach 0.05"). The thresholds are pre-registered rows. `test_resampling_equivalence.py` compares the exact path with an independent enumeration and keeps the Monte Carlo path bit-identical above 12 units; `test/test_permutation_reporting.py` is new.

### Changed -- the pre-registration is a draft until its proposed values are confirmed (plan A5)
- `config/prereg.tsv` gains a status, `proposed`: a value is proposed (rationale in the note) and awaits the maintainer's confirmation. The rows that were `TO_FIX` with a proposed default (the tool timeout, now proposed at 7200 s with its rationale; the integrated-element depth; the circular-path rule; the scorecard weights and bands; the scorecard minimum; the map size) are `proposed`; the A4/C2 bands, which have nothing to propose, stay `TO_FIX`. `min_alignment_length` (200) is now a pre-registered row.
- `freeze_prereg.py`: `proposed` and `TO_FIX` are *unfixed* and make the plan a **draft**; `--status` reports `proposed` and `draft`; a draft can be locked with `--write` (so a run records which draft it used) but `--strict` refuses to write it and fails `--verify` (`--require-fixed` now also fails on proposed rows). The manifest and the report's Pre-registration tab show the draft state ("frozen and unchanged, but a DRAFT: N value(s) ...") and list the proposed rows. `REQUIRE_PREREG=1` is unchanged in intent: it refuses a draft. `test/test_prereg_freeze.py` covers it. Nothing is frozen: confirming the values and freezing is the maintainer's decision.

### Changed -- stage 2 (truth) is faster, parallel, resumable and says where its time goes
- **Each sample's stage-2 steps are timed.** The times go to `data/<sample>/stage2_timing.tsv`, and the log names
  every step that took 10 s or more, for example `stage 2 for S1 took 21m05s: annotation 20m31s, repeat_content 14s`.
- **Samples run in parallel** with `MAX_PARALLEL_SAMPLES`, the same setting as stages 1, 3, 4 and 5. The default, 1,
  stays sequential. An unusable truth table still stops the stage, and the stop names the sample.
- **Reference annotation** (`RUN_REFERENCE_ANNOTATION=1`) runs its callers at the same time, instead of one after
  another, and gives them threads. ISEScan, the slowest by far, gets the whole `THREADS` allowance instead of 1;
  AMRFinderPlus gets half; MOB-typer, abricate and barrnap share a few.
- `measure_depth.py` counts both mates at the same time, decompresses with pigz/gzip in a separate process, and
  touches only the sequence lines, in C. That is about 2x faster on a 90x read pair, with identical counts.
- `repeat_content.py` slices k-mers in C instead of looping over every base in Python. That is 1.5x faster on a
  5 Mb genome, with identical output.
- `mash dist` (evidence labels) and `samtools sort` (depth anomalies) use `THREADS` instead of 1 and 2.
- **Re-runs reuse** repeat content and the depth-anomaly scan when their inputs have not changed, instead of
  recomputing them every time.

### Fixed -- a run cut off during assembly resumes cleanly
- **Stage 3 is crash-safe.** fastp now writes `*.trim.partial.fastq.gz` and renames the pair only when it succeeds;
  a `.fastp.complete` marker records a finished trim. Trimmed reads left by a run that was cut off (a full disk, WSL
  or the machine stopping) used to be taken for finished reads and assembled truncated; they are now trimmed again,
  with a log line saying so. An interrupted SPAdes/Unicycler folder is cleared before reassembling, and the contigs
  and graph are copied under `.partial` names first, so a half-copied `contigs.fasta` is never reused. Finished work
  is still reused, including samples trimmed and assembled by an earlier PlasBench.

### Changed -- warnings are yellow and errors red, in the window and in a terminal
- **The window's console** uses one colour code in all three tabs (Job output, Session log, Terminal): errors are
  red and bold, with a red bar in Job output, and warnings are yellow. A line PlasBench tags `WARNING:` (for example
  a tolerated `SPAdes failed for ...`) is yellow; `ERROR:`, tracebacks, `No space left on device`, `command not
  found` and non-zero exits are red. A success line that mentions a failure (`... -> PASS`) and zero counts such as
  `failed=0` are not flagged. The Terminal tab now colours command output, and the Session log shows failed jobs and
  terminal commands red, cancelled or interrupted ones yellow.
- **Runs in a terminal** print `WARNING:` lines yellow and `ERROR:` lines red (`scripts/lib.sh`), only when the
  output is a terminal, so log files stay plain. `NO_COLOR` or `PLASBENCH_COLOR=never` turns colour off, and
  `PLASBENCH_COLOR=always` forces it.

### Changed -- heavy files never go into git, and you can edit .gitignore from the window
- **One catalogue of heavy formats** (`plasbench/gitops.py`, `HEAVY`) drives both the managed `.gitignore` blocks and
  the commit check, so the two cannot drift apart. It covers:
  - reads (FASTQ, also bzip2/xz/zstd-compressed; SRA; nanopore FAST5/POD5/BLOW5);
  - alignments and their indexes (BAM, SAM, CRAM, BAI, CRAI, CSI, PAF);
  - variants (VCF, BCF, TBI);
  - coverage tracks (bigWig, bedGraph);
  - aligner indexes and tool databases (minimap2, Bowtie2, BWA, Kraken2, Mash, DIAMOND, BLAST, HMMER, SQLite, HDF5,
    model files);
  - archives (tar, zip, 7z, bz2, xz, zst);
  - in study repositories, assemblies and sequences (FASTA, GenBank, GFF, GFA).
  Previously SAM was missing from the developer rules, and VCF, CRAM/BAM indexes, nanopore signal, indexes, databases
  and archives were not covered at all.
- **Repositories set up by an earlier PlasBench get the new rules**: the managed block is brought up to date, and
  lines outside it are never touched.
- **Heavy files already committed** (before a rule covered them) are listed on Version control, with **Stop
  tracking** (`git rm --cached`: the files stay on disk).
- **Edit `.gitignore` in the window** (Version control > Ignored files). PlasBench's block is shown read-only. Your
  own rules are editable and come after it, so `!results/key_plasmids.fasta` brings back a file the block leaves
  out. **Test a path** shows whether a file is ignored and by which rule. A sequence file you keep with your own rule
  is a warning at commit time. Reads, alignments, variants, indexes and archives stay blocked whatever the rules say.

### Added -- a structured evidence record for every reference (review H3)
- `python/truth_provenance.py` records six evidence fields per reference, additively: assembly technology, circularity evidence, read support, replicon/MOB evidence, structural integrity and independent validation, each `declared` (new optional sample-sheet columns `truth_circularity_evidence`, `truth_read_support`, `truth_structural_integrity`, `truth_independent_validation`), `inferred` (NCBI metadata, `truth_labels.tsv`) or `unknown`; plus `evidence_recorded` and `evidence_sources`. The original columns keep their order. Unknown never demotes a reference; an explicit adverse value (read support none, unresolved repeats) caps Tier 1 at Tier 2 and says why. `validate_cohort.py` checks the new vocabularies; the headline design table gains an *Evidence recorded* column; the demo declares some evidence and now builds the provenance table before aggregating (so the headline and the report read the same references). `test/test_truth_evidence_record.py` covers it. The cohort `truth_quality_tier` column is kept for now: it still feeds the tier and replacing it needs the cohorts re-curated (maintainer-owned).

### Changed -- the primary analysis is unavailable, visibly, when no reference qualifies (review E27 / H4)
- `headline_design.Design.headline_selection` replaces the silent fallback to all samples. With no reference in tiers 1-2 (or no provenance table) the **primary analysis is unavailable**: the same numbers are computed on all samples but labelled provisional. New append-only leaderboard columns `primary_status` (`available` / `unavailable` / `fallback_allowed`) and `population`; `primary_status` in `benchmark.headline_design.tsv`; a PROVISIONAL banner in the markdown leaderboards; a stdout warning; and in the HTML a banner above the ranking, a "Leading method (provisional)" tile, a "Primary analysis unavailable" finding, and a Primary analysis column in the headline design table. `--allow-primary-fallback` / `ALLOW_PRIMARY_FALLBACK=1` (default off) keeps the numbers as the headline with the warning. An older leaderboard without the columns is read as available. `test/test_primary_eligibility.py` covers the design, the aggregation and the report; the review ledger rows (E26-E29) are re-pointed and E27 is marked fixed. **Public-v3 and the demo are in the unavailable state** (no Tier 1-2 reference / no provenance table).

### Fixed -- the recommendation model used truth-derived features
- `python/recommendation_model.py` fitted its ridge model on the truth's plasmid size and plasmid count and on the truth's AMR annotation, which are unknown for an isolate with no reference (they were imputed with the training mean there), so the model could learn the answer in a retrospective run. The inputs are now truth-free only: read depth, the isolate's own assembly statistics, tool, organism and Gram group. `TRUTH_DERIVED_FIELDS` lists what is barred, `assert_truth_free` enforces it when fitting, and `load_model` refuses a ready model whose spec used one (with the reason and the refit instruction); older specs still decode. `test/test_recommender_truth_free.py` covers it.

### Added -- reference figures folder (planning for v0.4.0)
- `docs/images/reference/README.md` (tracked) maps four third-party reference figures to the report features they inspire (map identity rings and resistance-region brackets, numeric heatmap, true/false-positive 3D scatter, radar fingerprint). The images are gitignored and not shipped. `test/test_reference_images.py` keeps the README and the ignore rules in place.

### Added
- **Study folders.** Every benchmark keeps everything it produces in its own folder, `<workspace>/<study>/`
  (results, report, logs, tmp and a `study.json` recording the sample sheet with its checksum, the cohort and every
  command). `plasbench run` names the study after the cohort or sample sheet, or `--study NAME`;
  `plasbench report --study NAME` rebuilds one. The workspace is `PlasBench/studies` by default, or
  `PLASBENCH_WORKSPACE`. Downloads, tool environments and databases stay shared between studies.
- **The window: Workspace & studies.** Choose and check the workspace (writable, free space, drive type, cloud-sync
  and long-path warnings; a missing chosen folder is reported, never silently replaced), recent workspaces, every
  study with its report and folder, and New study. The New benchmark wizard shows and names the study folder.
- **The window: Version control.** Git without the command line, after GenoSuv's design: status, staging, diffs,
  commit, branches, remote, fetch/pull/push (as console jobs) and history, for the PlasBench folder or the
  workspace. A managed `.gitignore` block keeps studies, results, downloads, reads and credentials out; every commit
  is scanned (reads and run folders, `config/local.env` with the NCBI API key, tokens, files over 100 MB); remote
  addresses may not carry credentials; nothing is force-pushed; AI co-author trailers are removed.
- **PlasBench starts like a desktop program.** The installer adds a PlasBench icon to the desktop and the
  applications/Start menu (`plasbench desktop-icon`; `--remove`, `--no-desktop`; `install.sh --no-icon` skips it).
  On Linux it is a `.desktop` entry, on macOS `~/Applications/PlasBench.app`, and on Windows, with PlasBench
  installed inside WSL2, a Windows shortcut that starts PlasBench in Ubuntu. Clicking it runs
  `scripts/plasbench_launcher.sh`, which activates the `plasbench` conda/mamba/micromamba environment and starts the
  window. A second click brings the running window back (one server per PlasBench folder, recorded in
  `~/.plasbench/ui/server.json`). The window opens as an app window (Edge/Chrome `--app`; `plasbench ui --tab` for a
  browser tab). **Quit** in the window stops PlasBench, and asks first if a job is still running.
- **The PlasBench logo and icon.** A plasmid map holding three rising benchmark bars (`plasbench/data/logo.svg`,
  `docs/images/plasbench-logo.svg`, `docs/images/plasbench-icon.svg`). It appears in the window's app bar, as its
  favicon, as the desktop icon (PNG/ICO/ICNS drawn from the same geometry, nothing downloaded) and at the top of the
  README.
- **A terminal in the window's console.** The console stays fixed at the bottom of the window and now has two tabs:
  **Job output** and **Terminal**, after GenoSuv's design. The Terminal runs your own commands in the PlasBench folder,
  confined to it and the studies workspace. It offers the login shell (Linux, macOS), Ubuntu (WSL) or PowerShell
  (Windows), keeps a command history, and records each command. `plasbench` there runs this PlasBench folder.
- **Set up this computer → This computer.** Operating system, WSL, architecture, CPUs and RAM, conda and the
  `plasbench` environment, Docker. It also gives the recommended way to run PlasBench there (the conda environment,
  or WSL2 on Windows), the steps still to do, the warnings (Apple Silicon, low RAM, `/mnt/c` speed) and Docker as the
  alternative, with its command. The checklist also checks for the `plasbench` environment.
- **Side panel and main-area tabs.** **Panel** (top bar) opens a right-hand panel as wide as the navigation rail,
  with three tabs. **Studies** (the default) is a folder tree of the workspace's studies: reports open in a report tab,
  and tables, logs and text files open as read-only tabs. **Jobs** shows running and recent jobs with cancel. **Git**
  (Ctrl+Shift+G) has changes with stage/unstage, commit, branches, remote, tracked files and history.
  The main area works like a browser. It opens with an Overview tab, and every page you open is its own tab. Reports
  (with **Open in browser**; Ctrl+click opens the browser directly), files, diffs (line numbers, Stage/Unstage) and
  commits (files changed, parents, patch) open in tabs next to the current one. Tabs close with × or a middle-click,
  and the last one closed brings back Overview.
- **Git history is colour-coded**: the commit you are on, pushed, not yet pushed, and merge commits, with branch and
  tag labels. Hovering a commit shows its author, date, labels and whether it is pushed; clicking it opens it in a tab.
- **Version control tracks your runs, not the program: one repository per study.** Each study folder is its own
  repository, with its own history and remote. Its managed `runs` `.gitignore` keeps the study's record, tables,
  reports, figures and logs, and leaves raw sequence data (reads, assemblies, FASTA, alignments), tmp folders and
  credentials out. Studies show whether they are tracked, with a Git button on Workspace & studies and in the side
  panel. A new repository can no longer be started in the
  PlasBench program folder, and a workspace inside a program checkout is no longer mistaken for that checkout.
- **`plasbench install-git`** (optional; Set up → Git → Install). On Windows it installs Git for Windows with Git Bash
  through winget, and you answer any prompt in the console. Elsewhere it installs conda-forge git into the plasbench
  environment, or prints the system command.
- **The Terminal lists each WSL distribution by name**, plus Git Bash (never the WSL launcher) and PowerShell, and runs
  `git` in every shell. When WSL does not respond, it says so and suggests `wsl --shutdown`.
- **Session log and run script.** The console has a third tab, **Session log**. It shows, one line per event, what
  happened in the session: commands started from the pages and how they ended, answers, cancels, terminal commands,
  settings, workspace and study changes. Earlier sessions can be chosen too. **Save as script** downloads the session
  as a bash script that repeats it, with failed commands, PowerShell commands and answers as comments. The log is
  `~/.plasbench/ui/sessions.jsonl`; secret settings are never written, and hidden answers are masked.
- **Help on every page.** A Help button on each page header, the **?** in the top bar, and F1 each explain the page:
  what it is for, the steps, what is good to know, and the command-line equivalent. **Add your own tool** has a full
  guide (**How it works**) covering the form's five sections, placeholders and output formats. Its worked example
  adds MOB-recon as a user tool, and **Load this example** fills the form with it.
- **Cohort details.** On the Cohorts page, **Details** describes each shipped cohort, from its sheet, its lock and
  `cohorts/README.md`: isolates and species, plasmids in the truth, read depth, BioProjects, Illumina read volume and
  the download estimate. Breakdowns cover organism, truth tier, truth technology and strategy, origin, country and
  plasmids per isolate. A searchable sample table has NCBI links and, from the lock, host, isolation source,
  collection date and how the reference was sequenced and assembled. It also says whether the lock still matches the
  sheet. Metagenomic sheets show their communities, regimes and truth status (`plasbench/cohort_info.py`).
- **The window's console answers questions.** A command that asks (for example "Install the missing items now?")
  shows the question in the console, which highlights it; answer in the reply box or with Yes/No.
- **Reference figures folder (planning for v0.4.0).** `docs/images/reference/README.md` (tracked) maps four third-party reference figures to the report features they inspire (map identity rings and resistance-region brackets, numeric heatmap, true/false-positive 3D scatter, radar fingerprint). The images are gitignored and not shipped. `test/test_reference_images.py` keeps the README and the ignore rules in place.

### Changed
- **One `PlasBench` folder, updated in place.** `install_latest.sh` installs into `~/PlasBench` (or
  `$PLASBENCH_INSTALL_DIR/PlasBench`), and `update.sh` / `plasbench upgrade` update that folder instead of creating
  `plasbench-<version>` folders. Only files the previous release installed are replaced (`scripts/release_sync.sh`
  keeps a checksummed list; an edited release file is backed up to `.plasbench-backup/`); studies, settings, own
  tools, downloads, tool environments and databases are kept. An older versioned install is carried in: its runs
  move to `PlasBench/studies/`, its settings and own tools are copied, its downloads move to the shared folder once,
  and the old folder is deleted after confirmation (`--yes`, or kept with `--keep-old`).
- Script prompts print their question explicitly, so it is visible when the command runs from the window.
- `scripts/docker_run.sh` mounts the studies workspace (`PLASBENCH_WORKSPACE`, default `./studies`) at
  `/work/studies`, so a run in the container lands in the same study folder as a native run. An explicit
  `RESULTS_DIR` in the environment is honoured like `--results-dir`.
- The console is open by default (a quarter of the window) and remembers its height and whether you closed it.
- The fixed console never hides the end of a page: the page keeps a bottom margin as tall as the console, and
  scrolling to a field stops above it. The body was `height:100%`, so that margin used to end at the first screen.
- `test_install_latest.sh` follows the installer into the one `PlasBench` folder.
- The Terminal's command box is an expandable text area: one line by default, it grows as you type (Shift+Enter for
  a new line) and can be dragged taller.

## [0.3.0] - 2026-11-13

A feature release: benchmark your own tools without changing PlasBench's code, and do everything from a window in your browser with `plasbench ui`. No scoring, ranking or report change for the built-in tools. See the [release notes](docs/releases/v0.3.0.md). Compare: [v0.2.3...v0.3.0](https://github.com/ubeffiong/plasbench/compare/v0.2.3...v0.3.0).

### Added
- **The PlasBench window: `plasbench ui`.** Everything the command line does, from a page in your browser: a setup
  checklist with one-click fixes, NCBI credentials, the tool catalogue with installs and default switches, a form
  that writes and installs your own tool's manifest, every setting with its default (saved to `config/local.env`),
  a five-step New benchmark wizard, your own isolates, cohorts, runs and reports (open, PDF, rebuild), a job console
  with live logs and cancel, and every `plasbench` command as a form generated from the CLI parser itself. It is
  served only to this computer, with a per-session key, a Host-header check and same-origin POSTs, and it runs
  nothing but `plasbench` commands that the real parser has accepted. No network resources; light and dark themes.
- **Bring your own tool.** Any plasmid reconstruction or classification tool can be benchmarked without changing
  PlasBench's code: a `plasbench-tool.ini` manifest declares its task and track, how to install it (conda, pip, a
  script, or nothing), how to run it per sample (a command with `{contigs}`, `{graph}`, `{reads_1}`, `{long_reads}`,
  `{outdir}`, ... placeholders) or where its existing outputs are, and how to read its output (contig-bin table,
  contig labels with probabilities, plasmid FASTA, a folder of FASTA files, or its own adapter). New commands:
  `plasbench tools new|validate|list|show|add|install`, `plasbench install-tools NAME` and `plasbench run --tool NAME`
  (`USER_TOOLS` in the config). User tools share the built-in tools' timeouts, retries, outcome states, result reuse,
  leakage check, long-read circularity rule, scoring, ranking and report, and their manifest, checksum and version
  are recorded in `run_manifest.json`. Guide: docs/ADDING_TOOLS.md; examples: tools.d/examples/.

## [0.2.3] - 2026-11-13

A patch release: database downloads resume, `plasbench check` fetches Platon's database itself, RFPlasmid's CheckM starts again, and `plasbench test` passes on a release install. No scoring, ranking or report change. See the [release notes](docs/releases/v0.2.3.md). Compare: [v0.2.2...v0.2.3](https://github.com/ubeffiong/plasbench/compare/v0.2.2...v0.2.3).

### Fixed
- **MOB-suite and Platon database downloads resume.** A new `resumable_download` helper (`scripts/lib.sh`) keeps every byte already received, continues with `curl -C -` after a dropped connection or a re-run, pauses while the internet is down instead of spending retries, checks the size, and only then renames the `.part` file. `mob_init` cannot resume (it truncates its archive on every attempt), so PlasBench downloads MOB-suite's archive itself and hands `mob_init` the finished file as a `file://` mirror; `mob_init` then only unpacks and builds.
- **`plasbench check` downloads Platon's database** from its documented Zenodo file (1,690,687,855 bytes, size-verified) instead of asking for a URL.
- **RFPlasmid / CheckM start again.** CheckM imports `pkg_resources`, removed in setuptools 81; the `rfplasmid` profile now pins `setuptools<81`.
- **`plasbench test` passes on a release install.** The review-ledger test no longer fails on `.github/` files, which release archives do not ship (still checked in a git checkout and CI).
- MOB-suite database paths no longer show conda-forge's `lib/python3.1` alias in messages.

### Added
- README **Step 7d**: one-time setup for AMRFinderPlus (`amrfinder -u`), RFPlasmid's CheckM data and Plasmer's database (links, checksums, default folder, RAM check). The installer's closing message points to it.

## [0.2.2] - 2026-11-13

A patch release: the `trycycler` install no longer stalls. No scoring, ranking or report change. See the [release notes](docs/releases/v0.2.2.md). Compare: [v0.2.1...v0.2.2](https://github.com/ubeffiong/plasbench/compare/v0.2.1...v0.2.2).

### Fixed
- **Trycycler and Medaka install into their own environment, `plasbench-trycycler`.** Solving Medaka's PyTorch stack into the large main environment ran for 45+ minutes without finishing during `install-tools all` / `install_latest.sh --tools`; in a fresh environment the same packages install in about 4 minutes. Wrappers for `trycycler`, `medaka` and `medaka_consensus` go into the main environment; the main environment's own `flye` is left untouched.

## [0.2.1] - 2026-11-13

A patch release: `plasbench install-tools all` now completes. No scoring, ranking or report change. See the [release notes](docs/releases/v0.2.1.md). Compare: [v0.2.0...v0.2.1](https://github.com/ubeffiong/plasbench/compare/v0.2.0...v0.2.1).

### Fixed
- **PlaScope, Plasmer and PlasmidHunter install into their own environments.** None could be solved into the python 3.12 main environment: PlaScope's pinned Centrifuge 1.0.3 is built only for python <= 3.6, Plasmer only for python 3.10, and every PlasmidHunter release requires python 3.10. Each now lives in `plasbench-plascope`, `plasbench-plasmer` or `plasbench-plasmidhunter`, with wrappers in the main environment, as MOB-suite already does. You still only activate `plasbench`.
- PlasmidHunter is pinned (1.4) with `setuptools<81`, which it needs for `pkg_resources`; the installer now proves each isolated tool starts instead of only checking that its file exists, and rebuilds an environment that does not.
- Plasmer no longer pulls Anaconda's commercial `defaults` channel.

## [0.2.0] - 2026-11-10

A minor release: rankings, the recommendation output and some column names differ from v0.1.5, and the HTML report is rebuilt. Read **Upgrading from v0.1.5** in the [release notes](docs/releases/v0.2.0.md) first; everything below is the detail behind them. Compare: [v0.1.5...v0.2.0](https://github.com/ubeffiong/plasbench/compare/v0.1.5...v0.2.0).

### Changed -- the sample report is replaced by every demo run
- `test/run_demo.sh` (so `plasbench demo` and the demo tests too) ends by running `python/refresh_sample_report.py`, which replaces `docs/sample_report/benchmark.report.html` with the demo report just built. It is skipped, with a printed reason, when `docs/sample_report/` is absent, `PLASBENCH_SAMPLE_REPORT=0`, or the report is incomplete or holds a local path, and it never fails the demo. `test/test_refresh_sample_report.py` covers it.

### Added -- a download button per isolate in the plasmid matrix
- In *Which tool recovered which plasmid* (one table per analysis track) every isolate has a small **FASTA** button that downloads that isolate's best reconstructed
  plasmid(s): the selected candidate, `selected_candidates/<isolate>/<isolate>.candidate.plasmid.fasta`. The button works when the report is open from its results
  folder. When the report has been copied away, so the file cannot be reached, the button is **greyed out** and says why; an isolate with no selected reconstruction is
  grey from the start. Over http(s) the check is a HEAD request; from a local file the browser forbids reading files, so the file is requested as a script (it loads when
  the file exists and fails when it does not; the browser may log one harmless parse error per file in its developer console).
- The notes under the Summary's sub-headings (the plasmid matrix, the report card) are now hover tooltips like every other section note; only the Summary's own lead
  stays visible.

### Added -- a sample report in the repository
- `docs/sample_report/benchmark.report.html` is the report built from the offline demo (synthetic data, about 11 MB), with a README that says what it is, how to regenerate it and what differs from a real run. The project README links to it, with an online preview link. `test/test_sample_report.py` keeps the link, the file and its contents honest.

### Added -- a "?" help button on every section and tab
- Every section and every tab of the report has a green **?** button beside its title. A click opens one help dialog that explains the analysis for a reader who is
  not a specialist, in the same six parts everywhere: *In plain words*, *Data used*, *How it was made*, *How to read it*, *Why it matters* and *Keep in mind*. Esc, the
  Close button or a click outside closes it; focus returns to the button; the button is hidden in print. The texts are in `python/report_help_text.py` (84 entries on
  the demo), injected by `python/report_help.py` as one JSON block, so the page grows by about 45 KB, not once per button.
- `test/test_report_help.py` fails when a section or tab has no entry or an entry leaves one of the six parts empty, so a new analysis cannot ship without its help.
  It sits beside the small "i" popovers, which still carry each section's own lead note on hover.

### Fixed -- 3D charts drawn flat
- Pruning a Not-run tab also removed the shared 3D engine script that was emitted after it, so the 3D landscape fell back to its flat static picture. Pruning now keeps
  script and style blocks, and a test checks the demo page carries the engine.

### Fixed -- out-of-memory failures counted as the tool's fault
- A run whose log shows "Cannot allocate memory", `std::bad_alloc`, `MemoryError` or "out of memory"
  is a **resource** failure, like exit 124/137: by default it still scores 0, but it is reported as
  `failed_resource`, and `--resource-failures exclude` drops it. Found on cohort 1, where plasmidSPAdes
  ran out of memory on one isolate (exit 250) and was counted as an ordinary tool failure.
- **PDF export from WSL**: a Windows Edge/Chrome found under `/mnt/c` is given Windows paths (`wslpath -w`)
  for the report, the PDF and its profile; it could not open Linux paths and wrote no PDF.

### Changed -- section review: duplicates, mixed tasks and not-run sections
- **Recommendations are made for one task.** `select_operational_method.py` now recommends among the reconstruction tools only (`binning_capable=yes` in
  `config/tool_capabilities.tsv`); classifiers are ranked separately and are no longer compared with reconstruction tools in one "recommended overall" line.
  `benchmark.recommendations.tsv` has a last column `task`; `--task all` keeps the old behaviour and warns. The report says "One task" above the recommendation.
- **One place for each result**: the Automated interpretation section (it repeated *Start here*) is gone; per-plasmid results live in Plasmid maps ("All per-plasmid
  results" is its tab); run outcomes are one table with a reason column; Assembly adequacy is a tab of Assembly quality; both database-leakage screens are one tab;
  the two truth-quality groups are one *Reference standard* group beside the Headline design (with the pre-registration); the contig layer no longer prints the
  independent second scorer twice.
- **Fewer views of the same data**: the scorecard and its by-scenario views and the five-dimension composite are one *Scorecard (exploratory)* view with tabs; the
  Overview keeps the result, its confidence and the findings, the rest moved to Detailed results and Methods; the per-isolate recommender evaluation is one
  *Recommender validation* card under Recommendation, closed by default.
- **Artifact explorer replaces the "Data in this report" table**: each of its files has a description (what it is, which step wrote it, where it is shown); empty
  Logs and Data folds are hidden.
- **Glossary**: the 40 key headings are one searchable table.
- **Not-run sections are listed once**: a section or tab that holds only a "Not run" notice is not shown; *Run metadata* lists it with its reason ("Not run in this
  run"), and the old section id still lands there. *Extended analyses and next steps* is one line in Run metadata unless results exist.
- **The interactive cohort dashboard is optional** (`--embed-dashboard` or `REPORT_EMBED_DASHBOARD=1`, default off): it repeats the heatmap and metric tables and
  adds about 1 MB (the 6.5 MB of evidence-explorer data is separate and stays, lazy-loaded). The evidence explorer is unaffected.
- Panels of the explorers no longer show two headings; "Selected reconstructions" says why a selection needs review. The feature manifest keeps an explicit
  `REMOVED_BY_DECISION` list (six rows, each with its reason and where the information went) so nothing is lost silently.

### Changed -- order and wording for readers who are deciding
- **View order**: Overview, Recommendation, Figures, Plasmid maps, Detailed results (was "Statistical diagnostics"), Data quality, Methods and limits, Scorecard
  (exploratory), Appendix. Menu labels equal view titles; section labels in the menu are two to four words. Figures run CPRR differences, CPRR distributions, heatmap,
  precision-recall, ladder, 3D landscape, then the interactive cohort dashboard; the dashboard (Figures) and the reconstruction evidence explorer (Plasmid maps, new
  section `evidence-explorer`) are no longer in the Appendix.
- **Banner**: the title only. The duplicate numbers (samples, tools, leader, execution issues) are gone; the Summary has them once, then *Start here*, the plasmid matrix,
  the report card and the scorecard overall. The eyebrow is no longer all capitals.
- **Phone top bar**: the isolate filter, palette, collapse all and print / save PDF sit behind one menu button; the search keeps the room.
- **Display names at build time** (`python/report_names.py`): tool ids in the page text become display names when the report is built (link text only when it is exactly
  one id; file names, attributes, options and code are left alone), so print, PDF and no-JavaScript readers see them too.

### Changed -- the two explorers load when first shown
- The interactive cohort dashboard and the reconstruction evidence explorer (7 to 8 MB each) were written into their iframes at page load even though they sit in the
  Appendix, which opens hidden. They are now written only when the frame first becomes visible (with a 400 px margin), when the reader presses *Load now*, or at once
  when printing or exporting a PDF (`?print=1`, `beforeprint`) or where `IntersectionObserver` is missing. The documents stay in the page (it is still one offline file).
  On the demo report the page finishes loading in about 1.5 s instead of 4.5 s. `test/test_lazy_frames.py` runs the loader in node against a stub DOM.

### Changed -- report layout, condensed analytics, full PDF
- **Page shell** (`python/report_layout.py`): fixed top bar and left rail, one view at a time (Overview, Scorecard, Figures, Plasmid maps, Diagnostics, Data quality,
  Recommendation, Methods, Appendix) in story order, compact title band, status-chip accordion for data quality, hash routing for every old id, no-JavaScript fallback
  (the full linear page). 73 top-level sections become 34.
- **Merged analyses** (`python/report_merge.py`): related sections become tabs of one container and keep their old id as the panel id (`python/report_aliases.py`
  resolves old links): Ranking confidence, Method ranking (chart, metric framework, MCC and F-beta, graded recovery, negative control, baselines), Cohort and truth
  quality, Run outcomes and cost, Bin diagnostics, Scorecard (composite as *Weights and sensitivity*), Recommendations, Recommender, All scores (by tool, by sample) and
  a Reference tables appendix. The duplicate paired-comparison table in the unseen-taxa section is gone (it was a second copy of the Paired tests table).
- **Isolate filter and plasmid matrix** (`python/report_isolates.py`): the Summary and the Scorecard used to show cohort-wide numbers only. The Summary now has a
  *Which tool recovered which plasmid* matrix (one row per truth plasmid, one column per tool, coverage with a tick, half circle or cross, the best tool starred, and
  per-tool counts of plasmids recovered and plasmids on which the tool was best; one table per analysis track). An **Isolate** filter in the top bar (default *All
  isolates*) swaps the report card, the scorecard overall, the whole Scorecard (every metric re-scored on that isolate alone) and the matrix to one isolate's own
  numbers; a scope label next to each heading says which isolate is shown, and the no-JavaScript and print views show all isolates. The run line under the title is
  removed (the run folder is in the top bar and the full run details are in *Run metadata*).
- **Content uses the full width; folds start open**: the right-hand "On this page" strip is gone and the list now sits at the bottom of the left rail (it follows the
  view on show and highlights the current section). Every fold (cards, folded tables, drill-downs) starts expanded and can be collapsed; the top-bar button reads
  *Collapse all* / *Expand all* according to the state of the view. Summaries written as "Show the X" read "The X".
- **Condensed tables** (`python/report_condense.py`): tables over 15 rows show 12 rows with a filter and *Show all*; consistent table typography.
- **Full PDF export** (the browser sandbox stays on; where it cannot start, e.g. a container, set `PLASBENCH_BROWSER_FLAGS=--no-sandbox` for that run): print stylesheet with cover and contents, one view per page, every fold open; `python/export_report_pdf.py` and `plasbench report-pdf`.
- **No feature lost**: `test/fixtures/report_feature_manifest.tsv` (254 features of the earlier report) is checked by `test/test_report_feature_manifest.py`.
- **Corrected statements**: the ranking metric is named where the ranking score is quoted; the claim that failed runs are excluded from means is replaced by the real rule
  (F1 = 0 for a failed run on a plasmid-bearing isolate); robustness column renamed; power table names its metric (`power_analysis.py --leaderboard`); scenario views share
  one definition; scorecard overall beside the report card; glossary covers CPRR, MCC, F2, scorecard terms and NGOC; `--scores` folder is the results directory.

### Added -- figure gallery
- **Reconstruction ladder** (`fig-ladder`, `docs/images/reconstruction_ladder.svg`): the five steps from contigs to a verified plasmid, the score layer that judges
  each, live values from the run, and three explicit distinctions (binning is not reconstruction, circular is not correct, 3D is illustrative), two of them quantified.
- **3D landscape** of accuracy, completeness and structural fidelity (`fig-landscape`), **tool-by-metric heatmap** with clustering (`fig-heatmap`), **CPRR distributions**
  and **forest plot** (`fig-distributions`, `fig-forest`), and an interactive **precision-recall** plot (`fig-pr`). Each has a side setup panel, tooltips, drilldown,
  a no-JavaScript fallback and SVG / PNG / CSV export. The shared 3D engine no longer uses `Math.random`.
- Plasmid viewer: linear **Reference versus reconstruction** pane and Alignment tab, linked to the circular map; per-tool alignment blocks in the payload.
- `python/report_collapse.py` folds the scorecard, accuracy, performance, stratified, replicon-recovery and graded-tier tables that a figure now draws into closed details
  (nothing is removed). `python/report_figures.py` wires the figure modules; a module that raises fails the build instead of leaving a silent gap.

### Added -- databases kept once per machine
- **`PLASBENCH_DB_DIR`** (default `~/.plasbench/databases`): every tool database default points
  there instead of `DATA_DIR/db`, so new checkouts, new `DATA_DIR`s and rebuilt environments reuse
  what is downloaded. A database still at the old `DATA_DIR/db` path is used until the store has it.
- **`env/preserve_databases.sh`** moves existing databases into the store and leaves a link at the
  old path; never deletes; reports duplicates.
- **MOB-suite's database** moves to the store and its environment folder becomes a link; setup and
  the MOB-suite installer link a rebuilt environment to the stored copy instead of downloading again.

### Fixed -- MOB-suite pandas incompatibility in local installs
- MOB-suite needs `pandas<=1.5.3`; in the main environment (pandas 3) `mob_recon` crashed at start
  and every run scored 0. `env/environment.yml` and its lock no longer include `mob_suite`;
  `env/install_tools.sh` installs it into its own environment, `<env>-mobsuite` (MOB-suite 3.1.9,
  the Dockerfile's pins), and writes `mob_recon`/`mob_typer`/`mob_cluster`/`mob_init` wrappers into
  the main environment. `setup_conda.sh` runs this step; `plasbench install-tools mobsuite` repairs
  an existing install. The MOB-suite database checks follow the wrapper (`scripts/lib.sh`
  `mobsuite_db_dir`), as does stage 6's database-containment step.

### Added -- downloads kept for future runs; broken tools caught early
- **Preserved downloads** (`PRESERVE_DOWNLOADS=1`): stage 1 writes `<sample>/downloads.sha256` for the
  reads and NCBI records and makes the reads read-only; a later run with the same `DATA_DIR` verifies
  them and downloads nothing, and re-fetches only a file that fails its checksum.
- **Tool smoke test at setup**: an enabled tool that is installed but cannot start (for example
  MOB-suite importing a name newer pandas removed) is reported as `[BROKEN]`, not `[ok]`.
- **Import failures are infrastructure failures**: a run whose log shows `ImportError`,
  `ModuleNotFoundError` or similar is never scored as the tool's F1 = 0; it is rerun after the fix.
- Download tests force `READ_SOURCE=sra`, so they never reach ENA over the network.

### Added -- interactive report views
- **Info popovers for explanatory notes** (`python/report_info.py`, `assets/report/info_script.html`): one post-processing step on the finished
  page moves section leads, "how to read" notes and figure captions into a circled "i" beside the heading that opens on hover, keyboard focus
  or tap (click pins, Esc closes, links inside stay usable, works inside collapsed sections). The plasmid viewer, the 3D views and the colour
  palette bar use the same icon for their hint lines. "Not run" notices, caution boxes, notes that carry a status or a value, and the Summary
  section stay on the page; the print view shows every note inline. Notes keep their original HTML and the page is shorter to read.
- **Interactive plasmid map viewer** (`assets/report/plasmid_viewer_*.html`, `python/report_maps.py`): one viewer with a side panel replaces the
  stack of static maps. Hover tooltips, click drilldown into a Detail tab, wheel zoom and drag rotate with labels re-laid out, region inputs,
  search, layer, class and tool filters, Tools / Features / Events tables as tabs, SVG, PNG and TSV export, shareable URL-hash state, keyboard
  and touch support. The static SVG maps stay as the no-JavaScript and print fallback.
- **3D views** (`python/report_3d.py`, `assets/report/viz3d_*.html`): rotatable SVG scenes (no libraries, offline) for the contig layer beside
  the reference layer (bars per tool and layer with the independent-scorer cross-check), the per-isolate recommender against the single best
  tool and the oracle (regret gaps and a verdict banner), and AMR genes on the right plasmid (a tower of rings, one per tool). A static server-
  rendered view is the no-JavaScript and print fallback; a test checks the JS and Python projections agree.
- Large tables are collapsed until opened: scorecard definitions, headline design and reference standard, classification and reconstruction
  metrics, interpretation limits, the per-plasmid table and the regret table (their rows are also in the viewer and 3D panels; nothing is removed).

### Added -- report overhaul: scorecard, maps, workflow, inventory
- **Workflow figure moved to the README**: it describes how the pipeline is built, not what one run produced, so the report no longer has a
  Workflow section. `python/report_workflow.py` now draws a static `docs/images/workflow.svg` (embedded in the README's "Benchmark workflow"
  section); a test fails if the committed file drifts from the generator.
- **Weighted scorecard** (`python/report_scorecard.py`, `config/scorecard.tsv`): 17 metrics A1-E3, piecewise-linear score (100/85/60/0), metric bands, overall
  bands (90/75/55), weights renormalised over scored metrics with the scored weight share, and non-exclusive scenarios (simple, complex, annotated,
  challenging) with an underpowered flag below `SCORECARD_MIN_SAMPLES` (5). Only the identity bands are `fixed`; the rest are `proposed` and registered in
  `config/prereg.tsv`. A4 and C2 are `undefined` (no truth variant set): no thresholds, excluded from the overall.
- **Circular plasmid maps** (`python/report_maps.py`): per truth plasmid, with truth genes, tool coverage rings, GC content and GC skew
  (`MAP_MAX_TOOLS` 8, `MAP_MAX_BP` 600000).
- **Data inventory** ("Data in this report", `python/report_surfaces.py`), per-plasmid detail, assembly-quality section, depth strip,
  grouped collapsible navigation, a column-group switch for the scores table, and links to `leaderboard.md` and `scoring_spec.md`.
- Corrected the paired-comparison table and the overlap wording.
- Docs: SCIENTIFIC_GUIDE 7.10, 13.3, 15, 17.4; METHODS; README. New variable `SCORECARD_MIN_SAMPLES`.

### Changed -- performance audit fixes ([docs/PERFORMANCE_AUDIT.md](docs/PERFORMANCE_AUDIT.md))
- **Bin matching is rectangular** (`python/matching.py`, shared by `score_bins.py`, `score_amr_placement.py` and
  `metagenomics.py`): O(r²c) instead of a padded O(max(B,P)³) square. Same optimal total weight; the same pairs
  wherever the optimum is unique (`test/test_matching.py`); 400 bins × 20 plasmids in 0.02 s.
- **Exact statistics without `Fraction` objects** (`python/resampling.py`): every mean, bootstrap interval and
  permutation p-value is bit-identical to before (`test/test_resampling_equivalence.py`), and resampling adds
  precomputed per-cluster integer sums. `headline_design` and `aggregate_results` no longer import each other.
- **Stage 4 reuses a tool result only when its fingerprint matches**: installed executable, adapter, database row,
  `<TOOL>_*` settings (thread counts excluded) and inputs are written into `.<tool>.complete`. An upgrade, a
  changed setting or a new assembly re-runs that tool. Markers from earlier releases re-run once
  (`REUSE_UNFINGERPRINTED=1` reuses them unchecked).
- **Capability registry read once per stage** (`tool_capabilities.py --dump`, `lib.sh load_capabilities`) instead
  of one `python3` launch per lookup (12.5% of the demo's wall time).
- **One minimap2 index per sample** in stage 5 (`.reference.<preset>.mmi`, deleted afterwards); byte-identical
  PAF across all 105 call shapes checked on the demo.
- **Stage 6 advisory analyses run as a bounded parallel group** (`STAGE6_PARALLEL_JOBS`, default 4; 1 restores
  the serial order).
- **`plasbench-score` applies the pre-registered alignment filters** the caller omits (`MIN_ALIGNMENT_*` when
  exported); a direct `score_plasmids.py` run without filters prints a note.
- **Shared, validated readers** in `plasbench_common.py` (`read_truth_table`, `read_bin_membership`, `iter_fasta`,
  `open_maybe_gz`, `union_length`) replace 20 local copies. `bin_quality.py` now applies the bin scorer's rules
  (a non-`PLASMID`/`CHROMOSOME` truth row, or a contig in two bins, is an error) instead of reading them differently.
- The leaderboard writer refuses a column/value count mismatch; `test/bench/` holds the timing harnesses.
- **Data-structure upgrades, results unchanged** (every output hash identical before and after,
  `test/bench/bench_dsa.py`): hash-map indexing in `bin_agreement.per_bin_rows` (64×) and hash-set dedup in
  `read_bins` (86×); hash sets for the matcher's live rows (6.8×); a bounded heap for the visualization top-k;
  a sliding window between N positions with bytes encoded once in `contig_crosscheck.sampled_kmers`; binary
  search in calibration bucketing; a `Counter` for duplicate checks; the permutation tests' fair-bit draw
  inlined (a bulk bit-decoding variant was measured slower and not kept).
- **Streaming reads**: `iter_fasta(path, wanted)` skips unwanted records without joining them; the database
  containment check no longer holds the chromosome (peak 12.7 → 0.4 MiB on a 5 Mb reference).
- **Parallel ENA downloads**: both mates at once and `ENA_DOWNLOAD_CONNECTIONS` (default 4) byte ranges per
  file of at least `ENA_SEGMENT_MIN_BYTES` (aria2c when installed; `ENA_USE_ARIA2=0` disables it), falling back
  to the resumable single stream and always MD5-verified (`test/test_fetch_ena_parallel.py`). 8.6 → 1.6 s for
  2 × 16 MiB at 4 MiB/s per connection.
- **Thread budget**: with `THREADS` unset, the cores are divided across `MAX_PARALLEL_SAMPLES × MAX_PARALLEL_TOOLS`
  instead of every job requesting every core (`test/test_thread_budget.sh`).
- Stage-4 fingerprints identify a tool's executable by path, size and modification time and never run it to ask
  its version (a tool that does not parse `--version` could otherwise start a real run).

### Fixed
- Leftover merge-conflict markers in this changelog.

### Changed -- track-specific endpoints and CPRR robustness
- **Long-read and hybrid reconstruction are now ranked on isolate-level CPRR** (`sample_cprr`); short-read reconstruction stays on
  length-weighted binning F1 with CPRR as the key secondary endpoint (`headline_design.ranking_metric()`; `config/prereg.tsv`
  `primary_endpoint`, `primary_endpoint_long_read`).
- **CPRR threshold sweep**: `score_bins.py` writes correct counts with coverage and bin share at 0.80-0.99; new
  `benchmark.cprr_threshold_sweep.tsv` and leaderboard `cprr_auc` (normalised area under the pooled curve).
- **Isolate-weighted CPRR** (`cprr_isolate_mean`, `cprr_isolates`) beside the pooled rate.
- **Stratified CPRR**: `cprr` and `n_cprr_assessed` per size band, replicon, MOB and AMR carriage in
  `benchmark.recovery_by_replicon.tsv` (identity rule via `--truth-provenance`), and pooled CPRR per reference tier.
- README evaluation framework and workflow sections; METHODS, PREREGISTRATION and the HTML report updated to match;
  `test/test_cprr_robustness.py` added.

### Added -- completing the plsMD, PlasEval and GAEMR follow-ups
- **PlasBin-flow output adapter** (`RUN_PLASBIN_FLOW`, `PLASBIN_FLOW_OUTPUTS_DIR`, `adapters/adapt_plasbin_flow.sh`): adapts the tool's own output
  (it needs a Gurobi licence, so PlasBench does not run it); a contig listed in several bins stays in the first and the rest are recorded.
- **Cross-check against the original PlasEval** (`test/test_plaseval_crosscheck.py`, optional, `PLASEVAL_SRC`): best-match precision, recall and F1
  agree on every case, and the normalised dissimilarity agrees on every case without repeated contigs.
- **Optional label evidence**: several Abricate replicon databases (`ANNOTATION_REPLICON_DB`) and BLAST-based ISFinder annotation (`ISFINDER_FASTA`).
- `env/download_plsdb.sh` now has an offline test and refuses a download that is not FASTA: the PLSDB address in plsMD's Dockerfile redirects to an HTML page.

### Fixed
- The `repeat_rich` scenario tag never fired on real annotation: it counted feature types `is` and `isescan`, while `annotate_reference.py` writes
  `insertion_sequence`.

### Added -- lessons from plsMD, PlasEval and GAEMR
- **plsMD wrapper** (`RUN_PLSMD`, `adapters/adapt_plsmd.sh`): an optional benchmarked reassembly tool, skipped with a recorded reason when
  its command, PLSDB index or Unicycler assembly is missing; PLSDB listed as its database for the leakage screens.
- **`baseline_replicon`**: a third trivial baseline (a replicon marker, with plsMD's Col-versus-Inc rule).
- **Bin agreement** (`python/bin_agreement.py`, PlasEval's published definitions reimplemented): best-match (non-one-to-one) precision, recall
  and F1, a split/join dissimilarity, a tool-vs-tool agreement matrix and a PlasEval-format export.
- **`CHIMERIC` contig label** and a `plasmids` column in the contig labels (GAEMR's misjoin idea).
- **Assembly adequacy**, **plasmid copy-number concordance**, **truth repeat content** and opt-in **truth depth anomalies**.
- **Origin-wrap fix**: a rotated circular plasmid is no longer reported as a tandem duplication by `call_structural_variants.py`.
- Local read pairing for `init-local --reads-dir` (`_1`, `_R1`, `_R1_001`), `env/download_plsdb.sh`, report sections for all of the above, and a README
  section on what PlasBench offers over the three projects, with where each is better.

### Added -- cross-check, ENA fallback, demo coverage
- **Independent second scorer for the contig layer** (`contig_crosscheck.py`): alignment-free k-mer
  labels and separately written metrics; per-run agreement table, report and validity statement.
- **ENA fallback for short reads** (`fetch_ena_reads.py`, `READ_SOURCE`): when `prefetch` fails (for
  example an old SRA Toolkit failing TLS), the same run is fetched from ENA and MD5-verified.
- The demo now has a synthetic assembly, so the contig layer, the cross-check, assembly statistics and
  the QC-gate warnings render with real values.

### Added -- scoring specification and panel examination
- **Pre-registration** (`config/prereg.tsv`, `freeze_prereg.py`): freeze/verify a SHA-256 lock; the
  manifest and report show the hash, lock state, `TO_FIX` items and departing settings;
  `REQUIRE_PREREG=1` gates stage 4.
- **Labelling schemes** (`label_schemes.py`, `TRUTH_LABEL_SCHEME`, default `ncbi`): the headline is
  now scored on NCBI labels (Scheme 3, decision E.15) instead of the evidence-checked truth; Scheme 1
  and the evidence scheme are rank-sensitivity variants. **Behaviour change:** set
  `TRUTH_LABEL_SCHEME=evidence` for the previous scoring.
- **Dimer collapse** (`detect_dimers.py`, `COLLAPSE_DIMERS`), **truth grades** A/B/C, optional cohort
  columns `same_extraction`, `split`, `genus`, `phylum`, `grade_source`, `collection_date`.
- **Scoring**: `TN_bp`, `mcc`, `f2`, `f0_5`, `abstention_rate`, `--min-contig-length`; per-plasmid
  outcome states (`score_bins.py --outcomes-out`); contig-level binning F1 and shared/unassigned
  lengths; AMR placement by gene class (`score_amr_placement.py`, `config/amr_gene_classes.tsv`).
- **Outcome states**: `infrastructure_failure` (never scored), `TOOL_RETRIES`, `TOOL_TIMEOUT_SECONDS`,
  `tool_outcomes.tsv`, `benchmark.outcome_states.tsv`; `tool_status.tsv` schema unchanged.
- **Statistics**: Wilcoxon signed-rank (exact n ≤ 25) with Holm, equivalence flag
  (`SMALLEST_DIFFERENCE`); new rank-sensitivity axes (schemes, min contig 500, micro, public/in-house,
  grade C excluded, MCC/F-beta/contig metrics).
- **Recommender evaluation** (`evaluate_recommender.py`, `evaluate_warnings.py`, `leave_taxon_out.py`):
  regret, near-optimal, gap closed, `benchmark_only` verdict, warning PPV/sensitivity, leave-taxon-out
  and a once-only holdout.
- **Panel items**: recommendation floor (`RECOMMENDATION_MIN_EXPECTED_SCORE`, D11); operational states
  `insufficient_sequence` and `ambiguous_between_references`; advisory assembly QC gate (D13); a
  "tools compared" reason table (D15).
- Ten new HTML report sections and `benchmark.scoring_spec.md`; the demo exercises all of them.
- Docs: `docs/PREREGISTRATION.md`, `docs/PANEL_ALIGNMENT.md`, the scientific guide, METHODS, and
  the question bank (clustering/relatedness answers cut to "outside this benchmark").

### Added -- metric rubric
- **Contig-level classification** (`contig_classification.py`): contigs labelled against truth
  (>= 95% identity over >= 80% of the contig; short, ambiguous and unplaced contigs excluded and
  counted); count-based and length-weighted precision, recall, F1 and **MCC** per tool.
- **ARI** (base-pair weighted) and **assembly-aware binning recall/F1** in `score_bins.py`.
- **Micro** (pooled-base) precision/recall/F1 beside the macro means.
- **Sequence-level database membership** (`database_containment.py`): truth plasmids checked against
  each tool's own database; recovery reported inside vs outside it.
- HTML sections "Classification and reconstruction metrics" and "Truth plasmids in tool databases";
  README metric tables updated, with a headline metric set.

### Added -- reviewer question bank
- **Trivial baselines** `baseline_coverage` and `baseline_reference`, scored like tools;
  leaderboard columns `is_baseline` and `beats_best_baseline`.
- **Probability calibration** for probability-exposing tools: Brier score, expected
  calibration error and a reliability table/diagram.
- HTML report sections **Baselines and calibration**, **Interpretation limits** and
  **Metadata completeness**; `benchmark.metadata_completeness.tsv`.
- `docs/FAQ_QUESTION_BANK.md` answers the 108-question reviewer bank.

### Fixed
- The run manifest now records every ranking-relevant setting added by recent releases.
- A duplicate `PLASMID_REFERENCE_SKETCH` default ignored `DATA_DIR`.
### Cohort and database data
- **`public-v3` panel** (98 isolates, locked): `public-v2` plus recorded truth provenance
  and 66 new long-read-first isolates, one per BioProject, across six species. All rows
  verified online; `accepted_accessions.tsv` regenerated; CI checks the v3 lock.
- `config/tool_database_releases.tsv`: release dates verified from each installed or pinned
  database's own record (MOB-suite DB v2.0.0 2020-05-04, Platon DB v1.5.0 2020-10-05,
  geNomad DB v1.9 2025-02-18, PlaScope 2018-07-13, RFPlasmid 0.0.18 models 2021-07-28);
  uninstalled databases left blank with the reason.
- New `python/collect_truth_provenance.py` and `python/discover_design_cohort.py`; the
  assembler pattern now tolerates NCBI's "Trycyler" misspelling.
### Added -- further benchmark dimensions (advisory; none changes the leaderboard)
- `python/alignment_accuracy.py`: nucleotide identity, mismatch, insertion and deletion rates decoded from the alignment CIGAR,
  and missing-region counts; `python/mask_accuracy.py` blanks the rates where the truth was polished with the benchmark's own
  reads (the same rule as the CPRR identity criterion). SNP concordance is not computed (no variant truth exists).
- `python/feature_preservation.py`: full-length, truncated and missed recovery per feature kind, and NGOC (gene or
  landmark-order conservation, strand and circularity aware), by projecting truth features through the alignments.
- `python/bin_quality.py`: high and medium quality-bin yield, homogeneity, completeness and V-measure, as secondary diagnostics.
- `python/performance_summary.py`: success rate, resource failures, runtime, memory, thread-seconds per recovered plasmid,
  CPU utilisation and scaling exponents. Stage 4 now records user and system CPU seconds beside peak memory.
- `python/power_analysis.py`, `python/scenario_tags.py`, `python/compare_runs.py`, and an optional gated composite with weight
  sensitivity (`python/composite_score.py`, `config/composite_weights.tsv`). The composite never changes the leaderboard.
- `python/stratify_recovery.py` also stratifies by size band and resistance-gene carriage and reports median and IQR;
  `python/audit_truth_labels.py` screens truth labels against replicon and MOB evidence; `plasbench derive-amr-truth`,
  `plasbench audit-truth-labels` and `plasbench analysis <name>` expose the standalone scripts.
- The HTML report gains sections for each of the above, with explicit empty states. `RUN_DIMENSION_ANALYSES=0` skips them.
- Tests: `test_alignment_accuracy.py`, `test_mask_accuracy.py`, `test_feature_preservation.py`, `test_bin_quality.py`,
  `test_performance_summary.py`, `test_power_analysis.py`, `test_scenario_tags.py`, `test_composite_score.py`,
  `test_compare_runs.py`, `test_audit_truth_labels.py`, `test_scoring_controls.py`, `test_scoring_real_minimap2.py`,
  `test_stratify_multilabel.py`, `test_script_wiring.py`, `test_demo_end_to_end.py`, `test_stage_dimensions.sh`.
- Docs: `FAQ.md` (evidence-backed answers, and the reviewer question bank answered section by section),
  `docs/REVIEW_TRACKER.tsv`, a METHODS section for the new dimensions, and the README metric-framework and roadmap section.
- CI installs minimap2 so the real-aligner golden test runs.

### Changed (breaking, experimental output only)
- **The Mash nearest-reference screen no longer claims novelty.** Its calls were renamed
  because they promised more than a Mash distance to 16 plasmids can show:
  `known_cluster` is now `close_reference_match`, `novel` is now `no_close_reference`, and
  the `confidence_score` column is now `distance_margin` (a linear margin to an uncalibrated
  threshold, not a probability). `plasmid_similarity.tsv` gains `mash_p_value` and
  `shared_hashes`. The default threshold is unchanged, but its documentation no longer calls
  it "roughly ANI >= 95%": for plasmids, two equal-size sequences sharing about 35% of their
  k-mers already reach it, and an exact piece under about 21% of a reference falls outside it.
  Anything that read the old labels or column must be updated. The feature remains off by
  default and unvalidated.
- **`make_truth.py` no longer guesses CHROMOSOME for a sequence it cannot label.** Such
  sequences are written as `REVIEW`, which `validate_truth_table.py` rejects, so stage 2 stops
  instead of silently biasing precision and recall. This now also covers location types other
  than Plasmid/Chromosome and reports that contradict themselves. `ALLOW_DEFAULTED_TRUTH=1`
  (or `--allow-default`) restores the old behaviour.
- A skipped tool run (command not installed, database missing, no assembly graph) no longer
  counts as a failure in the operational recommendation's `failure_rate`; it already lowers
  coverage, which gates eligibility.

### Added
- **`docs/SCIENTIFIC_GUIDE.md`**, a guide for domain experts: what PlasBench does, how and why,
  its scope, every metric and statistical procedure, the shipped cohorts, outputs and how to read
  them, reproducibility, how each kind of expert can check the claims, what has and has not been
  validated, and a scope matrix. It has a table of contents, a README section with its own
  contents list, and `python/build_guide_toc.py` keeps both in step with the headings.
  `test/test_guide_docs.py` checks the contents, every link, and that every configuration
  variable, command and `scores.tsv` column the guide names still exists in the code.
- `run_manifest.json` now lists selected candidates for a benchmark run. It looked only for the
  operational layout (`<sample>/selected_candidate/`), so an ordinary benchmark run listed none.
- `n_failed_resource` and `n_unknown_overlap` leaderboard columns; `--resource-failures
  {score-zero,exclude}` and `--tool-capabilities` on `aggregate_results.py`.
- A failed tool run's exit code is recorded in `tool_status.tsv`'s reason column
  (`exit_code=<n>`; the file's header is unchanged). Exit 124/137 is classed as a resource
  failure.
- The HTML report now shows the nearest-reference screen result in each sample's selection card,
  with its experimental caveat and support (p-value, shared hashes); reports from before the
  rename still display.
- `python/rank_sensitivity.py` and `benchmark.rank_robustness.tsv`: per-track sensitivity of the
  ranking to alignment filters (re-scored from the PAFs on disk) and to the metric (strict F1,
  per-plasmid recovery), with Kendall's tau and whether the top tool changes. Run from stage 6;
  `RUN_RANK_SENSITIVITY=0` skips it. It does not change the leaderboard.
- A leaderboard warning (stderr and the Markdown leaderboard) and a clearer HTML cell when the
  database-overlap screen could not judge any pair because `database_release_date` is blank.
- Tests: `test_scoring_adversarial.py`, `test_aggregate_failures.py`,
  `test_selection_undefined_metrics.py`, `test_study_groups.py`, `test_leakage_visibility.py`,
  `test_classifier_semantics.py`, `test_report_classifier_section.py`, `test_rank_sensitivity.py`, `test_failed_tool_exit_code.sh`.
### Changed -- research design (headline endpoints and reference standard)
- **Primary endpoint is now length-weighted binning F1** for binning-capable tools
  (`lw_bin_f1`, ungated Hungarian match; the count-based `bin_f1` is kept but not
  ranked). **CPRR** (Correct Plasmid Reconstruction Rate) is the secondary endpoint,
  with pre-specified `CPRR_MIN_COVERAGE`/`CPRR_MIN_SHARE`/`CPRR_MIN_IDENTITY`.
  Classifier-only tools are ranked on a separate classification track by
  base-level F1. Leaderboards add `task`, `ranking_metric`, `ranking_score` (+ CI),
  `ranking_species_basis`, `cprr` (+ CI) and `mean_lw_bin_f1`.
- **Reference standard.** `truth_provenance.py` classifies how each truth was built
  (long-read-first vs short-read-first; polished with the benchmark's own reads or
  not) and assigns reference tiers 1-3. Short-read-first and unknown-provenance truth
  (tier 3) leave the headline and become a sensitivity analysis; the CPRR identity
  criterion is dropped for truth polished with the benchmark's reads.
- **Evidence-based truth labels.** `label_truth_evidence.py` confirms each replicon
  with plasmid markers, rRNA genes (new barrnap caller) and long-read support;
  conflicting replicons (chromids, marker-free or short-read-only plasmids) are
  AMBIGUOUS and excluded from scoring via `truth.scored.tsv`. Self-built truth is no
  longer labelled by size alone.
- **Species balance.** The ranking score averages per-species means over species with
  >= `MIN_SPECIES_CLUSTERS` independent clusters; clusters join shared BioProjects and
  clonal groups (`clonal_groups.py`), and CIs/permutation tests resample whole
  clusters within species. New `benchmark.species.tsv`,
  `benchmark.reference_tiers.tsv`, `benchmark.headline_design.tsv`.
- `validate_cohort.py` prints advisory composition warnings (species count, dominant
  species, species below the minimum) and validates the new optional sheet columns
  `truth_assembly_strategy`, `truth_polish_reads` and `clonal_group`.
- HTML report: leaderboards per task with ranking score, CI and CPRR; new "Headline
  design and reference standard" section with provenance, tiers, species balance and
  a tier-sensitivity chart.

### Fixed
- `benchmark.species.tsv` now lists a tool that failed on every sample (mean 0 over the plasmid-bearing
  samples), as the leaderboard already did. `species_table` called `shared_values` without the failed-only tool,
  so the two outputs disagreed. The tool list passed in comes from the same (track, task) group, so failures of
  other groups' tools are not counted.
- **A tool that failed on every sample no longer vanishes from the leaderboard.** It now ranks
  last with F1 = 0 on every plasmid-bearing sample, in its own track.
- Equal mean F1 now ranks by tool name instead of by row order in `scores.tsv`, which made the
  "runner-up" in the significance test arbitrary.
- The operational recommendation no longer averages an undefined F1, precision or recall (an
  isolate with no true plasmid) as 0.0.
- Leave-one-study-out validation no longer silently drops samples with a blank `source_study`:
  they join the study of any sample sharing their bioproject, else use the bioproject, and
  samples with neither are reported.
- The mash query sketch now uses the same sketch size as the reference (it used Mash's default
  of 1000 against a 10000-hash reference), and mash's p-value and shared-hash count are no
  longer discarded; a close but statistically unsupported hit is no longer a match.
- `make_truth.py`: the version-less accession fallback is no longer order-dependent, and a
  `chr_name` shared by several records no longer silently resolves to the last one.
- The scorer ignores secondary alignment rows (`tp:A:S`) in a supplied PAF and warns.
- `scorable_truth.py` reads truth with the scorer's own validation.
- Removed `write_track_leaderboards`, which nothing called.
- **Empty predictions no longer inflate mean F1.** On an isolate with true
  plasmid, a tool that predicts nothing now scores F1 = 0 (precision stays
  empty). Previously F1 was left empty and the sample was dropped from the
  tool's mean, so a tool that abstained on hard isolates could tie a perfect one.
- **Tools are ranked on the same samples.** `mean_f1`, its CI and median now use
  only samples shared by every ranked tool in the track; a failed tool run
  (`tool_status.tsv`) on a plasmid-bearing sample counts as F1 = 0 for that tool,
  in both the ranking and the paired comparisons. New leaderboard columns:
  `analysis_track`, `n_ranking_samples`, `ranking_basis`, `mean_f1_all_scored`,
  `n_f1_scored`, `n_failures_scored_zero`.
- **The combined leaderboard no longer ranks across input tracks.**
  `benchmark.leaderboard.tsv/.md` now hold each track's table ranked within that
  track, and `benchmark.paired_comparisons.tsv` only compares tools within a
  track (new `analysis_track` column). Previously the combined file ranked
  short-read, long-read and hybrid tools against each other.
- `make_truth.py` no longer claims that defaulting an unclassified sequence to
  CHROMOSOME "only ever creates false negatives": if it is really a plasmid, correct
  plasmid calls on it are scored as false positives. Its warnings now say so, and
  the plasmid-free note no longer suggests excluding negative-control isolates.
- The HTML report no longer says failed tool runs are excluded from F1 aggregation
  or never become zero scores; it now describes the failure-as-zero ranking rule.
- METHODS.md now states that `unmapped_pred_bp` includes predicted sequence whose
  alignments were all removed by the alignment filters, so it lowers neither
  precision nor F1.

### Added
- **Cluster-aware statistics.** Bootstrap CIs and paired permutation tests resample
  whole BioProject clusters (sample-sheet `bioproject`, else `source_study`), so
  same-study isolates are not counted as independent. New columns
  `n_independent_clusters` (leaderboard) and `paired_clusters` (comparisons).
  Unchanged results when no cluster column is present.
- **Recall-ceiling diagnostic** (`python/scorable_truth.py`, stage 5, on by default):
  `scorable_plasmid_bp`, `recall_ceiling` and `ceiling_adjusted_recall` show how much
  plasmid sequence (shared repeats, duplicate plasmids) no prediction can be credited
  for under the alignment filters. Config: `RUN_SCORABLE_TRUTH`,
  `SCORABLE_WINDOW_BP`, `SCORABLE_STEP_BP`.
- **Strict precision** (`strict_precision`, `mean_strict_precision`): also charges
  unmapped and filter-rejected predicted bases. Supplementary, never ranking.
- **Reference-database overlap screen** (`python/flag_database_overlap.py`, stage 6,
  `config/tool_database_releases.tsv`): flags truth genomes public before a tool's
  database; leaderboard adds `n_possible_db_overlap`, `n_after_database`,
  `mean_f1_after_database`; `EXCLUDE_DATABASE_OVERLAP=1` drops flagged rows before
  ranking. Stage 1 now keeps `assembly_data_report.jsonl` for the release date.
- **HTML report "Robustness diagnostics" section** with a table and three charts
  (recall vs ceiling, precision vs strict precision, F1 vs F1 after database);
  the leaderboard shows the shared-sample basis and the comparisons table shows
  cluster counts.
- `redundant_pred_bp` score column: reference bases claimed more than once by
  retained alignments (e.g. duplicate predicted records). Diagnostic only; it never
  changes TP, FP or F1.

## [0.1.5] - 2026-09-10

### Added

- Optional operational-mode novel-vs-known plasmid classification
  (`RUN_PLASMID_NOVELTY_CLASSIFICATION`, `python/classify_operational_plasmid.py`,
  `python/build_plasmid_reference_set.py`): Mash distance from a truth-unknown
  isolate's own reconstructed candidate to a small, curated reference plasmid
  set, independently reimplementing santirdnd/COPLA's own known-cluster-or-
  novel pattern with PlasBench's existing Mash dependency rather than COPLA's
  code or its `graph-tool`/nested-SBM machinery. Off by default -- a purely
  supplementary, operational-only signal never wired into
  `recommendation_model.py`'s training features, since a genuinely unknown
  isolate has no truth reference, the entire reason this signal exists.
  - `python/build_plasmid_reference_set.py` builds the reference Mash sketch
    and metadata once from a committed, curated accession list
    (`cohorts/reference_plasmids/curated_accessions.tsv`, 16 real NCBI
    plasmids spanning *E. coli*, *Salmonella enterica*, *Klebsiella
    pneumoniae*, *Acinetobacter baumannii*, and *Staphylococcus aureus*, each
    with a one-line provenance justification). The built sketch/metadata are
    real downloaded data, not tracked metadata, so -- the same convention as
    `PLATON_DB`/`GENOMAD_DB`/`PLASME_DB` -- they live under `DATA_DIR/db`,
    gitignored.
  - `python/classify_operational_plasmid.py` calls the built-in `mash dist`
    against that sketch and calls `known_cluster` when the nearest reference
    is within `PLASMID_NOVELTY_SIMILARITY_THRESHOLD` (default Mash distance
    0.05, roughly ANI >= 95%) AND that reference's cluster has at least
    `PLASMID_NOVELTY_MIN_CLUSTER_MEMBERS` members (default 2); otherwise
    `novel`. A missing `mash` binary or reference set gives
    `insufficient_reference`, never a guess.
  - Wired into `scripts/08_operational_reconstruct.sh` (`plasbench
    reconstruct`); results land in `results/<sample>/plasmid_similarity.tsv`
    and under `plasmid_novelty` in `selection_report.json`. A failed or
    skipped classification never blocks reconstruction or the rest of the
    report -- it is supplementary, not a gate.
  - See `docs/OPERATIONAL_SELECTION.md`'s new "Novel-vs-known plasmid
    classification" section for the full usage walkthrough.

### Changed

- **Relicensed from MIT to the GNU General Public License, version 3
  (GPL-3.0-only)**, effective from this point forward. Releases v0.1.0
  through v0.1.4 remain published under the MIT License as distributed;
  this change is not retroactive. See `LICENSE`, `NOTICE`, and
  `CITATION.cff`.

### Documentation

- Recorded the two real, permanent Zenodo dataset DOIs minted by the
  existing `zenodo-upload.yml` workflow when the v0.1.3/v0.1.4 GitHub
  Releases were created during the v0.1.x renumbering
  ([10.5281/zenodo.22671309](https://doi.org/10.5281/zenodo.22671309),
  [10.5281/zenodo.22671314](https://doi.org/10.5281/zenodo.22671314)), in
  both release notes and `cohorts/README.md`, per `docs/RELEASING.md`'s own
  instruction. These are dataset-only DOIs (the archived `cohorts/*.tsv`),
  not a software citation.

### Removed

- **PyPI publishing.** `.github/workflows/release.yml`'s `pypa/gh-action-pypi-publish`
  step (and the now-unused `python -m build` step that only fed it) failed on
  every real attempt with `invalid-publisher` -- the trusted-publisher
  registration on PyPI's side never actually matched this workflow, and
  `plasbench` was never reachable at pypi.org/project/plasbench despite
  `continue-on-error` making every release job show green. A step that
  always fails silently is worse than no step: it lets a broken channel look
  configured. The GitHub Release archive remains the Python-package
  distribution; see `RELEASING.md` for how to re-add PyPI later with a
  verified trusted publisher.

## [0.1.4] - 2026-09-08

Supersedes the removed v0.2.5-v0.2.8 tags.

### Added

- A separately executable metagenomic community/bin scoring route:
  `plasbench metagenomics`, or `plasbench run --mode metagenomics`.
- Strict community manifests, three-class plasmid/chromosome/virus truth,
  normalized graph/bin tables, global one-to-one bin matching, split/merge
  and contamination diagnostics, a run manifest, and
  `metagenomics.report.html`.
- A metagenomics installer profile for the tested baseline runtime
  dependencies (`metaSPAdes` through SPAdes and geNomad).
- An auditable optional orthogonal-validation evidence validator for
  long-read, hybrid, PCR, plasmid-extraction, conjugation, Hi-C, and
  optical-mapping records. Evidence is preserved separately and cannot
  inflate a score.
- Public cohort release and governance standards, including two-reviewer,
  conflict-of-interest, versioning, representation, and annual-refresh
  rules.
- An `amr_context` decision profile that treats curated AMR-gene recovery,
  plasmid recovery, bin quality, and structural penalties as co-primary;
  it safely falls back when an AMR truth table is unavailable.
- A deterministic, offline metagenomic demonstration fixture covering bin
  recovery, merge and contamination trade-offs, three-class classifier
  calls, uncertainty, and non-scoring mobilome evidence.
- An auditable tool-installer registry covering every supported, non-demo
  adapter, with `plasbench install-tools list`, `plan`, and `validate`
  modes.
- An external-benchmark importer that preserves source data, checksums, and
  truth-definition boundaries instead of mixing external scores into native
  PlasBench results.
- A candidate-quality dataset builder for downstream research only.
  Aggregate tool scores are explicitly not converted into fabricated bin
  labels.
- Strict reference-recovery-rate metrics and nested-validation model cards.
- A complete user-facing release guide (`docs/RELEASES.md`), a reusable
  GitHub Release template, and version-specific release notes under
  `docs/releases/`.

### Changed

- Refreshed public project identity to **PlasBench: A Reproducible,
  Evidence-Calibrated Benchmarking Framework for Plasmid Reconstruction
  Tools** with the tagline *Benchmarking plasmid reconstruction from
  sequence to biological function.* The stable `plasbench` command is
  unchanged.
- The isolate and metagenomic HTML reports now carry the updated project
  identity, plus auto-sized reconstruction dashboard frames, balanced
  evidence panels, run labels, and a clearer heatmap/report handoff.
- Installation guidance defaults to the verified latest-release installer
  and separates normal laboratory use from recovery and troubleshooting.
- The CLI reports a clear recovery command when launched outside a
  PlasBench project directory.

### Fixed

- Reject duplicate or malformed BMock12 gold-standard memberships, fail
  clearly when truth-backed metagenomic scoring receives no normalized
  predictions, and safely escape cohort metadata embedded in a
  self-contained HTML dashboard.

### Safeguards

- Metagenomic and isolate reports/rankings are structurally separated.
  Candidate bins are never represented as host assignments, circular
  closure, or clinical confirmation without independent evidence.
- `gplas2` remains source-runtime-only until its upstream runtime and
  classifier provenance can be installed reproducibly. It is deliberately
  not misrepresented as a one-command package installation.

## [0.1.3] - 2026-09-07

Supersedes the removed v0.2.0-v0.2.4 tags. Nothing here is on by default --
an existing cohort run behaves exactly as before unless a new flag is
switched on.

### Added

- Three long-read/hybrid tools: `hybracter_long`, `hybracter_hybrid`, and
  `trycycler_mob_recon`, a second independent long-read assembly path
  alongside Flye+MOB-Recon and Plassembler (assembler choice materially
  affects plasmid completeness on ONT data). Hybracter reuses the
  Plassembler database.
- Three opt-in ML classifiers, all short-read-track contig classifiers, not
  binners: `genomad` (gene-based neural classifier), `plasme` (alignment +
  transformer hybrid), `plasgraph2` (GNN over assembly-graph nodes).
- A new `pr_auc` metric: where an adapter publishes a candidates universe
  plus per-record probabilities, scoring sweeps every distinct probability
  as a threshold and reports the area under the precision-recall curve.
  Ranking stays on `mean_f1`; PR-AUC is supplementary.
- A read-quality ladder, the long-read analog of the depth ladder, with
  combined length+quality `--rungs` cutoffs.
- A leave-one-study-out decision-support model and multi-track
  recommendation support.
- `./update.sh` / `plasbench upgrade` for one-command version upgrades that
  reuse shared data across releases, plus a latest-release bootstrap
  installer.

### Changed

- Each tool is now scored under its own declared `analysis_track`
  (`config/tool_capabilities.tsv`), so one run correctly scores short-read,
  long-read, and hybrid tools together instead of applying one global track
  to every tool. Stage 7 (long-read reconstruction) is now part of the
  default stage list, before scoring.
- **The circularity guard (truth independence from long reads) now applies
  to all five long-read/hybrid tools**, including retroactively to
  `flye_mob_recon`, which had no guard before. This is a real behavior
  change for existing cohorts: a sample lacking
  `truth_independent_of_long_reads=yes` is now correctly **skipped** where
  it previously ran; each tool has a `<TOOL>_ALLOW_CIRCULAR_TRUTH=1`
  override.
- `docs/COHORTS.md`/`docs/METHODS.md` now name all five guarded tools with
  their override variables, instead of the two they listed before.

### Fixed

- CI no longer lets a failed PyPI publish block the GHCR image/GitHub
  Release.
- An upgrade no longer re-fetches shared data it should reuse.

## [0.1.2] - 2026-09-05

Supersedes the removed v0.1.6-v0.1.9 tags.

### Added

- `plasbench init-local`, staging a user's own FASTQ reads and reference
  into the pipeline, writing the truth table and sample-sheet row.
  Unlabelled sequences are written as `REVIEW`, never guessed.
- Two input validators that run before any tool starts: staged reads
  (missing/empty/not actually gzipped, mates out of order) and the truth
  table (unmatched ids, unlabelled sequences, bad `molecule_type`, tabs vs.
  spaces, length mismatches).
- Cohort download-size estimation and confirmation before fetching.
- Plassembler support on the long-read/hybrid track, with a circularity
  guard.

### Changed

- `THREADS`/`MEMORY_GB` now default to 80% of the detected machine's
  cores/RAM (floor 2 GB) instead of a fixed value.
- Databases are checked for presence before being re-downloaded; a partial
  download is reported as **incomplete**, never mistaken for a working
  install. Re-downloading is opt-in via `--force`.

### Fixed

- A failed download no longer aborts the whole cohort: failures are
  recorded per sample in `results/download_status.tsv` with automatic
  linear-backoff retry (`NETWORK_RETRIES`, default 3); the stage aborts
  only when every sample fails.
- Two parallelism tests now assert that work genuinely overlaps, measured
  from the stubbed tools' own process logs, rather than comparing elapsed
  time.

## [0.1.1] - 2026-09-04

Supersedes the removed v0.1.1-v0.1.5 tags.

### Added

- The packaged install-archive distribution
  (`plasbench-<version>.tar.gz` + `.tar.gz.sha256`, installed with
  `./install.sh --tools`).
- Three Galaxy tool wrappers (align/score/aggregate) with a real bioconda
  recipe and `plasbench-score`/`plasbench-aggregate` PATH entry points.

### Fixed

- Release archives no longer ship CRLF line endings, which previously made
  `plasbench test` die with `set: pipefail: invalid option name`.
- The `public-v2` cohort lock was regenerated against LF content and
  re-verified online against NCBI (32/32 pairs).
- `plasbench run` with no stage numbers no longer exits 2 on Python <=
  3.12. `install.sh` now bootstraps Miniforge itself when no conda is
  present.
- A micromamba prefix-resolution bug that aborted `plasbench install-tools`
  with "No prefix found" against a working install. `install-tools all` no
  longer pulls the incompatible bioconda `gplas` package; the explicit
  `gplas` profile now warns and points at gplas2 instead.
- **Install-critical**: `env/setup_conda.sh` no longer destroys an existing
  environment (including MOB-suite's 450 MB database) when re-run against a
  working install -- an existing environment is detected and updated in
  place, non-destructively.

## [0.1.0] - 2026-09-01

Initial public release: the verified `public-v1` cohort, a reproducible
environment lock, capability-aware scoring metrics, and the depth-ladder
workflow.

## Release Reading Guide

- **GitHub Release assets** are the checksum-verified source distribution for
  terminal installations. There is no PyPI package (removed; see "Unreleased"
  above) -- external bioinformatics tools and databases are installed
  separately through the documented installer routes regardless.
- **GHCR** supplies the container image. Use an immutable version tag such as
  `ghcr.io/ubeffiong/plasbench:v0.1.5` for reproducible work, not `latest`.
- **Run manifests and cohort locks** are required companions when reporting or
  comparing scientific results; a software version alone is insufficient.
