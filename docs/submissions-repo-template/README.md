# PlasBench submissions

Results of plasmid tools on [PlasBench](https://github.com/ubeffiong/plasbench) benchmark panels, contributed as pull requests.
Read the [rules](RULES.md) first.

## Submit

From a finished PlasBench run that declared a panel:

```text
plasbench submission submit --panel cohorts/panels/<panel_id>/<release>/panel.json \
  --results-dir results --tool <tool> --tool-source release:<tag> --license CC-BY-4.0 \
  --contact "<public contact>" --repo CURATOR/REPOSITORY --dry-run
```

Read what it says would become public, then run it again without `--dry-run`. It needs git and the GitHub CLI signed in. The setup window's
**Submit results** page does the same.

## What happens next

1. The `validate` check reads your files with a fixed PlasBench version. It never runs them.
2. The curator reviews the pull request against the rules and merges or closes it.
3. A scheduled job in PlasBench re-validates every accepted folder and proposes an update of its public listing, `docs/EXTERNAL_SUBMISSIONS.md`.
   It appears in the next PlasBench release after a maintainer merges that update.

Accepted means complete and traceable. Nothing here is a ranking.

## For the curator

- Protect the default branch: require the `validate` check and your review. Add no repository secrets.
- Merge only pull requests confined to one new folder under `submissions/`.
- Withdraw by adding a row to `WITHDRAWN.tsv`.
- To move to a newer PlasBench, change the commit hash in `.github/workflows/validate.yml`.
