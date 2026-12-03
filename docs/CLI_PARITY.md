# Everything the window does, from the command line

`plasbench ui` is a convenience, never a requirement: every page and action of the window has a command that works over SSH, on a cluster login node or in a script.
The listing commands below have `--json`. Exit codes of the commands added for parity: 0 ok, 1 error or refused, 2 wrong usage, 3 problems found. None of them asks a question: what installs or destroys needs `--yes`.
A command-line run is a foreground process or a scheduler job, so it is controlled with `plasbench status`, `plasbench diagnose`, `plasbench stop` and your scheduler's tools (the window's Jobs page lists only jobs the window started).

The last column names the window's API routes (a name ending in `/` stands for every route below it); a test fails when the window gains a route that this table does not map.

| Window page | Action | Command | Window API routes |
|---|---|---|---|
| Home | Readiness | `plasbench setup` | `info`, `platform` |
| Set up this computer | Checklist | `plasbench setup [--json] [--only ID]` (alias `doctor`) | `env` |
| Set up | Fix buttons | `plasbench setup --fix --yes`, `plasbench install-conda --yes`, `plasbench install-git`, `plasbench install-tools NAME --yes` | |
| Set up | Databases | `plasbench databases list`, `plasbench databases status`, `plasbench databases install NAME --yes` | |
| Set up | Support tools card | `plasbench support-tools list`, `plasbench support-tools needs` | |
| Tools | Support tools, companions and databases table | `plasbench support-tools status`, `plasbench support-tools show NAME` | `support-tools` |
| Set up | NCBI email and key | `plasbench settings set NCBI_EMAIL=you@example.org`, `plasbench settings set NCBI_API_KEY=-` | |
| Set up | Runtime (conda or Docker), health, image pull | `plasbench runtime status`, `plasbench runtime use docker`, `plasbench runtime check`, `plasbench runtime pull` | `runtime`, `runtime/health`, `runtime/pull`, `runtime/ready`, `runtime/test`, `runtime/use` |
| Set up | Install or start Docker | `plasbench install-tools docker --dry-run`, `plasbench install-tools docker --start` | `docker/offer`, `docker/plan`, `docker/setup` |
| Set up | Updates | `plasbench upgrade --check-only`, `plasbench upgrade`, `plasbench ui-state` | `update-check`, `updates`, `updates/archive`, `updates/check`, `updates/install` |
| Set up | This computer card | `plasbench computer [--json]` | `computer` |
| Set up | Network checks | `plasbench net`, `plasbench net-bench` | `net/status` |
| Workspace & studies | Show, check, choose the workspace | `plasbench workspace show`, `plasbench workspace check PATH`, `plasbench workspace set PATH --create` | `workspace`, `workspace/check`, `workspace/set` |
| Workspace & studies | List, show, folder | `plasbench study list --archived`, `plasbench study show NAME`, `plasbench study path NAME` | `studies/`, `studies/facts`, `studies/archived` |
| Workspace & studies | New, add existing, remove from list | `plasbench study create NAME`, `plasbench study add FOLDER`, `plasbench study forget NAME` | `studies/create`, `studies/add_existing`, `studies/unregister` |
| Workspace & studies | Rename, copy, archive, restore | `plasbench study rename NAME NEW`, `plasbench study clone NAME NEW`, `plasbench study archive NAME`, `plasbench study restore NAME` | `studies/rename`, `studies/clone`, `studies/archive`, `studies/restore` |
| Workspace & studies | Delete, delete downloaded data | `plasbench study delete NAME --yes --keep-data`, `plasbench study delete-data NAME --yes` | `studies/delete`, `studies/delete_data` |
| Workspace & studies | Note and tags | `plasbench study meta NAME --note TEXT --tags a,b` | `studies/meta` |
| Workspace & studies | Export and import a bundle | `plasbench study export NAME OUT.zip --with-results`, `plasbench study import BUNDLE.zip --name NEW` | `studies/export`, `studies/import` |
| Workspace & studies | Resume | `plasbench study resume NAME --dry-run`, `plasbench study resume NAME` | |
| Storage | What takes the space | `plasbench disk-usage --study NAME` | `storage/usage` |
| Storage | Clean | `plasbench clean --study NAME --policy reads` (add `--apply --yes`) | `storage/clean` |
| Cohorts | List and details | `plasbench cohorts list`, `plasbench cohorts info NAME` (the About card: origin, why and how selected, independence, limits; `--json` for data), `plasbench cohort-summary --cohort NAME`, `plasbench validate-cohort --samples FILE` | `cohorts`, `cohorts/info`, `cohorts/about`, `validate` |
| New benchmark | The About card under the cohort picker | `plasbench cohorts info NAME` | `cohorts/about` |
| Cohorts, New benchmark | Filters and preview of the selection | `plasbench cohort-summary --cohort NAME`, then `plasbench run --cohort NAME --organism NAME --date-from 2023 --write-script run.sh` ([FILTERS.md](FILTERS.md)) | `sheet/preview` |
| Cohorts | Add metadata to a sheet | `plasbench enrich-sheet --samples FILE` | |
| Batches | Plan, run, status, merge | `plasbench batches plan --cohort NAME --batch-size 1000 --study S`, `plasbench run --cohort NAME --batch-size 1000 --study S`, `plasbench batches status --study S`, `plasbench batches consolidate --study S` ([BATCHES.md](BATCHES.md)) | `batches` |
| Your own isolates | Scan, template, stage | `plasbench scan-isolates FOLDER`, `plasbench intake template`, `plasbench intake scan`, `plasbench intake stage`, `plasbench init-local` | `intake/`, `intake/defaults`, `intake/template`, `isolates/add`, `isolates/scan`, `isolates/scan/status`, `isolates/scan/cancel` |
| New benchmark | Guided run | `plasbench run --cohort NAME` with tool switches, `--set KEY=VALUE`, `--write-script FILE` | `schema`, `workflow` |
| Runs & reports | List, details, add, forget, delete | `plasbench runs list`, `plasbench runs show NAME`, `plasbench runs add PATH`, `plasbench runs forget PATH`, `plasbench runs delete PATH --yes` | `runs`, `runs/add`, `runs/forget`, `runs/delete`, `runs/facts` |
| Runs & reports | Status panel, time spent | `plasbench status`, `plasbench diagnose`, `plasbench profile-run` | `runs/status`, `run-sessions` |
| Runs & reports | Open report, PDF, rebuild, read a file | `plasbench open-report`, `plasbench report-pdf`, `plasbench report`, `plasbench regenerate-visuals DIR`, `plasbench check-results DIR` | `files/read` |
| Runs & reports | A run failed | `plasbench explain --last`, `plasbench troubleshoot TEXT`, `plasbench issue-report` ([TROUBLESHOOTING.md](TROUBLESHOOTING.md)) | `issue-report` |
| Submit results | Panels, bundle, check, zip, publish | `plasbench panels list`, `plasbench submission create`, `plasbench submission validate`, `plasbench submission package`, `plasbench submission submit`, `plasbench submission ingest`, `plasbench submission score`, `plasbench submission list` ([BENCHMARK_PANELS_AND_SUBMISSIONS.md](BENCHMARK_PANELS_AND_SUBMISSIONS.md)) | `submission/`, `submission/options` |
| Jobs | Start, tail, cancel | N/A: the command runs in your terminal or scheduler; `plasbench status`, `plasbench stop` | `jobs`, `jobs/` |
| Jobs | Stop all | `plasbench stop`, `plasbench stop --runs` | `stop/plan`, `stop/run`, `shutdown`, `windows` |
| Jobs | Session history and replay script | `plasbench run --write-script FILE`, `plasbench study show NAME` (each run's command is in `study.json`) | `sessions`, `sessions/script` |
| Tools | Installed versions and updates | `plasbench update-tools`, `plasbench update-tools PROFILE --yes` (`--latest` for newer upstream versions) | |
| Tools | Catalogue and installs | `plasbench tools list`, `plasbench install-tools list`, `plasbench install-tools NAME --yes` | `tools` |
| Add your own tool | Create, check, add, remove | `plasbench tools new NAME`, `plasbench tools validate`, `plasbench tools add PATH`, `plasbench tools install NAME`, `plasbench tools remove NAME`, `plasbench tools show NAME` | `usertools`, `usertools/get`, `usertools/remove`, `usertools/save`, `usertools/upload`, `usertools/validate` |
| Scoring decisions | List, confirm, change, lock | `plasbench analysis prereg --help`, `plasbench analysis freeze-prereg --help` | `prereg`, `prereg/set`, `prereg/lock` |
| Version control | Git for your work | `git` in the workspace (`plasbench workspace show` prints it) | `git`, `git/` |
| Version control | GitHub sign-in and operations | `gh auth login`, then `gh` | `github/account`, `github/op`, `github/signin/start`, `github/signin/status`, `github/signin/cancel`, `github/signin/token`, `github/signout` |
| All commands | Every command as a form | `plasbench --help`, `plasbench run --help` | `schema` |
| Settings | List, read, change, reset | `plasbench settings list --all`, `plasbench settings describe KEY`, `plasbench settings get KEY`, `plasbench settings set KEY=VALUE`, `plasbench settings unset KEY` | `settings` |
| Guides | Read the documentation | `plasbench docs`, `plasbench concept-note` | `docs`, `doc` |
| AI help | Ask, diagnose, set up | `plasbench ask TEXT`, `plasbench ai`; offline: `plasbench explain`, `plasbench troubleshoot` | `ai/` |
| Window only | Folder and file pickers, file browser | N/A GUI only (use your shell) | `browse`, `fs/list`, `fs/mkdir`, `fs/properties`, `native-picker/capabilities`, `native-picker/status`, `native-picker/open`, `native-picker/cancel`, `native-picker/front`, `native-picker/selftest` |
| Window only | Terminal pane | N/A GUI only (you are in a terminal) | `terminal`, `terminal/run`, `terminal/shell` |
| Window only | Reveal in file manager, open a link | N/A GUI only | `reveal`, `open-link` |
| Window only | Window and server lifecycle | N/A GUI only (`plasbench ui`, `plasbench ui-state`, `plasbench stop`) | `server-state`, `server/restart`, `window-ping` |

## Metagenomic track

| In the window | On the command line |
|---|---|
| New benchmark → Metagenomics track → Communities | `plasbench run --mode meta --samples SHEET` or `--cohort NAME` |
| Check sheet; Cohorts → Validate (community sheets) | `plasbench metagenomics validate -s SHEET` |
| Make the sheet | `plasbench metagenomics init-sheet --reads-dir DIR --out SHEET` |
| Predictions folder | `-p DIR` |
| Tools to run, assembler, stages | `--meta-tools`, `--meta-assembler`, stage numbers |
| Runs & reports → Open report, Rebuild, Export PDF | `plasbench open-report --results-dir DIR`, `plasbench report --results-dir DIR`, `plasbench report-pdf --results-dir DIR` |
| All commands → Metagenomics track | `plasbench metagenomics score` and the other actions (simulate, build-truth, compare, normalize-plasmids, bin-classifier, import-bioboxes, export-bioboxes) |

Also under All commands: `meta tools`, `meta hpc-script`, `meta fetch-references`, `meta camisim-truth`, `meta replicons-from-genomes`,
`meta coverage`, `meta import-host-evidence`.

Command line only: `plasbench status` and `plasbench diagnose` detail for metagenomic stages (the window shows the job log).
