#!/usr/bin/env python3
"""
verify_platforms.py -- did every publishing platform receive a release?

Reads each platform's own public listing (never a workflow status: a job without its secret passes and sends nothing).

  python3 python/verify_platforms.py --version 0.6.2 [--summary FILE] [--issue-body FILE]

States: ok; waiting (cannot be done yet because Bioconda has not published); missing (should be there and is not, or could not be read).
Exit 0 all ok; 3 only waiting; 1 something is missing. Sends no data; standard library only.
"""
import argparse
import json
import sys
import urllib.parse
import urllib.request

REPO = "ubeffiong/plasbench"
DATA_RECORD = "24206633"          # Zenodo concept record of the cohort data (.github/workflows/zenodo-upload.yml)
WORKFLOWHUB_ID = "2418"
GALAXY = ("plasbench_aggregate", "plasbench_align", "plasbench_score")
ACCEPT = "application/vnd.oci.image.index.v1+json,application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json"


def fetch(url, headers=None):
    """(body text, response headers)."""
    request = urllib.request.Request(url, headers=dict({"User-Agent": "plasbench-release-check"}, **(headers or {})))
    with urllib.request.urlopen(request, timeout=60) as reply:
        return reply.read().decode("utf-8"), {k.lower(): v for k, v in reply.headers.items()}


def _json(get, url, headers=None):
    return json.loads(get(url, headers)[0])


def github_release(v, get):
    names = {a["name"] for a in _json(get, f"https://api.github.com/repos/{REPO}/releases/tags/v{v}")["assets"]}
    wanted = {f"plasbench-{v}.tar.gz", f"plasbench-{v}.tar.gz.sha256", f"plasbench-{v}.sbom.cdx.json"}
    return wanted <= names, "assets: " + ", ".join(sorted(names))


def container(v, get):
    token = _json(get, f"https://ghcr.io/token?scope=repository:{REPO}:pull")["token"]
    digest = lambda tag: get(f"https://ghcr.io/v2/{REPO}/manifests/{tag}", {"Authorization": "Bearer " + token, "Accept": ACCEPT})[1].get("docker-content-digest")
    tagged = digest(f"v{v}")
    return bool(tagged) and tagged == digest("latest"), f"v{v} {str(tagged)[:19]}; `latest` must be the same image"


def zenodo_software(v, get):
    query = urllib.parse.urlencode({"q": "title:PlasBench", "all_versions": "true", "size": 25, "sort": "mostrecent"})
    hits = _json(get, "https://zenodo.org/api/records?" + query)["hits"]["hits"]
    found = [h["doi"] for h in hits if h["metadata"].get("version") == f"v{v}" and h["metadata"]["title"] == "PlasBench"]
    return bool(found), found[0] if found else "no record for this version"


def zenodo_data(v, get):
    latest = _json(get, f"https://zenodo.org/api/records/{DATA_RECORD}")
    return latest["metadata"]["title"].endswith(f": v{v}"), f"latest: {latest['metadata']['title']} ({latest['doi']})"


def biotools(v, get):
    listed = _json(get, "https://bio.tools/api/tool/plasbench?format=json").get("version") or []
    return v in listed, "lists " + ", ".join(listed)


def bioconda(v, get):
    listed = _json(get, "https://api.anaconda.org/package/bioconda/plasbench")["versions"]
    return v in listed, "lists " + ", ".join(listed[-3:])


def biocontainers(v, get):
    token = _json(get, "https://quay.io/v2/auth?service=quay.io&scope=repository:biocontainers/plasbench:pull")["token"]
    tags = _json(get, "https://quay.io/v2/biocontainers/plasbench/tags/list", {"Authorization": "Bearer " + token}).get("tags") or []
    return any(t.startswith(f"{v}--") for t in tags), f"{len(tags)} tag(s)"


def galaxy(v, get):
    base = "https://toolshed.g2.bx.psu.edu/api/repositories"
    have = {}
    for repo in _json(get, base + "?owner=ubeffiong"):
        meta = _json(get, f"{base}/{repo['id']}/metadata")
        have[repo["name"]] = sorted({t.get("version", "") for rev in meta.values() for t in rev.get("tools", [])})
    ok = all(any(x.startswith(f"{v}+") for x in have.get(name, [])) for name in GALAXY)
    return ok, "; ".join(f"{n} {', '.join(have.get(n, [])) or 'absent'}" for n in GALAXY)


def workflowhub(v, get):
    base = f"https://workflowhub.eu/workflows/{WORKFLOWHUB_ID}"
    number = _json(get, base, {"Accept": "application/json"})["data"]["attributes"]["latest_version"]
    # WorkflowHub refuses its raw files (403) unless JSON is asked for.
    graph = _json(get, f"{base}/git/{number}/raw/ro-crate-metadata.json", {"Accept": "application/json"})["@graph"]
    listed = next((e.get("version") for e in graph if e.get("@id") == "./"), None)
    return listed == v, f"entry version {number} holds {listed}"


# name, check, True when it can only follow Bioconda
PLATFORMS = (("GitHub Release", github_release, False), ("Container image (GHCR)", container, False), ("Zenodo software", zenodo_software, False),
             ("Zenodo cohort data", zenodo_data, False), ("bio.tools", biotools, False), ("WorkflowHub", workflowhub, False),
             ("Bioconda", bioconda, True), ("BioContainers", biocontainers, True), ("Galaxy Tool Shed", galaxy, True))


def check(version, get=fetch, platforms=PLATFORMS):
    rows = []
    for name, probe, follows_bioconda in platforms:
        try:
            ok, detail = probe(version, get)
        except Exception as error:  # an unreadable listing is never counted as published
            ok, detail = False, f"could not be read: {str(error)[:120]}"
        bioconda_out = any(r[0] == "Bioconda" and r[1] != "ok" for r in rows) or name == "Bioconda"
        rows.append((name, "ok" if ok else "waiting" if follows_bioconda and bioconda_out else "missing", detail))
    return rows


def table(version, rows):
    lines = [f"Publishing platforms for {version}", "", "| Platform | State | What it shows |", "|---|---|---|"]
    lines += [f"| {n} | {s} | {d.replace('|', '/')} |" for n, s, d in rows]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", required=True)
    parser.add_argument("--summary", help="append the table to this file")
    parser.add_argument("--issue-body", help="write the table to this file")
    args = parser.parse_args(argv)
    rows = check(args.version.lstrip("v"))
    text = table(args.version.lstrip("v"), rows)
    print(text)
    for path, mode in ((args.summary, "a"), (args.issue_body, "w")):
        if path:
            with open(path, mode, encoding="utf-8") as handle:
                handle.write(text)
    states = {s for _, s, _ in rows}
    return 1 if "missing" in states else 3 if "waiting" in states else 0


if __name__ == "__main__":
    sys.exit(main())
