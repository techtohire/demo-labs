#!/usr/bin/env python3
"""
Strictly Read-Only Model Context Protocol (MCP) JSON-RPC 2.0 Server for Cisco IOSv & Arista cEOS.
- Exposes ONLY 4 whitelisted read-only diagnostic tools (get_ospf_neighbors, get_ospf_interfaces,
  get_route_table, get_recent_logs).
- HARD-DENIES any write/mutating tool call (push_config, configure_interface, fix_ospf_area, etc.)
  with JSON-RPC error -32003 (POLICY_DENIED: READ_ONLY_MCP_SERVER) and logs every call to JSONL!
"""
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

AUDIT_PATH = Path(os.environ.get("MCP_AUDIT_LOG", "captures/mcp-audit.jsonl"))
NS_PID = os.environ.get("MCP_NETNS_PID", "").strip()
SSH_USER = os.environ.get("NETOPS_SSH_USER", "admin")
SSH_PASS = os.environ.get("NETOPS_SSH_PASS", "LabAdmin2026!")

DEVICES = {
    "Core-IOSv": {"ip": os.environ.get("CORE_IOSV_IP", "10.175.0.11"), "os": "ios"},
    "Edge-cEOS": {"ip": os.environ.get("EDGE_CEOS_IP", "10.175.0.12"), "os": "eos"},
}

READ_ONLY_TOOLS = [
    {
        "name": "get_ospf_neighbors",
        "description": "Read-only: Return live 'show ip ospf neighbor' table from Core-IOSv or Edge-cEOS.",
        "inputSchema": {
            "type": "object",
            "properties": {"device": {"type": "string", "enum": ["Core-IOSv", "Edge-cEOS"]}},
            "required": ["device"],
        },
    },
    {
        "name": "get_ospf_interfaces",
        "description": "Read-only: Return live 'show ip ospf interface brief' (including Area ID and state) from Core-IOSv or Edge-cEOS.",
        "inputSchema": {
            "type": "object",
            "properties": {"device": {"type": "string", "enum": ["Core-IOSv", "Edge-cEOS"]}},
            "required": ["device"],
        },
    },
    {
        "name": "get_route_table",
        "description": "Read-only: Return live OSPF routes ('show ip route ospf') from Core-IOSv or Edge-cEOS.",
        "inputSchema": {
            "type": "object",
            "properties": {"device": {"type": "string", "enum": ["Core-IOSv", "Edge-cEOS"]}},
            "required": ["device"],
        },
    },
    {
        "name": "get_recent_logs",
        "description": "Read-only: Return recent OSPF syslog messages from Core-IOSv or Edge-cEOS.",
        "inputSchema": {
            "type": "object",
            "properties": {"device": {"type": "string", "enum": ["Core-IOSv", "Edge-cEOS"]}},
            "required": ["device"],
        },
    },
]

COMMAND_MAP = {
    ("get_ospf_neighbors", "ios"):  "show ip ospf neighbor",
    ("get_ospf_neighbors", "eos"):  "show ip ospf neighbor",
    ("get_ospf_interfaces", "ios"): "show ip ospf interface brief",
    ("get_ospf_interfaces", "eos"): "show ip ospf interface brief",
    ("get_route_table", "ios"):     "show ip route ospf",
    ("get_route_table", "eos"):     "show ip route ospf",
    ("get_recent_logs", "ios"):     "show logging | include OSPF",
    ("get_recent_logs", "eos"):     "show logging 30 | include OSPF",
}

FORBIDDEN_TOKENS = ("configure", "conf t", "no ", "write", "reload", "shutdown", "network ", "push", "set_")


def audit(entry: dict):
    AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry["ts"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with AUDIT_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def run_readonly_ssh(device: str, cli_cmd: str) -> str:
    # Defense-in-depth second check: NEVER allow mutating CLI keywords
    low = cli_cmd.lower()
    if not low.startswith("show ") or any(tok in low for tok in FORBIDDEN_TOKENS):
        raise PermissionError(f"Blocked non-show command: {cli_cmd}")
    info = DEVICES[device]
    ssh_cmd = [
        "sshpass", "-p", SSH_PASS,
        "ssh", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
        "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=8",
        "-o", "KexAlgorithms=+diffie-hellman-group14-sha1,diffie-hellman-group-exchange-sha1",
        "-o", "HostKeyAlgorithms=+ssh-rsa", "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa",
        f"{SSH_USER}@{info['ip']}", cli_cmd,
    ]
    if NS_PID:
        ssh_cmd = ["sudo", "-n", "nsenter", "-t", NS_PID, "-n"] + ssh_cmd
    r = subprocess.run(ssh_cmd, text=True, capture_output=True, timeout=20)
    out = (r.stdout or "").strip()
    if not out and r.stderr:
        out = r.stderr.strip()
    return out or "(empty output)"


def handle_request(req: dict) -> dict:
    rid = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": "2024-11-05",
            "serverInfo": {"name": "netops-readonly-mcp", "version": "1.0.0"},
            "capabilities": {"tools": {"listChanged": False}, "policy": "STRICT_READ_ONLY"},
        }}

    if method == "tools/list":
        audit({"method": "tools/list", "decision": "ALLOW", "tool_count": len(READ_ONLY_TOOLS)})
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": READ_ONLY_TOOLS}}

    if method == "tools/call":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        allowed_names = {t["name"] for t in READ_ONLY_TOOLS}
        if name not in allowed_names:
            audit({"method": "tools/call", "tool": name, "arguments": args,
                   "decision": "POLICY_DENIED", "reason": "READ_ONLY_MCP_SERVER_WRITE_BLOCKED"})
            return {"jsonrpc": "2.0", "id": rid, "error": {
                "code": -32003,
                "message": f"POLICY_DENIED: READ_ONLY_MCP_SERVER — write/unknown tool '{name}' is forbidden! Human review & change window required.",
            }}
        device = args.get("device", "")
        if device not in DEVICES:
            audit({"method": "tools/call", "tool": name, "arguments": args,
                   "decision": "POLICY_DENIED", "reason": "UNKNOWN_DEVICE"})
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": f"Unknown device: {device}"}}
        cli_cmd = COMMAND_MAP[(name, DEVICES[device]["os"])]
        output = run_readonly_ssh(device, cli_cmd)
        audit({"method": "tools/call", "tool": name, "device": device, "cli": cli_cmd,
               "decision": "ALLOW_READ_ONLY", "bytes": len(output)})
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": output}],
            "isError": False,
        }}

    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        req = json.loads(line)
        resp = handle_request(req)
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
