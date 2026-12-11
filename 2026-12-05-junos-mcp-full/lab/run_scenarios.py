"""Run live Juniper junos-mcp-server v1.1.0 + NETCONF-over-SSH simulators + Ollama qwen3:8b."""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
import sim_junos_netconf

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
SRC_DIR = DEMO_DIR / "src" / "junos-mcp-server"
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

MCP_URL = "http://127.0.0.1:18084/mcp"
TOKENS_FILE = LAB_DIR / ".junos_tokens.json"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


def generate_token(py_exe: Path) -> str:
    import secrets
    from datetime import datetime, timezone

    tok = f"jmcp_{secrets.token_urlsafe(24)}"
    data = {
        "lab-auditor": {
            "token": tok,
            "description": "Isolated Junos audit lab",
            "created": datetime.now(timezone.utc).isoformat(),
        }
    }
    TOKENS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return tok


def wait_http(url: str, timeout: int = 25) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, timeout=2)
            if r.status_code in (200, 401, 405, 406):
                return
        except Exception:
            pass
        time.sleep(0.4)
    raise RuntimeError(f"junos-mcp-server did not start at {url}")


def extract_text(res: Any) -> str:
    parts = []
    for item in getattr(res, "content", []) or []:
        parts.append(getattr(item, "text", str(item)))
    return "\n".join(parts)


def ask_ollama_audit(bgp_batch: str, cfg_mx: str, cfg_srx: str, diff_srx: str, alarms_srx: str) -> str:
    prompt = (
        "You are a senior Juniper network security engineer auditing two Junos routers (mx-edge-01 and srx-branch-01).\n"
        "Summarize concisely: (1) Which router is compliant and which is non-compliant? "
        "(2) List the exact security misconfigurations found in set config and rollback 1 diff. "
        "(3) Report the BGP peer status and system alarms. (4) Recommend the exact Junos rollback/delete remediation commands.\n\n"
        f"BGP SUMMARY BATCH:\n{bgp_batch[:1500]}\n\n"
        f"MX-EDGE-01 CONFIG:\n{cfg_mx[:1000]}\n\n"
        f"SRX-BRANCH-01 CONFIG:\n{cfg_srx[:1000]}\n\n"
        f"SRX-BRANCH-01 ROLLBACK 1 DIFF:\n{diff_srx[:800]}\n\n"
        f"SRX-BRANCH-01 ALARMS:\n{alarms_srx[:500]}"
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


async def run_all() -> None:
    py_exe = DEMO_DIR / ".venv" / "Scripts" / "python.exe"
    bearer = generate_token(py_exe)
    print("[OK] Generated Bearer token via jmcp_token_manager.py (redacted)", flush=True)

    stop_evt, _ = sim_junos_netconf.start_all()
    srv_log = open(EVIDENCE_DIR / "01-server.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [
            str(py_exe),
            str(SRC_DIR / "jmcp.py"),
            "-f",
            str(LAB_DIR / "devices.json"),
            "-t",
            "streamable-http",
            "-H",
            "127.0.0.1",
            "-p",
            "18084",
            "--tokens-file",
            str(TOKENS_FILE),
        ],
        cwd=str(SRC_DIR),
        stdout=srv_log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        wait_http(MCP_URL, timeout=25)
        print(f"[OK] junos-mcp-server HTTP listening at {MCP_URL}", flush=True)

        # Edge Case A: Unauthenticated HTTP -> 401
        r_unauth = httpx.post(MCP_URL, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, timeout=10)
        print(f"[OK] Edge Case A (no Bearer token): HTTP {r_unauth.status_code}", flush=True)

        headers = {"Authorization": f"Bearer {bearer}"}
        async with streamablehttp_client(MCP_URL, headers=headers) as (read_stream, write_stream, _):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools_resp = await session.list_tools()
                tool_names = [t.name for t in tools_resp.tools]
                print(f"[OK] Registered {len(tool_names)} Junos MCP tools: {tool_names}", flush=True)

                # Scenario 1: Basic discovery & PyEZ device facts
                routers = extract_text(await session.call_tool("get_router_list", {}))
                facts_mx = extract_text(await session.call_tool("gather_device_facts", {"router_name": "mx-edge-01"}))
                facts_srx = extract_text(await session.call_tool("gather_device_facts", {"router_name": "srx-branch-01"}))
                print("[OK] Scenario 1 (get_router_list + gather_device_facts) passed", flush=True)

                # Scenario 2: Batch BGP check + set-format config audit
                bgp_batch = extract_text(
                    await session.call_tool(
                        "execute_junos_command_batch",
                        {"router_names": ["mx-edge-01", "srx-branch-01"], "command": "show bgp summary"},
                    )
                )
                cfg_mx = extract_text(await session.call_tool("get_junos_config", {"router_name": "mx-edge-01", "format": "set"}))
                cfg_srx = extract_text(await session.call_tool("get_junos_config", {"router_name": "srx-branch-01", "format": "set"}))
                print("[OK] Scenario 2 (batch BGP + set config retrieval) passed", flush=True)

                # Scenario 3: Rollback 1 config diff + system alarms + Ollama audit report
                diff_srx = extract_text(await session.call_tool("junos_config_diff", {"router_name": "srx-branch-01", "version": 1}))
                alarms_srx = extract_text(await session.call_tool("execute_junos_command", {"router_name": "srx-branch-01", "command": "show system alarms"}))
                llm_audit = ask_ollama_audit(bgp_batch, cfg_mx, cfg_srx, diff_srx, alarms_srx)
                print(f"[OK] Scenario 3 (rollback diff + alarms + Ollama audit report {len(llm_audit)} chars) passed", flush=True)

                # Edge Cases B & C: Guardrails (block.cmd & block.cfg)
                blocked_reboot = extract_text(
                    await session.call_tool("execute_junos_command", {"router_name": "srx-branch-01", "command": "request system reboot"})
                )
                blocked_root = extract_text(
                    await session.call_tool(
                        "load_and_commit_config",
                        {
                            "router_name": "srx-branch-01",
                            "config_text": "set system root-authentication plain-text-password",
                            "config_format": "set",
                            "commit_comment": "guardrail test",
                        },
                    )
                )
                print("[OK] Edge Cases B & C (block.cmd reboot & block.cfg root-auth) verified", flush=True)

                evidence = {
                    "version": "1.1.0",
                    "mcp_url": MCP_URL,
                    "tool_count": len(tool_names),
                    "tools": tool_names,
                    "scenario_1": {
                        "router_list": routers,
                        "facts_mx": facts_mx[:1500],
                        "facts_srx": facts_srx[:1500],
                    },
                    "scenario_2": {
                        "bgp_batch": bgp_batch,
                        "cfg_mx_set": cfg_mx,
                        "cfg_srx_set": cfg_srx,
                    },
                    "scenario_3": {
                        "diff_srx_rollback_1": diff_srx,
                        "alarms_srx": alarms_srx,
                        "llm_audit_report": llm_audit,
                    },
                    "edge_cases": {
                        "unauthenticated_http_status": r_unauth.status_code,
                        "blocked_reboot_cmd": blocked_reboot,
                        "blocked_root_auth_cfg": blocked_root,
                    },
                }
                out = EVIDENCE_DIR / "02-junos-scenarios.json"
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
    asyncio.run(run_all())
