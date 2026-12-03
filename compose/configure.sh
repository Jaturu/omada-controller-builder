#!/usr/bin/env bash
# Fill CHANGEME_IMAGE in both compose files, and CHANGEME_MONGODB_URI in
# docker-compose-external.yml. Usage: bash compose/configure.sh <image> [mongodb_uri]
# Example: bash compose/configure.sh ghcr.io/jaturu/omada-controller:vX.X.X.X-N '<uri>'
set -euo pipefail

IMAGE="${1:?usage: configure.sh <image> [mongodb_uri]}"
URI="${2:-}"

# Escape sed-special chars (& | \) in the replacement values.
esc() { printf '%s' "$1" | sed 's/[&|\]/\&/g'; }
IMAGE_ESC="$(esc "$IMAGE")"; URI_ESC="$(esc "$URI")"

cd "$(dirname "$0")"
for f in docker-compose.yml docker-compose-external.yml; do
  sed -i.bak "s|CHANGEME_IMAGE|${IMAGE_ESC}|g" "$f"
  rm -f "$f.bak"
done
if [ -n "$URI" ]; then
  sed -i.bak "s|CHANGEME_MONGODB_URI|${URI_ESC}|g" docker-compose-external.yml
  rm -f docker-compose-external.yml.bak
  echo "Done. docker-compose-external.yml now holds your MONGODB_URI, don't commit it."
else
  echo "Done."
fi
