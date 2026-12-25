#!/usr/bin/env python3
"""Render the security status of the newest stable release from rescan.yml's Grype reports.

Writes docs/security-status.md, the README comparison table, the badges and the
issues to file. Suppressed findings count too, so reference images compare fairly.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from render_release_report import SEVERITY_ORDER, cell, normalize_timestamp

COLUMNS = ("Critical", "High", "Medium", "Low")
ISSUE_SEVERITIES = ("Critical", "High")
JARS = "java-archive"
OWN_BASE = "Base: Wolfi, Java 21 (headless)"
# Grype cannot match mongod in the image's SBOM, so it gets no counts.
MONGOD_STATUS = "https://github.com/Jaturu/mongodb-wolfi/blob/main/docs/security-status.md#mongod-80"
MONGOD = f"MongoDB 8.0: not checked by this scan, [see mongodb-wolfi]({MONGOD_STATUS})"

README_START = "<!-- security-table:start -->"
README_END = "<!-- security-table:end -->"


def _rank(severity: str) -> int:
    try:
        return SEVERITY_ORDER.index(severity)
    except ValueError:
        return len(SEVERITY_ORDER)


def _matches(doc: dict):
    for key in ("matches", "ignoredMatches"):
        for match in doc.get(key) or []:
            yield match


def findings(doc: dict, part: str = "all") -> list[dict]:
    """One entry per CVE. part is jars, base (everything else) or all."""
    merged: dict[str, dict] = {}
    for match in _matches(doc):
        vuln = match.get("vulnerability") or {}
        artifact = match.get("artifact") or {}
        is_jar = artifact.get("type") == JARS
        if (part == "jars" and not is_jar) or (part == "base" and is_jar):
            continue
        severity = vuln.get("severity") or "Unknown"
        entry = merged.setdefault(vuln.get("id") or "unknown", {
            "id": vuln.get("id") or "unknown",
            "severity": severity,
            "type": artifact.get("type") or "",
            "packages": [],
            "fix": "",
            "reason": "",
        })
        if _rank(severity) < _rank(entry["severity"]):
            entry["severity"] = severity
        label = f"{artifact.get('name') or 'unknown'} {artifact.get('version') or ''}".strip()
        if label not in entry["packages"]:
            entry["packages"].append(label)
        versions = (vuln.get("fix") or {}).get("versions") or []
        if versions and not entry["fix"]:
            entry["fix"] = ", ".join(versions)
        rules = match.get("appliedIgnoreRules") or []
        reason = next((r.get("reason") for r in rules if r.get("reason")), "")
        if reason and not entry["reason"]:
            entry["reason"] = reason
    for entry in merged.values():
        entry["packages"].sort()
    return sorted(merged.values(), key=lambda e: (_rank(e["severity"]), e["id"]))


def count(items: list[dict]) -> dict[str, int]:
    out = {name: 0 for name in COLUMNS}
    for item in items:
        if item["severity"] in out:
            out[item["severity"]] += 1
    return out


def scan_dates(doc: dict) -> tuple[str, str]:
    descriptor = doc.get("descriptor") or {}
    database = descriptor.get("db") or {}
    built = (database.get("status") or {}).get("built") or database.get("built") or ""
    return normalize_timestamp(descriptor.get("timestamp") or ""), normalize_timestamp(built)


def _key(counts: dict[str, int]) -> tuple[int, ...]:
    return tuple(counts[c] for c in COLUMNS)


def least_vulnerable(rows) -> tuple[int, ...] | None:
    """The best base by Critical, then High, Medium and Low."""
    bases = [_key(counts) for _, part, counts in rows if part.startswith("Base:") and counts]
    return min(bases) if bases else None


def table(rows: list[tuple[str, str, dict[str, int] | None]]) -> list[str]:
    out = ["| Image | Part | " + " | ".join(COLUMNS) + " |", "|---|---|" + "---|" * len(COLUMNS)]
    best = least_vulnerable(rows)
    previous = None
    for image, part, counts in rows:
        name = "" if image == previous else f"`{cell(image)}`"
        previous = image
        values = [str(counts[c]) if counts else "-" for c in COLUMNS]
        label = cell(part)
        if part.startswith("Base:") and _key(counts) == best:
            label, values = f"**{label}**", [f"**{v}**" for v in values]
        out.append(f"| {name} | {label} | " + " | ".join(values) + " |")
    return out


def lead(rows) -> list[str]:
    """A line above the table while this project's base is the least vulnerable."""
    own = next((counts for _, part, counts in rows if part == OWN_BASE), None)
    if own is None or _key(own) != least_vulnerable(rows):
        return []
    if any(own.values()):
        return ["**The base this project builds is the least vulnerable base compared here.**", ""]
    line = "**The Wolfi and Java base this project builds has no known vulnerabilities as of the time it was scanned.**"
    others = [counts for _, part, counts in rows if part.startswith("Base:") and part != OWN_BASE]
    if others and all(any(c.values()) for c in others):
        line += " Every stock base below still has findings."
    return [line, ""]


