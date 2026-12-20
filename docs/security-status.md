# Security status

Release `v6.4.0.53-1` is published as `ghcr.io/jaturu/omada-controller:v6.4.0.53-1` and `ghcr.io/jaturu/omada-controller:v6.4.0.53-1-patched`.
Re-scanned 2026-12-17 13:20 UTC against a vulnerability database built 2026-12-16 06:19 UTC.

rescan.yml regenerates this page weekly and after every release from the SBOMs attached to the published images. The release notes are the build-time snapshot and do not change. This page counts every known finding including the ones the release gates allow. The reference images are counted the same way.

A High or Critical base finding with a fix opens a GitHub issue. The issue closes once a re-scan no longer finds it.

## Compared with other images

All images are scanned for linux/amd64 in one run against the same database.

**The Wolfi and Java base this project builds has no known vulnerabilities as of the time it was scanned.** Every stock base below still has findings.

| Image | Part | Critical | High | Medium | Low |
|---|---|---|---|---|---|
| `omada-controller:v6.4.0.53-1` | Jars bundled by TP-Link | 22 | 57 | 41 | 2 |
|  | **Base: Wolfi, Java 21 (headless)** | **0** | **0** | **0** | **0** |
|  | MongoDB 8.0: not checked by this scan, [see mongodb-wolfi](https://github.com/Jaturu/mongodb-wolfi/blob/main/docs/security-status.md#mongod-80) | - | - | - | - |
| `omada-controller:v6.4.0.53-1-patched` | Jars, vulnerable ones swapped | 1 | 2 | 6 | 0 |
| `ubuntu:24.04 + OpenJDK 21` | Base: Ubuntu 24.04, Java 21 (headless) | 0 | 0 | 32 | 6 |
| `debian:12-slim + Temurin 21` | Base: Debian 12, Java 21 (Temurin JRE) | 1 | 39 | 67 | 13 |
| `cgr.dev/chainguard/jre:latest` | Base: Java (newest), full JRE | 0 | 0 | 3 | 0 |
| `mongo:8.0` | Base: MongoDB 8.0 image, mongod not checked | 0 | 7 | 43 | 6 |

## Base

The Wolfi packages and Java. Both lines share them. `mongod` is in the image too but this scan cannot match it. Its findings are in [mongodb-wolfi](https://github.com/Jaturu/mongodb-wolfi/blob/main/docs/security-status.md#mongod-80).

None.

## Jars on the -patched line

Bundled jars still vulnerable after the swaps. A reviewed exception is listed in `.grype-ignore.yaml` and explained in [VULNERABILITIES.md](VULNERABILITIES.md).

| CVE | Severity | Packages | Fixed in | Reviewed exception |
|---|---|---|---|---|
| CVE-2026-133325 | Critical | tomcat-embed-core 11.0.29 | No fix available | Tomcat 10.1.62 and 11.0.29: no release fixes the older advisories without this one. Recheck at every vendor release. |
| GHSA-78wr-2p64-hpwj | High | commons-io 2.8.0 | 2.14.0 | commons-io 2.8.0 embedded inside velocity-engine-core 2.3, no jar to swap. |
| GHSA-xxph-c9ww-hj94 | High | guava 32.1.0-jre | 33.7.2-android | guava 32 to 33 is a major version move, not swapped. |
| GHSA-3g76-f9xq-8vp6 | Medium | vertx-core 4.5.25 | 4.5.27 |  |
| GHSA-crwc-vw2r-qr6m | Medium | ognl 3.3.4 | 3.4.13 |  |
| GHSA-ghc9-756g-vrcv | Medium | json 20231013 | 20260719 |  |
| GHSA-hjcp-jmpx-g3qm | Medium | httpclient5 5.6.1 | 5.6.3 |  |
| GHSA-qv9r-c865-cp47 | Medium | log4j-api 2.25.4 | 2.25.5 |  |
| GHSA-w33c-445m-f8w7 | Medium | okio 2.8.0 | 3.4.0 |  |

## Jars on the vendor line

TP-Link's jars as shipped: 22 Critical, 57 High, 41 Medium, 2 Low. Each one is listed in the [release notes](https://github.com/Jaturu/omada-controller-builder/releases/tag/v6.4.0.53-1).
