import json

import pytest

import rescan_status as rs


def _match(vuln_id, severity, name, kind="apk", fix=(), reason=""):
    match = {
        "vulnerability": {"id": vuln_id, "severity": severity, "fix": {"versions": list(fix)}},
        "artifact": {"name": name, "version": "1.0", "type": kind},
    }
    if reason:
        match["appliedIgnoreRules"] = [{"vulnerability": vuln_id, "reason": reason}]
    return match


def _doc(matches=(), ignored=()):
    return {
        "matches": list(matches),
        "ignoredMatches": list(ignored),
        "descriptor": {"timestamp": "2026-12-05T10:00:00Z", "db": {"status": {"built": "2026-12-05T04:00:00Z"}}},
    }


VENDOR = _doc(
    matches=[_match("CVE-1", "High", "libssl3", fix=["3.1"]), _match("CVE-1", "Medium", "libcrypto3")],
    ignored=[_match("GHSA-1", "Critical", "shiro-core", kind="java-archive"),
             _match("GHSA-2", "Low", "guava", kind="java-archive")],
)
PATCHED = _doc(
    matches=[_match("CVE-1", "High", "libssl3", fix=["3.1"])],
    ignored=[_match("GHSA-1", "Critical", "shiro-core", kind="java-archive", reason="needs Shiro 2")],
)


def test_one_cve_in_two_packages_counts_once_at_its_worst():
    items = rs.findings(VENDOR, "base")
    assert [i["id"] for i in items] == ["CVE-1"]
    assert items[0]["severity"] == "High"
    assert items[0]["packages"] == ["libcrypto3 1.0", "libssl3 1.0"]


def test_suppressed_matches_count_and_split_by_part():
    assert rs.count(rs.findings(VENDOR, "jars")) == {"Critical": 1, "High": 0, "Medium": 0, "Low": 1}
    assert rs.count(rs.findings(VENDOR, "base")) == {"Critical": 0, "High": 1, "Medium": 0, "Low": 0}
    assert len(rs.findings(VENDOR)) == 3


def test_reason_comes_from_the_ignore_rule():
    assert rs.findings(PATCHED, "jars")[0]["reason"] == "needs Shiro 2"


def test_badge_color_follows_the_worst_severity():
    assert rs.badge("base", {"Critical": 0, "High": 0, "Medium": 0, "Low": 4})["color"] == "brightgreen"
    assert rs.badge("base", {"Critical": 0, "High": 2, "Medium": 1, "Low": 0})["color"] == "orange"
    assert rs.badge("x", {"Critical": 1, "High": 0, "Medium": 0, "Low": 0})["message"] == "1 critical, 0 high, 0 medium"


def test_table_names_an_image_once_and_escapes_pipes():
    rows = [("a:1", "Jars", rs.count([])), ("a:1", "Base", rs.count([])), ("b|c", "Base", rs.count([]))]
    lines = rs.table(rows)
    assert lines[2].startswith("| `a:1` | Jars")
    assert lines[3].startswith("|  | Base")
    assert "b\\|c" in lines[4]


def test_clean_base_is_bolded_and_called_out():
    zero, some = rs.count([]), {"Critical": 0, "High": 0, "Medium": 3, "Low": 0}
    rows = [("a:1", rs.OWN_BASE, zero), ("ubuntu", "Base: Ubuntu", some)]
    assert "| **0** | **0** |" in rs.table(rows)[2]
    assert "Every stock base below" in rs.lead(rows)[0]
    assert "Every stock base" not in rs.lead([rows[0], ("x", "Base: X", zero)])[0]
    assert "least vulnerable" in rs.lead([("a:1", rs.OWN_BASE, some)])[0]


def test_least_vulnerable_base_wins_by_critical_first():
    own = {"Critical": 0, "High": 1, "Medium": 0, "Low": 0}
    other = {"Critical": 0, "High": 0, "Medium": 40, "Low": 9}
    rows = [("a:1", "Jars", rs.count([])), ("a:1", rs.OWN_BASE, own), ("u", "Base: Ubuntu", other)]
    lines = rs.table(rows)
    assert "**" not in lines[2] and "**" not in lines[3]
    assert "| **0** | **0** | **40** | **9** |" in lines[4]
    assert rs.lead(rows) == []


def test_mongod_row_shows_no_counts():
    zero = rs.count([])
    rows = [("a:1", rs.OWN_BASE, zero), ("a:1", rs.MONGOD, None), ("u", "Base: Ubuntu", {**zero, "Low": 1})]
    line = rs.table(rows)[3]
    assert "not checked by this scan" in line
    assert line.endswith("| - | - | - | - |")
    assert "MongoDB" not in rs.lead(rows)[0]


