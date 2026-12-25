# Architecture

This document describes how this project's pieces fit together as currently implemented.

## Image composition

Built on Wolfi with melange and apko, in two steps, with no Dockerfile. `wolfi/build.sh` runs
both from pinned melange and apko images, locally and in CI.

- **apks** (melange, one build per architecture on a native runner):
  - `wolfi/omada-controller.yaml` fetches the vendor's generic Linux tarball, checks its SHA256,
    and unpacks it with `image/build/install.sh`. It also carries `/OMADA-VERSION.txt`, and
    `LICENSE` and `NOTICE`. The vendor's own `install.sh` inside the
    tarball is not run: it prompts, registers init links and starts the service. A copy of the
    tree then goes through `image/build/patch-jars.sh`, which replaces listed third-party jars in
    `lib/`. The vendor loads `lib/*` as a wildcard classpath, so a replaced jar needs no other
    change. Files that differ go into the subpackages `omada-controller-vendor` and
    `omada-controller-patched`, the rest stays in `omada-controller`. A failed swap marks the
    patched subpackage, and that line is left out rather than failing the vendor line, see
    [`VULNERABILITIES.md`](VULNERABILITIES.md).
  - `wolfi/omada-entrypoint.yaml` runs the entrypoint's Go tests and builds it as a static
    binary, `/usr/bin/omada-entrypoint`.
- **images** (apko, one per line): `wolfi/omada-controller.apko.yaml` installs `omada-controller`,
  the line's own package, the entrypoint and `mongod-8.0`, plus their dependencies such as
  `openjdk-21-jre-headless`. There is no shell, no busybox and no package manager. A local build
  also makes a `<line>-dev` image with busybox for a shell to debug with. It is never published.
  apko writes a lock file that pins every package by version and checksum.

Wolfi is a rolling distribution, so a rebuild picks up patched packages and two builds of one
vendor version are not byte-identical. Each release carries its lines' lock files as
`<line>.apko.lock.json`. The Omada and entrypoint apks they name are built in the same run and
are not published.

apko installs every file as root whatever owner the apk records, so `wolfi/build.sh` adds one
apko `paths` entry per file of the Omada package, with owner 508 and the mode the apk recorded.

melange dates every file it packages with `SOURCE_DATE_EPOCH`, or 1970 without it. `wolfi/build.sh`
sets it to the vendor's build time from the tarball name, and fails if an apk still holds a file
dated 1970.

The tarball carries no package metadata, so `install.sh` reads the version from `bin/control.sh`
and refuses to build when the tarball's top-level directory name disagrees with it.

### Bundled MongoDB

TP-Link's installer runs a local `mongod` next to the controller, and this image does the same by
default. The `mongod-8.0` apk comes from this project's sibling Wolfi MongoDB build
(`https://jaturu.github.io/mongodb-wolfi`, signed, key in the apko config), installed at
`/usr/bin/mongod` with `bin/mongod` linked to it. The database lives in `data/db`, on the same volume as the rest of the controller's data.

The app would normally start `bin/mongod` itself, but it does that through `sh`, which the image
does not have. The entrypoint starts `mongod` instead and points the app at it the same way as an
external database (see step 4 below). `mongod` listens on `127.0.0.1:27217`, the vendor's own
port, so nothing outside the container reaches it.

Bundling makes `mongod` part of every controller image. The image scans cannot match it, so its
findings are tracked in mongodb-wolfi. A new MongoDB 8.0 package starts a new build of the stable image. Setting
`MONGODB_URI` switches to an external MongoDB, and the bundled one then never starts.

### Platform notes

`webp-imageio-0.1.6.jar` carries native WebP code for x86-64 Linux but not arm64. Startup, login
and upgrades work on arm64, but an image upload that needs WebP may fail there. All other
bundled native code (Netty epoll, grpc-netty-shaded, JNA) covers both architectures.

### Image identity

`wolfi/omada-controller.apko.yaml` sets static OCI annotations (`org.opencontainers.image.title`,
`.vendor`, `.licenses`, `.source`) declaring that this is a community build packaging TP-Link's
software, not a TP-Link build. They live in the apko config rather than in the workflow so a
local build carries them too, and so they survive a CI platform change unchanged.

