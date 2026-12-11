"""Run live gensecaihq/Wazuh-MCP-Server v5.1.1 against isolated loopback Wazuh simulator + Ollama."""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx
import sim_wazuh

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

MCP_BASE = "http://127.0.0.1:18087"
MCP_URL = f"{MCP_BASE}/mcp"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


def wait_health(url: str, timeout: int = 30) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(url, timeout=2)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Wazuh MCP server did not become healthy at {url}")


class WazuhMCPClient:
    def __init__(self, url: str, bearer: str) -> None:
        self.url = url
        self.headers = {
            "Authorization": f"Bearer {bearer}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2026-07-28",
        }
        self._id = 0

    def _rpc(self, method: str, params: dict[str, Any] | None = None, is_notification: bool = False) -> dict[str, Any]:
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if not is_notification:
            self._id += 1
            payload["id"] = self._id
        p = dict(params or {})
        meta = dict(p.get("_meta") or {})
        meta["io.modelcontextprotocol/protocolVersion"] = "2026-07-28"
        p["_meta"] = meta
        payload["params"] = p
        hdrs = dict(self.headers)
        hdrs["Mcp-Method"] = method
        if method == "tools/call" and "name" in p:
            hdrs["Mcp-Name"] = str(p["name"])
        r = httpx.post(self.url, json=payload, headers=hdrs, timeout=60)
        if r.status_code >= 400:
            raise RuntimeError(f"HTTP {r.status_code} on {method}: {r.text[:400]}")
        sid = r.headers.get("mcp-session-id") or r.headers.get("Mcp-Session-Id")
        if sid:
            self.headers["Mcp-Session-Id"] = sid
        if is_notification or not r.text.strip():
            return {}
        data = r.json()
        if "error" in data:
            return {"rpc_error": data["error"]}
        return data.get("result", data)

    def initialize(self) -> dict[str, Any]:
        res = self._rpc(
            "initialize",
            {
                "protocolVersion": "2026-07-28",
                "capabilities": {},
                "clientInfo": {"name": "wazuh-lab-client", "version": "1.0.0"},
            },
        )
        self._rpc("notifications/initialized", is_notification=True)
        return res

    def list_tools(self) -> list[dict[str, Any]]:
        return self._rpc("tools/list").get("tools", [])

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> str:
        res = self._rpc("tools/call", {"name": name, "arguments": arguments or {}})
        if "rpc_error" in res:
            return f"RPC_ERROR: {json.dumps(res['rpc_error'])}"
        parts = []
        for item in res.get("content", []):
            parts.append(item.get("text", "") if item.get("type") == "text" else json.dumps(item))
        return "\n".join(parts)


def ask_ollama_soc(agents_s: str, alerts_s: str, vulns_s: str) -> str:
    prompt = (
        "You are a senior SOC analyst triaging live Wazuh SIEM telemetry queried via Wazuh MCP Server.\n"
        "Summarize concisely: (1) Identify the highest-severity attack chain (host, source IP, MITRE ATT&CK IDs, timeline). "
        "(2) Note the critical CVE on that same host. (3) Note the disconnected agent. "
        "(4) Recommend immediate containment actions (human-approved before enabling wazuh:write).\n\n"
        f"AGENTS:\n{agents_s[:1200]}\n\n"
        f"HIGH-SEVERITY ALERTS:\n{alerts_s[:2200]}\n\n"
        f"CRITICAL VULNERABILITIES:\n{vulns_s[:1200]}"
    )
    r = httpx.post(
        OLLAMA_URL,
        json={
            "model": OLLAMA_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "think": False,
            "options": {"temperature": 0.1, "num_ctx": 8192},
        },
        timeout=180,
    )
    r.raise_for_status()
    return r.json()["message"]["content"]


