# Rebuilding an archived run from outside the project

**For someone who is not part of PlasBench.** This is condition 6 of [FEATURE_FREEZE.md](FEATURE_FREEZE.md).

**Status: prepared, not done.** No archive of the registered comparison exists yet, so there is nothing to rebuild.

## What is asked

Download the archive, rebuild its scores on your own computer, and send back the report. No bioinformatics tools, databases or reads are needed: only
Python 3.9 or later and PlasBench at the version named with the archive. A rebuild shows that the published scores follow from the archived predictions,
alignments and truth tables. It does **not** show that the reads regenerate those files, or that the truth is right.

## Who can do it

Anyone who did not build PlasBench, did not run the comparison, and has no stake in a compared tool. Say if you have any connection to the project, its
institution or a tool's authors: it does not always disqualify you, but it is recorded.

## Steps

You will receive: the archive (Zenodo DOI), the **manifest digest** (sent separately, not inside the archive), and the commit.

```bash
git clone https://github.com/ubeffiong/plasbench.git && cd plasbench
git checkout <commit given with the archive>
# download the archive from its DOI and unpack it to ./run-archive
bash docs/registration/outside_rebuild.sh run-archive <manifest digest>
```

The script prints the result and writes `rebuild_report.tsv` and `rebuild_report.txt`.

## What to send back

The two report files, and:

| | |
|---|---|
| Your name and affiliation | |
| Connection to PlasBench, its institution or a compared tool | none, or describe it |
| Date and computer (operating system, Python version) | in `rebuild_report.txt` |
| Anything that failed or surprised you | |
| May your name be published with the result? | yes / no |

Send it by opening an [issue](https://github.com/ubeffiong/plasbench/issues/new/choose), or to the project owner directly if you prefer not to post
publicly. Your name appears only if you agree. A rebuild that does **not** reproduce is a result too, and is recorded.

## For the project owner

1. Make the archive and keep its digest outside it ([COHORT_RUN.md](COHORT_RUN.md), step 6); deposit it on Zenodo.
2. Invite someone who meets "Who can do it", with the DOI, digest and commit.
3. Record their report in [EXTERNAL_REVIEW_LOG.md](EXTERNAL_REVIEW_LOG.md), with their consent.
4. Tick condition 6 only when an outside report shows every row reproduced.
