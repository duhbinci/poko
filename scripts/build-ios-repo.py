#!/usr/bin/env python3
"""Adds the jailbreak repo (Sileo, Zebra, Cydia, Installer) to the root of the site.

Usage: build-ios-repo.py <site dir> [--debs DIR]
For every app in altstore/apps.json, takes the *_iphoneos-*.deb files from its newest GitHub releases and
writes the flat APT repo these apps expect: Packages (plain, gz, bz2, xz), Release, CydiaIcon.png and debs/.
--debs uses local packages instead of downloading. Needs dpkg-scanpackages (dpkg-dev).
Set GITHUB_TOKEN to raise the API rate limit.
"""
import argparse
import bz2
import email.utils
import gzip
import hashlib
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEP = 5  # versions per app, so people can go back to an older one
ARCHS = "iphoneos-arm iphoneos-arm64 iphoneos-arm64e"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "poko-repo-builder"})
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=120) as res:
        return res.read()


def download(repo, dest):
    kept = 0
    for rel in json.loads(get(f"https://api.github.com/repos/{repo}/releases?per_page=30")):
        debs = [a for a in rel["assets"] if re.fullmatch(r"[\w.+-]+_iphoneos-arm(64e?)?\.deb", a["name"])]
        if rel["draft"] or not debs:
            continue
        for asset in debs:
            data = get(asset["browser_download_url"])
            digest = asset.get("digest") or ""
            if digest.startswith("sha256:") and hashlib.sha256(data).hexdigest() != digest[7:]:
                sys.exit(f"checksum mismatch: {asset['name']}")
            with open(os.path.join(dest, asset["name"]), "wb") as f:
                f.write(data)
        kept += 1
        if kept == KEEP:
            break
    print(f"{repo}: {kept} version(s) with jailbreak packages")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("site")
    p.add_argument("--debs")
    args = p.parse_args()
    with open(os.path.join(ROOT, "altstore", "apps.json"), encoding="utf-8") as f:
        config = json.load(f)

    debs = os.path.join(args.site, "debs")
    os.makedirs(debs, exist_ok=True)
    if args.debs:
        for name in os.listdir(args.debs):
            if name.endswith(".deb"):
                shutil.copy(os.path.join(args.debs, name), debs)
    else:
        for entry in config["apps"]:
            download(entry["repo"], debs)

    packages = subprocess.run(["dpkg-scanpackages", "--multiversion", "debs"], cwd=args.site, check=True,
                              stdout=subprocess.PIPE).stdout
    if not packages.strip():
        sys.exit("no jailbreak packages found in any release")
    indexes = {"Packages": packages, "Packages.gz": gzip.compress(packages, 9, mtime=0),
               "Packages.bz2": bz2.compress(packages), "Packages.xz": lzma.compress(packages)}
    for name, data in indexes.items():
        with open(os.path.join(args.site, name), "wb") as f:
            f.write(data)

    name = config["source"]["name"]
    release = [f"Origin: {name}", f"Label: {name}", "Suite: stable", "Version: 1.0", "Codename: ios",
               f"Date: {email.utils.formatdate(usegmt=True).replace('GMT', 'UTC')}",
               f"Architectures: {ARCHS}", "Components: main", f"Description: {config['source']['description']}"]
    for title, algorithm in (("MD5Sum", "md5"), ("SHA1", "sha1"), ("SHA256", "sha256"), ("SHA512", "sha512")):
        release.append(f"{title}:")
        release += [f" {hashlib.new(algorithm, data).hexdigest()} {len(data)} {n}" for n, data in indexes.items()]
    with open(os.path.join(args.site, "Release"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(release) + "\n")
    shutil.copy(os.path.join(ROOT, "altstore", "icons", "poko.png"), os.path.join(args.site, "CydiaIcon.png"))


if __name__ == "__main__":
    main()
