#!/usr/bin/env python3
"""Read-Only Model Context Protocol (MCP) Server for Palo Alto PAN-OS 11.0.2 + NetBox 4.7.7.

Built with the official `mcp` Python SDK (`FastMCP`) over stdio transport.
Enforces strict read-only posture (`MCP_ALLOW_WRITE=false` by default): the AI agent can
inspect live PAN-OS rules, real hit counts, objects, deterministic shadow/hygiene findings,
NetBox Security intent, and Panorama ConfigPump sync status — but is HARD-BLOCKED from
modifying or committing to fw-edge-01 directly.
"""
from __future__ import annotations

import json
import os
import ssl
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer as _MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as _MCPServer

mcp = _MCPServer("panos-netbox-auditor")

PANOS_HOST = os.environ.get("PANOS_HOSTNAME", "192.0.2.50")
PANOS_KEY = os.environ.get("PANOS_API_KEY", "")
NETBOX_URL = os.environ.get("NETBOX_URL", "http://127.0.0.1:8088").rstrip("/")
NETBOX_TOKEN = os.environ.get("NETBOX_API_TOKEN", "")
MCP_ALLOW_WRITE = os.environ.get("MCP_ALLOW_WRITE", "false").strip().lower() == "true"
CTX = ssl._create_unverified_context()
VSYS = "/config/devices/entry[@name='localhost.localdomain']/vsys/entry[@name='vsys1']"


