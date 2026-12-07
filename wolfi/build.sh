#!/usr/bin/env bash
# Builds the Omada images on Wolfi: melange apks, then apko images per line,
# each also as <line>-dev with busybox for debugging.
# Usage, from the repository root:
#   wolfi/build.sh apks <x86_64|aarch64>   apks and a throwaway key in wolfi/out
#   wolfi/build.sh images <arch,...>       lock files and image archives per line
#   wolfi/build.sh publish <arch,...> <repo>   same, pushed to <repo>:<line>, -dev only with DEV=1
#   wolfi/build.sh load [arch]             both, then loads omada-wolfi:<line>-<arch>
# OMADA_VERSION, OMADA_TGZ_URL and OMADA_TGZ_SHA256 replace the recipe's pins.
set -euo pipefail

MELANGE=cgr.dev/chainguard/melange@sha256:5bfe28fbe3770bdf4c9a953f670f6afa08fbb07f1597a70c255b765e97a60299
APKO=cgr.dev/chainguard/apko@sha256:627d5cb31ef831748e2ae3528a0d7760276f823a6efc4f31b3a4cb87223fee73
OUT=wolfi/out
LINES=(vendor patched)

melange() { docker run --rm --privileged -e SOURCE_DATE_EPOCH -v "$PWD":/work -w /work "$MELANGE" "$@"; }
apko() { docker run --rm --network host -v "$PWD/$OUT":/work -w /work "$APKO" "$@"; }
package_of() { echo "omada-controller-$1"; }

apks() {
    local arch="$1" recipe="$OUT/omada-controller.yaml" ep="$OUT/omada-entrypoint.yaml"
    mkdir -p "$OUT/packages"
    SOURCE_DATE_EPOCH="$(vendor_date "${OMADA_TGZ_URL:-$(pin tgz-url)}")"
    export SOURCE_DATE_EPOCH
    [ -f "$OUT/melange-$arch.rsa" ] || melange keygen "$OUT/melange-$arch.rsa"
    sed -e "s#^  version: .*#  version: \"${OMADA_VERSION:-$(pin version)}\"#" \
        -e "s#^  tgz-url: .*#  tgz-url: ${OMADA_TGZ_URL:-$(pin tgz-url)}#" \
        -e "s#^  tgz-sha256: .*#  tgz-sha256: ${OMADA_TGZ_SHA256:-$(pin tgz-sha256)}#" \
        wolfi/omada-controller.yaml > "$recipe"
    sed "s#^  version: .*#  version: \"$(tr -d '[:space:]' < VERSION)\"#" wolfi/omada-entrypoint.yaml > "$ep"
    for r in "$ep" "$recipe"; do
        melange build "$r" --arch "$arch" --source-dir . \
            --signing-key "$OUT/melange-$arch.rsa" --out-dir "$OUT/packages"
    done
    for r in "$OUT/packages/$arch"/*.apk; do
        if { TZ=UTC tar -tvzf "$r" 2>/dev/null || true; } | grep ' 1970-01-01 ' >&2; then
            echo "build.sh: $r has files dated 1970" >&2
            exit 1
        fi
    done
}
pin() { grep -m1 "^  $1: " wolfi/omada-controller.yaml | sed -e "s/^  $1: //" -e 's/"//g'; }

# The vendor's build time, from the _YYYYMMDDhhmmss.tar.gz name in China time.
# melange dates every file with it, 1970 when unset. The web UI's Last-Modified
# is a file date. Without a time in the name, the commit's date is used.
vendor_date() {
    if [[ "$1" =~ _([0-9]{8})([0-9]{2})([0-9]{2})([0-9]{2})\.tar\.gz$ ]]; then
        date -d "${BASH_REMATCH[1]} ${BASH_REMATCH[2]}:${BASH_REMATCH[3]}:${BASH_REMATCH[4]} +0800" +%s
    else
        echo "build.sh: no build time in ${1##*/}, using the commit date" >&2
        git log -1 --format=%ct
    fi
}

