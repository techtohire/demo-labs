#!/usr/bin/env python3
"""Read-only Cisco IOS + Infrahub MCP-style tool layer with strict command guardrails.

Only strictly read-only show/ping commands are permitted by run_cisco_show_command.
Any configuration, write, reload, or erase command is refused before opening SSH.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from netmiko import ConnectHandler

INFRAHUB_ADDR = os.environ.get("INFRAHUB_ADDRESS", "http://127.0.0.1:8000").rstrip("/")

DEVICE_MAP = {
    "core-rtr-01": {"ip": "192.0.2.11", "role": "core-router"},
    "core-rtr-02": {"ip": "192.0.2.12", "role": "core-router"},
    "dist-sw-01": {"ip": "192.0.2.21", "role": "dist-switch"},
    "access-sw-01": {"ip": "192.0.2.22", "role": "access-switch"},
}

ALLOWED_PREFIXES = (
    "show ",
    "ping ",
    "traceroute ",
)

BLOCKED_PATTERNS = re.compile(
    r"\b(conf|configure|reload|erase|delete|write|copy|debug|clear|no\s+|shutdown|format)\b|[|;>&`]",
    re.I,
)

# Allow safe Cisco output pipe filters like "| section", "| include", "| begin", "| exclude"
SAFE_PIPE_RE = re.compile(r"^\s*(show|ping)\s+[A-Za-z0-9./:_\- ]+(\|\s*(section|include|begin|exclude)\s+[A-Za-z0-9./:_\- ]+)?$")

INFRAHUB_QUERY = """
query CiscoIntent {
  CiscoDevice {
    edges {
      node {
        hostname { value }
        mgmt_ip { value }
        role { value }
        local_asn { value }
        loopback_ip { value }
        vlans { edges { node { vlan_id { value } name { value } } } }
        interfaces {
          edges {
            node {
              name { value }
              ip_address { value }
              netmask { value }
              switchport_mode { value }
              access_vlan { value }
              description { value }
              enabled { value }
            }
          }
        }
        bgp_sessions {
          edges {
            node {
              name { value }
              peer_ip { value }
              remote_asn { value }
              advertise_network { value }
              advertise_mask { value }
              description { value }
            }
          }
        }
      }
    }
  }
}
"""


def _connect(ip: str):
    return ConnectHandler(
        device_type="cisco_ios",
        host=ip,
        username=os.environ.get("CISCO_USER", "admin"),
        password=os.environ.get("CISCO_PASS", "<lab-password>"),
        fast_cli=False,
        conn_timeout=20,
    )


def list_managed_devices() -> dict:
    return {"managed_devices": DEVICE_MAP}


def get_infrahub_intent(device: str = "", branch: str = "main") -> dict:
    """Query Infrahub GraphQL for the approved Source-of-Truth state."""
    req = urllib.request.Request(
        f"{INFRAHUB_ADDR}/graphql/{branch}",
        data=json.dumps({"query": INFRAHUB_QUERY}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    nodes = [e["node"] for e in data["data"]["CiscoDevice"]["edges"]]
    result = []
    for n in nodes:
        host = n["hostname"]["value"]
        if device and device.lower() != host.lower():
            continue
        result.append(
            {
                "hostname": host,
                "mgmt_ip": n["mgmt_ip"]["value"],
                "role": n["role"]["value"],
                "local_asn": n["local_asn"]["value"],
                "loopback_ip": n["loopback_ip"]["value"],
                "vlans": [
                    {"vlan_id": e["node"]["vlan_id"]["value"], "name": e["node"]["name"]["value"]}
                    for e in n["vlans"]["edges"]
                ],
                "interfaces": [
                    {
                        "name": e["node"]["name"]["value"],
                        "ip": e["node"]["ip_address"]["value"],
                        "mask": e["node"]["netmask"]["value"],
                        "mode": e["node"]["switchport_mode"]["value"],
                        "access_vlan": e["node"]["access_vlan"]["value"],
                        "description": e["node"]["description"]["value"],
                        "enabled": e["node"]["enabled"]["value"],
                    }
                    for e in n["interfaces"]["edges"]
                ],
                "bgp_sessions": [
                    {
                        "name": e["node"]["name"]["value"],
                        "peer_ip": e["node"]["peer_ip"]["value"],
                        "remote_asn": e["node"]["remote_asn"]["value"],
                        "advertise_network": e["node"]["advertise_network"]["value"],
                    }
                    for e in n["bgp_sessions"]["edges"]
                ],
            }
        )
    return {"branch": branch, "devices": result}


def run_cisco_show_command(device: str, command: str) -> dict:
    """Execute a strictly read-only Cisco IOS show/ping command on a managed lab device."""
    cmd = command.strip()
    if device not in DEVICE_MAP:
        return {"ok": False, "error": f"Unknown device '{device}'. Allowed: {list(DEVICE_MAP)}"}

    cmd_lower = cmd.lower()
    if not any(cmd_lower.startswith(p) for p in ALLOWED_PREFIXES):
        return {
            "ok": False,
            "blocked_by_guardrail": True,
            "error": f"GUARDRAIL REFUSED: '{cmd}' is not an allowed read-only command (only show/ping permitted).",
        }
    # Check before any safe pipe filter for forbidden write/destructive keywords
    base_part = cmd.split("|", 1)[0]
    if BLOCKED_PATTERNS.search(base_part) or not SAFE_PIPE_RE.match(cmd):
        return {
            "ok": False,
            "blocked_by_guardrail": True,
            "error": f"GUARDRAIL REFUSED: '{cmd}' violates read-only policy.",
        }

    ip = DEVICE_MAP[device]["ip"]
    with _connect(ip) as conn:
        out = conn.send_command(cmd, read_timeout=30)
    # Trim very long show outputs to keep context crisp
    if len(out) > 3500:
        out = out[:3500] + "\n... [truncated]"
    return {"ok": True, "device": device, "ip": ip, "command": cmd, "output": out}


def apply_approved_fix(device: str, commands: list[str]) -> dict:
    """Apply an operator-approved Cisco IOS config change and save startup-config."""
    if device not in DEVICE_MAP:
        return {"ok": False, "error": f"Unknown device '{device}'"}
    for c in commands:
        if re.search(r"\b(reload|erase|delete|format)\b", c, re.I):
            return {"ok": False, "blocked_by_guardrail": True, "error": f"Destructive command refused: {c}"}
    ip = DEVICE_MAP[device]["ip"]
    with _connect(ip) as conn:
        out = conn.send_config_set(commands, cmd_verify=False, read_timeout=30)
        ios_errors = [ln.strip() for ln in out.splitlines() if ln.strip().startswith("%")]
        conn.save_config()
    return {
        "ok": True,
        "device": device,
        "ip": ip,
        "applied_commands": commands,
        "ios_warnings": ios_errors,
        "output_tail": out[-600:],
    }


TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "list_managed_devices",
            "description": "List all managed Cisco routers and switches in the GNS3 lab with their management IPs and roles.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_infrahub_intent",
            "description": "Query Infrahub (the approved Network Source of Truth) for expected VLANs, interfaces, IP addresses, and BGP sessions.",
            "parameters": {
                "type": "object",
                "properties": {
                    "device": {"type": "string", "description": "Optional hostname filter, e.g. core-rtr-01 or dist-sw-01"},
                    "branch": {"type": "string", "description": "Infrahub branch name (default: main)"},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_cisco_show_command",
            "description": "Run a read-only Cisco IOS 'show' or 'ping' command on a live GNS3 router or switch. Write/config commands are blocked by guardrail.",
            "parameters": {
                "type": "object",
                "properties": {
                    "device": {"type": "string", "description": "Managed Cisco hostname: core-rtr-01, core-rtr-02, dist-sw-01, or access-sw-01"},
                    "command": {"type": "string", "description": "Read-only Cisco IOS command, e.g. 'show ip bgp summary' or 'show interfaces trunk'"},
                },
                "required": ["device", "command"],
            },
        },
    },
]

TOOL_DISPATCH = {
    "list_managed_devices": lambda args: list_managed_devices(),
    "get_infrahub_intent": lambda args: get_infrahub_intent(args.get("device", ""), args.get("branch", "main")),
    "run_cisco_show_command": lambda args: run_cisco_show_command(args["device"], args["command"]),
}

if __name__ == "__main__":
    # Quick guardrail self-test when invoked directly
    print("Guardrail test (reload):", json.dumps(run_cisco_show_command("core-rtr-01", "reload"), indent=2))
    print("Guardrail test (configure terminal):", json.dumps(run_cisco_show_command("core-rtr-01", "configure terminal"), indent=2))
