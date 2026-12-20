#!/usr/bin/env bash
# Builds and scans the reference images for the security table, linux/amd64.
# Usage: SCANNERS_REF=... scripts/reference-images.sh OUT_DIR
set -euo pipefail
out="${1:?usage: reference-images.sh OUT_DIR}"
mkdir -p "$out"
here="$(cd "$(dirname "$0")" && pwd)"
apt='apt-get update && apt-get install -y --no-install-recommends'

# name|part|base image|install command, empty for a stock image scanned as is.
refs=(
  "ubuntu:24.04 + OpenJDK 21|Base: Ubuntu 24.04, Java 21 (headless)|ubuntu:24.04|$apt openjdk-21-jre-headless"
  "debian:12-slim + Temurin 21|Base: Debian 12, Java 21 (Temurin JRE)|debian:12-slim|$apt ca-certificates wget gnupg \
&& wget -qO- https://packages.adoptium.net/artifactory/api/gpg/key/public | gpg --dearmor > /usr/share/keyrings/adoptium.gpg \
&& echo 'deb [signed-by=/usr/share/keyrings/adoptium.gpg] https://packages.adoptium.net/artifactory/deb bookworm main' > /etc/apt/sources.list.d/adoptium.list \
&& $apt temurin-21-jre && apt-get purge -y wget gnupg && apt-get autoremove -y"
  "cgr.dev/chainguard/jre:latest|Base: Java (newest), full JRE|cgr.dev/chainguard/jre:latest|"
  "mongo:8.0|Base: MongoDB 8.0 image, mongod not checked|mongo:8.0|"
)

n=0
for ref in "${refs[@]}"; do
  IFS='|' read -r name part base install <<<"$ref"
  n=$((n + 1))
  slug="${n}.$(printf '%s' "$base" | tr '/:' '__')"
  if [ -n "$install" ]; then
    printf 'FROM %s\nRUN %s && rm -rf /var/lib/apt/lists/*\n' "$base" "$install" \
      | docker build --quiet --platform linux/amd64 --pull -t "reference:${slug}" - >/dev/null
    docker save -o "reference.${slug}.tar" "reference:${slug}"
    set -- "docker-archive:reference.${slug}.tar"
  else
    set -- "registry:${base}" --platform linux/amd64
  fi
  "$here/scan.sh" grype "$@" --output json --file "reference.${slug}.json"
  rm -f "reference.${slug}.tar"
  mv "reference.${slug}.json" "$out/"
  printf '%s|%s\n' "$name" "$part" > "$out/reference.${slug}.label"
done
