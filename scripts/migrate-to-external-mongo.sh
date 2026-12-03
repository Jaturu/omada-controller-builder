#!/usr/bin/env bash
# Bundled-to-external Mongo migration for Omada 6.0+. Not the pre-6.0
# multi-step MongoDB upgrade chain.
#
# TODO: implement. Expected steps: dump embedded Mongo, verify the dump,
# stand up external Mongo, restore, point the app's properties at it.
set -euo pipefail

echo "TODO: scripts/migrate-to-external-mongo.sh not yet implemented" >&2
exit 1
