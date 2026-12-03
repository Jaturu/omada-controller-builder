#!/usr/bin/env python3
"""Capture normalized API responses from a running controller.

Usage: capture.py --base URL --username U --password P \
                  --endpoints FILE --outdir DIR

Volatile fields (timestamps, tokens, per-run runtime values) are stripped,
and the stripped key paths are recorded per endpoint so the differ can
verify both sides shed the same fields.
"""
import argparse
import json
import pathlib
import re
import ssl
import sys
import urllib.request

VOLATILE_KEY_RE = re.compile(
    r"(?i)^(token|.*time(stamp)?|uptime|.*uptime|lastLogin.*|loginIp|ip"
    r"|mac(Address)?|serverTime|systemTime|runTime|.*Date)$"
)


def strip_volatile(node, path="", removed=None):
    if removed is None:
        removed = []
    if isinstance(node, dict):
        out = {}
        for key, value in sorted(node.items()):
            child_path = f"{path}.{key}" if path else key
            if VOLATILE_KEY_RE.match(key):
                removed.append(child_path)
                continue
            out[key] = strip_volatile(value, child_path, removed)
        return out
    if isinstance(node, list):
        return [strip_volatile(v, f"{path}[]", removed) for v in node]
    return node


class Client:
    def __init__(self, base):
        self.base = base.rstrip("/")
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ctx),
            urllib.request.HTTPCookieProcessor(),
        )
        self.token = None
        self.cid = None

    def request(self, path, body=None):
        url = f"{self.base}/{path}"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data)
        req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Csrf-Token", self.token)
        with self.opener.open(req, timeout=30) as resp:
            return json.loads(resp.read())

    def login(self, username, password):
        info = self.request("api/info")
        self.cid = info["result"]["omadacId"]
        resp = self.request(
            f"{self.cid}/api/v2/login",
            {"username": username, "password": password},
        )
        if resp.get("errorCode") != 0:
            sys.exit(f"login failed: {resp}")
        self.token = resp["result"]["token"]

    def first_site_id(self):
        resp = self.request(
            f"{self.cid}/api/v2/sites?currentPage=1&currentPageSize=1"
        )
        return resp["result"]["data"][0]["id"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--username", required=True)
    ap.add_argument("--password", required=True)
    ap.add_argument("--endpoints", required=True)
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()

    outdir = pathlib.Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    client = Client(args.base)
    client.login(args.username, args.password)
    site = client.first_site_id()

    lines = pathlib.Path(args.endpoints).read_text().splitlines()
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        endpoint = line.replace("{site}", site)
        path = endpoint if endpoint == "api/info" else f"{client.cid}/{endpoint}"
        raw = client.request(path)
        removed = []
        clean = strip_volatile(raw, removed=removed)
        record = {"endpoint": line, "removed_fields": sorted(set(removed)),
                  "response": clean}
        name = re.sub(r"[^A-Za-z0-9]+", "_", line).strip("_") + ".json"
        (outdir / name).write_text(json.dumps(record, indent=1, sort_keys=True))
        print(f"captured {line} (stripped {len(set(removed))} volatile fields)")


if __name__ == "__main__":
    main()
