#!/usr/bin/env python3
"""Fills in links to the newest release files on the site's pages.

Usage: fill-downloads.py <site dir>
Replaces {{asset:owner/repo:ending}} in every .html file with the URL of the file in that repo's latest
release whose name has that ending, and {{version:owner/repo}} with its version. Fails if one is missing.
Set GITHUB_TOKEN to raise the API rate limit.
"""
import functools
import json
import os
import pathlib
import re
import sys
import urllib.request


@functools.lru_cache
def latest(repo):
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                 headers={"User-Agent": "poko-repo-builder"})
    if os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", f"Bearer {os.environ['GITHUB_TOKEN']}")
    with urllib.request.urlopen(req, timeout=60) as res:
        return json.load(res)


def asset(match):
    repo, ending = match.groups()
    for a in latest(repo)["assets"]:
        if a["name"].endswith(ending):
            return a["browser_download_url"]
    sys.exit(f"no file ending in {ending} in the latest release of {repo}")


for page in pathlib.Path(sys.argv[1]).rglob("*.html"):
    text = page.read_text(encoding="utf-8")
    new = re.sub(r"\{\{asset:([\w./-]+):([^}]+)\}\}", asset, text)
    new = re.sub(r"\{\{version:([\w./-]+)\}\}", lambda m: latest(m[1])["tag_name"].lstrip("v"), new)
    if new != text:
        page.write_text(new, encoding="utf-8", newline="\n")
