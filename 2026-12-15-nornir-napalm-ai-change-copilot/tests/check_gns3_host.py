#!/usr/bin/env python3
"""Check GNS3 server, project, and running nodes on demo-lab (redacted).

Reads GNS3 Basic Auth credentials dynamically from
~/.config/GNS3/2.2/gns3_server.conf and NEVER prints the password.
"""

from __future__ import annotations

import argparse
import base64
import configparser
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from redact import Redactor

EXPECTED_NODES = {
    "vyos-r1",
    "vyos-r2",
    "frr-r3",
    "frr-r4",
    "ovs-sw1",
    "ctrl",
}


def load_gns3_auth(conf_path: Path) -> tuple[str, dict[str, str]]:
    cfg = configparser.ConfigParser()
    cfg.read(conf_path, encoding="utf-8")
    host = cfg.get("Server", "host", fallback="127.0.0.1").strip()
    if host in ("0.0.0.0", ""):
        host = "127.0.0.1"
    port = cfg.get("Server", "port", fallback="3080").strip()
    user = cfg.get("Server", "user", fallback="admin").strip()
    password = cfg.get("Server", "password", fallback="").strip()
    auth_enabled = cfg.getboolean("Server", "auth", fallback=bool(password))

    headers: dict[str, str] = {"Accept": "application/json"}
    if auth_enabled and user and password:
        token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
        headers["Authorization"] = f"Basic {token}"
    return f"http://{host}:{port}", headers


def api_get(base_url: str, path: str, headers: dict[str, str]) -> object:
    req = urllib.request.Request(f"{base_url}{path}", headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify GNS3 project & nodes are running.")
    parser.add_argument("--project", default="nornir-napalm-copilot", help="GNS3 project name")
    parser.add_argument(
        "--gns3-conf",
        type=Path,
        default=Path.home() / ".config" / "GNS3" / "2.2" / "gns3_server.conf",
    )
    parser.add_argument("--out", type=Path, default=None, help="Optional file to save redacted report")
    args = parser.parse_args()

    redactor = Redactor(gns3_conf=args.gns3_conf)
    lines: list[str] = []
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines.append(f"=== GNS3 Lab Node Verification ({ts}) ===")

    try:
        base_url, headers = load_gns3_auth(args.gns3_conf)
        version_info = api_get(base_url, "/v2/version", headers)
        lines.append(f"GNS3 Server Version: {version_info.get('version')} (local={version_info.get('local')})")

        projects = api_get(base_url, "/v2/projects", headers)
        project = next((p for p in projects if p.get("name") == args.project), None)
        if not project:
            lines.append(f"ERROR: Project '{args.project}' not found.")
            output = redactor.scrub("\n".join(lines) + "\n")
            if args.out:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(output, encoding="utf-8", newline="\n")
            print(output, end="")
            return 1

        proj_id = project["project_id"]
        lines.append(f"Project: {project['name']} | status={project.get('status')}")

        nodes = api_get(base_url, f"/v2/projects/{proj_id}/nodes", headers)
        links = api_get(base_url, f"/v2/projects/{proj_id}/links", headers)
        lines.append(f"Total Nodes: {len(nodes)} | Total Links: {len(links)}")
        lines.append("")
        lines.append(f"{'NODE':<14} {'TYPE':<10} {'STATUS':<10} {'CONSOLE':<10} {'POS (x,y)'}")
        lines.append("-" * 62)

        seen_started: set[str] = set()
        nat_started = False
        for node in sorted(nodes, key=lambda n: n.get("name", "")):
            name = node.get("name", "")
            ntype = node.get("node_type", "")
            status = node.get("status", "")
            console_type = node.get("console_type") or "-"
            pos = f"({node.get('x')},{node.get('y')})"
            lines.append(f"{name:<14} {ntype:<10} {status:<10} {console_type:<10} {pos}")
            if status == "started":
                seen_started.add(name)
                if ntype == "nat" or name.lower().startswith("nat"):
                    nat_started = True

        missing = sorted(EXPECTED_NODES - seen_started)
        lines.append("")
        if not missing and nat_started:
            lines.append("RESULT: PASS - All 6 lab nodes + NAT are started.")
            rc = 0
        else:
            lines.append(f"RESULT: FAIL - Missing/stopped expected nodes: {missing}, nat_started={nat_started}")
            rc = 1

    except (urllib.error.URLError, Exception) as exc:
        lines.append(f"ERROR: GNS3 API check failed: {exc}")
        rc = 1

    output = redactor.scrub("\n".join(lines) + "\n")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output, encoding="utf-8", newline="\n")
    print(output, end="")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