Two different versions describe an image and should not be confused. The vendor's Omada version
is what the image runs, and it is baked in at `/OMADA-VERSION.txt` alongside the tarball filename
and hash. This project's own version, the version of the packaging that produced the image, is
kept in the root `VERSION` file and stamped as
`io.github.jaturu.omada-controller-builder.version`, next to `.line` for the image line. This is what gives the trailing counter in a
`v<vendor-version>-<build>` tag some meaning: the counter says a rebuild happened, the label says
which packaging produced it. Bumping `VERSION` is a manual step.

`LICENSE` and `NOTICE` are copied into the image under `/opt/omada-controller-builder/`. Apache-2.0
expects NOTICE to travel with a distribution, and a published image is one. Labels travel with the image everywhere a tag does not: pulls by digest, scanner
output, SBOMs, and admission controllers all see them, which is why the disclaiming lives here
rather than only in the image name or registry description.

## Entrypoint behavior

`image/entrypoint/` is a small Go program, built by melange into `/usr/bin/omada-entrypoint`. The
image has no shell, so nothing here can be a script. In order, it:

1. **Refuses root.** The image runs as `508:508`, set in the image config, and the entrypoint
   exits if started as uid 0. `PUID`, `PGID` and `ROOTLESS` from older deployments are ignored
   with a warning.
2. **Checks the volumes.** `data`, `logs` and `properties` must be writable by the running user,
   and `/tmp` too. It never changes ownership. A fresh volume inherits the image's 508 ownership,
   and Kubernetes `fsGroup: 508` covers volumes that start out owned by someone else.
3. **Reconciles property files.** It restores vendor default property files and `data/html` onto
   a fresh volume, never over a file that exists. `MANAGE_HTTP_PORT`, `MANAGE_HTTPS_PORT` and
   `UPGRADE_HTTPS_PORT` apply on first boot or with `WEB_CONFIG_OVERRIDE=true`.
   `PORTAL_HTTP_PORT` and `PORTAL_HTTPS_PORT` apply every start.
4. **Picks the database and writes its config.** MongoDB is reached through the vendor's
   distributed-cluster mechanism, in both
   modes. With `MONGODB_URI` set, it is checked, redacted before logging, and written to
   `data/cluster/omada-external-mongo.properties`. `OMADA_CLUSTER_NODE_ID` defaults to `node1`.
   Without it, the file is `data/cluster/omada-bundled-mongo.properties` and points at the
   bundled `mongod`. Cluster files are `0600` on every start. A single-node "cluster of one" is
   vendor-supported. A volume never switches modes on its own: an external cluster file with no
   `MONGODB_URI`, or a bundled database in `data/db` with one, stops the start with an error
   instead of bringing up an empty controller. `omada.properties` has no URI setting. The
   cluster file sets `omada.cluster.mode=distributed`, `...distributed.mongo.mode=external`,
   the node list and the URI. In that mode the vendor's `cluster_control.sh` only checks that
   the node is listed and the URI is set, so a single node is a supported shape.
5. **Guards the version.** It refuses to start if the image's Omada version is older than the last
   version that ran against this data, since schema migrations only go one way. It also
   enforces the vendor's own stepping stone: 6.4 and later refuse data that never ran 6.3,
   matching the check in the vendor tarball's installer. The 6.4 release notes name 6.0 as the
   minimum, but the installer code is stricter.
6. **Refreshes the web UI's pages.** It copies the HTML pages out of `lib/omada-web-*.jar` into
   `/tmp/omada-web-pages.jar`, about 250 KB, which goes first on the classpath. The app sends a
   page's jar date as `Last-Modified` and answers 304 to any copy cached later. With the vendor
   jar's date, a browser could keep another version's page and ask for scripts that no longer
   exist. A fixed date in the image cannot prevent this, because an older Omada version may come
   from an image built later. If the copy fails it logs a warning and starts anyway.
