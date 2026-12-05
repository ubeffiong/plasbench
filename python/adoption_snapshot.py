#!/usr/bin/env python3
"""Save today's public usage figures of PlasBench to a folder: release downloads, stars, forks, repository traffic, Zenodo and citation counts.

GitHub keeps traffic for 14 days only, so the figures are lost unless saved. Run weekly (.github/workflows/adoption-snapshot.yml) into a PRIVATE
repository. A figure that could not be read is left empty with the reason, never written as 0. They show reach, not quality, and clones are not users.
Sends no data of any run.
"""
import argparse
import datetime
import json
import os
import subprocess
import urllib.request

REPO = "ubeffiong/plasbench"
DOI = "10.5281/zenodo.22549345"
COLUMNS = ("date", "stars", "forks", "release_downloads", "views_14d", "view_uniques_14d", "clones_14d", "clone_uniques_14d",
           "zenodo_views", "zenodo_downloads", "citations")


def github(path):
    done = subprocess.run(["gh", "api", path], capture_output=True, text=True, timeout=120)
    if done.returncode:
        raise RuntimeError((done.stderr or "gh api failed").strip().splitlines()[-1])
    return json.loads(done.stdout)


def web(url):
    request = urllib.request.Request(url, headers={"User-Agent": "adoption-snapshot", "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as answer:
        return json.load(answer)


def collect(repo=REPO, doi=DOI, gh=github, get=web):
    values, raw, errors = {}, {}, {}

    def read(name, source, pick):
        try:
            raw[name] = source()
            values.update(pick(raw[name]))
        except Exception as error:          # one unreadable source must not lose the others
            errors[name] = str(error)

    read("repository", lambda: gh(f"repos/{repo}"), lambda r: {"stars": r["stargazers_count"], "forks": r["forks_count"]})
    read("releases", lambda: gh(f"repos/{repo}/releases?per_page=100"),
         lambda r: {"release_downloads": sum(a["download_count"] for release in r for a in release["assets"])})
    read("views", lambda: gh(f"repos/{repo}/traffic/views"), lambda r: {"views_14d": r["count"], "view_uniques_14d": r["uniques"]})
    read("clones", lambda: gh(f"repos/{repo}/traffic/clones"), lambda r: {"clones_14d": r["count"], "clone_uniques_14d": r["uniques"]})
    read("referrers", lambda: gh(f"repos/{repo}/traffic/popular/referrers"), lambda r: {})
    read("zenodo", lambda: get(f"https://zenodo.org/api/records/{doi.rsplit('.', 1)[1]}"),
         lambda r: {"zenodo_views": r["stats"]["views"], "zenodo_downloads": r["stats"]["downloads"]})
    read("datacite", lambda: get(f"https://api.datacite.org/dois/{doi}"), lambda r: {"citations": r["data"]["attributes"]["citationCount"]})
    return values, raw, errors


def save(folder, date, values, raw, errors):
    os.makedirs(os.path.join(folder, "snapshots"), exist_ok=True)
    with open(os.path.join(folder, "snapshots", f"{date}.json"), "w", encoding="utf-8") as handle:
        json.dump({"date": date, "values": values, "errors": errors, "raw": raw}, handle, indent=1, sort_keys=True)
    summary = os.path.join(folder, "summary.tsv")
    rows = {}
    if os.path.exists(summary):
        with open(summary, encoding="utf-8") as handle:
            rows = {line.split("\t")[0]: line.rstrip("\n") for line in handle.read().splitlines()[1:]}
    rows[date] = "\t".join([date] + [str(values.get(column, "")) for column in COLUMNS[1:]])
    with open(summary, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(["\t".join(COLUMNS)] + [rows[key] for key in sorted(rows)]) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, help="Folder of the private record.")
    args = parser.parse_args(argv)
    values, raw, errors = collect()
    save(args.out, datetime.date.today().isoformat(), values, raw, errors)
    for name, reason in errors.items():
        print(f"not read: {name}: {reason}")
    print(f"saved {len(values)} figures to {args.out}")
    return 0 if values else 1


if __name__ == "__main__":
    raise SystemExit(main())
