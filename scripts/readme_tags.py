#!/usr/bin/env python3
"""Rewrite the README's image tag table and point its examples at the latest stable tag.

Reads the repository's releases (GitHub API JSON) and the tags present on the
registry, one per line. Only releases whose vendor tag is on the registry are
listed, newest first, with only the newest build of each version.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

IMAGE = "ghcr.io/jaturu/omada-controller"
ROWS = 10
START = "<!-- image-tags:start -->"
END = "<!-- image-tags:end -->"
RELEASE_TAG = re.compile(r"^(v|beta-)(\d+(?:\.\d+)+)-(\d+)$")
EXAMPLE = re.compile(re.escape(IMAGE) + r":(?:<tag>|(?:v|beta-)\d+(?:\.\d+)+-\d+)")
HELM_TAG = re.compile(r"image\.tag=(?:v|beta-)\d+(?:\.\d+)+-\d+")


def image_releases(releases: list[dict], tags: set[str]) -> list[dict]:
    rows = []
    for rel in releases:
        tag = rel.get("tag_name") or ""
        m = RELEASE_TAG.match(tag)
        if not m or rel.get("draft") or tag not in tags:
            continue
        rows.append({
            "tag": tag,
            "patched": f"{tag}-patched" if f"{tag}-patched" in tags else "",
            "kind": "Pre-release" if rel.get("prerelease") else "Stable",
            "version": m.group(2),
            "published": rel.get("published_at") or "",
            "date": (rel.get("published_at") or "")[:10],
        })
    return sorted(rows, key=lambda r: (r["published"], r["tag"]), reverse=True)


def newest_per_version(rows: list[dict]) -> list[dict]:
    """Keep the newest build of each kind and version. Rows come newest first."""
    seen, out = set(), []
    for r in rows:
        key = (r["kind"], r["version"])
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def table(rows: list[dict], repo: str) -> str:
    lines = [
        "| Vendor tag | Patched tag | Kind | Omada version | Published |",
        "|---|---|---|---|---|",
    ]
    for r in rows[:ROWS]:
        patched = f"`{r['patched']}`" if r["patched"] else "not published"
        link = f"https://github.com/{repo}/releases/tag/{r['tag']}"
        lines.append(
            f"| [`{r['tag']}`]({link}) | {patched} | {r['kind']} | {r['version']} | {r['date']} |"
        )
    return "\n".join(lines)


def rewrite(readme: str, rows: list[dict], repo: str) -> str:
    start, end = readme.find(START), readme.find(END)
    if start < 0 or end < start:
        raise ValueError(f"README has no {START} ... {END} block")
    readme = readme[: start + len(START)] + "\n" + table(rows, repo) + "\n" + readme[end:]
    stable = next((r["tag"] for r in rows if r["kind"] == "Stable"), None)
    if stable:
        readme = EXAMPLE.sub(f"{IMAGE}:{stable}", readme)
        readme = HELM_TAG.sub(f"image.tag={stable}", readme)
    return readme


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--releases", required=True, type=Path, help="GitHub releases JSON")
    ap.add_argument("--tags", required=True, type=Path, help="registry tags, one per line")
    ap.add_argument("--repo", required=True, help="owner/name, for release links")
    ap.add_argument("readme", type=Path)
    args = ap.parse_args(argv)

    releases = json.loads(args.releases.read_text())
    if releases and isinstance(releases[0], list):  # gh api --paginate --slurp
        releases = [r for page in releases for r in page]
    tags = {t.strip() for t in args.tags.read_text().splitlines() if t.strip()}
    rows = newest_per_version(image_releases(releases, tags))
    if not rows:
        print("No published image releases found, README left as is.", file=sys.stderr)
        return 1
    args.readme.write_text(rewrite(args.readme.read_text(), rows, args.repo))
    return 0


if __name__ == "__main__":
    sys.exit(main())