# apko installs every file as root. One entry per Omada path, from the shared
# package and the line's own, gives it to 508 and keeps the recorded mode.
owner_paths() {
    for apk in "$@"; do tar -tvzf "$apk" 2>/dev/null; done | python3 -c '
import sys
seen = set()
for row in sys.stdin:
    perm, path = row.split()[0], row.split()[-1].rstrip("/")
    if path.startswith("opt/tplink/") and perm[0] in "-d" and path not in seen:
        seen.add(path)
        mode = sum(1 << (8 - i) for i, c in enumerate(perm[1:10]) if c != "-")
        print(f"  - path: /{path}\n    type: permissions\n    uid: 508\n    gid: 508\n    permissions: 0o{mode:o}")
'
}

# Lines whose jar swap failed in melange are left out, see the recipe.
built_lines() {
    local line apks
    for line in "${LINES[@]}"; do
        apks=("$OUT"/packages/*/"$(package_of "$line")"-[0-9]*.apk)
        [ -f "${apks[0]}" ] || continue
        if tar -tzf "${apks[0]}" 2>/dev/null | grep -q 'JAR-PATCH-FAILED$'; then
            echo "build.sh: $line jar swap failed, line left out" >&2
            continue
        fi
        echo "$line"
    done
}

# <line>.apko.yaml, or <line>-dev.apko.yaml when $2 is dev.
config() {
    local line="$1" dev="${2:-}" name="$1" pkg apks base keys extra=""
    [ -z "$dev" ] || { name="$line-dev"; extra="    - busybox"; }
    pkg="$(package_of "$line")"
    apks=("$OUT"/packages/*/"$pkg"-[0-9]*.apk)
    base=("$OUT"/packages/*/omada-controller-[0-9]*.apk)
    keys="$(cd "$OUT" && printf '    - /work/%s\n' melange-*.rsa.pub)"
    {
        awk -v pkg="$pkg" -v line="$line" -v keys="$keys" -v extra="$extra" \
            -v omada="${OMADA_VERSION:-$(pin version)}" -v ocb="$(tr -d '[:space:]' < VERSION)" \
            '/@KEYS@/ { print keys; next }
             /@DEV@/ { if (extra != "") print extra; next }
             { gsub(/@PACKAGE@/, pkg); gsub(/@LINE@/, line); gsub(/@OMADA_VERSION@/, omada); gsub(/@OCB_VERSION@/, ocb); print }' \
            wolfi/omada-controller.apko.yaml
        owner_paths "${base[0]}" "${apks[0]}"
    } > "$OUT/$name.apko.yaml"
}

# Lock, then build to OCI archives, or with a registry prefix publish there
# and write <name>.digest. Locks and SBOMs land in wolfi/out either way.
images() {
    local archs="$1" prefix="${2:-}" line dev variants=("" dev)
    # publish skips the -dev images unless DEV=1.
    [ -z "$prefix" ] || [ "${DEV:-0}" = 1 ] || variants=("")
    for line in $(built_lines); do
        for dev in "${variants[@]}"; do
            config "$line" "$dev"
            image "$archs" "$prefix" "$line${dev:+-dev}"
        done
    done
}

image() {
    local archs="$1" prefix="$2" line="$3"
    mkdir -p "$OUT/sbom-$line"
    apko lock "$line.apko.yaml" --arch "$archs" --output "$line.lock.json"
    if [ -z "$prefix" ]; then
        apko build --lockfile "$line.lock.json" --arch "$archs" --sbom-path "sbom-$line" \
            "$line.apko.yaml" "omada-wolfi:$line" "$line.tar"
    else
        # stdout is the index reference, the per-arch images come first in --image-refs.
        apko publish --lockfile "$line.lock.json" --arch "$archs" --sbom-path "sbom-$line" \
            "$line.apko.yaml" "$prefix:$line" | sed -n 's/.*@//p' | tail -n1 > "$OUT/$line.digest"
        [ -s "$OUT/$line.digest" ] || { echo "build.sh: no index digest for $line" >&2; exit 1; }
    fi
}

case "${1:-}" in
    apks) apks "${2:?arch}" ;;
    images) images "${2:?arch list}" ;;
    publish) images "${2:?arch list}" "${3:?registry prefix}" ;;
    load)
        arch="${2:-x86_64}"
        apks "$arch"
        images "$arch"
        for line in $(built_lines); do
            docker load -q -i "$OUT/$line.tar"
            docker load -q -i "$OUT/$line-dev.tar"
        done ;;
    *) sed -n '2,8p' "$0" >&2; exit 2 ;;
esac