7. **Starts the JVM.** It records the version as started, changes to `lib/` and runs `java` with
   `OmadaLinuxMain`. The app resolves `../properties/log4j2.properties` and `../logs/server.log`
   against its working directory, matching the `-cwd` the vendor's `control.sh` passes, so the
   image's `work-dir` is `lib/` as well. On `SIGTERM`, Spring's shutdown hook unsubscribes the
   monitors, flushes active sites to cache and closes the thread pools, waiting up to a minute
   on them (exit code 143). The hook logs to `server.log`, not the container's stdout.
   - External MongoDB: the entrypoint replaces itself with `java`, so Java is PID 1 and gets
     `SIGTERM` directly.
   - Bundled MongoDB: the entrypoint first checks `/proc/cpuinfo` for AVX (amd64) or an
     ARMv8.2-A feature (arm64), which MongoDB 8 needs, unless `MONGODB_SKIP_CPU_CHECK=true`.
     `MONGODB_CACHE_SIZE_GB` becomes `--wiredTigerCacheSizeGB`.
     The entrypoint stays PID 1 and runs `mongod` and `java` as children. It
     starts `mongod` (log in `logs/mongod.log`), waits for its port, then starts `java`. On
     `SIGTERM` it stops `java` first (90 seconds before `SIGKILL`), then `mongod` (30 seconds).
     If either child exits, it stops the other and exits.
   Give the container a stop timeout of about two minutes. Docker's default of 10 seconds kills
   both before they finish. MongoDB's journal recovers from that, but a clean stop is better.

The vendor's `control.sh` and jsvc are not used. jsvc exists to start as root and drop
privileges, which this image never needs.

UID/GID **508 is mandatory** and must never change: existing external deployments store their data
owned by 508, so a different runtime UID would leave that data unreadable after migrating onto this
image.

Ownership model: the tarball is extracted without its archive owners, `image/build/install.sh`
makes the tree group-writable, never world-writable, and apko creates the `omada` user and group
(508) and gives them every file of the tree.

**Health check**: the login page on the management HTTPS port (self-signed cert by default). No
cheap dedicated health endpoint exists, so the login page is the pragmatic choice. Kubernetes
probes request it directly. With no curl in the image, Compose runs
`omada-entrypoint healthcheck`, which requests the port set in `omada.properties` and succeeds on
any status below 400. OCI images carry no health check of their own, so a bare `docker run`
reports none.

**Not implemented yet**: TLS certificate import and dedicated heap size variables
(`_JAVA_OPTIONS` covers this).

**Container stop timeout**: the Helm chart, the Kubernetes manifests and the default Compose file
allow 120 seconds, enough for the JVM and then the bundled MongoDB to stop. The external Compose
example allows 70, enough for the JVM alone.

## CI/CD pipeline

One workflow, [`.github/workflows/release.yml`](../.github/workflows/release.yml), in twelve jobs:
`resolve`, `apks`, `build`, `smoke`, `lifecycle`, `scan`, `gate`, `publish`, `held`, `followup`,
`retag` and `readme`.

A push to `main` that touches only `helm/`, `k8s/`, `compose/`, `docs/`, Markdown files, the
pytest suites (`test/test_*.py`) or the rescan files does not
start it, since none of those go into the image.
[`source-scan.yml`](../.github/workflows/source-scan.yml) runs the same Trivy secret and
misconfiguration scan of the source tree on those pushes.

[`rescan.yml`](../.github/workflows/rescan.yml) runs weekly and after each successful release. It
re-scans the SBOMs attached to the newest stable release with Grype. It also builds and scans the
reference images in `scripts/reference-images.sh`. Then `scripts/rescan_status.py` rewrites
`docs/security-status.md`, the badge files and the README comparison table in one commit through
the Actions token. A High or Critical finding with a fix opens an issue: one per CVE in the base,
one per library for the jars on the patched line. Trivy also scans the patched line there, for the
issues only. A later re-scan closes an issue once the finding is gone. It never blocks anything.

Renaming that file breaks signature verification. The keyless certificate binds the workflow path
and ref, so the public verification identity is
`https://github.com/<owner>/<repo>/.github/workflows/release.yml@refs/heads/main`, and consumers
pin that string. The workflow verifies its own signature before tagging, so a rename fails loudly
in CI rather than silently shipping unverifiable images.

### Chain of custody for the vendor artifact

TP-Link publishes no signatures and no checksums for its own downloads. This is the chain that
replaces that, and every link is checked rather than assumed:

