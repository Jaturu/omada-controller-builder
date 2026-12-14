# Security status

Release `v6.3.0.112-8` is published as `ghcr.io/jaturu/omada-controller:v6.3.0.112-8` and `ghcr.io/jaturu/omada-controller:v6.3.0.112-8-patched`.
Re-scanned 2026-12-14 17:04 UTC against a vulnerability database built 2026-12-13 06:22 UTC.

rescan.yml regenerates this page weekly and after every release from the SBOMs attached to the published images. The release notes are the build-time snapshot and do not change. This page counts every known finding including the ones the release gates allow. The reference images are counted the same way.

A High or Critical base finding with a fix opens a GitHub issue. The issue closes once a re-scan no longer finds it.

## Compared with other images

All images are scanned for linux/amd64 in one run against the same database.

**The base this project builds including MongoDB 8.0 has no known vulnerabilities as of the time it was scanned.** Every stock base below carries only part of that stack and still has findings.

| Image | Part | Critical | High | Medium | Low |
|---|---|---|---|---|---|
| `omada-controller:v6.3.0.112-8` | Jars bundled by TP-Link | 21 | 69 | 57 | 6 |
|  | **Base: Wolfi, Java 21 (headless), MongoDB 8.0** | **0** | **0** | **0** | **0** |
| `omada-controller:v6.3.0.112-8-patched` | Jars, vulnerable ones swapped | 3 | 4 | 11 | 2 |
| `ubuntu:24.04 + OpenJDK 21` | Base: Ubuntu 24.04, Java 21 (headless) | 0 | 1 | 42 | 6 |
| `debian:12-slim + Temurin 21` | Base: Debian 12, Java 21 (Temurin JRE) | 1 | 38 | 67 | 13 |
| `cgr.dev/chainguard/jre:latest` | Base: Java (newest), full JRE | 0 | 0 | 3 | 0 |
| `mongo:8.0` | Base: MongoDB 8.0 | 0 | 4 | 69 | 5 |

## Base

The Wolfi packages, Java and MongoDB. Both lines share them.

| CVE | Severity | Packages | Fixed in |
|---|---|---|---|
| GO-2026-7037 | Unknown | stdlib go1.27.4 | 1.26.12, 1.27.5 |
| GO-2026-7038 | Unknown | stdlib go1.27.4 | 1.27.5 |
| GO-2026-7039 | Unknown | stdlib go1.27.4 | 1.26.12, 1.27.5 |
| GO-2026-7049 | Unknown | stdlib go1.27.4 | 1.26.12, 1.27.5 |
| GO-2026-7051 | Unknown | stdlib go1.27.4 | 1.27.5 |
| GO-2026-7052 | Unknown | stdlib go1.27.4 | 1.27.5 |

## Jars on the -patched line

Bundled jars still vulnerable after the swaps. A reviewed exception is listed in `.grype-ignore.yaml` and explained in [VULNERABILITIES.md](VULNERABILITIES.md).

| CVE | Severity | Packages | Fixed in | Reviewed exception |
|---|---|---|---|---|
| CVE-2026-133325 | Critical | tomcat-embed-core 10.1.62 | No fix available | Tomcat 10.1.62 and 11.0.29: no release fixes the older advisories without this one. Recheck at every vendor release. |
| GHSA-j9f9-w8pj-32f8 | Critical | spring-webmvc 6.2.19 | No fix available |  |
| GHSA-pc63-qcmh-9cmg | Critical | spring-webmvc 6.2.19 | No fix available |  |
| GHSA-5whc-4q84-fj73 | High | spring-data-mongodb 4.4.2 | No fix available |  |
| GHSA-78wr-2p64-hpwj | High | commons-io 2.8.0 | 2.14.0 | commons-io 2.8.0 embedded inside velocity-engine-core 2.3, no jar to swap. |
| GHSA-x96m-rh44-vgv8 | High | shiro-core 1.13.0 | 2.2.1 | shiro-core, 6.3 only: the fix is Shiro 2, which TP-Link's code cannot run on (NoSuchMethodError at startup). Needs a vendor release. |
| GHSA-xxph-c9ww-hj94 | High | guava 32.1.0-jre | 33.7.2-android | guava 32 to 33 is a major version move, not swapped. |
| GHSA-549f-4rpc-3rw9 | Medium | spring-web 6.2.19 | No fix available |  |
| GHSA-c244-p6m5-vqj6 | Medium | shiro-spring 1.13.0 | 2.1.0 |  |
| GHSA-c6r4-qjmw-cvj2 | Medium | shiro-web 1.13.0 | 2.2.0 |  |
| GHSA-crwc-vw2r-qr6m | Medium | ognl 3.3.4 | 3.4.13 |  |
| GHSA-fcvm-3cpj-f9qx | Medium | shiro-core 1.13.0 | 2.2.0 |  |
| GHSA-ggg2-9786-hwc8 | Medium | spring-boot-autoconfigure 3.5.14 | 3.5.15 |  |
| GHSA-ghc9-756g-vrcv | Medium | json 20231013 | 20260719 |  |
| GHSA-hc43-m36c-8v33 | Medium | spring-data-mongodb 4.4.2 | No fix available |  |
| GHSA-hjcp-jmpx-g3qm | Medium | httpclient5 5.4.4 | 5.6.3 |  |
| GHSA-qv9r-c865-cp47 | Medium | log4j-api 2.25.4 | 2.25.5 |  |
| GHSA-w33c-445m-f8w7 | Medium | okio 2.8.0 | 3.4.0 |  |
| GHSA-c4qc-4q9p-m9q9 | Low | shiro-core 1.13.0 | 2.1.0 |  |
| GHSA-m8g6-vrr2-x7ff | Low | shiro-core 1.13.0, shiro-web 1.13.0 | 3.0.0 |  |

## Jars on the vendor line

TP-Link's jars as shipped: 21 Critical, 69 High, 57 Medium, 6 Low. Each one is listed in the [release notes](https://github.com/Jaturu/omada-controller-builder/releases/tag/v6.3.0.112-8).
