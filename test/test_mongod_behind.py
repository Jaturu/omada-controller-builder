import pytest

import mongod_behind as mb


def lock(*versions):
    packages = [{"name": "mongod-8.0", "version": v} for v in versions]
    return {"contents": {"packages": [{"name": "openssl", "version": "3.6.0-r1"}, *packages]}}


def index(*versions):
    records = [f"C:Q1abc=\nP:mongod-8.0\nV:{v}\nA:x86_64" for v in versions]
    return "\n\n".join(["P:mongod-9.0\nV:9.0.9-r0", *records]) + "\n\n"


def test_versions_reads_only_the_package():
    assert mb.versions(index("8.0.38-r0", "8.0.40-r0")) == {"8.0.38-r0", "8.0.40-r0"}


def test_newest_compares_numbers():
    assert mb.newest([index("8.0.9-r0", "8.0.40-r2", "8.0.40-r10")] * 2) == "8.0.40-r10"


def test_newest_needs_every_architecture():
    assert mb.newest([index("8.0.40-r0", "8.0.41-r0"), index("8.0.40-r0")]) == "8.0.40-r0"


def test_locked_takes_the_older_architecture():
    assert mb.locked(lock("8.0.40-r0", "8.0.38-r0")) == "8.0.38-r0"


def test_locked_without_mongod_fails():
    with pytest.raises(ValueError):
        mb.locked(lock())


def test_odd_version_fails():
    with pytest.raises(ValueError):
        mb.key("8.0.40_rc1-r0")
