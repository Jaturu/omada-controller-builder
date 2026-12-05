#!/bin/sh
# Prints one image/build/jar-patches/<major.minor>/patched.txt entry, with the sha256 of the
# replacement jar. Maven Central publishes sha1 but rarely sha256, so the jar
# is downloaded, checked against Central's sha1, and hashed here.
# Usage: scripts/jar-patch-line.sh <group.id> <artifact> <classifier|-> <from> <to>
set -eu
[ $# -eq 5 ] || { echo "usage: $0 <group.id> <artifact> <classifier|-> <from> <to>" >&2; exit 2; }
group_id="$1"; artifact="$2"; classifier="$3"; from="$4"; to="$5"
repo="${MAVEN_REPO:-https://repo1.maven.org/maven2}"

group="$(printf '%s' "$group_id" | tr . /)"
cls=""; [ "$classifier" != "-" ] && cls="-$classifier"
url="$repo/$group/$artifact/$to/$artifact-$to$cls.jar"

tmp="$(mktemp)"; trap 'rm -f "$tmp"' EXIT
curl -fsSL --retry 5 --retry-all-errors --retry-delay 2 -o "$tmp" "$url"
sha1="$(curl -fsSL --retry 5 --retry-all-errors --retry-delay 2 "$url.sha1" | cut -c1-40)"
echo "$sha1  $tmp" | sha1sum -c - >/dev/null || { echo "$url: sha1 mismatch" >&2; exit 1; }

printf '%s %s %s %s %s %s\n' "$group" "$artifact" "$classifier" "$from" "$to" \
    "$(sha256sum "$tmp" | cut -d' ' -f1)"
