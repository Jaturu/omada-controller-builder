# omada-controller-builder

[![Wolfi and Java base](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/Jaturu/omada-controller-builder/main/docs/security-base.json)](docs/security-status.md)
[![TP-Link jars](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/Jaturu/omada-controller-builder/main/docs/security-jars.json)](docs/security-status.md)
[![Rescanned](https://img.shields.io/github/last-commit/Jaturu/omada-controller-builder/main?path=docs%2Fsecurity-status.md&label=rescanned)](docs/security-status.md)
[![Signed](https://img.shields.io/badge/signed-cosign%20keyless-blue)](#verifying-a-published-image)

A Docker image of TP-Link's Omada SDN Controller, built from TP-Link's own Linux release for amd64
and arm64.

Security is the first priority. This project addresses it with:

- **A minimal image.** Built on [Wolfi](https://github.com/wolfi-dev) with no shell and no
  package manager. It runs as the non-root user 508 only and refuses to start as root.
- **A verified source.** TP-Link publishes no signatures or checksums for its downloads. The
  tarball's SHA256 is recorded the first time it is fetched, every build is checked against it,
  and the filename and hash are baked into the image at `/OMADA-VERSION.txt`.
- **Published scan results.** Every build gets an SBOM and is scanned by Grype and Trivy. Every
  release publishes its full vulnerability report, and findings this project can fix open an issue.
- **Signed images.** Cosign keyless signatures tie each image to this repository's release
  workflow. The SBOM and scan reports are attached to the image in the registry.
- **Locked inputs.** Every release ships an apko lock file that pins each package by version and
  checksum.
- **Prompt updates.** New TP-Link releases are discovered and built automatically.

<!-- security-table:start -->
| Image | Part | Critical | High | Medium | Low |
|---|---|---|---|---|---|
| `omada-controller:v6.4.0.57-1` | Jars bundled by TP-Link | 34 | 67 | 41 | 2 |
|  | Base: Wolfi, Java 21 (headless) | 0 | 2 | 3 | 0 |
|  | MongoDB 8.0: not checked by this scan, [see mongodb-wolfi](https://github.com/Jaturu/mongodb-wolfi/blob/main/docs/security-status.md#mongod-80) | - | - | - | - |
| `omada-controller:v6.4.0.57-1-patched` | Jars, vulnerable ones swapped | 0 | 3 | 5 | 0 |
| `ubuntu:24.04 + OpenJDK 21` | Base: Ubuntu 24.04, Java 21 (headless) | 0 | 1 | 71 | 6 |
| `debian:12-slim + Temurin 21` | Base: Debian 12, Java 21 (Temurin JRE) | 3 | 26 | 61 | 11 |
| `cgr.dev/chainguard/jre:latest` | **Base: Java (newest), full JRE** | **0** | **0** | **3** | **0** |
| `mongo:8.0` | Base: MongoDB 8.0 image, mongod not checked | 0 | 8 | 56 | 7 |

Known vulnerabilities for linux/amd64 found by Grype on 2026-12-30. Each CVE counts once. The other rows are stock bases that could stand in for part of this image. Re-scanned weekly and after every release. [Full findings](docs/security-status.md).
<!-- security-table:end -->

## Quick start

**WARNING: never run a pre-release against a production database. Omada's database migrations only
go one way, so once a newer version touches the data there is no going back to an older one.
Before any upgrade, take a backup with the controller's own backup feature. With an external
MongoDB, also take a `mongodump` of the database. With the bundled one, stop the container and
copy its data volume.**

Run a published release with its bundled MongoDB. The controller and its database both live on
one data volume:

```bash
docker run -d --name omada --stop-timeout 120 \
  -v omada-data:/opt/tplink/EAPController/data \
  -p 8043:8043 -p 8088:8088 -p 8843:8843 \
  ghcr.io/jaturu/omada-controller:v6.4.0.57-1
```

Then open `https://localhost:8043/` (self-signed certificate by default). Images are published to GHCR.

To use an external MongoDB instead, set `MONGODB_URI`:

```bash
docker run -d --name omada --stop-timeout 120 \
  -v omada-data:/opt/tplink/EAPController/data \
  -e MONGODB_URI="mongodb://user:pass@mongo-host:27017/omada?authSource=omada" \
  -p 8043:8043 -p 8088:8088 -p 8843:8843 \
  ghcr.io/jaturu/omada-controller:v6.4.0.57-1
```

Before relying on it:

- Pin a tag. Tags are `v<vendor-version>-<build>` for a stable release and
  `beta-<vendor-version>-<build>` for a vendor pre-release, where `<build>` counts this project's
  own builds of that vendor version. There is no `latest` tag on purpose: an Omada upgrade
  migrates the database one way, and a floating tag would let an unplanned restart do that.
- A data volume stays in the mode it was first started in. The entrypoint refuses to start a
  bundled volume with `MONGODB_URI` set, or an external one without it.
- The bundled MongoDB 8.0 needs AVX on amd64 and ARMv8.2-A on arm64. The entrypoint checks
  before starting it and stops with an error on older hardware, where an external MongoDB is
  the way forward. `MONGODB_SKIP_CPU_CHECK=true` skips the check if it is wrong.
- MongoDB takes about half the memory it can see for its cache. Set a memory limit on the
  container, and `MONGODB_CACHE_SIZE_GB` (0.25 or more) to cap the cache below that.
- Omada takes up to a minute to shut down, and the bundled MongoDB stops after it. Docker's
  default 10 second stop timeout cuts that short, hence `--stop-timeout 120`
  (`stop_grace_period` in Compose, `terminationGracePeriodSeconds` in Kubernetes).

See [Running notes](#running-notes) for networking and backups, and [Deploying](#deploying) for
Helm, Kubernetes and Compose.

### Available tags

The release workflow updates this table and the tags in the examples after every release. It
lists the newest build of each Omada version. All
releases including their vulnerability reports are on the
[releases page](https://github.com/Jaturu/omada-controller-builder/releases).

<!-- image-tags:start -->
| Vendor tag | Patched tag | Kind | Omada version | Published |
|---|---|---|---|---|
| [`v6.4.0.57-1`](https://github.com/Jaturu/omada-controller-builder/releases/tag/v6.4.0.57-1) | `v6.4.0.57-1-patched` | Stable | 6.4.0.57 | 2026-12-30 |
| [`v6.4.0.53-2`](https://github.com/Jaturu/omada-controller-builder/releases/tag/v6.4.0.53-2) | `v6.4.0.53-2-patched` | Stable | 6.4.0.53 | 2026-12-29 |
| [`beta-6.4.0.55-1`](https://github.com/Jaturu/omada-controller-builder/releases/tag/beta-6.4.0.55-1) | `beta-6.4.0.55-1-patched` | Pre-release | 6.4.0.55 | 2026-12-25 |
| [`beta-6.4.0.53-1`](https://github.com/Jaturu/omada-controller-builder/releases/tag/beta-6.4.0.53-1) | `beta-6.4.0.53-1-patched` | Pre-release | 6.4.0.53 | 2026-12-15 |
| [`beta-6.4.0.51-1`](https://github.com/Jaturu/omada-controller-builder/releases/tag/beta-6.4.0.51-1) | `beta-6.4.0.51-1-patched` | Pre-release | 6.4.0.51 | 2026-12-14 |
| [`beta-6.4.0.41-6`](https://github.com/Jaturu/omada-controller-builder/releases/tag/beta-6.4.0.41-6) | `beta-6.4.0.41-6-patched` | Pre-release | 6.4.0.41 | 2026-12-07 |
| [`v6.3.0.112-8`](https://github.com/Jaturu/omada-controller-builder/releases/tag/v6.3.0.112-8) | `v6.3.0.112-8-patched` | Stable | 6.3.0.112 | 2026-12-07 |
<!-- image-tags:end -->

## Image lines

Each vendor release is published as two image lines:

- vendor: TP-Link's software exactly as shipped.
- patched: the same software with vulnerable third-party jars (Tomcat, Netty, Spring, Jackson and
  others) swapped for fixed releases, tagged with a `-patched` suffix. TP-Link's own code is
  unchanged.

WARNING: the patched image is built for the maintainer's own testing.
It is not supported by TP-Link or by this project, and must not be used in a production
environment under any circumstances. Use the vendor image for anything that matters.

See [`docs/VULNERABILITIES.md`](docs/VULNERABILITIES.md) for what each line changes, how each is
scanned, and how the swapped lines are tested.

## Verifying a published image

Images are signed keyless through GitHub's OIDC identity, so there is no public key to fetch or
trust. The signature binds the workflow that built the image, including its file path and branch:

```bash
cosign verify \
  --certificate-identity https://github.com/Jaturu/omada-controller-builder/.github/workflows/release.yml@refs/heads/main \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  ghcr.io/jaturu/omada-controller:v6.4.0.57-1
```

Pass that identity exactly rather than a pattern match. A regexp that accepts any workflow in the
repository would also accept one added by a compromised pull request.

Signing is recursive, so the manifest list and every platform manifest inside it carry a
signature. Verifying a single-architecture digest works, which is what an admission controller
resolving a platform digest actually needs.

`/OMADA-VERSION.txt` names the vendor tarball inside an image and the checksum the build verified.
The image has no shell or `cat`, so copy the file out of a stopped container:

```bash
id=$(docker create ghcr.io/jaturu/omada-controller:v6.4.0.57-1)
docker cp "$id:/OMADA-VERSION.txt" - | tar -xO
docker rm "$id" > /dev/null
```

The SBOM and both scan reports are attached to each platform digest as OCI referrers, and ship
again as assets on the corresponding GitHub Release, which needs no tooling to read:

```bash
oras discover --platform linux/amd64 --format tree ghcr.io/jaturu/omada-controller:v6.4.0.57-1
```

What a signature here proves: this exact digest was built and signed by that workflow, on `main`,
in this repository, and the certificate is recorded in Sigstore's public transparency log. What it
does not prove: that the image is free of vulnerabilities, or that TP-Link had anything to do with
it. The scans are a separate claim, and the published reports are a snapshot taken at build
time rather than a live statement, so a later advisory against the same packages will not appear in
them.

## Running notes

- Devices must reach the controller's real address. On a bridge network the controller reports
  its container address, so use host networking, or set each device's Inform URL to the host.
- If you change the management port, publish it on the same port number, or the UI loads blank.
- Back up with the controller's own auto-backup rather than copying the live data directory. The
  entrypoint warns on every start while none is configured.
- Management ports (`MANAGE_HTTP_PORT`, `MANAGE_HTTPS_PORT`, `UPGRADE_HTTPS_PORT`) apply on first
  start only, or with `WEB_CONFIG_OVERRIDE=true`. Portal ports apply on every start.
- Tools that keep a container's old command line across image updates, such as Synology's Docker
  UI or Portainer, can fail with `Could not find or load main class`. Recreate the container.

## Deploying

- **Helm** (primary, recommended): [`helm/omada-controller/`](helm/omada-controller/)
- **Plain Kubernetes manifests** (secondary/example, for users who prefer to avoid Helm):
  [`k8s/`](k8s/)
- **Docker Compose** (secondary/example): [`compose/docker-compose.yml`](compose/docker-compose.yml)

The chart is published as a Helm repository and as a signed OCI artifact:

```bash
helm repo add omada-controller https://jaturu.github.io/omada-controller-builder
helm install omada-controller omada-controller/omada-controller \
  --set image.repository=ghcr.io/jaturu/omada-controller --set image.tag=v6.4.0.57-1
```

Or from the OCI registry:

```bash
helm install omada-controller oci://ghcr.io/jaturu/charts/omada-controller \
  --set image.repository=ghcr.io/jaturu/omada-controller --set image.tag=v6.4.0.57-1
```

The chart has no default image, so always set `image.repository` and `image.tag`. A chart version
bump on main publishes it to both.

All three run the bundled MongoDB by default and support an external one: set
`mongodb.external.uriSecretRef` in the chart, apply the
[`k8s/overlays/external-mongodb`](k8s/overlays/external-mongodb/) overlay, or use
[`compose/docker-compose-external.yml`](compose/docker-compose-external.yml). See
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md#bundled-mongodb) for how the controller reaches
its database.

### Adopting an existing release

The chart can take over a controller already running in the cluster and keep its data, with
values like [`examples/adopt-existing.yaml`](helm/omada-controller/examples/adopt-existing.yaml).
Install it as release `omada-controller`: the StatefulSet, the Service and the selector labels
(`app.kubernetes.io/name`, `app.kubernetes.io/instance`) are then all `omada-controller`. The pod
runs as 508 with `fsGroup: 508`, the owner of existing Omada data.

Kubernetes can't change a StatefulSet's `serviceName` in place. It defaults to the release's full
name. Set `statefulset.serviceName` to the existing one, `""` included, so the StatefulSet can be
upgraded in place. When the claim templates and selector also match, step 2 is not needed.
`ingress.backendPort` picks the Service port the management hosts route to, for example `8043`
with an HTTPS backend annotation, and `ingress.portalBackendPort` does the same for the portal.

1. Take a backup from the controller. List the claims with `kubectl get pvc -n <ns>` and set
   their names in `persistence.data.existingClaim` and `persistence.logs.existingClaim`. With
   both set, the StatefulSet has no `volumeClaimTemplates`.
2. Delete the old StatefulSet with `kubectl delete statefulset omada-controller -n <ns>`.
   Kubernetes does not allow changing a StatefulSet's claim templates or selector in place.
   Deleting it stops the controller and leaves its claims in place.
3. If the Service or ServiceAccount named `omada-controller` was not created by a Helm release of
   that name, mark each one that exists for Helm to adopt:

   ```bash
   kubectl label -n <ns> service/omada-controller serviceaccount/omada-controller \
     app.kubernetes.io/managed-by=Helm
   kubectl annotate -n <ns> service/omada-controller serviceaccount/omada-controller \
     meta.helm.sh/release-name=omada-controller meta.helm.sh/release-namespace=<ns>
   ```

   A kept Service keeps its load balancer address. To pin it, set it in `service.annotations`,
   for example `metallb.io/loadBalancerIPs` for MetalLB, or in `service.loadBalancerIP`.
4. Install the chart:

   ```bash
   helm upgrade --install omada-controller helm/omada-controller -n <ns> \
     -f helm/omada-controller/examples/adopt-existing.yaml
   ```

Without Helm, [`k8s/overlays/adopt-existing`](k8s/overlays/adopt-existing/) does the same with
plain manifests: follow steps 1 and 2, then `kubectl apply -k` the overlay.

`service.extraPorts` adds ports to both the Service and the container. The example adds the
device ports the chart leaves out by default:

| Port | Name | 6.3 | 6.4 |
|---|---|---|---|
| 29811 TCP | manager-v1 | open | closed |
| 29812 TCP | adopt-v1 | open | closed |
| 29813 TCP | upgrade-v1 | open | closed |
| 29814 TCP | manager-v2 | open | open |
| 29815 TCP | transfer-v2 | open | open |
| 29816 TCP | rtty | open | open |
| 19810 UDP | olt-discovery | open | open |

TP-Link removed the v1 listeners in 6.4. They serve devices whose firmware was built for Omada
Controller v4. `omada.properties` still lists the three ports in 6.4 but nothing opens them, and
exposing them has no effect. Remove them from `extraPorts` on 6.4. A device that needs them has to
stay on a 6.3 controller.

## Building locally

Needs git, Docker and jq. melange and apko run from pinned images and there is no Dockerfile.
melange packages the vendor tarball and the Go entrypoint as apks. apko assembles one image per
line from those apks and Wolfi's OpenJDK 21.

Run every command below from a clone of this repository:

```bash
git clone https://github.com/Jaturu/omada-controller-builder.git
cd omada-controller-builder
```

Build the version pinned in `wolfi/omada-controller.yaml`:

```bash
wolfi/build.sh load
```

This builds for x86_64 (`wolfi/build.sh load aarch64` for arm64) and loads
`omada-wolfi:vendor-amd64` and `omada-wolfi:patched-amd64`. It also loads a `-dev` variant of each
(`omada-wolfi:vendor-dev-amd64`) that adds busybox for debugging. Run a local image the same way
as in the quick start.

To build the latest stable release instead, take its version, URL and hash from the signed release
catalog:

```bash
export $(docker run --rm ghcr.io/jaturu/omada-release-watch:latest \
  --refresh --latest --kind stable --platform linux --package tgz --json \
  | jq -r '.records[0] | "OMADA_VERSION=\(.version)", "OMADA_TGZ_URL=\(.download_url)", "OMADA_TGZ_SHA256=\(.sha256)"')
wolfi/build.sh load
```

omada-release-watch verifies the catalog signature before it answers. melange then checks the
download against `OMADA_TGZ_SHA256`.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for how the pieces fit together, and
[its entrypoint section](docs/ARCHITECTURE.md#entrypoint-behavior) for what happens at start.

## CI/CD

`.github/workflows/release.yml` is the only image pipeline. It finds new TP-Link releases through
the sibling `omada-release-watch` tool, and git tags, not the registry, record what has already
been built.

Every image build goes through a build→test→scan→sign→attach→publish pipeline. Each image line
builds both architectures in one pass and is pushed by digest, so nothing is reachable by any tag
until it has passed. Then: a smoke test that boots the controller, SBOM (Syft), vulnerability
scans (Grype + Trivy, reported and never blocking), keyless signing via OIDC (Cosign), SBOM and scan reports
attached to the platform digests (ORAS), and only then a release tag. See
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md#cicd-pipeline) for the full design.

`.github/workflows/rescan.yml` re-scans the newest stable release weekly and after every release.
It updates the badges, the comparison table above Quick start and
[`docs/security-status.md`](docs/security-status.md).

The vendor artifact arrives through a signed chain rather than on trust: the sibling
`omada-release-watch` image is resolved to a digest and its signature verified before it runs, it
verifies the signed release catalog it reads, and the build refuses to start unless that catalog
reported itself verified and supplied a checksum for the tarball.

### Triggering a release-image build (`release.yml`)

One workflow with three modes, selected by how it was triggered (see
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md#releaseyml-specifics) for the reasoning behind
each):

**validate**: builds and scans, then stops. Nothing is promoted, tagged or signed, and the
image remains reachable only by digest. This is what proves an entrypoint or recipe change works before it reaches `main`.
- Automatic: push/merge to `main`. Every merge is built and scanned but not released.
- Manual: `workflow_dispatch` from any branch. On `main` this needs neither `publish` nor
  `pin_version`.
- Manual, to validate a specific version such as a pre-release: `workflow_dispatch` from a branch
  with `pin_version` set, and `pin_kind: pre-release` if applicable.
  ```bash
  gh workflow run release.yml --ref my-branch \
    -f pin_version=6.4.0.41 -f pin_kind=pre-release
  ```

**release**: the real publish path. Always rebuilds the current latest vendor release, whether or
not that version has been built before, so a fix that only changes the image recipe still reaches
a real release.
- Manual, to release the latest stable: `workflow_dispatch` on `main` with `publish` ticked. When
  the latest pre-release is newer than stable, a pinned run for it starts after the stable build.
  ```bash
  gh workflow run release.yml --ref main -f publish=true
  ```
- Manual, to ship one version now: `workflow_dispatch` on `main` with `pin_version` set.
  ```bash
  gh workflow run release.yml --ref main \
    -f pin_version=6.4.0.41 -f pin_kind=pre-release
  ```

**weekly run**: `release.yml` on its schedule, Wednesdays at 11:22 AM US Eastern. GitHub can start it
hours late. The crawler also starts the same run with `new_only` as soon as it publishes a changed
release catalog, and mongodb-wolfi starts it after a new MongoDB 8.0 package. It publishes a TP-Link
release that has no build tag yet, or rebuilds the stable image when a newer MongoDB 8.0 is out.
Otherwise it does nothing. If a version already shipped as a
pre-release has since gone stable, the existing image is retagged rather than rebuilt, since it is
the same artifact at the same digest.

#### Example: build a new pre-release without waiting for the weekly run

1. Find the version in the
   [release list](https://github.com/Jaturu/omada-release-watch/blob/main/docs/releases.md). The
   build needs the catalog to have a checksum for it.
2. Start the run on `main`. This publishes the image.
   ```bash
   gh workflow run release.yml --repo Jaturu/omada-controller-builder --ref main \
     -f pin_version=6.4.0.51 -f pin_kind=pre-release
   ```
   For a stable version use `-f pin_kind=stable`. In the browser, open the Actions tab, pick
   **release**, then **Run workflow** and fill in the same fields.
3. Follow the run.
   ```bash
   gh run list --repo Jaturu/omada-controller-builder --workflow release.yml --limit 1
   gh run watch --repo Jaturu/omada-controller-builder <run id>
   ```

The result is tagged `beta-<version>-<build>` for a pre-release or `v<version>-<build>` for a stable
release, and it appears on the
[releases page](https://github.com/Jaturu/omada-controller-builder/releases).

## Known vulnerabilities

TP-Link bundles several hundred third-party Java libraries with the controller, and many carry
High and Critical advisories that already have fixes upstream. Often the fix is nothing more than
a newer jar. The vendor line reports these findings in every release without holding back for them,
since only TP-Link can fix them.

The patched line shows how many of those findings a library update alone would clear. It is
built for the maintainer's own testing.
It is not supported by TP-Link or by this project, and must not be used in production. Use the
vendor line.

[Compare the vendor and patched findings for the latest release](https://github.com/Jaturu/omada-controller-builder/releases/latest).
The release page summarizes both lines, and the attached `release-report.md` lists every finding.
[`docs/VULNERABILITIES.md`](docs/VULNERABILITIES.md) covers how each line is built and scanned, and
the findings no jar swap can fix.

## Validating changes locally

Python tests run under pytest from the repo root, covering the release report
renderer and `helm template` renders of the chart (skipped without `helm` on PATH). They need
pytest and pyyaml. With uv:

```bash
uvx --with pyyaml pytest
```

[`scripts/validate.sh`](scripts/validate.sh) covers the packaging artifacts that tests can't:
workflow YAML syntax, Helm lint plus renders in both MongoDB modes, a check that the chart's
guards refuse a half-set Secret reference or a bundled database without a data volume, the k8s
Kustomize builds, and `docker compose config` for both Compose files. It needs `python3` with pyyaml, `helm`, `kubectl`
and `docker compose` on PATH. The k8s check runs `kubectl apply --dry-run=client`, which needs a
reachable cluster in the current kubectl context. Everything else runs offline.

[`test/smoke/smoke.sh`](test/smoke/smoke.sh) boots a built image against a throwaway MongoDB
and fails unless the controller starts cleanly. CI runs it on every image line:

```bash
IMAGE=omada-wolfi:vendor-amd64 FIXTURE=test/fixtures/omada-fixture-6.2.14.11.dump test/smoke/smoke.sh
```

[`test/smoke/lifecycle.sh`](test/smoke/lifecycle.sh) runs the setup wizard, a login and a
restart on the same volume. With `MONGO_IMAGE=bundled` it uses the bundled MongoDB and checks it
was shut down cleanly:

```bash
IMAGE=omada-wolfi:vendor-amd64 MONGO_IMAGE=bundled test/smoke/lifecycle.sh
```

Run these before pushing changes to the image, the entrypoint, the chart or the manifests.

## Repo layout

```
wolfi/                     melange recipes (Omada, entrypoint), apko image config, build.sh
image/build/               tarball extraction, jar swap and per-line jar lists
image/entrypoint/          runtime entrypoint, Go, runs as 508 only
helm/omada-controller/     Helm chart (primary deployment artifact)
k8s/                       plain manifests (secondary/example)
compose/                   Docker Compose example
scripts/                   report rendering, scanner wrapper, validation
test/                      pytest suites, report fixtures, smoke test, parity harness
docs/ARCHITECTURE.md       how this project's pieces fit together
docs/VULNERABILITIES.md    the two image lines, their scans, and what no jar swap can fix
docs/DECISIONS.md          why the main design choices were made
.github/workflows/         CI: release.yml (sole image pipeline), rescan.yml (security status)
```

## License

Apache-2.0, covering this project's own packaging code: the melange and apko recipes, the build and entrypoint
scripts, the Helm chart, the manifests, and the tooling and tests. See [`LICENSE`](LICENSE) and
[`NOTICE`](NOTICE).

Images built by this project embed TP-Link's Omada SDN Controller, which is proprietary, is
downloaded from TP-Link at build time rather than redistributed in this repository, and is **not**
covered by Apache-2.0. If you publish images built from this project, you are redistributing that
vendor software and are responsible for complying with TP-Link's terms.

## Trademarks

TP-Link and Omada are trademarks of TP-Link. This project is an independent, community-built
packaging effort and is **not** affiliated with, authorized by, sponsored by, or endorsed by
TP-Link. Those names appear here only to identify the software this project packages.
