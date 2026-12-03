#!/usr/bin/env python3
"""Determine the next Omada release build to run.

Three modes, selected by trigger:

- validate-ci: a push to dev, or workflow_dispatch with a pinned
  PIN_VERSION/PIN_KIND. Staging only, blocking scan gates, never
  promoted or tagged. Predicts what a push to main would do, or lets
  you validate a version main can't reach (a beta).
- main-rebuild: a push to main. Always rebuilds the current latest
  stable, even if already built, since landing on main is itself the
  build signal (this is how a recipe-only fix reaches production).
- discover: the daily schedule, or workflow_dispatch with no pin.
  Walks all candidates, returns the first with no build tag yet.

Git tags, not the registry, are the source of truth for "already
built": a build's tag is v<version>-<build> or beta-<version>-<build>,
with <build> counting existing tags for that version so a recipe-only
rebuild of an already-shipped version gets its own tag instead of
colliding or being skipped.

Writes has_candidate/version/kind/tag/mode to $GITHUB_OUTPUT.
"""
import json
import os
import subprocess
import sys

def tag_prefix(kind: str) -> str:
    return "beta-" if kind == "pre-release" else "v"


def list_matching_tags(pattern: str) -> list[str]:
    result = subprocess.run(
        ["git", "tag", "-l", pattern],
        capture_output=True, text=True, check=True,
    )
    return [t for t in result.stdout.splitlines() if t.strip()]


def has_build(version: str, kind: str) -> bool:
    return bool(list_matching_tags(f"{tag_prefix(kind)}{version}-*"))


def next_build_number(version: str, kind: str) -> int:
    prefix = tag_prefix(kind)
    base = f"{prefix}{version}-"
    numbers = []
    for t in list_matching_tags(f"{base}*"):
        suffix = t[len(base):]
        if suffix.isdigit():
            numbers.append(int(suffix))
    return max(numbers) + 1 if numbers else 1


def discover_latest_stable(orw_image: str, major_version: str):
    """Current latest stable release, per omada-release-watch. Used by both
    validate-ci (unpinned) and main-rebuild, which always rebuild whatever
    this returns rather than walking/skipping candidates."""
    result = subprocess.run(
        [
            "docker", "run", "--rm", orw_image,
            "--refresh", "--latest", "--kind", "stable",
            "--version-prefix", major_version,
            "--platform", "linux", "--package", "deb", "--json",
        ],
        capture_output=True, text=True, check=True,
    )
    candidates = json.loads(result.stdout)
    if not candidates:
        return None, None
    entry = candidates[0]
    return entry["version"], entry["kind"]


def discover_next_unbuilt(orw_image: str, major_version: str):
    """discover mode: walk all candidates (stable and pre-release), return
    the first with no build tag yet."""
    result = subprocess.run(
        [
            "docker", "run", "--rm", orw_image,
            "--refresh", "--version-prefix", major_version,
            "--platform", "linux", "--package", "deb", "--json",
        ],
        capture_output=True, text=True, check=True,
    )
    candidates = json.loads(result.stdout)
    print(f"Found {len(candidates)} candidate(s) for major version {major_version}")

    for entry in candidates:
        version = entry["version"]
        kind = entry["kind"]
        if has_build(version, kind):
            print(f"Skipping {version} ({kind}): already has a build tag")
            continue
        print(f"Next candidate: {version} ({kind})")
        return version, kind
    return None, None


def determine() -> dict:
    pin_version = os.environ.get("PIN_VERSION", "")
    pin_kind = os.environ.get("PIN_KIND", "") or "stable"
    github_ref = os.environ.get("GITHUB_REF", "")
    github_event = os.environ.get("GITHUB_EVENT_NAME", "")
    orw_image = os.environ.get("ORW_IMAGE", "")
    major_version = os.environ.get("MAJOR_VERSION", "")

    if pin_version:
        mode = "validate-ci"
        version, kind = pin_version, pin_kind
    elif github_event == "push" and github_ref == "refs/heads/dev":
        mode = "validate-ci"
        version, kind = discover_latest_stable(orw_image, major_version)
    elif github_event == "push" and github_ref == "refs/heads/main":
        mode = "main-rebuild"
        version, kind = discover_latest_stable(orw_image, major_version)
    else:
        # schedule, or workflow_dispatch with no pin. Publishes to
        # production, so only main may run it.
        if github_ref != "refs/heads/main":
            sys.exit(
                "discover mode publishes to production and must run from main "
                f"(got {github_ref}). Use pin_version for a staging-only build."
            )
        mode = "discover"
        version, kind = discover_next_unbuilt(orw_image, major_version)

    if not version:
        return {"has_candidate": "false"}

    if mode == "validate-ci":
        tag = f"validate-{version}"
    else:
        tag = f"{tag_prefix(kind)}{version}-{next_build_number(version, kind)}"

    return {
        "has_candidate": "true",
        "version": version,
        "kind": kind,
        "tag": tag,
        "mode": mode,
    }


def main():
    outputs = determine()
    if outputs.get("has_candidate") == "false":
        print("No new candidates to build.")
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        for key, value in outputs.items():
            f.write(f"{key}={value}\n")


if __name__ == "__main__":
    main()
