#!/usr/bin/env bash
# Build-time install of the vendor's generic Linux tarball. The vendor's own
# install.sh is not run: it prompts, registers init links and starts the app.
set -euo pipefail

OMADA_TGZ_URL="${1:?usage: install.sh <omada-tgz-url> <sha256|skip>}"
OMADA_TGZ_SHA256="${2:-}"
# DESTDIR stages the tree for a package build, see wolfi/omada-controller.yaml.
INSTALL_ROOT="${DESTDIR:-}/opt/tplink/EAPController"

fatal() { echo "install.sh: $*" >&2; exit 1; }

# Checked before the download so a missing hash fails in a second.
if [ -z "$OMADA_TGZ_SHA256" ]; then
    echo "install.sh: OMADA_TGZ_SHA256 is required." >&2
    echo "  Get it with: omada-release-watch --latest --kind stable --platform linux --package tgz --json" >&2
    echo "  Or pass 'skip' to build without verifying the download." >&2
    exit 1
fi

WORK="$(mktemp -d)"
ARCHIVE="$WORK/omada.tar.gz"
curl -fsSL "$OMADA_TGZ_URL" -o "$ARCHIVE"

if [ "$OMADA_TGZ_SHA256" = "skip" ]; then
    echo "install.sh: WARNING, building without sha256 verification of $OMADA_TGZ_URL" >&2
else
    echo "$OMADA_TGZ_SHA256  $ARCHIVE" | sha256sum -c -
fi

# Archive owners are the vendor's build account, so never keep them.
mkdir "$WORK/x"
tar -xzf "$ARCHIVE" -C "$WORK/x" --no-same-owner

mapfile -t found < <(find "$WORK/x" -mindepth 3 -maxdepth 3 -path '*/bin/control.sh')
[ "${#found[@]}" -eq 1 ] || fatal "expected exactly one */bin/control.sh in the tarball, found ${#found[@]}"
SRC="$(dirname "$(dirname "${found[0]}")")"

# The tarball has no package metadata. Read the version from control.sh and
# require the directory name to agree with it.
OMADA_VERSION="$(grep -oP 'Omada Controller v\K[0-9]+(\.[0-9]+){3}(?= for Linux)' "$SRC/bin/control.sh" | head -n1)"
[ -n "$OMADA_VERSION" ] || fatal "could not read the version from bin/control.sh"
case "$(basename "$SRC")" in
    *"_v${OMADA_VERSION}_"*) ;;
    *) fatal "tarball directory $(basename "$SRC") does not match control.sh version $OMADA_VERSION" ;;
esac

mkdir -p "$INSTALL_ROOT"
for d in bin data lib properties logs; do
    [ -d "$SRC/$d" ] || fatal "vendor tarball has no $d/"
    cp -a "$SRC/$d" "$INSTALL_ROOT/"
done
chmod 755 "$INSTALL_ROOT"/bin/*

# The app starts bin/mongod for its bundled database. mongod-8.0 from the
# mongodb-wolfi apk repository provides it, see wolfi/omada-controller.apko.yaml.
ln -s /usr/bin/mongod "$INSTALL_ROOT/bin/mongod"

OMADA_TGZ_FILENAME="$(basename "$OMADA_TGZ_URL")"
OMADA_TGZ_SHA256_ACTUAL="$(sha256sum "$ARCHIVE" | awk '{print $1}')"
echo "Vendor tarball: $OMADA_TGZ_FILENAME"
echo "Vendor tarball SHA256: $OMADA_TGZ_SHA256_ACTUAL"
echo "Omada version: $OMADA_VERSION"
rm -rf "$WORK"

echo "$OMADA_VERSION" > "$INSTALL_ROOT/IMAGE_OMADA_VER.txt"
printf '%s\n%s\n' "$OMADA_TGZ_FILENAME" "$OMADA_TGZ_SHA256_ACTUAL" > "$INSTALL_ROOT/OMADA-VERSION.txt"

# Vendor defaults, restored by the entrypoint onto a fresh volume.
cp -a "$INSTALL_ROOT/properties" "$INSTALL_ROOT/properties.defaults"
if [ -d "$INSTALL_ROOT/data/html" ]; then
    cp -a "$INSTALL_ROOT/data/html" "$INSTALL_ROOT/data/html.defaults"
fi

# 508 owns the tree so the app needs no runtime chown. Group-writable,
# never world-writable: this is app config.
if [ -z "${DESTDIR:-}" ]; then
    groupadd -g 508 omada
    useradd -u 508 -g 508 -M -s /usr/sbin/nologin omada
fi
chown -R 508:508 "$INSTALL_ROOT"
chmod -R g+rwX "$INSTALL_ROOT"
