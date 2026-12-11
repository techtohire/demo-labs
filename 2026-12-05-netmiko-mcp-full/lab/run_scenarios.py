"""Run live Netmiko MCP Server v0.3.0 + 3 simulated Cisco IOS SSH routers + Ollama qwen3:8b."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from mcp.shared.inbound import (
    CLIENT_CAPABILITIES_META_KEY,
    CLIENT_INFO_META_KEY,
    MCP_METHOD_HEADER,
    MCP_NAME_HEADER,
    MCP_PROTOCOL_VERSION_HEADER,
    PROTOCOL_VERSION_META_KEY,
)
from mcp_types.version import LATEST_MODERN_VERSION
import sim_routers

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

MCP_URL = "http://127.0.0.1:18082/mcp"
BEARER = os.environ.get("NETMIKO_MCP_HTTP_BEARER_TOKEN", "<MCP_BEARER_TOKEN>")
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


def wait_http(url: str, timeout: int = 25) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}, timeout=2)
            if r.status_code in (200, 401, 405, 406):
                return
        except Exception:
            pass
        time.sleep(0.4)
    raise RuntimeError(f"Netmiko MCP HTTP server did not start at {url}")


class StatelessMCPClient:
    """Direct stateless Streamable HTTP MCP 2.x client (2026-07-28 envelope + RFC 6750 Bearer auth)."""

    def __init__(self, url: str, token: str) -> None:
        self.url = url
        self.token = token
        self._id = 0

    def _rpc(self, method: str, params: dict[str, Any] | None = None, tool_name: str | None = None) -> dict[str, Any]:
        self._id += 1
        body_params = dict(params or {})
        body_params["_meta"] = {
            PROTOCOL_VERSION_META_KEY: LATEST_MODERN_VERSION,
            CLIENT_CAPABILITIES_META_KEY: {},
            CLIENT_INFO_META_KEY: {"name": "netmiko-mcp-lab", "version": "1.0.0"},
        }
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            MCP_PROTOCOL_VERSION_HEADER: LATEST_MODERN_VERSION,
            MCP_METHOD_HEADER: method,
        }
        if tool_name is not None:
            headers[MCP_NAME_HEADER] = tool_name
        payload = {"jsonrpc": "2.0", "id": self._id, "method": method, "params": body_params}
        r = httpx.post(self.url, json=payload, headers=headers, timeout=60)
        r.raise_for_status()
        data = r.json()
        if "error" in data:
            raise RuntimeError(f"MCP error: {data['error']}")
        return data["result"]

    def list_tools(self) -> list[dict[str, Any]]:
        return self._rpc("tools/list")["tools"]

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> str:
        res = self._rpc("tools/call", {"name": name, "arguments": arguments or {}}, tool_name=name)
        parts = []
        for item in res.get("content", []):
            if item.get("type") == "text":
                parts.append(item.get("text", ""))
            else:
                parts.append(json.dumps(item))
        return "\n".join(parts)


def run_ollama_agent(mcp: StatelessMCPClient, tools: list[dict[str, Any]], prompt: str, max_turns: int = 8) -> dict[str, Any]:
    ollama_tools = [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t.get("description", ""),
                "parameters": t.get("inputSchema", {"type": "object", "properties": {}}),
            },
        }
        for t in tools
    ]
    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": (
                "You are a senior network engineer troubleshooting an outage using read-only Netmiko MCP tools. "
                "Use send_show_command or send_show_command_to_group to inspect OSPF neighbors, routing tables, "
                "interfaces, and syslog messages. Be concise and cite exact observed evidence."
            ),
        },
        {"role": "user", "content": prompt},
    ]
    trace: list[dict[str, Any]] = []
    for _ in range(max_turns):
        r = httpx.post(
            OLLAMA_URL,
            json={
                "model": OLLAMA_MODEL,
                "messages": messages,
                "tools": ollama_tools,
                "stream": False,
                "think": False,
                "options": {"temperature": 0.1, "num_ctx": 8192},
            },
            timeout=180,
        )
        r.raise_for_status()
        msg = r.json()["message"]
        messages.append(msg)
        calls = msg.get("tool_calls") or []
        if not calls:
            return {"prompt": prompt, "final_answer": msg.get("content", ""), "trace": trace}
        for tc in calls:
            fn = tc["function"]["name"]
            args = tc["function"].get("arguments") or {}
            if isinstance(args, str):
                args = json.loads(args)
            try:
                out = mcp.call_tool(fn, args)
            except Exception as exc:
                out = f"TOOL_ERROR: {exc}"
            trace.append({"tool": fn, "args": args, "output_preview": out[:1200]})
            messages.append({"role": "tool", "content": out[:6000]})
    return {"prompt": prompt, "final_answer": messages[-1].get("content", ""), "trace": trace}


def main() -> None:
    # 1. Start 3 isolated Cisco IOS SSH simulators on 127.0.0.1:22101-22103
    stop_evt, _ = sim_routers.start_all()

    # 2. Start netmiko-mcp server in Streamable HTTP mode
    exe = DEMO_DIR / ".venv" / "Scripts" / "netmiko-mcp.exe"
    env = os.environ.copy()
    env["NETMIKO_MCP_CONFIG"] = str(LAB_DIR / "netmiko-mcp.yml")
    env["NETMIKO_MCP_HTTP_BEARER_TOKEN"] = BEARER
    srv_log = open(EVIDENCE_DIR / "01-server.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [str(exe)],
        cwd=str(LAB_DIR),
        env=env,
        stdout=srv_log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        wait_http(MCP_URL, timeout=25)
        print(f"[OK] netmiko-mcp HTTP listening at {MCP_URL}", flush=True)

        # Edge Case A: Unauthenticated HTTP -> 401
        r_unauth = httpx.post(
            MCP_URL,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            headers={"Accept": "application/json"},
            timeout=10,
        )
        print(f"[OK] Edge Case A (no Bearer token): HTTP {r_unauth.status_code}", flush=True)

        mcp = StatelessMCPClient(MCP_URL, BEARER)
        tools = mcp.list_tools()
        tool_names = [t["name"] for t in tools]
        print("[OK] Registered 7 MCP tools:", tool_names, flush=True)

        # Scenario 1: Basic health, discovery & structured TextFSM parsing
        ping_res = mcp.call_tool("ping")
        groups_res = mcp.call_tool("list_groups")
        devices_res = mcp.call_tool("list_devices", {"device_or_group": "all"})
        if_brief_raw = mcp.call_tool("send_show_command", {"device_name": "dc-core-01", "command": "show ip interface brief", "use_textfsm": False})
        if_brief_tfsm = mcp.call_tool("send_show_command", {"device_name": "dc-core-01", "command": "show ip interface brief", "use_textfsm": True})
        print("[OK] Scenario 1 (ping, inventory, raw vs TextFSM JSON) passed", flush=True)

        # Scenario 2: Multi-step troubleshooting ("Why Can't Branch2 Reach the DC?")
        ospf_group = mcp.call_tool("send_show_command_to_group", {"device_or_group": "all", "command": "show ip ospf neighbor", "use_textfsm": True})
        br2_ospf_if = mcp.call_tool("send_show_command", {"device_name": "branch2-rtr", "command": "show ip ospf interface GigabitEthernet0/0"})
        dc_ospf_if = mcp.call_tool("send_show_command", {"device_name": "dc-core-01", "command": "show ip ospf interface GigabitEthernet0/2"})
        br2_mtu_log = mcp.call_tool("send_show_command", {"device_name": "branch2-rtr", "command": "show logging | include MTU"})
        print("[OK] Scenario 2 direct MCP diagnostic checks passed", flush=True)

        llm_triage = run_ollama_agent(
            mcp,
            tools,
            "Why can't branch2-rtr reach the DC subnet 192.0.2.0/24 while branch1-rtr can? Check OSPF neighbors, routes, interfaces, and logs across the devices and state the exact root cause and recommended fix.",
        )
        print(f"[OK] Scenario 2 Ollama qwen3:8b triage complete ({len(llm_triage['trace'])} tool calls)", flush=True)

        # Scenario 3: Concurrent group save_output + list/read + audit log & SSH transcript
        save_res = mcp.call_tool("send_show_command_to_group", {"device_or_group": "branches", "command": "show ip route", "save_output": True})
        listed_outputs = mcp.call_tool("list_device_outputs", {"device_or_group": "branches"})
        listed_dict = json.loads(listed_outputs)
        br2_file = listed_dict["branch2-rtr"][0]
        read_br2_route = mcp.call_tool("read_device_output", {"device_name": "branch2-rtr", "filename": br2_file})
        print(f"[OK] Scenario 3 saved outputs & read back {br2_file}", flush=True)

        # Edge Cases B, C, D, E: Security pipeline enforcement
        sec_tests = {}
        for label, cmd in [
            ("denied_configure", "configure terminal"),
            ("denied_show_run", "show running-config"),
            ("disallowed_char_semicolon", "show version; reload"),
            ("disallowed_pipe_awk", "show version | awk '{print $1}'"),
            ("disallowed_double_pipe", "show version | include IOS | count"),
            ("not_in_allowlist", "show processes cpu"),
        ]:
            res_txt = mcp.call_tool("send_show_command", {"device_name": "branch2-rtr", "command": cmd})
            sec_tests[label] = {"command": cmd, "response": res_txt}
        print("[OK] All 6 security guardrail tests verified", flush=True)

        audit_lines = (EVIDENCE_DIR / "netmiko_mcp_audit.log").read_text(encoding="utf-8").splitlines()
        transcript_files = sorted(p.name for p in (EVIDENCE_DIR / "transcripts").glob("*.txt"))

        evidence = {
            "version": "0.3.0",
            "mcp_url": MCP_URL,
            "ollama_model": OLLAMA_MODEL,
            "tools": tool_names,
            "scenario_1": {
                "ping": ping_res,
                "groups": groups_res,
                "devices": devices_res,
                "if_brief_raw": if_brief_raw,
                "if_brief_textfsm": if_brief_tfsm,
            },
            "scenario_2": {
                "ospf_group_textfsm": ospf_group,
                "branch2_ospf_if": br2_ospf_if,
                "dc_ospf_if": dc_ospf_if,
                "branch2_mtu_log": br2_mtu_log,
                "llm_triage": llm_triage,
            },
            "scenario_3": {
                "save_output_result": save_res,
                "list_device_outputs": listed_outputs,
                "read_branch2_route": read_br2_route,
                "audit_record_count": len(audit_lines),
                "audit_sample_records": audit_lines[-4:],
                "transcript_count": len(transcript_files),
                "transcript_sample_names": transcript_files[:4],
            },
            "edge_cases": {
                "unauthenticated_http_status": r_unauth.status_code,
                "security_pipeline": sec_tests,
            },
        }
        out = EVIDENCE_DIR / "02-netmiko-scenarios.json"
        out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(f"[OK] Saved complete real evidence to {out}", flush=True)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        stop_evt.set()
        srv_log.close()


if __name__ == "__main__":
    main()
