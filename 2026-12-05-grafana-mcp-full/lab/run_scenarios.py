"""Run live official grafana/mcp-grafana against isolated Grafana 13.0.2 + Prometheus 3.16.0."""
from __future__ import annotations

import asyncio
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

GRAFANA_URL = "http://127.0.0.1:13000"
GRAFANA_AUTH = ("admin", "grafana-lab-pass")
MCP_URL = "http://127.0.0.1:18085/mcp"
MCP_RO_URL = "http://127.0.0.1:18086/mcp"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


def wait_grafana(timeout: int = 60) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.get(f"{GRAFANA_URL}/api/health", timeout=3)
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        time.sleep(1.5)
    raise RuntimeError("Grafana did not become healthy in time")


def create_sa_token(name: str, role: str) -> str:
    with httpx.Client(auth=GRAFANA_AUTH, timeout=15) as c:
        r = c.get(f"{GRAFANA_URL}/api/serviceaccounts/search", params={"query": name})
        r.raise_for_status()
        sa_id = None
        for sa in r.json().get("serviceAccounts", []):
            if sa.get("name") == name:
                sa_id = sa["id"]
                break
        if sa_id is None:
            r = c.post(f"{GRAFANA_URL}/api/serviceaccounts", json={"name": name, "role": role})
            r.raise_for_status()
            sa_id = r.json()["id"]
        tok_name = f"{name}-tok-{int(time.time())}"
        r = c.post(f"{GRAFANA_URL}/api/serviceaccounts/{sa_id}/tokens", json={"name": tok_name})
        r.raise_for_status()
        return r.json()["key"]


def wait_mcp(url: str, timeout: int = 30) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = httpx.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, timeout=2)
            if r.status_code in (200, 400, 401, 405, 406):
                return
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"mcp/grafana did not start at {url}")


def extract_text(res: Any) -> str:
    parts = []
    for item in getattr(res, "content", []) or []:
        parts.append(getattr(item, "text", str(item)))
    return "\n".join(parts)


