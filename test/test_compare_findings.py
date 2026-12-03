from scripts.compare_findings import main, new_findings


def match(advisory, package, version="1.0"):
    return {"vulnerability": {"id": advisory}, "artifact": {"name": package, "version": version}}


def test_same_findings_are_not_new():
    vendor = {"matches": [match("CVE-1", "guava")]}
    candidate = {"matches": [match("CVE-1", "guava")]}
    assert new_findings(vendor, candidate) == []


def test_version_change_alone_is_not_new():
    vendor = {"matches": [match("CVE-1", "tomcat-embed-core", "10.1.55")]}
    candidate = {"matches": [match("CVE-1", "tomcat-embed-core", "10.1.62")]}
    assert new_findings(vendor, candidate) == []


def test_suppressed_matches_count_on_both_sides():
    vendor = {"ignoredMatches": [match("CVE-1", "netty-handler")]}
    candidate = {"matches": [match("CVE-1", "netty-handler")]}
    assert new_findings(vendor, candidate) == []
    vendor = {"matches": []}
    candidate = {"ignoredMatches": [match("CVE-2", "netty-handler")]}
    assert new_findings(vendor, candidate) == [("CVE-2", "netty-handler")]


def test_new_advisory_on_swapped_jar_is_reported():
    vendor = {"matches": [match("CVE-1", "jackson-core")]}
    candidate = {"matches": [match("CVE-9", "jackson-core")]}
    assert new_findings(vendor, candidate) == [("CVE-9", "jackson-core")]


def test_fixed_findings_are_fine(tmp_path, capsys):
    v = tmp_path / "v.json"
    c = tmp_path / "c.json"
    v.write_text('{"matches": [{"vulnerability": {"id": "CVE-1"}, "artifact": {"name": "x"}}]}')
    c.write_text('{"matches": []}')
    assert main(["--vendor", str(v), "--candidate", str(c), "--label", "patched"]) == 0
    assert "no findings beyond" in capsys.readouterr().out


def test_exit_code_on_regression(tmp_path, capsys):
    v = tmp_path / "v.json"
    c = tmp_path / "c.json"
    v.write_text('{"matches": []}')
    c.write_text('{"matches": [{"vulnerability": {"id": "CVE-9"}, "artifact": {"name": "x"}}]}')
    assert main(["--vendor", str(v), "--candidate", str(c)]) == 1
    assert "CVE-9 in x" in capsys.readouterr().out


def test_accepted_advisory_is_not_new(tmp_path):
    accept = tmp_path / "accept.txt"
    accept.write_text("# reviewed\nCVE-9  tomcat 10.1.62, see VULNERABILITIES.md\n\n")
    v = tmp_path / "v.json"
    c = tmp_path / "c.json"
    v.write_text('{"matches": []}')
    c.write_text('{"matches": [{"vulnerability": {"id": "CVE-9"}, "artifact": {"name": "x"}}]}')
    assert main(["--vendor", str(v), "--candidate", str(c), "--accept", str(accept)]) == 0
