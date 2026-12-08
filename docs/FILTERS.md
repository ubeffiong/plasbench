# Choosing isolates by metadata: dates, organism, place, source

A cohort such as `public-v4` has 7,227 isolates. You rarely want all of them: you want the *Klebsiella pneumoniae* from the last three years, or the
Swiss isolates, or only clinical ones. The filter options of `plasbench run` and `plasbench report` choose those isolates before anything is
downloaded. They are the same options in the window (**New benchmark**, step *Isolates*, card *Filter isolates*), where a live line says
"N of M isolates match".

Everything here works offline, on the cohort files that ship with PlasBench. Only `plasbench enrich-sheet` (last section) goes online.

## 1. Look before you filter: `plasbench cohort-summary`

```bash
plasbench cohort-summary --cohort public-v4          # a shipped cohort
plasbench cohort-summary --samples my_isolates.tsv   # a sheet of your own
plasbench cohort-summary --cohort public-v4 --json   # for a script
```

For every date-like column (any column whose name contains `date` or `year`) it prints the **oldest and latest** value and how many rows have none.
For public-v4:

```
truth_release_date     oldest 2013-11-25  latest 2026-10-21   dated 7227, missing 0
first_read_year        oldest 2012  latest 2026   dated 7227, missing 0
collection_date        oldest 1884  latest 2026   dated 6015, missing 1212   [cohort lock]
```

and the top organisms, regions, countries, source categories, studies, technologies, each with counts. `cohort-summary` only describes the sheet; it takes no filters. The filters in section 2 belong to `plasbench run`, `plasbench hpc script` (after the `--`) and `plasbench report`. To leave out some values, use `--where` with `not in`, for example `--where "region not in Unknown geography, Unassigned geography"`; the run prints how many isolates each filter removed. The note `[cohort lock]` means the sheet itself has
no such column and the value comes from the cohort's lock (see section 6).

## 2. The options

Filters are ANDed. Repeating one option (`--organism A --organism B`) means A **or** B inside that option. They are applied to the sheet first;
`--independent-truth-only` and `--max-isolates` then work on what is left.

| Option | Keeps isolates ... |
|---|---|
| `--organism NAME` | of this organism: a species (`"Escherichia coli"`), a genus (`Klebsiella`), an abbreviation (`"E. coli"`) or a prefix with `*` (`"Kleb*"`). Case-insensitive; `_` and spacing are ignored. A strain suffix is fine: `"Escherichia coli"` also keeps `Escherichia coli O157:H7`. |
| `--date-from D`, `--date-to D` | dated on or after / on or before `D` (see section 3). |
| `--date-field COLUMN` | tells the two options above which column to read. Default: the first of `collection_date`, `truth_release_date`, `first_read_year`, `release_date` that dates at least half the rows; the run prints which one it used. |
| `--region TEXT` | whose `region` (or `africa_subregion`) contains this whole word or phrase, e.g. `"Western Europe"`, `Africa`. |
| `--country TEXT` | from this country. Read from the sheet's `country` column, else from the part of `geo_loc_name` before the colon (public-v4 gets it from its lock). |
| `--source-category TEXT` | of this isolation-source category: `"Human clinical"`, `Environmental`, `Food`, `Animal`. `Unclassified` selects exactly the unclassified ones. |
| `--source-study TEXT` | whose `source_study` or BioProject contains the text. |
| `--technology TEXT` | whose reference was made with this technology: `hybrid`, `long_read`, or a word of the sequencing platform. |
| `--where "COLUMN OP VALUE"` | any column. Operators: `=` `!=` `>=` `<=` `>` `<` `~` (contains) `!~` `in` `not in`. Repeat to AND several. |
| `--include-missing` | keeps isolates whose value is missing in a filtered field (section 4). |

`--where` compares numbers as numbers (`read_depth_x >= 50` does not think `9.5` is bigger than `45`), date columns as dates, everything else as
case-insensitive text. `in` takes a comma list: `--where "organism in Escherichia coli, Klebsiella pneumoniae"`. Quote the whole condition. The column
name is case-insensitive; a misspelling is answered with the closest column names.

`COLUMN = missing` selects the isolates that have *no* value (`--where "host = missing"`); `COLUMN != missing` keeps those that have one. These two forms are
not affected by `--include-missing`.

## 3. How dates are read

A date may be partial, and a partial date means *the whole of that period*.

| In the sheet | Read as |
|---|---|
| `2019` | 1 Jan to 31 Dec 2019 |
| `2019-05` | 1 to 31 May 2019 |
| `2019-05-17`, `2019/05/17`, `17-May-2019`, `May 2019` | that day / that month |
| `2022-10-24T13:30:11Z` | 24 Oct 2022 |
| `2019-06-01/2019-08-31`, `2005/2009` (NCBI ranges) | from the start of the first to the end of the last |
| `missing`, `not collected`, `not applicable`, `not provided`, `NA`, `n/a`, `restricted access`, `missing: lab stock`, an empty cell | **no date** (section 4) |
| `2019-02-30`, `sometime` | unreadable: counted as missing, and reported separately |

