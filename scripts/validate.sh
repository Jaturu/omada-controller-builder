#!/usr/bin/env bash
# Static, offline validation for this repo's packaging artifacts. Run
# before pushing changes to workflows, the Helm chart, k8s, or Compose.
# Requires: python3+pyyaml, helm, kubectl, docker compose. Not yet in CI.
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== Workflow YAML syntax =="
for f in .github/workflows/*.yml; do
  python3 -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" "$f"
  echo "OK: $f"
done

echo
echo "== Helm chart (helm lint --strict) =="
helm lint --strict helm/omada-controller

echo
echo "== Helm chart (render, bundled and external MongoDB) =="
render() {
  helm template validate helm/omada-controller \
    --set image.repository=example/omada-controller --set image.tag=v0.0.0.0 "$@"
}
if render | grep -q MONGODB_URI; then
  echo "FAIL: the default render sets MONGODB_URI, bundled should be the default" >&2
  exit 1
fi
render --set mongodb.external.uriSecretRef.name=x \
  --set mongodb.external.uriSecretRef.key=uri | grep -q MONGODB_URI
echo "OK"

echo
echo "== Helm chart (guards refuse half-set or volume-less configs) =="
for args in "--set mongodb.external.uriSecretRef.name=x" "--set persistence.data.enabled=false"; do
  # shellcheck disable=SC2086 # args is a flag list
  if render $args > /dev/null 2>&1; then
    echo "FAIL: chart rendered with $args (a fail() guard in templates/statefulset.yaml is broken)" >&2
    exit 1
  fi
done
echo "OK (rendering correctly refused)"

echo
echo "== k8s manifests (kubectl kustomize + apply --dry-run=client) =="
kubectl kustomize k8s/base > /dev/null
echo "OK: k8s/base"
kubectl kustomize k8s/overlays/example | kubectl apply --dry-run=client -f - > /dev/null
echo "OK: k8s/overlays/example"
kubectl kustomize k8s/overlays/external-mongodb | kubectl apply --dry-run=client -f - > /dev/null
echo "OK: k8s/overlays/external-mongodb"
kubectl kustomize k8s/overlays/adopt-existing | kubectl apply --dry-run=client -f - > /dev/null
echo "OK: k8s/overlays/adopt-existing"

echo
echo "== Docker Compose (docker compose config) =="
for f in compose/docker-compose.yml compose/docker-compose-external.yml; do
  docker compose -f "$f" config > /dev/null
  echo "OK: $f"
done

echo
echo "All validation checks passed."
