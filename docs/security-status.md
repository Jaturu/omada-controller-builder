# Security status

Release `v6.4.0.53-1` is published as `ghcr.io/jaturu/omada-controller:v6.4.0.53-1` and `ghcr.io/jaturu/omada-controller:v6.4.0.53-1-patched`.
Re-scanned 2026-12-25 22:09 UTC against a vulnerability database built 2026-12-24 06:22 UTC.

rescan.yml regenerates this page weekly and after every release from the SBOMs attached to the published images. The release notes are the build-time snapshot and do not change. This page counts every known finding including the reviewed exceptions. The reference images are counted the same way.

A High or Critical finding with a fix opens a GitHub issue when it is in the base or in a jar on the -patched line, unless it is a reviewed exception. The issue closes once a re-scan no longer finds it.

## Compared with other images

All images are scanned for linux/amd64 in one run against the same database.

| Image | Part | Critical | High | Medium | Low |
|---|---|---|---|---|---|
| `omada-controller:v6.4.0.53-1` | Jars bundled by TP-Link | 34 | 67 | 41 | 2 |
|  | Base: Wolfi, Java 21 (headless) | 0 | 3 | 3 | 1 |
|  | MongoDB 8.0: not checked by this scan, [see mongodb-wolfi](https://github.com/Jaturu/mongodb-wolfi/blob/main/docs/security-status.md#mongod-80) | - | - | - | - |
| `omada-controller:v6.4.0.53-1-patched` | Jars, vulnerable ones swapped | 11 | 9 | 6 | 0 |
| `ubuntu:24.04 + OpenJDK 21` | Base: Ubuntu 24.04, Java 21 (headless) | 0 | 1 | 50 | 6 |
| `debian:12-slim + Temurin 21` | Base: Debian 12, Java 21 (Temurin JRE) | 3 | 26 | 61 | 11 |
| `cgr.dev/chainguard/jre:latest` | **Base: Java (newest), full JRE** | **0** | **0** | **3** | **0** |
| `mongo:8.0` | Base: MongoDB 8.0 image, mongod not checked | 0 | 8 | 54 | 7 |

## Base

The Wolfi packages and Java. Both lines share them. `mongod` is in the image too but this scan cannot match it. Its findings are in [mongodb-wolfi](https://github.com/Jaturu/mongodb-wolfi/blob/main/docs/security-status.md#mongod-80).

| CVE | Severity | Packages | Fixed in |
|---|---|---|---|
| CVE-2026-146837 | High | glibc-2.44 2.44-r35, glibc-2.44-locale-posix 2.44-r35, ld-linux-2.44 2.44-r35, libcrypt1-2.44 2.44-r35 | 2.44-r38 |
| CVE-2026-154739 | High | sqlite-libs 3.55.0-r0 | No fix available |
| CVE-2026-154740 | High | sqlite-libs 3.55.0-r0 | No fix available |
| CVE-2026-152923 | Medium | sqlite-libs 3.55.0-r0 | No fix available |
| CVE-2026-154741 | Medium | sqlite-libs 3.55.0-r0 | No fix available |
| CVE-2026-154742 | Medium | sqlite-libs 3.55.0-r0 | No fix available |
| CVE-2026-145112 | Low | glibc-2.44 2.44-r35, glibc-2.44-locale-posix 2.44-r35, ld-linux-2.44 2.44-r35, libcrypt1-2.44 2.44-r35 | 2.44-r37 |
| GHSA-6x5v-fg4j-mr8r | Unknown | glibc-2.44 2.44-r35, glibc-2.44-locale-posix 2.44-r35, ld-linux-2.44 2.44-r35, libcrypt1-2.44 2.44-r35 | 2.44-r38 |
| GHSA-96c9-9hf6-38qm | Unknown | glibc-2.44 2.44-r35, glibc-2.44-locale-posix 2.44-r35, ld-linux-2.44 2.44-r35, libcrypt1-2.44 2.44-r35 | 2.44-r37 |

## Jars on the -patched line

Bundled jars still vulnerable after the swaps. A reviewed exception is listed in `.grype-ignore.yaml` and explained in [VULNERABILITIES.md](VULNERABILITIES.md).

| CVE | Severity | Packages | Fixed in | Reviewed exception |
|---|---|---|---|---|
| CVE-2026-118580 | Critical | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-135281 | Critical | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-135329 | Critical | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-135902 | Critical | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-136767 | Critical | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-136824 | Critical | tomcat-embed-websocket 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-136989 | Critical | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-137115 | Critical | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-138046 | Critical | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-94232 | Critical | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| GHSA-72q8-9rgw-5g6j | Critical | httpclient5 5.6.1 | 5.6.4 |  |
| CVE-2026-132614 | High | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-133868 | High | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-135103 | High | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-136450 | High | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-137599 | High | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| CVE-2026-137918 | High | tomcat-embed-core 11.0.29 | 9.0.125, 10.1.63, 11.0.30 |  |
| GHSA-78wr-2p64-hpwj | High | commons-io 2.8.0 | 2.14.0 | commons-io 2.8.0 embedded inside velocity-engine-core 2.3, no jar to swap. |
| GHSA-j78m-9g88-c867 | High | jjwt-impl 0.12.6 | No fix available |  |
| GHSA-xxph-c9ww-hj94 | High | guava 32.1.0-jre | 33.7.2-android | guava 32 to 33 is a major version move, not swapped. |
| GHSA-3g76-f9xq-8vp6 | Medium | vertx-core 4.5.25 | 4.5.27 |  |
| GHSA-crwc-vw2r-qr6m | Medium | ognl 3.3.4 | 3.4.13 |  |
| GHSA-ghc9-756g-vrcv | Medium | json 20231013 | 20260719 |  |
| GHSA-hjcp-jmpx-g3qm | Medium | httpclient5 5.6.1 | 5.6.3 |  |
| GHSA-qv9r-c865-cp47 | Medium | log4j-api 2.25.4 | 2.25.5 |  |
| GHSA-w33c-445m-f8w7 | Medium | okio 2.8.0 | 3.4.0 |  |

## Jars on the vendor line

TP-Link's jars as shipped: 34 Critical, 67 High, 41 Medium, 2 Low. Each one is listed in the [release notes](https://github.com/Jaturu/omada-controller-builder/releases/tag/v6.4.0.53-1).
