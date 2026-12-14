# Independent review of the PlasBench scoring methods

This pack holds the request to send to a reviewer and the brief to send once they accept.

## 1. Request

**Subject:** Would you review the scoring methods of a plasmid benchmark?

Dear [name],

I develop PlasBench, open-source software that compares plasmid-reconstruction tools against complete bacterial reference genomes. Nobody independent of the project has
reviewed its scoring rules, and I would be grateful for your assessment before I rely on them in published work.

The task is to read a short brief and the relevant code, and to answer eight questions about how predictions are scored. I estimate three to six hours. It is unpaid. You
would receive the written outcome, and your name would be published only if you agree. Disagreement is welcome: findings are recorded whether or not they favour the current
design, together with what I did about them.

If you can help, I would ask you to say first whether you have written, funded or collaborated on any of the compared tools, and whether you have worked with me before. If
you cannot, a suggestion of someone else would be very welcome.

With thanks,
Ubokobong Effiong
ORCID: https://orcid.org/0009-0004-2463-2501
ueffiong@ihvnigeria.org

## 2. Who can review

* Has published or built work on plasmid reconstruction, genome assembly or benchmarking of bioinformatics methods.
* Is **not** an author of a compared tool, a PEAP pilot participant, a contributor to PlasBench or a member of the developer's team.
* Declares any interest before starting. An author of a tool can still comment on that tool's configuration, but that is recorded as tool-author review, not independent review.

## 3. Review brief

**What to read**

* [Methods: the scoring model](https://github.com/ubeffiong/plasbench/blob/main/docs/METHODS.md)
* [Binning metric review brief](https://github.com/ubeffiong/plasbench/blob/main/docs/METRIC_REVIEW_BRIEF.md): the metrics awaiting review and what already tests them
* [Decision on repeats and filtered sequence](https://github.com/ubeffiong/plasbench/blob/main/docs/decisions/2026-12-04-repeat-scoring.md)
* Code: `python/score_plasmids.py`, `python/score_bins.py`, `python/matching.py`, `python/resampling.py`

**Questions**

1. **Truth.** Is labelling reference sequences from the NCBI sequence report, and accepting only long-read or hybrid assemblies, adequate? What would you also require?
2. **Unmapped and filtered sequence.** It counts neither for nor against a tool in the headline score. Can this reward a tool it should not?
3. **Redundant coverage.** It is reported but not penalised. Is that right for all three tasks?
4. **Repeats.** The headline score is unchanged by repeats shared between chromosome and plasmid, and a leader must also lead under repeat-resolved strict scoring. Is this enough?
5. **Plasmid recovery.** A plasmid counts as recovered at 90% coverage. Is the threshold defensible, and what should be shown beside it?
6. **Binning metrics.** For each metric in the metric review brief: is its weighting, treatment of chromosomal and unassigned contigs and behaviour on empty cases correct?
7. **Isolates without plasmids.** Are false-positive calls on them reported fairly?
8. **Statistics.** Are resampling isolates for intervals, the paired test between tools and the minimum numbers of independent clusters appropriate?

**Please return**, for each question: your verdict (acceptable, acceptable with changes, or not acceptable), the reason, and the change you would make. An example input that
breaks a rule is the most useful thing you can send.

**What happens next.** Each point is entered in the [external review log](https://github.com/ubeffiong/plasbench/blob/main/docs/EXTERNAL_REVIEW_LOG.md) with the response. A
metric moves from `review_pending` only under the [metric audit rules](https://github.com/ubeffiong/plasbench/blob/main/docs/METRIC_AUDIT.md). This review is not journal peer
review and does not imply endorsement.
