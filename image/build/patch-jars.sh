#!/usr/bin/env bash
# Swaps vendor-bundled third-party jars for fixed releases from Maven Central.
# Usage: patch-jars.sh <lists-dir>
# Reads <lists-dir>/<major>.<minor>/patched.txt.
# Fails when a listed vendor jar is missing. See docs/VULNERABILITIES.md.
set -euo pipefail

LISTS_DIR="${1:?usage: patch-jars.sh <lists-dir>}"
INSTALL_ROOT="${INSTALL_ROOT:-/opt/tplink/EAPController}"
LIB="$INSTALL_ROOT/lib"
MARKER="$INSTALL_ROOT/JAR-PATCHES.txt"
MAVEN_REPO="${MAVEN_REPO:-https://repo1.maven.org/maven2}"

fail() { echo "patch-jars.sh: $*" >&2; exit 1; }

vendor_version="$(cat "$INSTALL_ROOT/IMAGE_OMADA_VER.txt")"
line="$(printf '%s' "$vendor_version" | cut -d. -f1,2)"
manifest="$LISTS_DIR/$line/patched.txt"
[ -f "$manifest" ] || fail "no $manifest, the patched line is not defined for Omada $line"

cat > "$MARKER" <<EOF
NOTICE: this is a patched build of Omada $vendor_version, NOT a TP-Link release.
Third-party libraries below were replaced after extraction to remediate known
CVEs. TP-Link's own code is unchanged. TP-Link has not built, tested, or
endorsed this image.
WARNING: built for the maintainer's own testing. Not supported by TP-Link or by
this project. Never use this image in a production environment.
EOF

# Pass 1 checks the whole list before anything changes, so a stale manifest
# fails with every mismatch listed rather than the first one.
missing=0
while read -r group artifact classifier from to sha256; do
    case "$group" in ''|\#*) continue ;; esac
    [ -n "$sha256" ] || fail "malformed line for $artifact in the $line jar lists"
    cls=""; [ "$classifier" != "-" ] && cls="-$classifier"
    if [ ! -f "$LIB/$artifact-$from$cls.jar" ]; then
        echo "patch-jars.sh: expected $artifact-$from$cls.jar, not in the vendor's lib" >&2
        missing=$((missing + 1))
    fi
done < "$manifest"
[ "$missing" -eq 0 ] || fail "$missing jar(s) differ from the $line jar lists, the vendor jar set changed"

replaced=0
leftovers=()
while read -r group artifact classifier from to sha256; do
    case "$group" in ''|\#*) continue ;; esac
    cls=""; [ "$classifier" != "-" ] && cls="-$classifier"
    old_jar="$artifact-$from$cls.jar"
    new_jar="$artifact-$to$cls.jar"

    tmp="$(mktemp)"
    curl -fsSL --retry 5 --retry-all-errors --retry-delay 2 -o "$tmp" "$MAVEN_REPO/$group/$artifact/$to/$new_jar"
    echo "$sha256  $tmp" | sha256sum -c - >/dev/null \
        || fail "$new_jar does not match the sha256 in the $line jar lists"

    rm -f "$LIB/$old_jar"
    mv "$tmp" "$LIB/$new_jar"
    chown 508:508 "$LIB/$new_jar"
    chmod 0664 "$LIB/$new_jar"

    echo "$old_jar -> $new_jar" | tee -a "$MARKER"
    replaced=$((replaced + 1))
    # Family prefix and the version it moved off, for the leftover check.
    leftovers+=("${artifact%%-*}:$from")
done < "$manifest"

# A library family split across two versions is the classic way a swap
# breaks at runtime. Any jar of a touched family still on an old version
# means the manifest missed a member.
stale=0
for pair in $(printf '%s\n' "${leftovers[@]}" | sort -u); do
    prefix="${pair%%:*}"; from="${pair#*:}"
    for f in "$LIB/$prefix"-*"-$from".jar "$LIB/$prefix"-*"-$from"-*.jar; do
        [ -e "$f" ] || continue
        echo "patch-jars.sh: ${f##*/} left on $from while its family moved" >&2
        stale=$((stale + 1))
    done
done
[ "$stale" -eq 0 ] || fail "$stale jar(s) left behind, add them to the $line jar lists"

chown 508:508 "$MARKER"
echo "patch-jars.sh: replaced $replaced jar(s) for Omada $vendor_version, recorded in $MARKER"
