#!/usr/bin/env python3
"""Prints true when a newer mongod-8.0 is published than the one in an apko lock file.

mongod_behind.py LOCK   Compares LOCK with the mongodb-wolfi package index.
"""

import io
import json
import re
import sys
import tarfile
import urllib.request

REPO = "https://jaturu.github.io/mongodb-wolfi"
PACKAGE = "mongod-8.0"
ARCHES = ("x86_64", "aarch64")


def key(version):
    if not re.fullmatch(r"\d+(\.\d+)*-r\d+", version):
        raise ValueError(f"unexpected version {version!r}")
    return [int(n) for n in re.findall(r"\d+", version)]


def locked(lock):
    """The oldest mongod in the lock, so one architecture left behind counts."""
    found = [p["version"] for p in lock["contents"]["packages"] if p["name"] == PACKAGE]
    if not found:
        raise ValueError(f"no {PACKAGE} in the lock file")
    return min(found, key=key)


def versions(index):
    """Every version of PACKAGE in the text of an APKINDEX."""
    out = set()
    for record in index.split("\n\n"):
        fields = dict(line.split(":", 1) for line in record.splitlines() if ":" in line)
        if fields.get("P") == PACKAGE:
            out.add(fields["V"])
    return out


def newest(indexes):
    """The newest version every architecture has."""
    return max(set.intersection(*map(versions, indexes)), key=key)


def fetch(arch):
    with urllib.request.urlopen(f"{REPO}/{arch}/APKINDEX.tar.gz", timeout=60) as response:
        data = response.read()
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        return tar.extractfile("APKINDEX").read().decode()


def main():
    with open(sys.argv[1]) as f:
        have = locked(json.load(f))
    want = newest([fetch(a) for a in ARCHES])
    print(f"{PACKAGE}: image has {have}, newest is {want}", file=sys.stderr)
    print("true" if key(want) > key(have) else "false")


if __name__ == "__main__":
    main()