def readme_block(rows, scanned: str) -> str:
    when = f" on {scanned[:10]}" if scanned else ""
    return "\n".join(lead(rows) + table(rows) + [
        "",
        f"Known vulnerabilities for linux/amd64 found by Grype{when}. Each CVE counts once. "
        "The other rows are stock bases that could stand in for part of this image. "
        "Re-scanned weekly and after every release. "
        "[Full findings](docs/security-status.md).",
    ])


def replace_block(text: str, block: str) -> str:
    start, end = text.find(README_START), text.find(README_END)
    if start < 0 or end < start:
        raise ValueError("README markers not found")
    return text[: start + len(README_START)] + "\n" + block + "\n" + text[end:]


def badge(label: str, counts: dict[str, int]) -> dict:
    message = ", ".join(f"{counts[n]} {n.lower()}" for n in ("Critical", "High", "Medium"))
    for severity, color in (("Critical", "red"), ("High", "orange"), ("Medium", "yellow")):
        if counts[severity]:
            break
    else:
        color = "brightgreen"
    return {"schemaVersion": 1, "label": label, "message": message, "color": color}


def _findings_table(items: list[dict], with_reason: bool) -> list[str]:
    if not items:
        return ["None."]
    header = "| CVE | Severity | Packages | Fixed in |" + (" Reviewed exception |" if with_reason else "")
    out = [header, "|---|---|---|---|" + ("---|" if with_reason else "")]
    for item in items:
        row = (
            f"| {cell(item['id'])} | {cell(item['severity'])} "
            f"| {', '.join(cell(p) for p in item['packages'])} "
            f"| {cell(item['fix']) if item['fix'] else 'No fix available'} |"
        )
        if with_reason:
            row += f" {cell(item['reason'])} |"
        out.append(row)
    return out


def render_status(image, tag, vendor, patched, rows, repo) -> str:
    scanned, built = scan_dates(vendor)
    base = findings(vendor, "base")
    for item in findings(patched, "base"):
        if all(item["id"] != b["id"] for b in base):
            base.append(item)
    base.sort(key=lambda e: (_rank(e["severity"]), e["id"]))
    vendor_jars = count(findings(vendor, "jars"))

    out = [
        "# Security status",
        "",
        f"Release `{tag}` is published as `{image}:{tag}` and `{image}:{tag}-patched`.",
    ]
    if scanned:
        line = f"Re-scanned {scanned}"
        if built:
            line += f" against a vulnerability database built {built}"
        out.append(f"{line}.")
    out += [
        "",
        "rescan.yml regenerates this page weekly and after every release from the SBOMs "
        "attached to the published images. The release notes are the build-time snapshot and "
        "do not change. This page counts every known finding including the reviewed "
        "exceptions. The reference images are counted the same way.",
        "",
        "A High or Critical finding with a fix opens a GitHub issue when it is in the base or in a jar on "
        "the -patched line, unless it is a reviewed exception. The issue closes once a re-scan no "
        "longer finds it.",
        "",
        "## Compared with other images",
        "",
        "All images are scanned for linux/amd64 in one run against the same database.",
        "",
        *lead(rows),
        *table(rows),
        "",
        "## Base",
        "",
        "The Wolfi packages and Java. Both lines share them. `mongod` is in the image too but this "
        f"scan cannot match it. Its findings are in [mongodb-wolfi]({MONGOD_STATUS}).",
        "",
        *_findings_table(base, with_reason=False),
        "",
        "## Jars on the -patched line",
        "",
        "Bundled jars still vulnerable after the swaps. A reviewed exception is listed in "
        "`.grype-ignore.yaml` and explained in [VULNERABILITIES.md](VULNERABILITIES.md).",
        "",
        *_findings_table(findings(patched, "jars"), with_reason=True),
        "",
        "## Jars on the vendor line",
        "",
        "TP-Link's jars as shipped: "
        + ", ".join(f"{vendor_jars[c]} {c}" for c in COLUMNS)
        + f". Each one is listed in the [release notes](https://github.com/{repo}/releases/tag/{tag}).",
        "",
    ]
    return "\n".join(out)


def from_trivy(doc: dict) -> dict:
    """A Trivy report in the shape of a Grype one. Trivy leaves out its exceptions itself."""
    matches = []
    for result in doc.get("Results") or []:
        kind = JARS if result.get("Type") == "jar" else result.get("Type") or ""
        for vuln in result.get("Vulnerabilities") or []:
            fixed = vuln.get("FixedVersion")
            matches.append({
                "vulnerability": {
                    "id": vuln.get("VulnerabilityID"),
                    "severity": (vuln.get("Severity") or "Unknown").capitalize(),
                    "fix": {"versions": [fixed] if fixed else []},
                },
                # Java packages are group:artifact in Trivy, artifact in Grype.
                "artifact": {
                    "name": (vuln.get("PkgName") or "unknown").rsplit(":", 1)[-1],
                    "version": vuln.get("InstalledVersion") or "",
                    "type": kind,
                },
            })
    return {"matches": matches}


