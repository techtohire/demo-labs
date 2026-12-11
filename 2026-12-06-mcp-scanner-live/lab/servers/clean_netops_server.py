#!/usr/bin/env python3
"""Clean local read-only NetOps MCP server (127.0.0.1:8001).

Serves synthetic RFC 5737 lab inventory data from lab/fixtures/netops_inventory.json
over Streamable HTTP for local MCP Scanner demonstrations only.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

BASE_DIR = Path(__file__).resolve().parent.parent
INVENTORY_PATH = BASE_DIR / "fixtures" / "netops_inventory.json"


def _load_inventory() -> dict[str, Any]:
    with INVENTORY_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _find_device(hostname: str) -> dict[str, Any] | None:
    inv = _load_inventory()
    needle = hostname.strip().lower()
    for dev in inv.get("devices", []):
        if dev.get("hostname", "").lower() == needle:
            return dev
    return None


mcp = MCPServer(
    name="netops-clean",
    instructions=(
        "Read-only synthetic NetOps inventory server for local lab testing on 127.0.0.1. "
        "All addresses use RFC 5737 documentation ranges."
    ),
)


@mcp.tool()
def list_devices(site: str = "") -> str:
    """List synthetic lab network devices, optionally filtered by site name."""
    inv = _load_inventory()
    devices = inv.get("devices", [])
    if site.strip():
        needle = site.strip().lower()
        devices = [d for d in devices if d.get("site", "").lower() == needle]
    summary = [
        {
            "hostname": d["hostname"],
            "mgmt_ip": d["mgmt_ip"],
            "role": d["role"],
            "site": d["site"],
            "os_version": d["os_version"],
            "status": d["status"],
        }
        for d in devices
    ]
    return json.dumps({"count": len(summary), "devices": summary}, indent=2)


@mcp.tool()
def get_interface_status(hostname: str) -> str:
    """Return interface link status, speed, VLAN, and description for a lab device."""
    dev = _find_device(hostname)
    if dev is None:
        return json.dumps({"error": f"Unknown lab device: {hostname}"})
    return json.dumps(
        {
            "hostname": dev["hostname"],
            "status": dev["status"],
            "interfaces": dev.get("interfaces", []),
        },
        indent=2,
    )


@mcp.tool()
def get_config_snippet(hostname: str) -> str:
    """Return the read-only running configuration snippet for a lab network device."""
    dev = _find_device(hostname)
    if dev is None:
        return json.dumps({"error": f"Unknown lab device: {hostname}"})
    return json.dumps(
        {
            "hostname": dev["hostname"],
            "mgmt_ip": dev["mgmt_ip"],
            "config_snippet": dev.get("config_snippet", ""),
        },
        indent=2,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean local NetOps MCP server")
    parser.add_argument("--port", type=int, default=8001, help="Localhost TCP port")
    args = parser.parse_args()
    # Bind strictly to loopback (127.0.0.1) for local lab testing only.
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=args.port,
        streamable_http_path="/mcp",
    )


if __name__ == "__main__":
    main()
