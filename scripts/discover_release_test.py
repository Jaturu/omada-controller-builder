#!/usr/bin/env python3
"""Unit tests for discover_release.py. Run: python3 scripts/discover_release_test.py"""
import json
import os
import tempfile
import unittest
from unittest.mock import patch, MagicMock

import discover_release as dr


class TestBuildNumbering(unittest.TestCase):
    def test_next_build_number_no_existing_tags(self):
        with patch("subprocess.run", return_value=MagicMock(stdout="")):
            self.assertEqual(dr.next_build_number("6.2.10.17", "stable"), 1)

    def test_next_build_number_picks_max_plus_one(self):
        tags = "v6.2.10.17-1\nv6.2.10.17-3\nv6.2.10.17-2\n"
        with patch("subprocess.run", return_value=MagicMock(stdout=tags)):
            self.assertEqual(dr.next_build_number("6.2.10.17", "stable"), 4)

    def test_next_build_number_pre_release_uses_beta_prefix(self):
        captured = {}

        def fake_run(cmd, **kwargs):
            captured["pattern"] = cmd[-1]
            return MagicMock(stdout="beta-6.2.14.10-1\n")

        with patch("subprocess.run", side_effect=fake_run):
            self.assertEqual(dr.next_build_number("6.2.14.10", "pre-release"), 2)
        self.assertEqual(captured["pattern"], "beta-6.2.14.10-*")

    def test_has_build_true_when_any_tag_matches(self):
        with patch("subprocess.run", return_value=MagicMock(stdout="v6.2.10.17-1\n")):
            self.assertTrue(dr.has_build("6.2.10.17", "stable"))

    def test_has_build_false_when_no_tags(self):
        with patch("subprocess.run", return_value=MagicMock(stdout="")):
            self.assertFalse(dr.has_build("6.2.10.17", "stable"))


class TestModeValidateCi(unittest.TestCase):
    def _env(self, event="push", ref="refs/heads/dev"):
        return {
            "GITHUB_EVENT_NAME": event,
            "GITHUB_REF": ref,
            "ORW_IMAGE": "registry.example/library/omada-release-watch:tag",
            "MAJOR_VERSION": "6",
        }

    def test_pinned_version_skips_discovery_entirely(self):
        with patch.dict(os.environ, {**self._env(), "PIN_VERSION": "6.9.9.9", "PIN_KIND": "pre-release"}, clear=True), \
             patch("subprocess.run") as run:
            result = dr.determine()
        run.assert_not_called()
        self.assertEqual(result, {
            "has_candidate": "true", "version": "6.9.9.9",
            "kind": "pre-release", "tag": "validate-6.9.9.9", "mode": "validate-ci",
        })

    def test_pinned_version_defaults_kind_stable(self):
        with patch.dict(os.environ, {**self._env(), "PIN_VERSION": "6.9.9.9"}, clear=True):
            result = dr.determine()
        self.assertEqual(result["kind"], "stable")

    def test_pin_wins_even_on_workflow_dispatch_with_no_ref_signal(self):
        env = self._env(event="workflow_dispatch", ref="")
        with patch.dict(os.environ, {**env, "PIN_VERSION": "6.9.9.9"}, clear=True):
            result = dr.determine()
        self.assertEqual(result["mode"], "validate-ci")

    def test_dev_push_uses_latest_stable_no_build_number(self):
        candidates = [{"version": "6.2.10.17", "kind": "stable"}]
        with patch.dict(os.environ, self._env(), clear=True), \
             patch("subprocess.run", return_value=MagicMock(stdout=json.dumps(candidates))):
            result = dr.determine()
        self.assertEqual(result, {
            "has_candidate": "true", "version": "6.2.10.17",
            "kind": "stable", "tag": "validate-6.2.10.17", "mode": "validate-ci",
        })

    def test_dev_push_no_candidate_from_orw(self):
        with patch.dict(os.environ, self._env(), clear=True), \
             patch("subprocess.run", return_value=MagicMock(stdout="[]")):
            result = dr.determine()
        self.assertEqual(result, {"has_candidate": "false"})


