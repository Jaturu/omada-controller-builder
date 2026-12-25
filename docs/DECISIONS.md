# Design decisions

The choices that shaped this project, with the reason for each. [`ARCHITECTURE.md`](ARCHITECTURE.md)
describes how the result works, and [`VULNERABILITIES.md`](VULNERABILITIES.md) covers the image lines
and how each is scanned.

## Non-root only, no shell

The entrypoint is a static Go binary. The image runs as UID 508 only and ships no shell, busybox or
package manager. That removes a whole class of packages from every scan and every running container.
A local build can also produce a `-dev` variant with busybox for debugging. It is never published.

## Two image lines

The vendor line ships TP-Link's jars unmodified. Its jar findings are published in full in each
release report but never block a build, since only TP-Link can fix them. The patched line swaps
vulnerable jars for fixed versions where the vendor code still works with them, to show what an
update from TP-Link would fix. Upgrades that break the vendor code are left out, and the reasons
are listed in `VULNERABILITIES.md`. The patched line is for the maintainer's own testing and is not
for production use.

## Findings do not block releases

A new advisory can appear at any time against software that has not changed. Stopping a release for
it leaves users on an older image that usually has the same finding and more. So the scans report,
the release page publishes the results, and an issue opens for each finding this project can fix.
Failed builds and failed startup tests still stop a release, and so does a secret or a
misconfiguration found in the source tree.

## Accepted findings are explicit

When every available version of a component has a fixable finding, the build pins the version with
the fewest and records the remaining finding, with its reason, in the accepted list that the
comparison with the vendor line reads. Nothing is suppressed silently.

## Native builds and small CI artifacts

Each architecture builds on a native runner, so nothing is emulated. The controller apk is split
into a shared package and one small package per line, so CI moves the large shared files once
instead of once per line.

## Immutable release tags

Release tags are never overwritten. Each build of a vendor version gets the next build number. A
pre-release that goes stable is promoted by moving tags onto the already signed digest instead of
being rebuilt.

A merge to `main` builds and scans but does not release. Releases come from the weekly
scheduled run or a dispatch on `main`, so several merges in a day do not each add a build number.
