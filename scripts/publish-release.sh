#!/usr/bin/env bash
# Creates the GitHub release page, retrying GitHub server errors.
# Usage: scripts/publish-release.sh <tag> <body.md> <assets-dir> [--prerelease]
# A retry finishes a release an earlier attempt half created.
set -euo pipefail

tag="$1"; body="$2"; assets="$3"; shift 3

for attempt in 1 2 3 4 5; do
    if gh release view "$tag" >/dev/null 2>&1; then
        gh release edit "$tag" --title "$tag" --notes-file "$body" --draft=false "$@" \
            && gh release upload "$tag" "$assets"/* --clobber \
            && exit 0
    elif gh release create "$tag" --title "$tag" --notes-file "$body" "$@" "$assets"/*; then
        exit 0
    fi
    echo "publish-release.sh: attempt $attempt failed, retrying" >&2
    sleep $((attempt * 15))
done
echo "::error::Release page for $tag was not created. The images are published, rerun scripts/publish-release.sh."
exit 1
