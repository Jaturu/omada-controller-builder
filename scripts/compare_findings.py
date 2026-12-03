#!/usr/bin/env python3
"""Fail when a swapped-jar image has a finding the vendor image does not.

The -patched line exists to remove findings. A replacement jar that brings
in an advisory of its own is a regression even when the gate's exception
list or fix filter would let it through, so this compares the raw Grype
reports for one platform, suppressed matches included. Advisories listed in
the --accept file are reviewed trade-offs and do not count.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def findings(doc: dict) -> set[tuple[str, str]]:
    """(advisory id, package name) for every match, suppressed or not.

    Package name without version: the swap changes the version by design, so
    a finding that only moved from the old jar to the new one is not new.
    """
    out = set()
    for key in ("matches", "ignoredMatches"):
        for match in doc.get(key) or []:
            vuln = match.get("vulnerability") or {}
            artifact = match.get("artifact") or {}
            out.add((vuln.get("id") or "unknown", artifact.get("name") or "unknown"))
    return out


def accepted(text: str) -> set[str]:
    """Advisory ids, one per line as the first word. # starts a comment."""
    ids = set()
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            ids.add(line.split()[0])
    return ids


def new_findings(
    vendor: dict, candidate: dict, accept: set[str] | None = None
) -> list[tuple[str, str]]:
    accept = accept or set()
    return sorted(f for f in findings(candidate) - findings(vendor) if f[0] not in accept)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vendor", required=True, type=Path, help="vendor line Grype JSON")
    parser.add_argument("--candidate", required=True, type=Path, help="swapped line Grype JSON")
    parser.add_argument("--accept", type=Path, help="file of advisory ids accepted as new")
    parser.add_argument("--label", default="candidate", help="name used in the output")
    args = parser.parse_args(argv)

    accept = accepted(args.accept.read_text()) if args.accept else set()
    added = new_findings(
        json.loads(args.vendor.read_text()), json.loads(args.candidate.read_text()), accept
    )
    if not added:
        print(f"{args.label}: no findings beyond the vendor image")
        return 0
    print(f"{args.label}: {len(added)} finding(s) the vendor image does not have:")
    for advisory, package in added:
        print(f"  {advisory} in {package}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