class TestModeMainRebuild(unittest.TestCase):
    def _env(self):
        return {
            "GITHUB_EVENT_NAME": "push",
            "GITHUB_REF": "refs/heads/main",
            "ORW_IMAGE": "registry.example/library/omada-release-watch:tag",
            "MAJOR_VERSION": "6",
        }

    def test_always_rebuilds_even_if_already_built(self):
        """The push itself is the rebuild signal: no already-built skip here,
        unlike discover below."""
        candidates = [{"version": "6.2.10.17", "kind": "stable"}]

        def fake_run(cmd, **kwargs):
            if cmd[:2] == ["docker", "run"]:
                return MagicMock(stdout=json.dumps(candidates))
            if cmd[:2] == ["git", "tag"]:
                return MagicMock(stdout="v6.2.10.17-1\nv6.2.10.17-2\n")
            raise AssertionError(f"unexpected command: {cmd}")

        with patch.dict(os.environ, self._env(), clear=True), \
             patch("subprocess.run", side_effect=fake_run):
            result = dr.determine()

        self.assertEqual(result, {
            "has_candidate": "true", "version": "6.2.10.17",
            "kind": "stable", "tag": "v6.2.10.17-3", "mode": "main-rebuild",
        })

    def test_first_build_of_a_version_is_dash_one(self):
        candidates = [{"version": "6.3.0.1", "kind": "stable"}]

        def fake_run(cmd, **kwargs):
            if cmd[:2] == ["docker", "run"]:
                return MagicMock(stdout=json.dumps(candidates))
            if cmd[:2] == ["git", "tag"]:
                return MagicMock(stdout="")
            raise AssertionError(f"unexpected command: {cmd}")

        with patch.dict(os.environ, self._env(), clear=True), \
             patch("subprocess.run", side_effect=fake_run):
            result = dr.determine()

        self.assertEqual(result["tag"], "v6.3.0.1-1")

    def test_no_candidate_from_orw(self):
        with patch.dict(os.environ, self._env(), clear=True), \
             patch("subprocess.run", return_value=MagicMock(stdout="[]")):
            result = dr.determine()
        self.assertEqual(result, {"has_candidate": "false"})


class TestModeDiscover(unittest.TestCase):
    def _env(self, event="schedule"):
        return {
            "GITHUB_EVENT_NAME": event,
            # discover publishes to production, so it refuses any other ref.
            "GITHUB_REF": "refs/heads/main",
            "ORW_IMAGE": "registry.example/library/omada-release-watch:tag",
            "MAJOR_VERSION": "6",
        }

    def test_skips_already_built_walks_to_next(self):
        candidates = [
            {"version": "6.3.0.1", "kind": "stable"},
            {"version": "6.2.14.10", "kind": "pre-release"},
        ]

        def fake_run(cmd, **kwargs):
            if cmd[:2] == ["docker", "run"]:
                return MagicMock(stdout=json.dumps(candidates))
            if cmd[:2] == ["git", "tag"]:
                pattern = cmd[-1]
                if pattern.startswith("v6.3.0.1-"):
                    return MagicMock(stdout="v6.3.0.1-1\n")
                return MagicMock(stdout="")
            raise AssertionError(f"unexpected command: {cmd}")

        with patch.dict(os.environ, self._env(), clear=True), \
             patch("subprocess.run", side_effect=fake_run):
            result = dr.determine()

        self.assertEqual(result, {
            "has_candidate": "true", "version": "6.2.14.10",
            "kind": "pre-release", "tag": "beta-6.2.14.10-1", "mode": "discover",
        })

    def test_all_candidates_already_built(self):
        candidates = [{"version": "6.3.0.1", "kind": "stable"}]

        def fake_run(cmd, **kwargs):
            if cmd[:2] == ["docker", "run"]:
                return MagicMock(stdout=json.dumps(candidates))
            return MagicMock(stdout="v6.3.0.1-1\n")

        with patch.dict(os.environ, self._env(), clear=True), \
             patch("subprocess.run", side_effect=fake_run):
            result = dr.determine()

        self.assertEqual(result, {"has_candidate": "false"})

    def test_workflow_dispatch_without_pin_behaves_like_discover(self):
        candidates = [{"version": "6.3.0.1", "kind": "stable"}]

        def fake_run(cmd, **kwargs):
            if cmd[:2] == ["docker", "run"]:
                return MagicMock(stdout=json.dumps(candidates))
            return MagicMock(stdout="")

        with patch.dict(os.environ, self._env(event="workflow_dispatch"), clear=True), \
             patch("subprocess.run", side_effect=fake_run):
            result = dr.determine()

        self.assertEqual(result["mode"], "discover")
        self.assertEqual(result["tag"], "v6.3.0.1-1")


class TestMainWritesGithubOutput(unittest.TestCase):
    def test_writes_expected_lines(self):
        with tempfile.NamedTemporaryFile(mode="w", delete=False) as f:
            output_path = f.name
        try:
            with patch.dict(os.environ, {
                "PIN_VERSION": "6.9.9.9",
                "GITHUB_OUTPUT": output_path,
            }, clear=True):
                dr.main()
            with open(output_path) as f:
                lines = set(f.read().splitlines())
            self.assertEqual(lines, {
                "has_candidate=true", "version=6.9.9.9", "kind=stable",
                "tag=validate-6.9.9.9", "mode=validate-ci",
            })
        finally:
            os.unlink(output_path)

    def test_no_candidate_writes_only_that(self):
        with tempfile.NamedTemporaryFile(mode="w", delete=False) as f:
            output_path = f.name
        try:
            with patch.dict(os.environ, {
                "GITHUB_EVENT_NAME": "push", "GITHUB_REF": "refs/heads/dev",
                "ORW_IMAGE": "x", "MAJOR_VERSION": "6",
                "GITHUB_OUTPUT": output_path,
            }, clear=True), patch("subprocess.run", return_value=MagicMock(stdout="[]")):
                dr.main()
            with open(output_path) as f:
                lines = set(f.read().splitlines())
            self.assertEqual(lines, {"has_candidate=false"})
        finally:
            os.unlink(output_path)


if __name__ == "__main__":
    unittest.main()
