"""Run real MCP tool calls and local Ollama LLM agent scenarios against netbox-mcp-server."""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from fastmcp import Client
from fastmcp.client.transports import StreamableHttpTransport

DEMO_DIR = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

NETBOX_URL = os.environ.get("NETBOX_URL", "http://127.0.0.1:18080/")
NETBOX_TOKEN = os.environ.get("SUPERUSER_API_TOKEN", "<NETBOX_READONLY_TOKEN>")
MCP_HOST = "127.0.0.1"
MCP_PORT = 18081
MCP_URL = f"http://{MCP_HOST}:{MCP_PORT}/mcp"
MCP_AUTH_TOKEN = os.environ.get("MCP_AUTH_TOKEN", "<MCP_BEARER_TOKEN>")
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


def wait_http(url: str, timeout: int = 30) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(url, timeout=2)
            if r.status_code in (200, 401, 405, 406):
                return
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"Server at {url} did not start in time")


def extract_text(result: Any) -> str:
    if hasattr(result, "content"):
        parts = []
        for item in result.content:
            if hasattr(item, "text"):
                parts.append(item.text)
            else:
                parts.append(str(item))
        return "\n".join(parts)
    return str(result)


async def run_ollama_agent(
    client: Client,
    ollama_tools: list[dict[str, Any]],
    user_prompt: str,
    max_turns: int = 6,
) -> dict[str, Any]:
    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": (
                "You are a concise, accurate network engineer assistant connected to NetBox via MCP tools. "
                "Always use the MCP tools to query real data. Never invent devices, IPs, or IDs. "
                "When using netbox_get_objects, pass object_type in app_label.model format like 'dcim.device', 'ipam.prefix', 'dcim.site', 'ipam.ipaddress' "
                "and use fields filtering when helpful."
            ),
        },
        {"role": "user", "content": user_prompt},
    ]
    trace: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=180) as http:
        for turn in range(max_turns):
            resp = await http.post(
                OLLAMA_URL,
                json={
                    "model": OLLAMA_MODEL,
                    "messages": messages,
                    "tools": ollama_tools,
                    "stream": False,
                    "think": False,
                    "options": {"temperature": 0.1, "num_ctx": 8192},
                },
            )
            resp.raise_for_status()
            msg = resp.json()["message"]
            messages.append(msg)
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                return {"prompt": user_prompt, "final_answer": msg.get("content", ""), "trace": trace}

            for tc in tool_calls:
                fn = tc["function"]["name"]
                args = tc["function"].get("arguments") or {}
                if isinstance(args, str):
                    args = json.loads(args)
                try:
                    res = await client.call_tool(fn, args)
                    txt = extract_text(res)
                except Exception as exc:
                    txt = f"TOOL_ERROR: {exc}"
                trace.append({"tool": fn, "args": args, "result_preview": txt[:1200], "result_len": len(txt)})
                messages.append({"role": "tool", "content": txt[:8000]})
    return {"prompt": user_prompt, "final_answer": messages[-1].get("content", ""), "trace": trace}


