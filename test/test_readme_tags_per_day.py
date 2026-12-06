import readme_tags as rt


def _row(tag, kind, published):
    return {"tag": tag, "patched": "", "kind": kind, "version": "6.3.0.112",
            "published": published, "date": published[:10]}


def test_keeps_the_newest_build_per_kind_version_and_day():
    rows = [
        _row("v6.3.0.112-7", "Stable", "2026-12-05T23:40:00Z"),
        _row("beta-6.3.0.112-6", "Pre-release", "2026-12-05T23:30:00Z"),
        _row("v6.3.0.112-6", "Stable", "2026-12-05T22:30:00Z"),
        _row("v6.3.0.112-4", "Stable", "2026-12-04T22:31:00Z"),
        _row("v6.3.0.112-3", "Stable", "2026-12-04T17:07:00Z"),
    ]
    assert [r["tag"] for r in rt.newest_per_day(rows)] == [
        "v6.3.0.112-7", "beta-6.3.0.112-6", "v6.3.0.112-4",
    ]
