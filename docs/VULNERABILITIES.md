# Vulnerabilities and the two image lines

TP-Link bundles several hundred third-party Java libraries with the Omada controller and updates
them slowly. At any given time the vendor's tarball carries dozens of High and Critical advisories
against Tomcat, Netty, Spring, Jackson and others, most with fixes already released upstream. This
project publishes each vendor release two ways so a user can choose between fidelity to the
vendor and fewer known vulnerabilities.

Findings never hold a release back. The scans report them, and a GitHub issue opens for those this
project can fix. A failed build or a failed startup test does hold the image back.

| Line | Tag | Contents | Opens an issue |
|---|---|---|---|
| vendor | `v<version>-<build>` | TP-Link's software exactly as shipped | fixable High or Critical in the Wolfi base |
| patched | `v<version>-<build>-patched` | vendor, with vulnerable third-party jars swapped for fixed releases | every fixable High or Critical, minus reviewed exceptions |

Pre-releases follow the same pattern with the `beta-` prefix. Both lines come from the same
verified tarball in the same run and share one Omada package, see "How the lines are packaged". TP-Link's own
code is never modified in any line. Only third-party jars move.

WARNING: the patched image is built for the maintainer's own testing.
It is not supported by TP-Link or by this project, and must not be used in a production
environment under any circumstances.

The patched image is not a TP-Link build. It carries
`/opt/tplink/EAPController/JAR-PATCHES.txt` listing every replaced jar, the entrypoint logs a
notice at startup, and the image label `io.github.jaturu.omada-controller-builder.line` names the
line.

## The vendor line

The vendor line exists so there is always an image that matches what TP-Link ships. Findings in
its bundled jars are counted on the release page, listed in full in the attached
`release-report.md`, and open no issue, since only TP-Link can fix them in that line. Publishing them in full is also the point:
the list is a public record of what the vendor ships.

The Wolfi base, with the entrypoint this project builds, is this project's own responsibility, so its findings open issues. Grype reads
`.grype-vendor.yaml`, which moves every `java-archive` match to the ignored list with a reason, and
Trivy lists fixable findings for OS packages only. A base finding without a fix appears in the report.
Once Wolfi ships a fixed package the re-scan opens an issue, and the next release picks the
package up, since every build resolves the newest Wolfi packages before locking them.

## The patched line

Jar lists live in `image/build/jar-patches/<major>.<minor>/patched.txt`, one per vendor line.
`image/build/patch-jars.sh` applies them at build time. What qualifies:

- Tier 1: patch releases within the same series, for any library with a fixable High or
  Critical finding.
- Tier 2: minor-version moves where the series TP-Link ships has no fix, such as Jackson 2.16 to
  2.18 and HttpClient 5.4 to 5.6 on 6.3, Bouncy Castle 1.84 to 1.87, HttpCore 5.3 to 5.4 and
  lz4-java 1.10 to 1.11.

Major-version moves are left out, such as Guava 32 to 33, since they are the swaps most likely to
break TP-Link's code. Their findings are reviewed exceptions. So is a copy of commons-io embedded
inside velocity-engine-core 2.3, which has no jar of its own to swap. Libraries without findings are left exactly as TP-Link ships them. A library family moves as one
set (all 35 Netty jars, every Spring Framework module, every Tomcat jar, all of Jackson), and the
build fails if any jar of a touched family is left on its old version.

Every list entry names the exact vendor jar it replaces. When a new vendor release ships different
versions, the patched build fails rather than guessing, and the vendor line still publishes. The
list then needs regenerating with `scripts/jar-patch-line.sh`, which downloads each replacement,
checks it against Maven Central's sha1 and prints the entry with its sha256.

The weekly re-scan opens one issue per library with a fixable High or Critical finding, except the
reviewed exceptions in `.grype-ignore.yaml` and `.trivyignore.yaml`. It scans the newest stable
release, so an issue closes after a release with the fix, not when the fix is merged. Each exception states why no jar swap fixes it. The
two scanners disagree on identifiers and sometimes on whether a fix exists, so each list is derived
from a real report of its own scanner. A second check, `scripts/compare_findings.py`, shows
in the run summary whether the patched line has any finding the vendor image does not, unless the advisory is listed in
`image/build/jar-patches/accepted-findings.txt` as a reviewed trade-off.

That list is empty now. Add an entry only when every available version of a library has a finding
the vendor image does not, and remove it once a release without the finding ships.

## How the lines are packaged

The two lines differ only in the jars the patched list replaces, so melange splits one build of
the vendor tarball into three apks. `omada-controller` holds every file both lines share.
`omada-controller-vendor` holds TP-Link's copies of the replaced jars, and
`omada-controller-patched` holds their replacements and `JAR-PATCHES.txt`. Each image installs
the shared package plus its line's own, so the vendor image holds exactly the files TP-Link
ships. The controller is packaged once per architecture instead of once per line.

## What no swap can fix

Some findings stay in every line until TP-Link ships a newer library itself. Each was tried and
the controller failed to start.

- Shiro 1 to 2 (6.3 only). TP-Link's login configuration calls
  `DefaultHashService.setGeneratePublicSalt`, which Shiro 2 removed. 6.4 already ships Shiro 3.
- Spring Data MongoDB 4.4 to 4.5 (6.3 only). 4.5 needs MongoDB Java driver 5, and driver 5
  changes `MongoDatabase.listCollectionNames`, which TP-Link's code calls directly.

Two spring-webmvc advisories on 6.3, CVE-2026-47884 and CVE-2026-47890, have no fix in Spring 6.2
at all. They are fixed only in Spring 7.0, which needs Spring Boot 4. Both depend on how an
application uses Spring (a catch-all view mapping, server-sent events with view fragments), and
whether the controller does either is not visible from outside.

## Testing the patched line

Scanners cannot tell whether the controller still works, so the patched line goes through:

1. The build-time checks in `patch-jars.sh`: exact vendor versions, sha256 of every download, and
   no family left split across versions.
2. `test/smoke/smoke.sh` in CI, which boots the image against a throwaway MongoDB, waits for the
   controller to report itself started, checks the management UI and the portal, and fails on any
   class-loading error in the logs. 6.3 starts on a 6.2 fixture so the vendor's database upgrade
   runs too. 6.4 refuses data that never ran 6.3, so it starts on an empty database.
3. `test/smoke/lifecycle.sh` in CI, which runs the setup wizard, a login and a restart on each
   line and both architectures. It reports only and does not gate.

`test/parity/run-parity.sh` boots the vendor and patched images on the same fixture and compares
their API responses. It needs the fixture's admin login, which is not recorded, so it does not run
in CI. The fixture has no adopted devices, so parity covers configuration reads, not device
traffic.

Device adoption and firmware upgrades go through Netty and port 8044, which none of the above
exercise. Testing them needs a real access point or switch on a lab network.

Replacing jars leaves one cosmetic effect. TP-Link's starter jar lists every library by its exact
filename in its manifest `Class-Path`, so Tomcat's jar scanner logs a "Failed to scan" warning for
each replaced name. The JVM ignores missing manifest entries and loads `lib/*` by wildcard, so the
warnings change nothing. Removing them would mean editing a vendor jar.

## Keeping the lists current

Re-derive the jar lists and the exception lists whenever the vendor line moves or new advisories
appear against the jars this project swaps in. Exception entries match by advisory, not by
version, so one kept past its reason hides a finding a later release makes live again.
