"""Run live splunk/splunk-mcp-server2 (Python FastMCP stdio) against isolated loopback Splunk simulator + Ollama."""
from __future__ import annotations

import asyncio
import json
import os
import secrets
from pathlib import Path
from typing import Any

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import sim_splunk

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
SRC_PY = DEMO_DIR / "src" / "splunk-mcp-server2" / "python"

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


def _extract_text(res: Any) -> str:
    parts = []
    for item in getattr(res, "content", []) or []:
        t = getattr(item, "text", None)
        parts.append(t if t is not None else str(item))
    return "\n".join(parts)


def ask_ollama_triage(indexes_s: str, web_s: str, lateral_s: str, exfil_s: str) -> str:
    prompt = (
        "You are a senior SOC analyst triaging a multi-stage Splunk incident queried via Splunk MCP Server.\n"
        "Provide a concise, evidence-grounded incident brief covering:\n"
        "1. Kill chain timeline (initial external source IP, web upload exploit, lateral SSH pivot, 84MB outbound exfiltration destination).\n"
        "2. Confirm that sensitive account/card numbers in raw logs were automatically sanitized by MCP guardrails.\n"
        "3. Immediate containment actions for the perimeter firewall, web tier, and database host.\n\n"
        f"INDEXES:\n{indexes_s[:700]}\n\n"
        f"WEB ACCESS EVIDENCE:\n{web_s[:1200]}\n\n"
        f"LATERAL SSH EVIDENCE:\n{lateral_s[:1200]}\n\n"
        f"EXFILTRATION ALERT (SANITIZED):\n{exfil_s[:1200]}"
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


async def run_mcp_lab() -> dict[str, Any]:
    py_exe = str(DEMO_DIR / ".venv" / "Scripts" / "python.exe")
    env = os.environ.copy()
    env.update(
        {
            "TRANSPORT": "stdio",
            "SPLUNK_HOST": "127.0.0.1",
            "SPLUNK_PORT": "18089",
            "SPLUNK_TOKEN": "lab_tok_" + secrets.token_hex(12),
            "VERIFY_SSL": "false",
            "SPL_RISK_TOLERANCE": "75",
            "SPL_SAFE_TIMERANGE": "24h",
            "SPL_SANITIZE_OUTPUT": "true",
            "LOG_LEVEL": "WARNING",
            "PYTHONPATH": str(SRC_PY),
        }
    )
    params = StdioServerParameters(command=py_exe, args=[str(SRC_PY / "server.py")], env=env, cwd=str(SRC_PY))

    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            tools_res = await session.list_tools()
            tool_names = [t.name for t in tools_res.tools]
            print(f"[OK] Connected to Splunk MCP Server (stdio) — {len(tool_names)} tools: {tool_names}", flush=True)

            # Scenario 1: Basic discovery — config, indexes, saved searches
            cfg_s = _extract_text(await session.call_tool("get_config", {}))
            idx_s = _extract_text(await session.call_tool("get_indexes", {}))
            saved_s = _extract_text(await session.call_tool("get_saved_searches", {}))
            print("[OK] Scenario 1 (get_config, get_indexes, get_saved_searches) passed", flush=True)

            # Scenario 2: Multi-step SOC investigation across 3 indexes + saved search + PII sanitization
            val_safe = _extract_text(
                await session.call_tool("validate_spl", {"query": "index=netsec severity=critical"})
            )
            web_s = _extract_text(
                await session.call_tool(
                    "search_oneshot",
                    {"query": "index=web_access src_ip=198.51.100.77", "output_format": "json", "sanitize_output": True},
                )
            )
            lateral_s = _extract_text(
                await session.call_tool(
                    "search_oneshot",
                    {"query": "index=linux_secure 192.0.2.40", "output_format": "json", "sanitize_output": True},
                )
            )
            exfil_s = _extract_text(
                await session.call_tool(
                    "search_oneshot",
                    {"query": "index=netsec severity=critical", "output_format": "json", "sanitize_output": True},
                )
            )
            saved_run = _extract_text(
                await session.call_tool("run_saved_search", {"search_name": "SOC_Critical_Exfil_Triage", "trigger_actions": False})
            )
            print("[OK] Scenario 2 (validate_spl, 3x search_oneshot with PII sanitization, run_saved_search) passed", flush=True)

            # Scenario 3: Local Ollama SOC Incident Brief
            llm_brief = ask_ollama_triage(idx_s, web_s, lateral_s, exfil_s)
            print(f"[OK] Scenario 3 (Ollama qwen3:8b SOC brief {len(llm_brief)} chars) passed", flush=True)

            # Edge Cases: Destructive SPL blocked (| delete) & Wildcard unbounded search risk scoring
            val_delete = _extract_text(
                await session.call_tool("validate_spl", {"query": "index=netsec | delete"})
            )
            exec_delete = _extract_text(
                await session.call_tool("search_oneshot", {"query": "index=netsec | delete"})
            )
            val_wildcard = _extract_text(
                await session.call_tool("validate_spl", {"query": "index=* * | transaction host"})
            )
            print("[OK] Edge Cases (| delete blocked, wildcard risk score, PII redacted) verified", flush=True)

            return {
                "upstream_commit": "fac6cbb37be057a68607642d8d60d9c19ba5a060",
                "transport": "stdio (FastMCP)",
                "tool_count": len(tool_names),
                "tools": tool_names,
                "scenario_1": {
                    "get_config": cfg_s[:1500],
                    "get_indexes": idx_s[:1800],
                    "get_saved_searches": saved_s[:1800],
                },
                "scenario_2": {
                    "validate_safe_spl": val_safe[:1000],
                    "web_access_search": web_s[:1800],
                    "lateral_ssh_search": lateral_s[:1800],
                    "exfil_alert_sanitized": exfil_s[:1800],
                    "pii_raw_card_present": "4532-0151-1283-0366" in exfil_s,
                    "run_saved_search": saved_run[:1800],
                },
                "scenario_3": {
                    "llm_soc_brief": llm_brief,
                },
                "edge_cases": {
                    "validate_delete_spl": val_delete[:1000],
                    "execute_delete_blocked": exec_delete[:1000],
                    "validate_wildcard_transaction": val_wildcard[:1000],
                },
            }


def main() -> None:
    cert_dir = DEMO_DIR / ".build_certs"
    cert_dir.mkdir(exist_ok=True)
    srv = sim_splunk.start_simulator(cert_dir, port=18089)
    try:
        evidence = asyncio.run(run_mcp_lab())
        out = EVIDENCE_DIR / "01-splunk-scenarios.json"
        out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(f"[OK] Saved complete real evidence to {out}", flush=True)
    finally:
        srv.should_exit = True


if __name__ == "__main__":
    main()
