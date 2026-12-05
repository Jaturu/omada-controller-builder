# Test fixtures

## `omada-fixture-6.2.14.11.dump`

A `mongodump --archive --gzip` of an Omada Controller database, captured against
vendor version 6.2.14.11. `test/smoke/smoke.sh` restores it in CI so 6.3 images
run the vendor's 6.2 to 6.3 database upgrade. `test/parity/run-parity.sh` restores
it into two controller instances and diffs their normalized API responses.

Entirely lab-synthetic. It contains no real network data: no adopted devices, no
real MAC addresses or serial numbers, and the only configured subnet is the
vendor default. The controller is named `Omada Network Test`, the site
`My Test Site`, the SSID `my_test_wireless`, and the portal user
`portaltestuser`. Its credentials are disposable. The admin login was not
recorded, so the parity harness cannot log in to it until the fixture is rebuilt
with a known one.

**What parity actually covers with this fixture.** There are zero adopted
devices, so `api/v2/sites/{site}/devices` returns empty on both sides of the
diff. Beyond a freshly initialized controller, this fixture adds a renamed site,
one configured SSID, one portal user, some UI settings, and a handful of audit
log rows. Parity therefore demonstrates that configuration-read endpoints
serialize identically. It demonstrates nothing about device handling or the
inform protocol.

That gap matters for jar patching. Netty is the largest block of replacements in
`image/build/jar-patches/`, and netty is the network stack handling device
traffic, which is exactly the path this fixture does not exercise. Treat a green
parity run as necessary but not sufficient evidence for a patched build. Closing
the gap needs a fixture containing at least one adopted device, which means real
hardware or a stand-in for the inform protocol.

### Regenerating

Boot a controller against an empty MongoDB, complete the setup wizard, apply
whatever configuration the comparison needs, then:

```bash
mongodump --archive=omada-fixture-<version>.dump --gzip
```

Use obviously fake names and credentials. Never capture from a controller that
has seen a real network: the Omada database stores SSIDs, WiFi pre-shared keys,
device serials and client history.

## `reports/`

Real Grype, Trivy and CycloneDX SBOM output for one platform, used by
`test/test_render_release_report.py`. Note these were captured against the sibling
`omada-release-watch` image rather than this project's own, since the renderer and
its tests came from there. That is fine for testing the renderer, which only cares
about report shape, but do not read them as a record of this image's contents.
Regenerate by copying the corresponding artifacts from a release workflow run.
