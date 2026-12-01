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

## Without a GitHub account

1. Make the bundle and package it (nothing is sent):

   ```text
   plasbench submission create --panel <panel.json> --results-dir results --tool <tool> --tool-source release:<tag> \
     --license CC-BY-4.0 --contact "<public contact>"
   plasbench submission package submissions/<bundle>/submission.json --panel <panel.json>
   ```

2. Deliver the zip one of two ways, with this statement: *"I may publish these files under the license stated in submission.json, they hold no personal
   or patient data, and I agree to them being published."*
   - **Zenodo:** upload the zip to a new record on zenodo.org with the same license, publish it, and send its DOI (the DOI of that version) to the curator.
   - **E-mail:** send the zip to the submissions address.

   Submissions address: **SUBMISSIONS_ADDRESS**

3. The curator checks it, and if accepted opens the pull request. Your name as you give it is public; your e-mail address is not added.

Anything published on Zenodo is public before the curator sees it, and is hard to remove.

## What happens next

1. The `validate` check reads your files with a fixed PlasBench version. It never runs them.
2. The curator reviews the pull request against the rules and merges or closes it.
3. A scheduled job in PlasBench re-validates every accepted folder and proposes an update of its public listing, `docs/EXTERNAL_SUBMISSIONS.md`.
   It appears in the next PlasBench release after a maintainer merges that update.

Accepted means complete and traceable. Nothing here is a ranking.

## For the curator

- Protect the default branch: require the `validate` check and your review. Add no repository secrets.
- Merge only pull requests confined to one new folder under `submissions/`.
- For a submission that did not arrive as a pull request, in your PlasBench folder, with a clean checkout of this repository:

  ```text
  plasbench submission add <zip or Zenodo DOI> --checkout <this repository> --submitter "<name>" --permission-confirmed --open-pr
  ```

  Keep the contributor's written permission. `--permission-confirmed` is your statement that you hold it.
- Withdraw by adding a row to `WITHDRAWN.tsv`.
- To move to a newer PlasBench, change the commit hash in `.github/workflows/validate.yml`.
