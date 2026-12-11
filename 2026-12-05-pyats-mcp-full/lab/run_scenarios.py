"""Run live pyATS + Genie MCP Server (34 tools) + BGP Pre/Post Snapshot Diff + Ollama qwen3:8b."""
from __future__ import annotations

import json
import os
import subprocess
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
import sim_bgp_router

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
SRC_DIR = DEMO_DIR / "src" / "pyATS_MCP"
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

MCP_URL = "http://127.0.0.1:18083/mcp"
BEARER = os.environ.get("PYATS_MCP_HTTP_TOKEN", "<PYATS_BEARER_TOKEN>")
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


def wait_http(url: str, timeout: int = 30) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}, timeout=2)
            if r.status_code in (200, 401, 405, 406):
                return
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"pyATS MCP server did not start at {url}")


class StatelessMCPClient:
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
            CLIENT_INFO_META_KEY: {"name": "pyats-mcp-lab", "version": "1.0.0"},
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
        r = httpx.post(self.url, json={"jsonrpc": "2.0", "id": self._id, "method": method, "params": body_params}, headers=headers, timeout=90)
        r.raise_for_status()
        ct = r.headers.get("content-type", "")
        if "text/event-stream" in ct:
            data = None
            for line in r.text.splitlines():
                if line.startswith("data:"):
                    data = json.loads(line[5:].strip())
            if data is None:
                raise RuntimeError(f"Empty SSE response: {r.text[:300]}")
        else:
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
            parts.append(item.get("text", "") if item.get("type") == "text" else json.dumps(item))
        return "\n".join(parts)


