#!/usr/bin/env python3
"""Run real end-to-end connectivity checks from GNS3 zone hosts (ext-client-01 and corp-desktop-01)
across fw-edge-01 to dmz-web-01 and external targets.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

META_PATH = os.path.expanduser("~/panos-lab/gns3_meta.json")


def run_in(cid: str, cmd: str, timeout: int = 8) -> tuple[int, str]:
    try:
        p = subprocess.run(
            ["docker", "exec", cid, "sh", "-c", cmd],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        out = (p.stdout + p.stderr).strip()
        return p.returncode, out
    except subprocess.TimeoutExpired:
        return 124, "TIMEOUT (blocked or no route)"


def main() -> None:
    if not os.path.exists(META_PATH):
        print(f"ERROR: {META_PATH} not found.", file=sys.stderr)
        sys.exit(1)
    meta = json.load(open(META_PATH, encoding="utf-8"))
    c = meta["containers"]

    tests = [
        ("ext-client-01 -> dmz-web-01 HTTP:80 (inbound ALLOW)", c["ext-client-01"],
         "curl -sS --max-time 4 -o /dev/null -w 'HTTP %{http_code}' http://198.51.100.20/"),
        ("ext-client-01 -> dmz-web-01 HTTPS:443 (inbound ALLOW)", c["ext-client-01"],
         "curl -skS --max-time 4 -o /dev/null -w 'HTTPS %{http_code}' https://198.51.100.20/"),
        ("ext-client-01 -> dmz-web-01 Admin:8080 (inbound DENY)", c["ext-client-01"],
         "curl -sS --max-time 3 -o /dev/null -w 'HTTP %{http_code}' http://198.51.100.20:8080/"),
        ("corp-desktop-01 -> dmz-web-01 HTTPS:443 (internal ALLOW)", c["corp-desktop-01"],
         "curl -skS --max-time 4 -o /dev/null -w 'HTTPS %{http_code}' https://198.51.100.20/"),
        ("corp-desktop-01 -> ext-client-01 HTTP:80 (outbound ALLOW)", c["corp-desktop-01"],
         "curl -sS --max-time 4 -o /dev/null -w 'HTTP %{http_code}' http://203.0.113.10/"),
        ("corp-desktop-01 -> ext-client-01 Telnet:23 (outbound DENY)", c["corp-desktop-01"],
         "nc -z -w 3 203.0.113.10 23 && echo OPEN || echo BLOCKED"),
    ]

    print("Live dataplane probes from GNS3 zone endpoints:")
    for label, cid, cmd in tests:
        rc, out = run_in(cid, cmd)
        short = out.splitlines()[-1][:80] if out else f"rc={rc}"
        print(f"  {label:<58} => rc={rc:<3} {short}")


if __name__ == "__main__":
    main()
