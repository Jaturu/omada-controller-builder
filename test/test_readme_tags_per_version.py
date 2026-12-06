import readme_tags as rt


def _row(tag, kind, version, published):
    return {"tag": tag, "patched": "", "kind": kind, "version": version,
            "published": published, "date": published[:10]}


def test_keeps_only_the_newest_build_of_each_kind_and_version():
    rows = [
        _row("beta-6.4.0.41-5", "Pre-release", "6.4.0.41", "2026-12-05T23:46:00Z"),
        _row("v6.3.0.112-7", "Stable", "6.3.0.112", "2026-12-05T23:40:00Z"),
        _row("beta-6.4.0.41-2", "Pre-release", "6.4.0.41", "2026-12-04T22:31:00Z"),
        _row("v6.3.0.112-4", "Stable", "6.3.0.112", "2026-12-04T22:30:00Z"),
        _row("v6.3.0.111-1", "Stable", "6.3.0.111", "2026-12-03T10:00:00Z"),
    ]
    assert [r["tag"] for r in rt.newest_per_version(rows)] == [
        "beta-6.4.0.41-5", "v6.3.0.112-7", "v6.3.0.111-1",
    ]
