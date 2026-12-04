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