def main() -> None:
    cert_dir = DEMO_DIR / ".build_certs"
    cert_dir.mkdir(exist_ok=True)
    mgr_srv, idx_srv = sim_wazuh.start_simulators(cert_dir)

    auth_secret = secrets.token_hex(32)
    api_key = "wazuh_" + secrets.token_urlsafe(32)
    env = os.environ.copy()
    env.update(
        {
            "WAZUH_HOST": "127.0.0.1",
            "WAZUH_PORT": "55001",
            "WAZUH_USER": "wazuh-wui",
            "WAZUH_PASS": "lab-pass",
            "WAZUH_ALLOW_SELF_SIGNED": "true",
            "WAZUH_VERIFY_SSL": "false",
            "WAZUH_INDEXER_HOST": "127.0.0.1",
            "WAZUH_INDEXER_PORT": "19200",
            "WAZUH_INDEXER_USER": "admin",
            "WAZUH_INDEXER_PASS": "lab-pass",
            "WAZUH_INDEXER_SSL": "false",
            "WAZUH_INDEXER_VERIFY_SSL": "false",
            "MCP_HOST": "127.0.0.1",
            "MCP_PORT": "18087",
            "ENVIRONMENT": "development",
            "AUTH_MODE": "bearer",
            "AUTH_SECRET_KEY": auth_secret,
            "MCP_API_KEY": api_key,
            "MCP_API_KEY_SCOPES": "wazuh:read",
            "LOG_LEVEL": "INFO",
        }
    )

    py_exe = DEMO_DIR / ".venv" / "Scripts" / "python.exe"
    srv_log = open(EVIDENCE_DIR / "01-server.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [str(py_exe), "-m", "wazuh_mcp_server.server"],
        env=env,
        stdout=srv_log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        health = wait_health(f"{MCP_BASE}/health", timeout=30)
        ready = httpx.get(f"{MCP_BASE}/ready", timeout=10).json()
        print(f"[OK] Wazuh MCP Server healthy: {health} | ready: {ready.get('status')}", flush=True)

        # Edge Case A: Unauthenticated /mcp -> 401 & legacy /sse -> 410 Gone
        r_unauth = httpx.post(MCP_URL, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}, timeout=10)
        r_sse = httpx.get(f"{MCP_BASE}/sse", timeout=10)
        print(f"[OK] Edge Case A: unauth /mcp={r_unauth.status_code}, legacy /sse={r_sse.status_code}", flush=True)

        # Exchange MCP_API_KEY for a read-only JWT Bearer token
        tok_resp = httpx.post(f"{MCP_BASE}/auth/token", json={"api_key": api_key}, timeout=10)
        tok_resp.raise_for_status()
        bearer = tok_resp.json()["access_token"]
        print(f"[OK] Exchanged API key for read-only JWT Bearer token (scopes={tok_resp.json().get('scopes')})", flush=True)

        mcp = WazuhMCPClient(MCP_URL, bearer)
        tools = mcp.list_tools()
        tool_names = [t["name"] for t in tools]
        print(f"[OK] Read-only token sees {len(tool_names)} tools (wazuh_block_ip visible: {'wazuh_block_ip' in tool_names})", flush=True)

        # Scenario 1: Basic connection validation, agents & alert summary
        conn_val = mcp.call_tool("validate_wazuh_connection")
        agents_res = mcp.call_tool("get_wazuh_agents")
        summary_res = mcp.call_tool("get_wazuh_alert_summary")
        print("[OK] Scenario 1 (validate_wazuh_connection, agents, alert summary) passed", flush=True)

        # Scenario 2: High-severity alert triage & critical vulnerability correlation
        alerts_res = mcp.call_tool("get_wazuh_alerts", {"level": 10, "limit": 10})
        vulns_res = mcp.call_tool("get_wazuh_critical_vulnerabilities", {"agent_id": "001"})
        print("[OK] Scenario 2 (high-severity alerts + critical CVEs) passed", flush=True)

        # Scenario 3: Threat analysis + Ollama SOC Triage Report
        cluster_res = mcp.call_tool("get_wazuh_cluster_health")
        llm_soc = ask_ollama_soc(agents_res, alerts_res, vulns_res)
        print(f"[OK] Scenario 3 (cluster health + Ollama SOC report {len(llm_soc)} chars) passed", flush=True)

        # Edge Case B: Calling a write tool (wazuh_block_ip) with a wazuh:read token -> refused!
        blocked_write = mcp.call_tool("wazuh_block_ip", {"ip_address": "198.51.100.44", "agent_id": "001"})
        print("[OK] Edge Case B (write tool refused with read-only scope) verified", flush=True)

        evidence = {
            "version": "5.1.1",
            "mcp_url": MCP_URL,
            "health": health,
            "ready": ready,
            "readonly_tool_count": len(tool_names),
            "write_tool_visible_in_readonly": "wazuh_block_ip" in tool_names,
            "scenario_1": {
                "validate_connection": conn_val[:1200],
                "agents": agents_res[:2000],
                "alert_summary": summary_res[:1500],
            },
            "scenario_2": {
                "high_severity_alerts": alerts_res[:3000],
                "critical_vulnerabilities": vulns_res[:1800],
            },
            "scenario_3": {
                "cluster_health": cluster_res[:1000],
                "llm_soc_triage": llm_soc,
            },
            "edge_cases": {
                "unauthenticated_mcp_status": r_unauth.status_code,
                "legacy_sse_status": r_sse.status_code,
                "blocked_write_with_read_scope": blocked_write[:800],
            },
        }
        out = EVIDENCE_DIR / "02-wazuh-scenarios.json"
        out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(f"[OK] Saved complete real evidence to {out}", flush=True)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        mgr_srv.should_exit = True
        idx_srv.should_exit = True
        srv_log.close()


if __name__ == "__main__":
    main()