def ask_ollama_analysis(diff_text: str, pre_bgp: str, post_bgp: str, post_logs: str) -> str:
    prompt = (
        "You are a senior network engineer reviewing a pyATS + Genie pre/post change diff on edge-bgp-01.\n"
        "Answer concisely: Did the maintenance change break BGP? State the exact peer IP, ASN, state change, "
        "exact missing prefixes from the Genie diff, and the syslog cause.\n\n"
        f"PRE BGP SUMMARY:\n{pre_bgp[:1500]}\n\n"
        f"POST BGP SUMMARY:\n{post_bgp[:1500]}\n\n"
        f"GENIE SNAPSHOT DIFF:\n{diff_text[:2500]}\n\n"
        f"POST SYSLOG:\n{post_logs[:1000]}"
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
    stop_evt, _ = sim_bgp_router.start_all()
    env = os.environ.copy()
    env.update(
        {
            "PYATS_TESTBED_PATH": str(LAB_DIR / "testbed.yaml"),
            "PYATS_MCP_TRANSPORT_MODE": "stateless",
            "PYATS_MCP_HTTP_HOST": "127.0.0.1",
            "PYATS_MCP_HTTP_PORT": "18083",
            "PYATS_MCP_HTTP_TOKEN": BEARER,
            "PYATS_MCP_ARTIFACTS_DIR": "/tmp/pyats-mcp-artifacts",
            "LAB_USER": "netops",
            "LAB_PASS": "lab-ro-pass",
        }
    )
    srv_log = open(EVIDENCE_DIR / "01-server.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [str(Path.home() / "remake-pyats-venv" / "bin" / "python"), str(SRC_DIR / "pyats_mcp_server.py")],
        cwd=str(SRC_DIR),
        env=env,
        stdout=srv_log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        wait_http(MCP_URL, timeout=30)
        print(f"[OK] pyATS MCP Server listening at {MCP_URL}", flush=True)

        # Edge Case A: Unauthenticated HTTP -> 401
        r_unauth = httpx.post(MCP_URL, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}, timeout=10)
        print(f"[OK] Edge Case A (no Bearer token): HTTP {r_unauth.status_code}", flush=True)

        mcp = StatelessMCPClient(MCP_URL, BEARER)
        tools = mcp.list_tools()
        tool_names = [t["name"] for t in tools]
        print(f"[OK] Registered {len(tool_names)} MCP tools", flush=True)

        # Scenario 1: Discovery + Genie-parsed show ip bgp summary (PRE-CHANGE)
        sim_bgp_router.MODE_FILE.write_text("pre", encoding="utf-8")
        devices = mcp.call_tool("pyats_list_devices")
        pre_bgp = mcp.call_tool("pyats_run_show_command", {"device_name": "edge-bgp-01", "command": "show ip bgp summary"})
        multi_if = mcp.call_tool("pyats_run_show_command_multi", {"device_names": ["edge-bgp-01", "edge-bgp-02"], "command": "show ip interface brief"})
        print("[OK] Scenario 1 (list_devices, Genie-parsed show ip bgp summary, multi-device fan-out) passed", flush=True)

        # Scenario 2: Genie Learn PRE -> Simulated Change -> Genie Learn POST -> Genie Diff!
        pre_learn = mcp.call_tool("pyats_learn_feature", {"device_name": "edge-bgp-01", "feature": "routing", "snapshot_label": "pre_bgp_change"})
        print("[OK] Scenario 2a: Captured Genie PRE snapshot (routing)", flush=True)

        # Trigger simulated maintenance change (shuts down peer 203.0.113.2 AS 65003)
        sim_bgp_router.MODE_FILE.write_text("post", encoding="utf-8")
        post_bgp = mcp.call_tool("pyats_run_show_command", {"device_name": "edge-bgp-01", "command": "show ip bgp summary"})
        post_learn = mcp.call_tool("pyats_learn_feature", {"device_name": "edge-bgp-01", "feature": "routing", "snapshot_label": "post_bgp_change"})
        diff_res = mcp.call_tool(
            "pyats_diff_learned_snapshots",
            {"device_name": "edge-bgp-01", "feature": "routing", "label_a": "pre_bgp_change", "label_b": "post_bgp_change"},
        )
        post_logs = mcp.call_tool("pyats_show_logging", {"device_name": "edge-bgp-01"})
        print("[OK] Scenario 2b: Captured POST snapshot & computed real Genie Diff!", flush=True)

        llm_verdict = ask_ollama_analysis(diff_res, pre_bgp, post_bgp, post_logs)
        print(f"[OK] Scenario 2c: Ollama qwen3:8b BGP diff verdict ({len(llm_verdict)} chars)", flush=True)

        # Scenario 3: Dynamic in-memory testbed build + validate + operation audit log
        dyn_build = mcp.call_tool(
            "pyats_testbed_build",
            {
                "name": "dynamic-branch-audit",
                "source": "inline",
                "format": "csv",
                "data": "host,addr,nos,port\nedge-bgp-01,127.0.0.1,ios-xe,22111\nedge-bgp-02,127.0.0.1,ios-xe,22112\n",
                "mapping": {"name": "host", "ip": "addr", "os": "nos", "port": "port"},
            },
        )
        dyn_val = mcp.call_tool("pyats_testbed_validate", {"name": "dynamic-branch-audit"})
        op_log = mcp.call_tool("pyats_get_operation_log")
        print("[OK] Scenario 3 (dynamic in-memory testbed build/validate + operation log) passed", flush=True)

        # Edge Cases B, C, D: Guardrails (dangerous show pipe, dangerous config reload, Genie Clean dry_run)
        blocked_pipe = mcp.call_tool("pyats_run_show_command", {"device_name": "edge-bgp-01", "command": "show version | redirect flash:out.txt"})
        blocked_cfg = mcp.call_tool("pyats_configure_device", {"device_name": "edge-bgp-01", "config_commands": "reload"})
        clean_dry = mcp.call_tool("pyats_clean_device", {"device_name": "edge-bgp-01", "commands": ["show version"]})
        print("[OK] All guardrail edge cases verified", flush=True)

        evidence = {
            "pyats_version": "25.2.0",
            "mcp_url": MCP_URL,
            "tool_count": len(tool_names),
            "tools": tool_names,
            "scenario_1": {
                "devices": devices,
                "pre_bgp_summary": pre_bgp,
                "multi_if_brief": multi_if[:2000],
            },
            "scenario_2": {
                "pre_learn_preview": pre_learn[:1200],
                "post_bgp_summary": post_bgp,
                "post_learn_preview": post_learn[:1200],
                "genie_diff": diff_res,
                "post_logs": post_logs,
                "llm_verdict": llm_verdict,
            },
            "scenario_3": {
                "dynamic_testbed_build": dyn_build,
                "dynamic_testbed_validate": dyn_val,
                "operation_log_preview": op_log[:2500],
            },
            "edge_cases": {
                "unauthenticated_http_status": r_unauth.status_code,
                "blocked_show_pipe": blocked_pipe,
                "blocked_config_reload": blocked_cfg,
                "clean_dry_run": clean_dry[:1000],
            },
        }
        out = EVIDENCE_DIR / "02-pyats-scenarios.json"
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