`--date-from` and `--date-to` take the same forms: `--date-from 2019` is 1 January 2019, `--date-to 2019` is 31 December 2019, `--date-to 2019-05` is 31 May 2019.

An isolate matches when its date **overlaps** the window you ask for. An isolate recorded only as `2019` could be from June, so `--date-from 2019-06` keeps it;
`--date-from 2020` does not. A range such as `2005/2009` matches any window that touches 2005-2009. If you need "certainly inside", filter on a finer
column or add `--where "collection_date >= 2019-06"` (which also uses overlap) and check the counts with `cohort-summary`.

In `--where`, `>` means *after the whole of* the value (`collection_date > 2019` is 2020 onward) and `>=`, `<`, `<=` follow the same rule.

## 4. Missing values

The default is the cautious one: **an isolate whose value is missing in a filtered field is dropped**, because you asked for "2022 or later" and PlasBench
cannot tell. Nothing is dropped silently: every filter prints how many it removed because they did not match and how many because the value was missing
(and how many of those were unreadable). `--include-missing` flips the policy for the whole command and keeps them.

In public-v4, `--date-from 2024` keeps 413 isolates by collection date; `--date-from 2024 --include-missing` keeps 1,625, because 1,212 isolates have no
collection date at NCBI.

If a filter leaves **zero** isolates the command stops before creating a run and explains: for each filter, how many isolates match it alone and how
many have no usable value, plus what to try. An empty run is never started.

## 5. What is written

`plasbench run` never changes the cohort file (its lock still matches). It writes, next to the run's results:

- `<name>.filtered.tsv`: the chosen isolates. Each kept line is copied **exactly** as it is in the cohort, under `#` comment lines that record the filters, the counts
  and the SHA-256 of the source sheet. The run is pointed at this copy.
- `sheet_filter.json`: the same record for machines (filters, per-filter counts, date field used, hashes).

The same sheet and the same filters give the same bytes. With `--max-isolates` the balanced N is taken from the filtered sheet
(`<name>.filtered.balanced_40.tsv`).

## 6. public-v4 and the cohort lock

public-v4's sheet has no collection date, country, host or isolation-source column: they live in `cohorts/public-v4.lock.json`, the NCBI evidence that pins
the cohort. The filter engine reads the lock beside the sheet, matches it by `sample_id`, and offers those four fields (plus `geo_loc_name`) as if they were
columns of the sheet. A column the sheet has itself always wins. `cohort-summary` marks them `[cohort lock]`. Any other sheet that has a
`<name>.lock.json` beside it is treated the same way.

## 7. Recipes (public-v4)

Run a balanced 40 of the most recent *Klebsiella pneumoniae* (100 match `--date-from 2023`):

```bash
plasbench run --cohort public-v4 --organism "Klebsiella pneumoniae" --date-from 2023 --max-isolates 40
```

*E. coli* from Africa (63 isolates; `E. coli` is understood):

```bash
plasbench run --cohort public-v4 --organism "E. coli" --region Africa
```

Isolates collected in Switzerland in 2022 or 2023 (97):

```bash
plasbench run --cohort public-v4 --country Switzerland --date-from 2022 --date-to 2023
```

Clinical isolates whose reads became public in 2024 or later (416), by the year of the first reads rather than the collection date:

```bash
plasbench run --cohort public-v4 --source-category "Human clinical" --date-field first_read_year --date-from 2024
```

Deep-sequenced *Staphylococcus* (272 with at least 100x):

```bash
plasbench run --cohort public-v4 --organism Staphylococcus --where "read_depth_x >= 100"
```

Isolates whose collection date is unknown, to see what you are leaving out:

```bash
plasbench run --cohort public-v4 --where "collection_date = missing" --max-isolates 20
```

Only the long-read-only references of *Klebsiella* (197 with `--technology long_read`), then the part whose truth is independent of the benchmark's reads:

```bash
plasbench run --cohort public-v4 --organism Klebsiella --technology long_read --independent-truth-only
```

Count first, run later: `plasbench run ... --write-script go.sh` writes the filtered copy and the script without starting anything, and the window's
*Filter isolates* card shows the same count while you type.

`plasbench report` takes the same options, so a report can be rebuilt for a filtered part of a larger study.

### More examples (evaluation-study-v1, 2,000 isolates)

The counts below were checked by running the filters over `cohorts/evaluation-study-v1.tsv`. On a cluster, put the filters after the `--` of
`plasbench hpc script`; they reach `plasbench run` unchanged:

```bash
plasbench hpc script --scheduler slurm --cohort evaluation-study-v1 -- --region Africa --technology illumina
```