def _fixable(item: dict) -> bool:
    return item["severity"] in ISSUE_SEVERITIES and bool(item["fix"])


def _base_issues(docs: list[dict], tag: str) -> list[dict]:
    """One per CVE. A rebuild picks up the fix."""
    found: dict[str, dict] = {}
    for doc in docs:
        for item in findings(doc, "base"):
            if not _fixable(item):
                continue
            entry = found.setdefault(item["id"], {**item, "packages": []})
            for package in item["packages"]:
                if package not in entry["packages"]:
                    entry["packages"].append(package)
    out = []
    for key in sorted(found):
        item = found[key]
        names = sorted({p.split(" ", 1)[0] for p in item["packages"]})
        out.append({
            "title": f"{item['id']} in {', '.join(names)}",
            "body": "\n".join([
                f"The re-scan found {item['id']} ({item['severity']}) in "
                f"{', '.join(f'`{p}`' for p in sorted(item['packages']))} in release `{tag}`.",
                "",
                f"The fixed package is out, version {item['fix']}. The next release build "
                "picks it up.",
                "",
                "This issue closes itself once a re-scan no longer finds it. Details are in "
                "[docs/security-status.md](../blob/main/docs/security-status.md).",
            ]),
        })
    return out


def _jar_issues(docs: list[dict], tag: str) -> list[dict]:
    """One per library on the -patched image, since one new version fixes all its findings."""
    found: dict[str, dict[str, dict]] = {}
    for doc in docs:
        for item in findings({"matches": doc.get("matches")}, "jars"):
            if _fixable(item):
                for package in item["packages"]:
                    found.setdefault(package.split(" ", 1)[0], {}).setdefault(item["id"], item)
    out = []
    for name in sorted(found):
        items = sorted(found[name].values(), key=lambda e: (_rank(e["severity"]), e["id"]))
        out.append({
            "title": f"Update {name} in the -patched image",
            "body": "\n".join([
                f"The re-scan found these in `{name}` in release `{tag}-patched`.",
                "",
                *_findings_table(items, with_reason=False),
                "",
                "Pin a fixed version in `image/build/jar-patches/`, or record why none works in "
                "`.grype-ignore.yaml` and `.trivyignore.yaml`. See "
                "[docs/VULNERABILITIES.md](../blob/main/docs/VULNERABILITIES.md).",
                "",
                "This issue closes itself once a release without them is re-scanned.",
            ]),
        })
    return out


def issues(docs: list[dict], tag: str) -> list[dict]:
    """High and Critical findings with a fix and no reviewed exception."""
    return _base_issues(docs, tag) + _jar_issues(docs, tag)


def _load(path: Path) -> dict:
    return json.loads(path.read_text())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--repo", required=True, help="owner/name, for the release link")
    parser.add_argument("--vendor", required=True, type=Path, help="Grype report of TAG")
    parser.add_argument("--patched", required=True, type=Path, help="Grype report of TAG-patched")
    parser.add_argument("--patched-trivy", type=Path, help="Trivy report of TAG-patched, for the issues")
    parser.add_argument("--reference", action="append", default=[], metavar="IMAGE|PART=GRYPE_JSON")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--badge-base", type=Path)
    parser.add_argument("--badge-jars", type=Path)
    parser.add_argument("--readme", type=Path)
    parser.add_argument("--issues", type=Path)
    args = parser.parse_args(argv)

    vendor, patched = _load(args.vendor), _load(args.patched)
    name = args.image.rsplit("/", 1)[-1]
    rows = [
        (f"{name}:{args.tag}", "Jars bundled by TP-Link", count(findings(vendor, "jars"))),
        (f"{name}:{args.tag}", OWN_BASE, count(findings(vendor, "base"))),
        (f"{name}:{args.tag}", MONGOD, None),
        (f"{name}:{args.tag}-patched", "Jars, vulnerable ones swapped", count(findings(patched, "jars"))),
    ]
    for entry in args.reference:
        label, _, path = entry.rpartition("=")
        image, _, part = label.partition("|")
        if not image or not part or not path:
            parser.error(f"expected IMAGE|PART=GRYPE_JSON, got {entry!r}")
        rows.append((image, part, count(findings(_load(Path(path))))))

    body = render_status(args.image, args.tag, vendor, patched, rows, args.repo)
    if args.output:
        args.output.write_text(body)
    else:
        sys.stdout.write(body)
    if args.badge_base:
        args.badge_base.write_text(json.dumps(badge("Wolfi and Java base", rows[1][2]), indent=2) + "\n")
    if args.badge_jars:
        args.badge_jars.write_text(json.dumps(badge("TP-Link jars", rows[0][2]), indent=2) + "\n")
    if args.readme:
        args.readme.write_text(replace_block(args.readme.read_text(), readme_block(rows, scan_dates(vendor)[0])))
    if args.issues:
        docs = [vendor, patched]
        if args.patched_trivy:
            docs.append(from_trivy(_load(args.patched_trivy)))
        args.issues.write_text(json.dumps(issues(docs, args.tag), indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