async def run_all() -> None:
    exe = DEMO_DIR / ".venv" / "Scripts" / "netbox-mcp-server.exe"
    env = os.environ.copy()
    env.update(
        {
            "NETBOX_URL": NETBOX_URL,
            "NETBOX_TOKEN": NETBOX_TOKEN,
            "TRANSPORT": "http",
            "HOST": MCP_HOST,
            "PORT": str(MCP_PORT),
            "MCP_AUTH_TOKEN": MCP_AUTH_TOKEN,
            "VERIFY_SSL": "false",
            "LOG_LEVEL": "INFO",
        }
    )

    srv_log = open(EVIDENCE_DIR / "02-mcp-server.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [str(exe)],
        env=env,
        stdout=srv_log,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        wait_http(MCP_URL, timeout=30)
        print(f"[OK] netbox-mcp-server HTTP listening at {MCP_URL}")

        # Edge Case A: Unauthenticated request -> 401 Unauthorized
        unauth = httpx.post(
            MCP_URL,
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            headers={"Accept": "application/json, text/event-stream"},
            timeout=10,
        )
        edge_a = {"status_code": unauth.status_code, "body": unauth.text[:300]}
        print("[OK] Edge Case A (missing Bearer token):", edge_a["status_code"])

        transport = StreamableHttpTransport(
            url=MCP_URL,
            headers={"Authorization": f"Bearer {MCP_AUTH_TOKEN}"},
        )
        async with Client(transport) as client:
            tools = await client.list_tools()
            tool_names = [t.name for t in tools]
            print("[OK] Registered MCP tools:", tool_names)

            ollama_tools = []
            for t in tools:
                ollama_tools.append(
                    {
                        "type": "function",
                        "function": {
                            "name": t.name,
                            "description": t.description or "",
                            "parameters": getattr(t, "input_schema", None) or t.inputSchema,
                        },
                    }
                )

            # Scenario 1: Basic inventory + field-filtering token optimization
            full_res = await client.call_tool("netbox_get_objects", {"object_type": "dcim.device", "filters": {"site": "dc-east-01"}})
            full_txt = extract_text(full_res)
            slim_res = await client.call_tool(
                "netbox_get_objects",
                {
                    "object_type": "dcim.device",
                    "filters": {"site": "dc-east-01"},
                    "fields": ["id", "name", "status", "device_type", "site", "primary_ip4"],
                },
            )
            slim_txt = extract_text(slim_res)
            reduction_pct = round((1.0 - len(slim_txt) / max(len(full_txt), 1)) * 100, 1)
            print(f"[OK] Scenario 1 field filtering: {len(full_txt)} -> {len(slim_txt)} bytes ({reduction_pct}% reduction)")

            llm_s1 = await run_ollama_agent(
                client,
                ollama_tools,
                "List all devices in site dc-east-01 with their role or model, status, and primary IPv4 address. Keep it concise.",
            )
            print("[OK] Scenario 1 LLM answer length:", len(llm_s1["final_answer"]))

            # Scenario 2: Multi-step IPAM capacity planning & available prefixes
            prefixes_res = await client.call_tool(
                "netbox_get_objects",
                {"object_type": "ipam.prefix", "filters": {"prefix": "192.0.2.0/24"}, "fields": ["id", "prefix", "status", "vrf", "description"]},
            )
            prefixes_txt = extract_text(prefixes_res)
            p_json = json.loads(prefixes_txt)
            parent_obj = p_json["results"][0]
            parent_id = parent_obj["id"]
            vrf_id = parent_obj["vrf"]["id"]
            parent_detail = await client.call_tool(
                "netbox_get_object_by_id",
                {"object_type": "ipam.prefix", "object_id": parent_id, "fields": ["id", "prefix", "status", "vrf", "description"]},
            )
            avail_res = await client.call_tool(
                "netbox_get_available_prefixes",
                {"parent_id": parent_id, "prefix_length": 26, "vrf_id": vrf_id, "limit": 10},
            )
            avail_txt = extract_text(avail_res)
            print(f"[OK] Scenario 2 parent_id={parent_id} vrf_id={vrf_id} available /26 prefixes:", avail_txt[:220])

            llm_s2 = await run_ollama_agent(
                client,
                ollama_tools,
                f"Find the parent prefix 192.0.2.0/24 (id {parent_id}, vrf_id {vrf_id}), list available /26 prefixes inside it using netbox_get_available_prefixes, and recommend which /26 block to assign for a new Ashburn transit subnet.",
            )
            print("[OK] Scenario 2 LLM answer length:", len(llm_s2["final_answer"]))

            # Scenario 3: Advanced audit trail + non-active device triage
            offline_res = await client.call_tool(
                "netbox_get_objects",
                {"object_type": "dcim.device", "filters": {"status": "offline"}, "fields": ["id", "name", "status", "site", "description"]},
            )
            staged_res = await client.call_tool(
                "netbox_get_objects",
                {"object_type": "dcim.device", "filters": {"status": "staged"}, "fields": ["id", "name", "status", "site", "description"]},
            )
            search_res = await client.call_tool("netbox_search_objects", {"query": "core-rtr-02"})
            chlog_res = await client.call_tool("netbox_get_changelogs", {"filters": {"changed_object_type": "dcim.device"}})
            print("[OK] Scenario 3 audit & triage queries succeeded")

            llm_s3 = await run_ollama_agent(
                client,
                ollama_tools,
                "Audit our network: find any offline or staged devices, and check recent device changelogs to summarize the latest documented changes.",
            )
            print("[OK] Scenario 3 LLM answer length:", len(llm_s3["final_answer"]))

            # Edge Case B: Legacy/invalid object_type ("devices") -> clean validation error -> fix with ("dcim.device", {"role": "core-router"})
            try:
                bad_res = await client.call_tool("netbox_get_objects", {"object_type": "devices", "filters": {}})
                edge_b_err = extract_text(bad_res)
            except Exception as exc:
                edge_b_err = str(exc)
            fixed_res = await client.call_tool(
                "netbox_get_objects",
                {"object_type": "dcim.device", "filters": {"role": "core-router"}, "fields": ["id", "name", "site", "primary_ip4"]},
            )
            edge_b_fix = extract_text(fixed_res)
            print("[OK] Edge Case B captured & resolved")

            evidence = {
                "server_version": "1.5.0",
                "mcp_url": MCP_URL,
                "ollama_model": OLLAMA_MODEL,
                "tools": tool_names,
                "scenario_1": {
                    "full_bytes": len(full_txt),
                    "slim_bytes": len(slim_txt),
                    "reduction_pct": reduction_pct,
                    "slim_output": slim_txt,
                    "llm_run": llm_s1,
                },
                "scenario_2": {
                    "prefixes_output": prefixes_txt,
                    "parent_detail": extract_text(parent_detail),
                    "available_prefixes_output": avail_txt,
                    "llm_run": llm_s2,
                },
                "scenario_3": {
                    "offline_devices": extract_text(offline_res),
                    "staged_devices": extract_text(staged_res),
                    "search_core_rtr_02": extract_text(search_res),
                    "changelogs": extract_text(chlog_res)[:4000],
                    "llm_run": llm_s3,
                },
                "edge_cases": {
                    "unauthenticated_http": edge_a,
                    "invalid_object_type_error": edge_b_err[:1200],
                    "invalid_object_type_fix": edge_b_fix,
                    "write_tools_exposed": [t for t in tool_names if any(k in t for k in ("create", "update", "delete", "patch", "set"))],
                },
            }
            out_file = EVIDENCE_DIR / "02-mcp-scenarios.json"
            out_file.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
            print(f"[OK] Saved complete real evidence to {out_file}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    asyncio.run(run_all())
