# Leaderboards

No board is published. The [OPBI page](https://ubeffiong.github.io/plasbench/) shows "coming later" until every gate is met.

1. **All conditions** in [FEATURE_FREEZE.md](../FEATURE_FREEZE.md) are ticked.
2. **Re-score** the accepted submissions, on a computer holding the panels' truth, and commit the result:

   ```bash
   python python/opbi_leaderboard.py --submissions <checkout of the submissions repository> --data-dir <data folder>
   ```

3. Every panel isolate is counted for every tool; what was not delivered is a failure, scored zero.
4. A leader is named only if the paired test separates it and it leads, and is separated, under strict scoring.
5. **Tell the developers** (they may reply or withdraw), wait 14 days, and have a reviewer with no stake add a row to [`signoffs.tsv`](signoffs.tsv) for
   that exact table. The website opens an issue asking for the review when a table waits for one.

Then the board appears by itself at the next site build. Editing a table by hand, or withdrawing a submission in it, hides it again.

## Tool pages

Every tool with an accepted submission has a page (`tools/<tool>.html` on the website): coverage isolate by isolate and by species, why isolates have no
result, run time, memory and output size where the submission carries them, and provenance. Accuracy views on those pages stay hidden until that panel's
board passes every gate. New bundles carry a small `run_metrics.tsv` per completed isolate (numbers only) so the pages have something to show.

A published board also shows a **matrix by species** (measures against species, one colour per tool) and, on tool pages, **plasmid maps**: each reference
plasmid as a circle with one ring per tool for the positions it recovered, taken from the alignment the scorer used. Both pass the same gates as the board.

## Consent comes first

Publishing a submission is not consent to chart, rank or write about it. The submitter agrees separately, **from their own GitHub account**, by opening an
[OPBI consent](https://github.com/ubeffiong/plasbench-submissions/issues/new?template=consent.yml) issue. It counts only when its author is the account
that opened the pull request which added the submission. The issue is the record; editing it changes the answer, closing it withdraws it, and the board
hides itself until recomputed. The curator cannot agree on their behalf: for them, [`consents.tsv`](consents.tsv) can only record a withdrawal. Only for a
submission the curator added for someone without GitHub (it has an `origins/` record) does that file give consent, with their permission linked.
`publication = yes` only means they may be contacted: authorship and wording are agreed then.

OPBI cannot stop others from reusing what a submitter has published under CC0 or CC BY; the notices say so before anyone submits.

## Plasmid explorer

A published panel has an explorer (`plasmids/<panel>.html`): by species (fully, partly or not recovered; recovery against length; every plasmid), then one
isolate, then one plasmid's circular map. Plasmids are never overlaid: they do not share coordinates.

## Who can see the drill-down pages

The tool pages and the plasmid explorer are **off**. This website is static GitHub Pages and cannot check who is visiting: a "sign in" button made of
browser code would not protect anything, because the pages and their data would still be downloadable by anyone. Restricting them to GitHub accounts needs a
host that signs visitors in before serving the files. Until that exists they are not built. Setting the repository variable `OPBI_DRILLDOWN` to `public`
publishes them for everyone.

## Reviewers

Only a person signed in to GitHub can write a review. The issue is the record: account, date and edit history. The account name is shown with the review.