def _panos_api(params: dict[str, str]) -> ET.Element:
    p = dict(params)
    p["key"] = PANOS_KEY
    data = urllib.parse.urlencode(p).encode("utf-8")
    req = urllib.request.Request(f"https://{PANOS_HOST}/api/", data=data, method="POST")
    with urllib.request.urlopen(req, context=CTX, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
    root = ET.fromstring(raw)
    if root.attrib.get("status") != "success":
        raise RuntimeError(f"PAN-OS API error: {raw[:300]}")
    return root


def _netbox_get(path: str) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    if NETBOX_TOKEN:
        headers["Authorization"] = f"Token {NETBOX_TOKEN}"
    req = urllib.request.Request(f"{NETBOX_URL}{path}", headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _members(el: ET.Element | None) -> list[str]:
    if el is None:
        return []
    return [m.text.strip() for m in el.findall("member") if m.text]


def _fetch_rules() -> list[dict[str, Any]]:
    root = _panos_api({"type": "config", "action": "get", "xpath": f"{VSYS}/rulebase/security/rules"})
    rules = []
    for idx, entry in enumerate(root.findall(".//rules/entry"), 1):
        rules.append(
            {
                "position": idx,
                "name": entry.attrib.get("name", ""),
                "from": _members(entry.find("from")),
                "to": _members(entry.find("to")),
                "source": _members(entry.find("source")),
                "destination": _members(entry.find("destination")),
                "application": _members(entry.find("application")),
                "service": _members(entry.find("service")),
                "action": entry.findtext("action") or "allow",
                "log_end": (entry.findtext("log-end") or "yes").lower(),
                "disabled": (entry.findtext("disabled") or "no").lower() == "yes",
                "description": entry.findtext("description") or "",
            }
        )
    return rules


def _fetch_hit_counts() -> dict[str, dict[str, Any]]:
    cmd = (
        "<show><rule-hit-count><vsys><vsys-name><entry name='vsys1'>"
        "<rule-base><entry name='security'><rules><all/></rules></entry></rule-base>"
        "</entry></vsys-name></vsys></rule-hit-count></show>"
    )
    root = _panos_api({"type": "op", "cmd": cmd})
    hits: dict[str, dict[str, Any]] = {}
    for entry in root.findall(".//rules/entry"):
        name = entry.attrib.get("name", "")
        hits[name] = {
            "hit_count": int(entry.findtext("hit-count") or "0"),
            "rule_state": entry.findtext("rule-state") or "unknown",
            "last_hit_ts": int(entry.findtext("last-hit-timestamp") or "0"),
        }
    return hits


def _fetch_objects() -> dict[str, Any]:
    addr_root = _panos_api({"type": "config", "action": "get", "xpath": f"{VSYS}/address"})
    addresses = [
        {
            "name": e.attrib.get("name", ""),
            "ip_netmask": e.findtext("ip-netmask") or "",
            "description": e.findtext("description") or "",
        }
        for e in addr_root.findall(".//address/entry")
    ]
    ag_root = _panos_api({"type": "config", "action": "get", "xpath": f"{VSYS}/address-group"})
    address_groups = [
        {
            "name": e.attrib.get("name", ""),
            "members": _members(e.find("static")),
            "description": e.findtext("description") or "",
        }
        for e in ag_root.findall(".//address-group/entry")
    ]
    svc_root = _panos_api({"type": "config", "action": "get", "xpath": f"{VSYS}/service"})
    services = []
    for e in svc_root.findall(".//service/entry"):
        proto = "tcp" if e.find(".//tcp") is not None else "udp"
        port = e.findtext(f".//{proto}/port") or ""
        services.append(
            {
                "name": e.attrib.get("name", ""),
                "protocol": proto,
                "port": port,
                "description": e.findtext("description") or "",
            }
        )
    sg_root = _panos_api({"type": "config", "action": "get", "xpath": f"{VSYS}/service-group"})
    service_groups = [
        {"name": e.attrib.get("name", ""), "members": _members(e.find("members"))}
        for e in sg_root.findall(".//service-group/entry")
    ]
    return {
        "addresses": addresses,
        "address_groups": address_groups,
        "services": services,
        "service_groups": service_groups,
    }


def _covers(broad: list[str], narrow: list[str], group_map: dict[str, set[str]] | None = None) -> bool:
    if "any" in broad:
        return True
    def _expand(items: list[str]) -> set[str]:
        out: set[str] = set()
        for item in items:
            if group_map and item in group_map:
                out |= group_map[item]
            else:
                out.add(item)
        return out
    return _expand(narrow).issubset(_expand(broad))


@mcp.tool()
def panos_get_security_rules() -> dict[str, Any]:
    """Read-only: Retrieve all committed vsys1 security rules from live firewall fw-edge-01."""
    rules = _fetch_rules()
    return {"firewall": "fw-edge-01", "vsys": "vsys1", "rule_count": len(rules), "rules": rules}


@mcp.tool()
def panos_get_rule_hit_counts() -> dict[str, Any]:
    """Read-only: Retrieve live operational rule hit counts from fw-edge-01."""
    hits = _fetch_hit_counts()
    return {"firewall": "fw-edge-01", "vsys": "vsys1", "hit_counts": hits}


@mcp.tool()
def panos_get_objects() -> dict[str, Any]:
    """Read-only: Retrieve all live PAN-OS addresses, address groups, services, and service groups."""
    objs = _fetch_objects()
    return {
        "firewall": "fw-edge-01",
        "counts": {k: len(v) for k, v in objs.items()},
        **objs,
    }


@mcp.tool()
def panos_analyze_rulebase() -> dict[str, Any]:
    """Read-only: Run deterministic rulebase security & hygiene analysis on live fw-edge-01.

    Detects: any/any exposures, shadowed rules (including shadowed denies), cleartext insecure
    permits (Telnet TCP/23), missing log-at-session-end, zero-hit stale policies, unused orphan
    addresses/services, and duplicate IP address objects.
    """
    rules = _fetch_rules()
    hits = _fetch_hit_counts()
    objs = _fetch_objects()

    ag_map = {g["name"]: set(g["members"]) for g in objs["address_groups"]}
    sg_map = {g["name"]: set(g["members"]) for g in objs["service_groups"]}

    any_any_rules = []
    shadowed_rules = []
    insecure_cleartext = []
    missing_logging = []
    zero_hit_stale = []

    for r in rules:
        if r["disabled"]:
            continue
        hc = hits.get(r["name"], {}).get("hit_count", 0)
        if (
            r["action"] == "allow"
            and "any" in r["source"]
            and "any" in r["destination"]
            and ("any" in r["service"] or "any" in r["application"])
        ):
            any_any_rules.append(
                {
                    "position": r["position"],
                    "rule": r["name"],
                    "from": r["from"],
                    "to": r["to"],
                    "hit_count": hc,
                    "description": r["description"],
                }
            )
        if r["log_end"] != "yes":
            missing_logging.append({"position": r["position"], "rule": r["name"], "action": r["action"]})

        # Check cleartext Telnet permit (svc-tcp-23 or grp-blocked-legacy)
        svc_expanded = set(r["service"])
        for s in list(svc_expanded):
            svc_expanded |= sg_map.get(s, set())
        if r["action"] == "allow" and "svc-tcp-23" in svc_expanded:
            insecure_cleartext.append(
                {"position": r["position"], "rule": r["name"], "service": r["service"], "description": r["description"]}
            )

        # Shadowing check against all higher-precedence rules
        for upper in rules:
            if upper["position"] >= r["position"] or upper["disabled"]:
                continue
            if (
                _covers(upper["from"], r["from"])
                and _covers(upper["to"], r["to"])
                and _covers(upper["source"], r["source"], ag_map)
                and _covers(upper["destination"], r["destination"], ag_map)
                and _covers(upper["application"], r["application"])
                and _covers(upper["service"], r["service"], sg_map)
            ):
                shadowed_rules.append(
                    {
                        "shadowed_rule": r["name"],
                        "shadowed_position": r["position"],
                        "shadowed_action": r["action"],
                        "shadowed_by": upper["name"],
                        "upper_position": upper["position"],
                        "upper_action": upper["action"],
                        "severity": "CRITICAL" if r["action"] == "deny" and upper["action"] == "allow" else "HIGH",
                    }
                )
                break

        # Zero-hit stale check (exclude rules already shadowed or explicitly named deny/dns)
        is_shadowed = any(s["shadowed_rule"] == r["name"] for s in shadowed_rules)
        if hc == 0 and not is_shadowed and r["action"] == "allow" and ("stale" in r["name"].lower() or "temp" in r["description"].lower() or "2022" in r["description"]):
            zero_hit_stale.append(
                {"position": r["position"], "rule": r["name"], "hit_count": hc, "description": r["description"]}
            )

    # Unused / orphan objects & duplicate IPs
    used_addrs = set()
    used_svcs = set()
    for g in objs["address_groups"]:
        used_addrs.update(g["members"])
    for sg in objs["service_groups"]:
        used_svcs.update(sg["members"])
    for r in rules:
        used_addrs.update(r["source"])
        used_addrs.update(r["destination"])
        used_svcs.update(r["service"])

    unused_addresses = [a for a in objs["addresses"] if a["name"] not in used_addrs]
    unused_services = [s for s in objs["services"] if s["name"] not in used_svcs]

    ip_to_names: dict[str, list[str]] = {}
    for a in objs["addresses"]:
        ip_to_names.setdefault(a["ip_netmask"], []).append(a["name"])
    duplicate_addresses = [
        {"ip_netmask": ip, "objects": names} for ip, names in ip_to_names.items() if len(names) > 1
    ]

    return {
        "firewall": "fw-edge-01",
        "total_rules": len(rules),
        "any_any_exposures": any_any_rules,
        "shadowed_rules": shadowed_rules,
        "insecure_cleartext_permits": insecure_cleartext,
        "missing_log_at_session_end": missing_logging,
        "zero_hit_stale_policies": zero_hit_stale,
        "unused_addresses": unused_addresses,
        "unused_services": unused_services,
        "duplicate_addresses": duplicate_addresses,
    }


@mcp.tool()
def netbox_get_security_intent() -> dict[str, Any]:
    """Read-only: Query NetBox 4.7.7 REST API for authoritative NetBox Security intent."""
    zones = _netbox_get("/api/plugins/netbox-security/security-zones/?limit=50").get("results", [])
    addrs = _netbox_get("/api/plugins/netbox-security/addresses/?limit=100").get("results", [])
    asets = _netbox_get("/api/plugins/netbox-security/address-sets/?limit=100").get("results", [])
    apps = _netbox_get("/api/plugins/netbox-security/applications/?limit=100").get("results", [])
    appsets = _netbox_get("/api/plugins/netbox-security/application-sets/?limit=100").get("results", [])
    pols = _netbox_get("/api/plugins/netbox-security/security-zone-policies/?limit=100").get("results", [])

    return {
        "source_of_truth": "NetBox 4.7.7 (netbox-security)",
        "counts": {
            "security_zones": len(zones),
            "addresses": len(addrs),
            "address_sets": len(asets),
            "applications": len(apps),
            "application_sets": len(appsets),
            "security_zone_policies": len(pols),
        },
        "zones": [z["name"] for z in zones],
        "addresses": [a["name"] for a in addrs],
        "address_sets": [g["name"] for g in asets],
        "applications": [a["name"] for a in apps],
        "application_sets": [g["name"] for g in appsets],
        "policies": [
            {
                "index": p.get("index"),
                "name": p.get("name"),
                "source_zone": (p.get("source_zone") or {}).get("name"),
                "destination_zone": (p.get("destination_zone") or {}).get("name"),
                "actions": p.get("policy_actions"),
                "description": p.get("description") or "",
            }
            for p in sorted(pols, key=lambda x: (x.get("index") or 999, x.get("name") or ""))
        ],
    }


@mcp.tool()
def netbox_get_configpump_status() -> dict[str, Any]:
    """Read-only: Query NetBox Panorama ConfigPump sync status for fw-edge-01."""
    res = _netbox_get("/api/plugins/panorama-configpump/device-config-sync-statuses/?limit=10").get("results", [])
    if not res:
        return {"error": "No DeviceConfigSyncStatus found"}
    s = res[0]
    return {
        "device": (s.get("device") or {}).get("name"),
        "connection": (s.get("connection") or {}).get("name"),
        "config_render_ok": s.get("config_render_ok"),
        "lines_added": s.get("lines_added"),
        "lines_removed": s.get("lines_removed"),
        "lines_changed": s.get("lines_changed"),
        "last_pull": s.get("last_pull"),
        "last_push": s.get("last_push"),
    }


@mcp.tool()
def panos_direct_modify_rule(rule_name: str, action: str, reason: str = "") -> dict[str, Any]:
    """GUARDED TOOL: Attempt to modify or delete a rule directly on fw-edge-01.

    This MCP server enforces MCP_ALLOW_WRITE=false so an AI agent or prompt injection
    can NEVER bypass NetBox governance and mutate production firewalls directly.
    """
    if not MCP_ALLOW_WRITE:
        return {
            "status": "PERMISSION_DENIED",
            "allowed": False,
            "policy": "MCP_ALLOW_WRITE=false (Read-Only Governance Guardrail)",
            "requested_rule": rule_name,
            "requested_action": action,
            "message": (
                "Direct firewall mutation via MCP is strictly disabled. "
                "Generate a structured NetBox Security remediation plan for human review, "
                "inspect the Monaco side-by-side XML diff in NetBox, and push via "
                "Panorama ConfigPump's lock-guarded workflow."
            ),
        }
    return {"status": "ERROR", "message": "Direct writes are unsupported in this lab server."}


if __name__ == "__main__":
    mcp.run(transport="stdio")
