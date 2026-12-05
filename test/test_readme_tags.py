import json

import pytest

import readme_tags as rt

README = f"""intro

    docker run ghcr.io/jaturu/omada-controller:<tag>
    cosign verify ghcr.io/jaturu/omada-controller:v6.3.0.112-1
    helm pull oci://ghcr.io/jaturu/charts/omada-controller
    helm install x --set image.tag=v6.3.0.112-1

{rt.START}
old table
{rt.END}

outro
"""

RELEASES = [
    {"tag_name": "beta-6.4.0.41-3", "prerelease": True, "published_at": "2026-12-05T01:19:19Z"},
    {"tag_name": "v6.3.0.112-5", "prerelease": False, "published_at": "2026-12-05T01:11:50Z"},
    {"tag_name": "omada-controller-0.4.1", "prerelease": False, "published_at": "2026-12-05T01:03:15Z"},
    {"tag_name": "v6.3.0.112-4", "prerelease": False, "published_at": "2026-12-04T22:31:41Z"},
    {"tag_name": "v6.3.0.112-9", "draft": True, "published_at": None},
    {"tag_name": "v6.3.0.112-1", "prerelease": False, "published_at": "2026-12-03T22:15:50Z"},
]
TAGS = {"beta-6.4.0.41-3", "beta-6.4.0.41-3-patched", "v6.3.0.112-5", "v6.3.0.112-5-patched",
        "v6.3.0.112-4", "v6.3.0.112-9", "sha256-abc.sig"}


def test_rows_skip_charts_drafts_and_missing_tags():
    rows = rt.image_releases(RELEASES, TAGS)
    assert [r["tag"] for r in rows] == ["beta-6.4.0.41-3", "v6.3.0.112-5", "v6.3.0.112-4"]
    assert rows[0]["kind"] == "Pre-release" and rows[0]["version"] == "6.4.0.41"
    assert rows[2]["patched"] == ""


def test_rewrite_table_and_examples():
    out = rt.rewrite(README, rt.image_releases(RELEASES, TAGS), "o/r")
    assert "old table" not in out
    assert "| [`beta-6.4.0.41-3`](https://github.com/o/r/releases/tag/beta-6.4.0.41-3) | `beta-6.4.0.41-3-patched` | Pre-release | 6.4.0.41 | 2026-12-05 |" in out
    assert "| [`v6.3.0.112-4`](https://github.com/o/r/releases/tag/v6.3.0.112-4) | not published | Stable |" in out
    assert out.count("omada-controller:v6.3.0.112-5") == 2
    assert "--set image.tag=v6.3.0.112-5\n" in out
    assert "<tag>" not in out
    assert "oci://ghcr.io/jaturu/charts/omada-controller\n" in out
    assert out.endswith("outro\n")
    assert rt.rewrite(out, rt.image_releases(RELEASES, TAGS), "o/r") == out


def test_rewrite_needs_markers():
    with pytest.raises(ValueError):
        rt.rewrite("no markers", [], "o/r")


def test_row_limit():
    rels = [{"tag_name": f"v6.3.0.{i}-1", "published_at": f"2026-01-{i:02d}T00:00:00Z"} for i in range(1, 15)]
    rows = rt.image_releases(rels, {r["tag_name"] for r in rels})
    assert rt.table(rows, "o/r").count("\n") == rt.ROWS + 1


def test_main_slurped_pages(tmp_path):
    (tmp_path / "rel.json").write_text(json.dumps([RELEASES[:2], RELEASES[2:]]))
    (tmp_path / "tags.txt").write_text("\n".join(sorted(TAGS)))
    readme = tmp_path / "README.md"
    readme.write_text(README)
    assert rt.main(["--releases", str(tmp_path / "rel.json"), "--tags", str(tmp_path / "tags.txt"),
                    "--repo", "o/r", str(readme)]) == 0
    assert "v6.3.0.112-5" in readme.read_text()


def test_main_no_rows(tmp_path):
    (tmp_path / "rel.json").write_text("[]")
    (tmp_path / "tags.txt").write_text("")
    readme = tmp_path / "README.md"
    readme.write_text(README)
    assert rt.main(["--releases", str(tmp_path / "rel.json"), "--tags", str(tmp_path / "tags.txt"),
                    "--repo", "o/r", str(readme)]) == 1
    assert readme.read_text() == README
