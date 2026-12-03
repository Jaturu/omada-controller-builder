#!/usr/bin/env bash
# One release page, and one full release-report.md, for every image line.
# Usage: scripts/release-notes.sh <artifacts-dir> <out-dir> <tag> <line>...
# Reads reports-<line>-<slug>/ from the scan job, writes body.md and assets/.
# Needs $IMAGE and the published tags, or PREVIEW=1 with DIGEST_<LINE> set.
set -euo pipefail

artifacts="$1"; out="$2"; tag="$3"; shift 3
: "${IMAGE:?set IMAGE}"
max_chars=100000
mkdir -p "$out/assets"
: > "$out/body.md"
: > "$out/assets/release-report.md"

first=yes
for line in "$@"; do
    case "$line" in
        vendor)
            suffix=""
            note="Vendor line: TP-Link's software exactly as shipped. Findings in TP-Link's bundled jars are reported and do not gate this image, only TP-Link can fix them here. The Wolfi base gates on any fixable High or Critical."
            heading="Bundled by TP-Link, reported here and not gated:"
            count=(--count-ignored) ;;
        patched)
            suffix="-patched"
            note="Patched line: third-party jars swapped for fixed releases, TP-Link's own code unchanged. WARNING: built for the maintainer's own testing, not supported by TP-Link or this project, never for production use. Gates on every fixable High or Critical except the reviewed exceptions below."
            heading="Reviewed exceptions, see .grype-ignore.yaml:"
            count=() ;;
        *) echo "release-notes.sh: unknown line $line" >&2; exit 1 ;;
    esac

    dir="$(mktemp -d)"
    if [ -n "${PREVIEW:-}" ]; then
        # Before tagging: digests of the same length, so the size is exact.
        var="DIGEST_$(echo "$line" | tr '[:lower:]' '[:upper:]')"
        index="${!var:?set $var}"
    else
        index="$(crane digest "$IMAGE:$tag$suffix")"
    fi
    platforms=()
    for d in "$artifacts"/reports-"$line"-*/; do
        [ -d "$d" ] || continue
        slug="${d%/}"; slug="${slug##*/reports-"$line"-}"
        cp "$d"/*.json "$dir"/
        for f in "$d"/*.json; do cp "$f" "$out/assets/$line.$(basename "$f")"; done
        if [ -n "${PREVIEW:-}" ]; then
            digest="sha256:$(printf '0%.0s' $(seq 64))"
        else
            digest="$(crane digest --platform "${slug/-//}" "$IMAGE@$index")"
        fi
        platforms+=(--platform "$slug=$digest")
    done
    # Every platform in the published index has to appear in the report.
    if [ -n "${PREVIEW:-}" ]; then
        expected="$(( ${#platforms[@]} / 2 ))"
    else
        expected="$(crane manifest "$IMAGE@$index" \
            | jq '[.manifests[] | select(.platform.os != "unknown")] | length')"
    fi

    intro=()
    [ "$first" = yes ] || intro=(--no-intro)
    common=(--tag "$tag$suffix" --index-digest "$index" --reports-dir "$dir" "${platforms[@]}"
        --expect-platforms "$expected" --note "$note" --ignored-heading "$heading" "${intro[@]}")
    python3 -m scripts.render_release_report "${common[@]}" --summary "${count[@]}" \
        --output "$dir/summary.md"
    python3 -m scripts.render_release_report "${common[@]}" --output "$dir/full.md"
    if [ "$first" = no ]; then
        printf '\n---\n\n' >> "$out/body.md"
        printf '\n---\n\n' >> "$out/assets/release-report.md"
    fi
    cat "$dir/summary.md" >> "$out/body.md"
    cat "$dir/full.md" >> "$out/assets/release-report.md"
    rm -rf "$dir"
    first=no
done

size="$(wc -m < "$out/body.md")"
echo "release-notes.sh: release page is $size characters, full report $(wc -m < "$out/assets/release-report.md")"
if [ "$size" -gt "$max_chars" ]; then
    echo "::error::Release page is $size characters, over the $max_chars limit. See scripts/release-notes.sh."
    exit 1
fi