1. `crane digest` resolves the sibling `omada-release-watch` image tag to a digest, and `cosign
   verify` checks that digest against a pinned certificate identity. Verifying a tag and then
   running the tag would leave a window for the tag to move in between, so the digest is what runs.
2. That image reads a signed release catalog and verifies the signature on load. The workflow
   refuses to continue unless it reports `verification == "verified"`, so the check does not rest
   on merely never passing an opt-out flag.
3. The resolver returns the vendor tarball URL and its recorded SHA256. A missing version, kind,
   URL or hash is a hard failure, because building anyway would download whatever the URL happens
   to serve, unverified.
4. `image/build/install.sh` verifies the download against that hash before unpacking, and bakes the
   filename and a recomputed hash into the image at `/OMADA-VERSION.txt`.

The identity is pinned exactly rather than matched by pattern. That is stricter than a regexp form
and is deliberate: it is what consumers verify against.

### Stages, per build

`apks` runs melange once per architecture, each on a native GitHub runner, so nothing is
emulated. It packages the vendor tarball as three apks, a shared one and one per line (see
[`VULNERABILITIES.md`](VULNERABILITIES.md#how-the-lines-are-packaged)), plus the entrypoint, and uploads
them as a run artifact. The split keeps that artifact to one copy of the controller per
architecture. A throwaway signing key made in the job signs them: they are an input to the image
build and are never published.

`build` downloads both architectures' apks and runs apko for each line. apko locks the package
set, builds a multi-arch index, and pushes it to a registry that runs inside the job. `crane copy`
then pushes each index to GHCR by digest, untagged, so nothing is reachable by any tag. A
patched build that fails, for example because a new vendor release ships jars its list does not
name, leaves that line out of the run. The vendor line still goes ahead. The lock files and SBOMs
are kept as a run artifact for the release.

`smoke` boots each line's amd64 image with `test/smoke/smoke.sh`. `lifecycle` runs
`test/smoke/lifecycle.sh` on both architectures on the bundled MongoDB: the setup
wizard, a login, and a graceful restart on the same volume, failing if `mongod` reports an
unclean shutdown. It reports only, the gate does not read it. `scan` runs per line and per
platform: a Syft SBOM, then Grype and Trivy, each with the line's own policy (see
[`VULNERABILITIES.md`](VULNERABILITIES.md)). Findings are reported and never fail the job. A
scanner that cannot run does. Both scanners read the SBOM rather than the image.
An image scan in Trivy skips files that an installed package owns, and the Omada apk owns every
jar, so it would miss them all. The SBOM and both scan reports are then attached to the platform
digest as OCI referrers (ORAS). The source scan (Trivy `secret,misconfig`) runs once, on
the vendor amd64 leg, and fails it on a High or Critical result. Every leg records a verdict and uploads its reports even when it fails, so a
failure leaves something to read.

`gate` reads the verdicts and decides which lines publish. The vendor line must pass, or nothing
publishes. A line passes when it was built, passed its smoke test and was scanned on every platform,
whatever the scans found. The run summary has a table of every line's result, including whether
patched has a finding the vendor image lacks (`scripts/compare_findings.py`).

`publish` records SLSA build provenance for each passing index with GitHub's attestation action,
stored next to the image on GHCR. It signs each passing index with `--recursive` so platform digests carry signatures too,
and verifies those signatures before anything is tagged. Everything up to this point is
digest-scoped, so a failure leaves no release behind and the run is safe to retry.

Only after that does publishing begin: claim the release number as a git tag, promote each line's
digest to its tag on GHCR, and publish one release report covering every line. `held` then fails the run if the
patched line was held back, so a blocked patched release is visible without delaying the vendor
one. The release also carries each line's apko lock file as `<line>.apko.lock.json`.

After a release or a promotion on `main`, `readme` rewrites the README's tag table and the tags in
its examples from the releases and the registry's tags, with `scripts/readme_tags.py`, and commits
the result through the contents API. That commit is signed by GitHub and starts no workflow.

### Ordering and safety rules worth preserving

The release number is claimed in git *before* the image is tagged. The reverse order can strand a
published image with no tag, after which every retry recomputes the same number, is refused, and
blocks all further releases.

Release tags are immutable. Before tagging, the workflow asks the registry whether the tag already
exists and refuses to overwrite it. A rate limit, a 5xx or a DNS failure must not read as "the tag
is free", so only a genuine not-found counts as absent.

Images are signed `--recursive`, because automation resolves a platform digest and a signature
on the index alone is invisible to it, which would make an admission controller reject every
image.

There is no `latest` tag, deliberately. An Omada upgrade migrates the MongoDB data one way and
cannot be reversed, so a floating tag would let an unplanned container restart perform that
migration. The entrypoint's version guard blocks downgrades but allows upgrades, which is exactly
the case a floating tag would walk into.

### `release.yml` specifics

Three modes, selected by trigger rather than by a flag someone has to remember to pass. One step
computes a `publish` decision that every publishing step reads, so adding a trigger is a change in
one place rather than at each guarded step.

- **validate**: a push to `main`, a `workflow_dispatch` from any branch other than `main`, or one
  on `main` without `publish` or `pin_version`. Merges are built and scanned on every push but
  released only on purpose, so a day of merges does not pile up release numbers. Builds, tests and scans like a release, then stops, leaving the index
  reachable only by digest.
  Never promoted, tagged or signed. This is what catches a broken entrypoint, melange or apko
  recipe, or `install.sh` change before it reaches `main`, and with a pin it can validate a chosen
  version, such as a pre-release, on a branch.
- **pinned release**: a `workflow_dispatch` on `main` with `pin_version` set. Builds exactly that
  version and publishes it like a release. This is how a pre-release ships on demand, and it is the
  run the other two modes start when a pre-release also needs building.
- **release**: a `workflow_dispatch` on `main` with `publish` ticked. Always rebuilds the latest
  stable vendor release, whether or not that version has been built before. This is how a fix that
  changes only the image recipe reaches a real release without waiting for the vendor to ship
  anything. When the catalog's latest pre-release is newer than stable, a pinned
  release run for it follows, so the recipe change reaches the beta too.
- **weekly run**: the workflow's own schedule, or a `workflow_dispatch` on `main` with `new_only`
  ticked, which the crawler sends after it publishes a changed catalog and mongodb-wolfi after it
  publishes a new `mongod-8.0`. Publishes, but skips a version that already has a build tag. The
  exception is the stable image: `scripts/mongod_behind.py` compares the `mongod-8.0` in its lock
  file with the package index, and a newer one gives the same vendor version a new build number. Stable and pre-release are resolved as separate
  queries, stable first, and one run builds at most one of them. When stable was built and a newer
  pre-release has no build yet, a pinned release run for the pre-release follows. Pre-release version numbers can sort above
  stable ones, so a single cross-kind latest could keep returning the pre-release. A pre-release whose
  catalog record carries no checksum yet is skipped, not failed, since the catalog may hash it
  later and a stable build must never wait on it. If a version already shipped as a pre-release
  has since gone stable, the `retag` job promotes it instead of rebuilding: same vendor artifact,
  same digest, so tags move onto the existing image and no new signature is needed, since
  signatures bind the digest. The promoted digest's signature is verified before the stable tag
  points at it.

Version selection is always delegated to `omada-release-watch`, never re-derived here. That tool
has dedicated, tested logic for what counts as latest.

### Tag scheme

Git tags are the single source of truth for whether a version has been built, not the registry. A
build's tag is `v<version>-<build>`, or `beta-<version>-<build>` for a vendor pre-release, where
`<build>` counts *this project's* builds of that vendor version, not anything the vendor publishes.
That is what lets a recipe-only rebuild of an already-shipped version get a fresh, non-colliding
tag instead of being treated as nothing to do. The workflow creates and pushes that tag, and the
next scheduled run reads it back to decide whether there is anything to build.

Git tags rather than the registry because there is no registry round-trip, no OCI label parsing,
and this repo is the only writer of these tags either way.

One git tag covers every image line of a build. The registry carries the line as a suffix:
`v<version>-<build>` for vendor and `-patched` after it for the other line. The build-number count only reads tags ending in a number, so the suffixes never affect it.
Promoting a pre-release to stable promotes every line the pre-release published.

### Platform constraints this design works around

A tag pushed with the Actions token does not trigger workflows. That is deliberate on the
platform's side, to stop a workflow from triggering itself, and it is why the numbered image has to
be published in the same run that computes and claims its tag. Splitting "compute the tag" and
"publish the image" into two runs chained by the tag push does not work: the second run never
fires.

The workflow has no `pull_request` trigger. A branch is validated with a `workflow_dispatch` run
on it, and a pull request starts no build.

### Release reports

Each release publishes what its scans found. `scripts/release-notes.sh` runs
`scripts/render_release_report.py` twice per published line. The release page gets a summary:
per-platform finding counts, the reviewed exceptions, and for the vendor line a count of
TP-Link's bundled-jar findings. Every finding goes into
`release-report.md`, attached with the raw JSON as release assets named `<line>.<file>`. The full
report lists each finding once per line, with a Platforms column only where amd64 and arm64
differ. That is permanent and browsable with no tooling, which run artifacts and registry
attachments are not.

GitHub caps a release body at 125,000 characters, and publishing a page near that size failed
with server errors. The summary is a few KB per line. The `gate` job renders it before anything
is signed and fails the run over 100,000 characters, while nothing has been published yet.
`scripts/publish-release.sh` retries server errors and finishes a release an earlier attempt half
created. The pipeline's own writes, the release tag and the README commit, use the Actions
token, so they never start another build. The one run it starts on purpose is `followup`.

Scanner-supplied text is escaped before it reaches the rendered page. Package names describe
whatever is installed in the image, so they are treated as untrusted.

The report step is non-blocking. By the time it runs the image is promoted, signed and tagged, so
failing the run would not undo anything and a retry would build a different release.

### Scanners

Syft, Grype and Trivy run from `ghcr.io/jaturu/scanners`, an image with all three tools and the
scanner databases baked in and rebuilt nightly, through `scripts/scan.sh`. Each scan job resolves
the floating tag to a digest once, so every tool in the job comes from one image and every scan
uses the same databases. This project uses the `latest` variant, not `slim`: `slim` omits Trivy's
Java DB, and Trivy refuses to scan the vendor jars without it.

### Scan suppressions

`.trivyignore.yaml` suppresses two findings on the k8s base StatefulSet and one
(`readOnlyRootFilesystem`) on the Helm chart's. No `expired_at` is set, so
these do not re-surface on their own. Worth revisiting: evaluating `readOnlyRootFilesystem`, which
is untested. Vulnerability findings are handled per image line,
see [`VULNERABILITIES.md`](VULNERABILITIES.md).

## Deployment shape (Helm chart)

See [`helm/omada-controller/`](../helm/omada-controller/). Summary of the design:

- **StatefulSet**, not Deployment, `replicas: 1`: a stateful singleton, not horizontally
  scalable (vendor doesn't support clustering for this deployment model).
- **Non-root only**: the pod runs as 508:508 with `fsGroup: 508`, no capabilities and
  `allowPrivilegeEscalation: false`.
- **Dual probe strategy**: a generous `startupProbe` (first-run DB init is slow) against the
  HTTPS login page, then readiness without liveness once startup succeeds (avoids
  restart-looping a slow-but-healthy instance while still pulling a stuck pod out of Service
  endpoints).
- **Bundled MongoDB by default**: the database lives on the data volume, so the chart refuses
  to render with `persistence.data` disabled. `mongodb.external.uriSecretRef` switches to an
  external MongoDB, with the URI read from a Kubernetes Secret, never a plain value.
- **Existing claims**: `persistence.data.existingClaim` and `persistence.logs.existingClaim`
  mount claims that already exist in place of the claim templates, so the chart can take over
  a running controller's volumes. The bundled-MongoDB guard counts an existing data claim.
- **Dual ingress host lists**: `managementHosts` and `portalHosts` configured separately (same
  Service, different logical audiences).
- **Extensibility hooks**: extra env vars, extra volumes/mounts, init containers, an
  extra-manifests mechanism, so users can adapt to their own TLS/secret conventions without
  forking the chart.

Plain Kubernetes manifests in `k8s/` are a secondary/example artifact for users who prefer to
avoid Helm, kept as a base + overlay example, not a fully-featured parallel implementation.
