#!/usr/bin/env bash
# Setup wizard, login and restart with persisted data, on an empty database.
# Usage: IMAGE=<ref> [MONGO_IMAGE=<ref>|bundled] test/smoke/lifecycle.sh
# MONGO_IMAGE=bundled uses the database inside the image, stopped gracefully.
set -euo pipefail

: "${IMAGE:?set IMAGE}"
MONGO_IMAGE="${MONGO_IMAGE:-ghcr.io/jaturu/mongod:8.0}"
PORT="${PORT:-18043}"
NET="life-$$"
LOG="${LOG:-$(mktemp)}"
USER_NAME=smoke
PASS=Smoke-Test-Pass1
SITE=smoke-site
BASE="https://localhost:$PORT"
JAR="$(mktemp)"

cleanup() {
    docker rm -f "$NET-omada" "$NET-mongo" >/dev/null 2>&1 || true
    docker volume rm "$NET-db" "$NET-data" >/dev/null 2>&1 || true
    docker network rm "$NET" >/dev/null 2>&1 || true
    rm -f "$JAR"
}
trap cleanup EXIT
fail() {
    docker logs "$NET-omada" > "$LOG" 2>&1 || true
    echo "lifecycle: FAIL: $*, log in $LOG" >&2
    exit 1
}
post() { curl -fsk -H 'Content-Type: application/json' -X POST "$BASE$1" -d "$2" "${@:3}"; }
ok() { [ "$(jq -r .errorCode <<< "$1")" = 0 ] || fail "$2: $(jq -c . <<< "$1")"; }

start_mongo() {
    [ "$MONGO_IMAGE" != bundled ] || return 0
    docker run -d --name "$NET-mongo" --network "$NET" -v "$NET-db:/data/db" "$MONGO_IMAGE" >/dev/null
    # Plain TCP check, the server image has no shell or mongosh.
    local mongo_ip
    mongo_ip="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$NET-mongo")"
    for _ in $(seq 1 60); do
        timeout 1 bash -c ">/dev/tcp/$mongo_ip/27017" 2>/dev/null && return
        [ "$(docker inspect -f '{{.State.Status}}' "$NET-mongo")" = running ] || fail "mongo exited"
        sleep 1
    done
    fail "mongo never accepted connections"
}
start_omada() {
    local uri=()
    [ "$MONGO_IMAGE" = bundled ] || uri=(-e "MONGODB_URI=mongodb://$NET-mongo:27017/omada")
    docker run -d --name "$NET-omada" --network "$NET" \
        --user 508:508 \
        "${uri[@]}" \
        -e OMADA_CLUSTER_NODE_ID=node1 \
        -v "$NET-data:/opt/tplink/EAPController/data" \
        -p "$PORT:8043" "$IMAGE" >/dev/null
    for _ in $(seq 1 120); do
        [ "$(curl -fsk "$BASE/api/info" 2>/dev/null | jq -r .errorCode 2>/dev/null)" = 0 ] && return
        [ "$(docker inspect -f '{{.State.Status}}' "$NET-omada")" = running ] || fail "controller exited"
        sleep 5
    done
    fail "controller never became ready"
}
info() { curl -fsk "$BASE/api/info" | jq -r ".result.$1"; }
login() {
    local r
    r="$(post "/$(info omadacId)/api/v2/login" "{\"username\":\"$USER_NAME\",\"password\":\"$PASS\"}" -c "$JAR")" || fail "login request"
    ok "$r" login
    TOKEN="$(jq -r .result.token <<< "$r")"
}
# 6.4 moved first-run registration and answers the old path with -1600.
register() {
    local body r
    body="{\"username\":\"$USER_NAME\",\"password\":\"$PASS\",\"email\":\"\",\"allowRemoteBinding\":false,\"language\":1}"
    r="$(post /api/v2/anon/register "$body")" || fail "register request"
    [ "$(jq -r .errorCode <<< "$r")" != -1600 ] || r="$(post /api/v2/anon/local/register "$body")" || fail "register request"
    ok "$r" register
}
# 6.3 lists sites at sites?currentPage, the 6.4 UI uses sites/basic.
sites_raw() {
    local p
    for p in 'sites?currentPage=1&currentPageSize=10' 'sites/basic'; do
        curl -sk -b "$JAR" -H "Csrf-Token: $TOKEN" "$BASE/$(info omadacId)/api/v2/$p"
    done
}
sites() { sites_raw | jq -r '.result? | .. | objects | .name? | strings' 2>/dev/null || true; }

docker network create "$NET" >/dev/null
start_mongo
start_omada
echo "lifecycle: mongo $MONGO_IMAGE, controller $(info controllerVer) ready"
[ "$(info configured)" = false ] || fail "fresh controller already configured"

register
WIZ="$(post /api/v2/anon/cmd/wizardConfigForLocal "{\"orgName\":\"$SITE\",\"region\":\"United States\",\"timeZone\":\"UTC\",\"language\":1,\"expImprove\":false,\"username\":\"$USER_NAME\",\"password\":\"$PASS\",\"networkConfig\":{\"enable\":true,\"name\":\"network\",\"devices\":[]}}")" || fail "wizard request"
ok "$WIZ" wizard
[ "$(info configured)" = true ] || fail "wizard did not mark the controller configured"
login
# 6.4 returns the site it created, 6.3 names it after orgName.
FIRST_SITE="$(jq -r '.result.siteName // empty' <<< "$WIZ")"
FIRST_SITE="${FIRST_SITE:-$SITE}"
sites | grep -qxF "$FIRST_SITE" || fail "site $FIRST_SITE missing after wizard: $(sites_raw | jq -c . | cut -c1-400)"
echo "lifecycle: wizard, login and site list ok, site $FIRST_SITE"

# New containers on the same volumes: only what reached disk survives.
if [ "$MONGO_IMAGE" = bundled ]; then
    # docker stop must shut the bundled mongod down cleanly.
    docker stop -t 150 "$NET-omada" >/dev/null
    docker rm "$NET-omada" >/dev/null
else
    docker rm -f "$NET-omada" "$NET-mongo" >/dev/null
fi
start_mongo
start_omada
if [ "$MONGO_IMAGE" = bundled ]; then
    docker cp "$NET-omada:/opt/tplink/EAPController/logs/mongod.log" - 2>/dev/null | tar -xO > "$LOG.mongod" \
        || fail "no mongod.log in the restarted container"
    ! grep -q 'Detected unclean shutdown' "$LOG.mongod" || fail "bundled mongod was not shut down cleanly"
fi
[ "$(info configured)" = true ] || fail "configuration lost after restart"
login
sites | grep -qxF "$FIRST_SITE" || fail "site $FIRST_SITE lost after restart"
echo "lifecycle: PASS $IMAGE on $MONGO_IMAGE"