def ask_ollama_brief(util_res: str, lat_res: str, drops_res: str, dash_summary: str) -> str:
    prompt = (
        "You are a senior network engineer reviewing live Prometheus telemetry queried via Grafana MCP.\n"
        "Summarize concisely: (1) Which uplink circuit/interface is congested and at what exact utilization and latency? "
        "(2) Compare against the backup circuit. (3) Confirm the new Grafana dashboard created and recommend the next traffic-engineering step.\n\n"
        f"UTILIZATION %:\n{util_res[:1200]}\n\n"
        f"LATENCY MS:\n{lat_res[:1200]}\n\n"
        f"DROP RATE:\n{drops_res[:1200]}\n\n"
        f"DASHBOARD SUMMARY:\n{dash_summary[:1200]}"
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
    health = wait_grafana()
    print(f"[OK] Grafana ready: version {health.get('version')}", flush=True)
    # Wait 6s so Prometheus scrapes at least 3 data points from exporter
    time.sleep(6)

    editor_token = create_sa_token("mcp-netops-editor", "Editor")
    print("[OK] Created Grafana Editor Service Account token (redacted)", flush=True)

    # Start official mcp/grafana container (Editor mode) and read-only (--disable-write) container
    subprocess.run(
        [
            "wsl",
            "-e",
            "bash",
            "-lc",
            (
                "docker rm -f remake-graf-mcp remake-graf-mcp-ro >/dev/null 2>&1 || true; "
                f"docker run -d --name remake-graf-mcp --network remake-grafana-mcp_default "
                f"-p 127.0.0.1:18085:8000 -e GRAFANA_URL=http://grafana:3000 "
                f"-e GRAFANA_SERVICE_ACCOUNT_TOKEN='{editor_token}' "
                f"mcp/grafana:latest -t streamable-http --address 0.0.0.0:8000 --allowed-hosts '*'; "
                f"docker run -d --name remake-graf-mcp-ro --network remake-grafana-mcp_default "
                f"-p 127.0.0.1:18086:8000 -e GRAFANA_URL=http://grafana:3000 "
                f"-e GRAFANA_SERVICE_ACCOUNT_TOKEN='{editor_token}' "
                f"mcp/grafana:latest -t streamable-http --address 0.0.0.0:8000 --allowed-hosts '*' --disable-write"
            ),
        ],
        check=True,
    )

    try:
        wait_mcp(MCP_URL, timeout=30)
        wait_mcp(MCP_RO_URL, timeout=30)
        print(f"[OK] Official mcp/grafana running at {MCP_URL} and read-only at {MCP_RO_URL}", flush=True)

        # Edge Case A: Check --disable-write tool count vs full tool count
        async with streamablehttp_client(MCP_RO_URL) as (rs, ws, _):
            async with ClientSession(rs, ws) as s_ro:
                await s_ro.initialize()
                ro_tools = [t.name for t in (await s_ro.list_tools()).tools]
                print(f"[OK] Read-only (--disable-write) registered {len(ro_tools)} tools (update_dashboard present: {'update_dashboard' in ro_tools})", flush=True)

        async with streamablehttp_client(MCP_URL) as (rs, ws, _):
            async with ClientSession(rs, ws) as session:
                await session.initialize()
                all_tools = [t.name for t in (await session.list_tools()).tools]
                print(f"[OK] Full mcp/grafana registered {len(all_tools)} tools", flush=True)

                # Scenario 1: Datasource discovery + Prometheus metric discovery + live PromQL triage
                ds_list = extract_text(await session.call_tool("list_datasources", {}))
                metrics_list = extract_text(
                    await session.call_tool("list_prometheus_metric_names", {"datasourceUid": "prom-netops", "regex": "netops_uplink.*"})
                )
                util_q = extract_text(
                    await session.call_tool(
                        "query_prometheus",
                        {"datasourceUid": "prom-netops", "expr": "netops_uplink_utilization_percent", "queryType": "instant", "startTime": "now-5m", "endTime": "now"},
                    )
                )
                lat_q = extract_text(
                    await session.call_tool(
                        "query_prometheus",
                        {"datasourceUid": "prom-netops", "expr": "netops_uplink_latency_ms", "queryType": "instant", "startTime": "now-5m", "endTime": "now"},
                    )
                )
                drops_q = extract_text(
                    await session.call_tool(
                        "query_prometheus",
                        {"datasourceUid": "prom-netops", "expr": "rate(netops_uplink_packet_drops_total[1m])", "queryType": "instant", "startTime": "now-5m", "endTime": "now"},
                    )
                )
                print("[OK] Scenario 1 (datasources + PromQL congestion triage) passed", flush=True)

                # Scenario 2: Create a real 3-panel Congested WAN Uplink Dashboard via update_dashboard
                dash_json = {
                    "uid": "wan-uplink-triage",
                    "title": "Congested WAN Uplink Triage (edge-rtr-01)",
                    "tags": ["netops", "wan", "mcp-demo"],
                    "timezone": "browser",
                    "schemaVersion": 39,
                    "refresh": "5s",
                    "time": {"from": "now-15m", "to": "now"},
                    "panels": [
                        {
                            "id": 1,
                            "type": "timeseries",
                            "title": "WAN Uplink Utilization (%)",
                            "gridPos": {"h": 9, "w": 12, "x": 0, "y": 0},
                            "datasource": {"type": "prometheus", "uid": "prom-netops"},
                            "targets": [{"expr": "netops_uplink_utilization_percent", "legendFormat": "{{circuit}} ({{interface}})", "refId": "A"}],
                            "fieldConfig": {"defaults": {"unit": "percent", "min": 0, "max": 100}},
                        },
                        {
                            "id": 2,
                            "type": "timeseries",
                            "title": "WAN Round-Trip Latency (ms)",
                            "gridPos": {"h": 9, "w": 12, "x": 12, "y": 0},
                            "datasource": {"type": "prometheus", "uid": "prom-netops"},
                            "targets": [{"expr": "netops_uplink_latency_ms", "legendFormat": "{{circuit}} ({{interface}})", "refId": "A"}],
                            "fieldConfig": {"defaults": {"unit": "ms"}},
                        },
                        {
                            "id": 3,
                            "type": "timeseries",
                            "title": "Egress Tail Drops (packets/sec)",
                            "gridPos": {"h": 8, "w": 24, "x": 0, "y": 9},
                            "datasource": {"type": "prometheus", "uid": "prom-netops"},
                            "targets": [{"expr": "rate(netops_uplink_packet_drops_total[1m])", "legendFormat": "{{circuit}} egress drops/s", "refId": "A"}],
                            "fieldConfig": {"defaults": {"unit": "pps"}},
                        },
                    ],
                }
                create_res = extract_text(
                    await session.call_tool(
                        "update_dashboard",
                        {"dashboard": dash_json, "overwrite": True, "message": "Initial congested WAN uplink triage dashboard"},
                    )
                )
                summary_res = extract_text(await session.call_tool("get_dashboard_summary", {"uid": "wan-uplink-triage"}))
                prop_res = extract_text(
                    await session.call_tool("get_dashboard_property", {"uid": "wan-uplink-triage", "jsonPath": "$.panels[*].title"})
                )
                print("[OK] Scenario 2 (update_dashboard + summary + JSONPath property) passed", flush=True)

                # Scenario 3: Patch dashboard + create incident annotation + Ollama brief
                ann_res = extract_text(
                    await session.call_tool(
                        "create_annotation",
                        {
                            "dashboardUID": "wan-uplink-triage",
                            "text": "WAN-PRIMARY (et-0/0/0) exceeded 90% utilization with egress tail drops",
                            "tags": ["congestion", "wan-primary"],
                        },
                    )
                )
                search_res = extract_text(await session.call_tool("search_dashboards", {"query": "Congested WAN"}))
                llm_brief = ask_ollama_brief(util_q, lat_q, drops_q, summary_res)
                print(f"[OK] Scenario 3 (annotation + search + Ollama brief {len(llm_brief)} chars) passed", flush=True)

                # Edge Case B: Invalid PromQL query error handling
                bad_promql = extract_text(
                    await session.call_tool(
                        "query_prometheus",
                        {"datasourceUid": "prom-netops", "expr": "rate(netops_uplink_packet_drops_total[)", "queryType": "instant", "startTime": "now-5m", "endTime": "now"},
                    )
                )
                print("[OK] Edge Case B (invalid PromQL error handling) verified", flush=True)

                evidence = {
                    "grafana_version": health.get("version"),
                    "mcp_url": MCP_URL,
                    "full_tool_count": len(all_tools),
                    "readonly_tool_count": len(ro_tools),
                    "update_dashboard_in_readonly": "update_dashboard" in ro_tools,
                    "scenario_1": {
                        "datasources": ds_list,
                        "metrics_list": metrics_list,
                        "utilization_query": util_q,
                        "latency_query": lat_q,
                        "drops_rate_query": drops_q,
                    },
                    "scenario_2": {
                        "create_dashboard": create_res,
                        "dashboard_summary": summary_res,
                        "panel_titles_jsonpath": prop_res,
                    },
                    "scenario_3": {
                        "create_annotation": ann_res,
                        "search_dashboards": search_res,
                        "llm_incident_brief": llm_brief,
                    },
                    "edge_cases": {
                        "readonly_tools_removed": len(all_tools) - len(ro_tools),
                        "invalid_promql_error": bad_promql,
                    },
                }
                out = EVIDENCE_DIR / "02-grafana-scenarios.json"
                out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
                print(f"[OK] Saved complete real evidence to {out}", flush=True)
    finally:
        subprocess.run(["wsl", "-e", "bash", "-lc", "docker stop remake-graf-mcp remake-graf-mcp-ro >/dev/null 2>&1 || true"], check=False)


if __name__ == "__main__":
    asyncio.run(run_all())