def test_replace_block_refuses_missing_markers():
    with pytest.raises(ValueError):
        rs.replace_block("no markers", "x")
    text = f"a\n{rs.README_START}\nold\n{rs.README_END}\nb"
    assert rs.replace_block(text, "new") == f"a\n{rs.README_START}\nnew\n{rs.README_END}\nb"


def test_issues_cover_fixable_base_findings_only():
    issues = rs.issues([VENDOR, PATCHED], "v6.3.0.112-7")
    assert [i["title"] for i in issues] == ["CVE-1 in libcrypto3, libssl3"]
    assert "3.1" in issues[0]["body"]


def test_swapped_jar_findings_share_one_issue_per_library():
    grype = _doc(matches=[
        _match("CVE-2", "Critical", "tomcat-embed-core", kind="java-archive", fix=["11.0.30"]),
        _match("CVE-3", "High", "tomcat-embed-core", kind="java-archive", fix=["11.0.30"]),
        _match("CVE-4", "High", "guava", kind="java-archive"),
        _match("CVE-5", "Medium", "okio", kind="java-archive", fix=["3.4.0"]),
    ])
    issues = rs.issues([VENDOR, grype], "v1-1")
    assert [i["title"] for i in issues] == [
        "CVE-1 in libcrypto3, libssl3", "Update tomcat-embed-core in the -patched image"]
    assert "| CVE-2 | Critical |" in issues[1]["body"] and "| CVE-3 | High |" in issues[1]["body"]


def test_reviewed_jar_exceptions_open_no_issue():
    excepted = _match("CVE-6", "Critical", "guava", kind="java-archive", fix=["33.0"], reason="major move")
    assert rs.issues([_doc(ignored=[excepted])], "v1-1") == []


def test_trivy_findings_join_the_grype_ones():
    trivy = {"Results": [
        {"Type": "wolfi", "Vulnerabilities": [
            {"VulnerabilityID": "CVE-1", "PkgName": "libssl3", "InstalledVersion": "1.0",
             "FixedVersion": "3.1", "Severity": "HIGH"}]},
        {"Type": "jar", "Vulnerabilities": [
            {"VulnerabilityID": "CVE-7", "PkgName": "org.springframework:spring-web",
             "InstalledVersion": "6.2.19", "FixedVersion": "7.0.9", "Severity": "HIGH"}]},
        {"Type": "gobinary"},
    ]}
    issues = rs.issues([PATCHED, rs.from_trivy(trivy)], "v1-1")
    assert [i["title"] for i in issues] == [
        "CVE-1 in libssl3", "Update spring-web in the -patched image"]
    assert "spring-web 6.2.19" in issues[1]["body"] and "7.0.9" in issues[1]["body"]


def test_main_writes_every_output(tmp_path):
    for name, doc in (("vendor", VENDOR), ("patched", PATCHED), ("ref", _doc([_match("CVE-9", "Medium", "x")]))):
        (tmp_path / f"{name}.json").write_text(json.dumps(doc))
    readme = tmp_path / "README.md"
    readme.write_text(f"top\n{rs.README_START}\n{rs.README_END}\n")
    rc = rs.main([
        "--image", "ghcr.io/jaturu/omada-controller", "--tag", "v6.3.0.112-7", "--repo", "Jaturu/x",
        "--vendor", str(tmp_path / "vendor.json"), "--patched", str(tmp_path / "patched.json"),
        "--reference", f"ubuntu:24.04 + OpenJDK 21|Base: Ubuntu=" + str(tmp_path / "ref.json"),
        "--output", str(tmp_path / "status.md"), "--badge-base", str(tmp_path / "base.json"),
        "--badge-jars", str(tmp_path / "jars.json"), "--readme", str(readme),
        "--issues", str(tmp_path / "issues.json"),
    ])
    assert rc == 0
    table = readme.read_text()
    assert "| `omada-controller:v6.3.0.112-7` | Jars bundled by TP-Link | 1 | 0 | 0 | 1 |" in table
    assert "| `ubuntu:24.04 + OpenJDK 21` | **Base: Ubuntu** | **0** | **0** | **1** | **0** |" in table
    assert json.loads((tmp_path / "base.json").read_text())["color"] == "orange"
    assert json.loads((tmp_path / "jars.json").read_text())["label"] == "TP-Link jars"
    assert "needs Shiro 2" in (tmp_path / "status.md").read_text()
