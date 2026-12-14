#!/usr/bin/env bash
# Boots one image against a throwaway MongoDB, fails unless it starts clean.
# Usage: IMAGE=<ref> [FIXTURE=<mongodump archive>] [MONGO_IMAGE=<ref>] test/smoke/smoke.sh
# MONGO_TOOLS (the Wolfi client image) runs mongorestore, the server image has none.
# Without FIXTURE the controller starts on an empty database.
set -euo pipefail

: "${IMAGE:?set IMAGE}"
FIXTURE="${FIXTURE:-}"
MONGO_IMAGE="${MONGO_IMAGE:-ghcr.io/jaturu/mongod:8.0}"
MONGO_TOOLS="${MONGO_TOOLS:-ghcr.io/jaturu/mongosh:2.14}"
PORT="${PORT:-18043}"
PORTAL_PORT="${PORTAL_PORT:-18843}"
SETTLE="${SETTLE:-30}"
NET="smoke-$$"
LOG="${LOG:-$(mktemp)}"

cleanup() {
    docker rm -f "$NET-omada" "$NET-mongo" >/dev/null 2>&1 || true
    docker network rm "$NET" >/dev/null 2>&1 || true
}
trap cleanup EXIT
fail() { echo "smoke: FAIL: $*" >&2; exit 1; }

docker network create "$NET" >/dev/null
docker run -d --name "$NET-mongo" --network "$NET" "$MONGO_IMAGE" >/dev/null
# Plain TCP check, the server image has no shell or mongosh.
mongo_ip="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$NET-mongo")"
mongo_ready=""
for _ in $(seq 1 60); do
    timeout 1 bash -c ">/dev/tcp/$mongo_ip/27017" 2>/dev/null && { mongo_ready=1; break; }
    sleep 1
done
[ -n "$mongo_ready" ] || fail "mongo never accepted connections"
if [ -n "$FIXTURE" ]; then
    docker run --rm -i --network "$NET" --entrypoint mongorestore "$MONGO_TOOLS" --quiet \
        --uri "mongodb://$NET-mongo:27017" --archive --gzip < "$FIXTURE"
fi

# A page cached from another image just before this one started.
cached_at="$(LC_ALL=C date -u -d '10 seconds ago' '+%a, %d %b %Y %H:%M:%S GMT')"
docker run -d --name "$NET-omada" --network "$NET" \
    --user 508:508 \
    -e "MONGODB_URI=mongodb://$NET-mongo:27017/omada" \
    -e OMADA_CLUSTER_NODE_ID=node1 \
    -p "$PORT:8043" -p "$PORTAL_PORT:8843" "$IMAGE" >/dev/null

# /api/info answers during startup with errorCode -1611, so wait for 0.
start=$(date +%s)
ready=no
for _ in $(seq 1 120); do
    if [ "$(curl -fsk "https://localhost:$PORT/api/info" 2>/dev/null | jq -r .errorCode 2>/dev/null)" = 0 ]; then
        ready=yes; break
    fi
    [ "$(docker inspect -f '{{.State.Status}}' "$NET-omada")" = running ] || break
    sleep 5
done
# docker cp, not exec: it also works once the controller has exited, which
# is when the server log matters most.
collect_logs() {
    local d; d="$(mktemp -d)"
    docker cp "$NET-omada:/opt/tplink/EAPController/logs" "$d" >/dev/null 2>&1 || true
    { docker logs "$NET-omada" 2>&1; cat "$d"/logs/*.log 2>/dev/null; } > "$LOG" || true
    rm -rf "$d"
}
if [ "$ready" != yes ]; then
    collect_logs
    grep -E 'Caused by|Exception:|Error:' "$LOG" | grep -v 'NoSuchFileException' | sort | uniq -c | sort -rn | head -15 >&2 || true
    fail "$IMAGE never became ready, full log in $LOG"
fi
echo "smoke: ready after $(( $(date +%s) - start ))s"
curl -fsk "https://localhost:$PORT/api/info" | jq -c '.result | {controllerVer, configured}'

# Let background services start, then look at the whole run.
sleep "$SETTLE"
[ "$(docker inspect -f '{{.State.Status}}' "$NET-omada")" = running ] || fail "container exited after startup"

ui="$(curl -sk -o /dev/null -w '%{http_code}' "https://localhost:$PORT/")"
portal="$(curl -sk -o /dev/null -w '%{http_code}' "https://localhost:$PORTAL_PORT/")"
echo "smoke: management UI $ui, portal $portal"
[ "$ui" = 200 ] || fail "management UI returned $ui"
case "$portal" in 2??|3??) ;; *) fail "portal returned $portal" ;; esac
# A 304 here leaves the browser on the previous version's page, which is blank.
cached="$(curl -sk -o /dev/null -w '%{http_code}' -H "If-Modified-Since: $cached_at" "https://localhost:$PORT/")"
[ "$cached" = 200 ] || fail "management UI returned $cached for a page cached before the upgrade"

# Device ports. TP-Link removed the v1 listeners (29811-29813) in 6.4.
version="$(curl -fsk "https://localhost:$PORT/api/info" | jq -r .result.controllerVer)"
omada_ip="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$NET-omada")"
listening() { timeout 2 bash -c ">/dev/tcp/$omada_ip/$1" 2>/dev/null; }
expected="29814 29815 29816 29817"
case "$version" in
    6.[0-3].*) expected="29811 29812 29813 $expected" ;;
    *) for p in 29811 29812 29813; do
           if listening "$p"; then echo "smoke: $p is open on $version, the docs say closed"; fi
       done ;;
esac
for p in $expected; do listening "$p" || fail "device port $p is closed on $version"; done
echo "smoke: device ports open on $version: $expected"

collect_logs

# The signatures of a library swap gone wrong. Any one fails the run.
linkage='ClassNotFoundException|NoClassDefFoundError|NoSuchMethodError|NoSuchFieldError|AbstractMethodError|IncompatibleClassChangeError|LinkageError|UnsupportedClassVersionError|ServiceConfigurationError'
if grep -qE "$linkage" "$LOG"; then
    grep -E "$linkage" "$LOG" | sort | uniq -c | sort -rn | head -20 >&2
    fail "class loading errors in the log, see $LOG"
fi
# Expected on swapped lines: the vendor's starter jar lists jars by their old
# names, and Tomcat's jar scanner warns about each one. Counted, not failed.
echo "smoke: $(grep -c 'Failed to scan' "$LOG" || true) Tomcat jar-scan warnings, full log in $LOG"
echo "smoke: PASS $IMAGE"