| What you want | Filter | Keeps |
|---|---|---|
| Leave out unknown places (`not in`, comma list) | `--where "region not in Unknown geography, Unassigned geography"` | 1,602 |
| Leave out one value (`!=`) | `--where "region != Unknown geography"` | 1,614 |
| Only one region | `--region Africa` | 96 |
| Several organisms (repeating the option means OR) | `--organism "Escherichia coli" --organism "Klebsiella pneumoniae"` | 628 |
| A number (`>=`) | `--where "assembly_plasmid_count >= 2"` | 1,270 |
| Text contains (`~`) / does not contain (`!~`) | `--where "plasmid_names ~ IncF"` / `--where "plasmid_names !~ IncF"` | 7 / 1,928 |
| By platform | `--technology illumina` | 1,747 |
| By source | `--source-category "Human clinical"` | 349 |
| Dates, naming the column | `--date-field first_read_year --date-from 2025 --date-to 2026` | 1,710 |
| Same, without naming it | `--date-from 2025 --date-to 2026` | 1,662 (reads `truth_release_date`, the first usable date column) |

Keep these in mind:

- Without `--date-field` the run reads the first date column that covers at least half the rows, and prints which one. For this sheet that is
  `truth_release_date`, so the same years give a different count from `first_read_year`. Name the column when it matters.
- Filters are ANDed: `--region Africa --technology illumina` keeps isolates that satisfy both.
- Isolates with no value in a filtered column are dropped unless you add `--include-missing`; the run prints how many each filter removed.
- `cohort-summary` takes no filters. Use it to see the values first, then filter with `plasbench run`, `plasbench hpc script ... --` or `plasbench report`.
- `--independent-truth-only` is applied after the filters and before `--max-isolates`.

## 8. Your own sheet: `plasbench enrich-sheet`

A sheet made by `plasbench intake` or `init-local` has accessions and no dates or places, so there is nothing to filter on. `enrich-sheet` asks NCBI
for them and writes a **new** sheet (the input is never modified, and `--out` equal to the input is refused):

```bash
plasbench enrich-sheet --samples my_isolates.tsv                   # writes my_isolates.enriched.tsv
plasbench enrich-sheet --samples my_isolates.tsv --out dated.tsv --cache ~/.cache/plasbench-enrich
plasbench cohort-summary --samples my_isolates.enriched.tsv        # now there are dates to see
plasbench run --samples my_isolates.enriched.tsv --local-inputs --date-from 2021 --country Kenya
```

It needs an `assembly_accession`, `sra_run` or `biosample` column. For each isolate it looks up the assembly release date (`release_date`), the BioSample's
`collection_date`, `geo_loc_name` (plus `country`, the part before the colon), `host` and `isolation_source`, and the SRA run's first-public date
(`sra_first_public`); `biosample` is filled when missing; `isolation_source_category` is a **keyword guess** (Human clinical, Environmental, Food, Animal,
else Unclassified) that you should spot-check. Values already in your sheet are kept; only blanks are filled; your cells are copied exactly.

- **Resumable.** Every answer is kept in a cache folder (default `<out>.enrich_cache`, one small file per accession). Run the same command again and only what
  is missing is fetched.
- **Polite.** It goes through the shared NCBI client (`python/ncbi_client.py`): 3 requests per second (10 with `--api-key` or `NCBI_API_KEY`), retries with back-off,
  `Retry-After` honoured. Set `NCBI_EMAIL` so NCBI can contact you. Expect roughly 4 requests per isolate on the first run: about an hour for 1,000 isolates
  without an API key.
- **Offline-safe.** The command needs the NCBI E-utilities and is refused up front, with a plain message, when they are unreachable
  (`PLASBENCH_OFFLINE=1` also refuses it). If NCBI stops answering during a run, the rest is left blank after 5 failures in a row and the file is still written;
  run the command again to continue from the cache. An accession NCBI does not know leaves blanks and is listed in `<out>.enrich_report.json`.
- A BioSample's collection date is often partial or `missing`: those isolates are dropped by date filters unless you pass `--include-missing`. Check with `cohort-summary`.

## 9. In the window

**New benchmark**, step *Isolates*, card *Filter isolates* (shown for a cohort or a sheet): the date range with the cohort's oldest and latest, organism /
region / country / source lists with counts, a study box, free condition rows (`read_depth_x >= 50`), the missing-value switch, and a line "N of M isolates
match" with the per-filter counts and, when nothing matches, the explanation. The review step lists the filters, and the command shown is the exact
`plasbench run` command, with the flags above.

## 10. Limits

- Filters choose isolates from one sheet; they cannot add isolates.
- Organism matching is by name, not by taxonomy: `Shigella` does not match `Escherichia coli`, and a synonym is a different name.
- `E. coli` style abbreviations match any genus beginning with that letter whose species is `coli`; use the full name if two genera could collide.
- Free text columns (`isolation_source`, `host`) are as the submitter wrote them. `isolation_source_category` from `enrich-sheet` is a guess.
- A filter that depends on a lock-provided field needs the lock beside the sheet; a copy of a cohort made elsewhere without its lock has only the columns it has.
