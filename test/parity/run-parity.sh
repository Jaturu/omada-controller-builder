#!/usr/bin/env bash
# Parity test: boot two controller images on the same Mongo fixture and
# diff their normalized API responses. See docs/ARCHITECTURE.md.
# Usage: IMAGE_A=<vendor> IMAGE_B=<patched> FIXTURE=<dump> \
#        OMADA_USER=<u> OMADA_PASS=<p> ./run-parity.sh
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${IMAGE_A:?set IMAGE_A (vendor-exact image)}"
: "${IMAGE_B:?set IMAGE_B (patched image)}"
: "${FIXTURE:?set FIXTURE (mongodump --archive --gzip file)}"
: "${OMADA_USER:?set OMADA_USER}"
: "${OMADA_PASS:?set OMADA_PASS}"
PORT="${PORT:-18043}"
MONGO_IMAGE="${MONGO_IMAGE:-ghcr.io/jaturu/mongod:8.0}"
MONGO_TOOLS="${MONGO_TOOLS:-ghcr.io/jaturu/mongosh:2.14}"
OUTROOT="${OUTROOT:-$(mktemp -d)}"
NET=parity-net

cleanup_side() {
    docker rm -f parity-omada parity-mongo >/dev/null 2>&1 || true
}
trap 'cleanup_side; docker network rm "$NET" >/dev/null 2>&1 || true' EXIT

docker network create "$NET" >/dev/null 2>&1 || true

run_side() { # side image
    local side="$1" image="$2"
    echo "=== side $side: $image"
    cleanup_side
    docker run -d --name parity-mongo --network "$NET" "$MONGO_IMAGE" >/dev/null
    # Plain TCP check, the server image has no shell or mongosh.
    local mongo_ip ready
    mongo_ip="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' parity-mongo)"
    ready=""
    for _ in $(seq 1 60); do
        timeout 1 bash -c ">/dev/tcp/$mongo_ip/27017" 2>/dev/null && { ready=1; break; }
        sleep 1
    done
    [ -n "$ready" ] || { echo "side $side: mongo never accepted connections" >&2; exit 1; }
    docker run --rm -i --network "$NET" --entrypoint mongorestore "$MONGO_TOOLS" --quiet \
        --uri mongodb://parity-mongo:27017 --archive --gzip < "$FIXTURE"
    docker run -d --name parity-omada --network "$NET" \
        --user 508:508 \
        -e MONGODB_URI=mongodb://parity-mongo:27017/omada \
        -e OMADA_CLUSTER_NODE_ID=node1 \
        -p "$PORT:8043" "$image" >/dev/null
    for _ in $(seq 1 90); do
        if curl -fsk "https://localhost:$PORT/api/info" >/dev/null 2>&1; then
            break
        fi
        if [ "$(docker inspect -f '{{.State.Status}}' parity-omada)" != "running" ]; then
            echo "side $side: container died" >&2
            docker logs --tail 30 parity-omada >&2
            exit 1
        fi
        sleep 5
    done
    curl -fsk "https://localhost:$PORT/api/info" >/dev/null || {
        echo "side $side: never became reachable" >&2
        exit 1
    }
    python3 "$SCRIPT_DIR/capture.py" --base "https://localhost:$PORT" \
        --username "$OMADA_USER" --password "$OMADA_PASS" \
        --endpoints "$SCRIPT_DIR/endpoints.txt" --outdir "$OUTROOT/$side"
    cleanup_side
}

run_side A "$IMAGE_A"
run_side B "$IMAGE_B"

echo "=== comparing captures in $OUTROOT"
python3 "$SCRIPT_DIR/diff.py" "$OUTROOT/A" "$OUTROOT/B"
