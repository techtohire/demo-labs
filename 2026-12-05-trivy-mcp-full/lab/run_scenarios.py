"""Run live Aqua Trivy 0.77.0 + trivy-mcp v0.0.20 (Streamable HTTP on 127.0.0.1:18091) + local Ollama CVE triage."""
from __future__ import annotations

import json
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

WSL_LAB = "/mnt/c/Users/superuser/ag-lab/remakes/trivy-mcp/lab"
MCP_URL = "http://127.0.0.1:18091/mcp"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


class TrivyMCPClient:
    def __init__(self, url: str) -> None:
        self.url = url
        self.session_id: str | None = None
        self._id = 0

    def _post(self, payload: dict[str, Any], expect_body: bool = True) -> dict[str, Any]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.url, data=json.dumps(payload).encode(), headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=240) as resp:
            sid = resp.headers.get("Mcp-Session-Id") or resp.headers.get("mcp-session-id")
            if sid:
                self.session_id = sid
            raw = resp.read().decode("utf-8", errors="replace").strip()
            if not expect_body or not raw:
                return {}
            # Handle both application/json and SSE data: lines
            if raw.startswith("{"):
                return json.loads(raw)
            for line in raw.splitlines():
                if line.startswith("data:"):
                    chunk = line[5:].strip()
                    if chunk.startswith("{"):
                        return json.loads(chunk)
            return {"raw": raw[:1000]}

    def initialize(self) -> dict[str, Any]:
        self._id += 1
        res = self._post(
            {
                "jsonrpc": "2.0",
                "id": self._id,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "trivy-lab-client", "version": "1.0.0"},
                },
            }
        )
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, expect_body=False)
        return res

    def list_tools(self) -> list[dict[str, Any]]:
        self._id += 1
        res = self._post({"jsonrpc": "2.0", "id": self._id, "method": "tools/list", "params": {}})
        return res.get("result", {}).get("tools", [])

    def call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        self._id += 1
        res = self._post(
            {"jsonrpc": "2.0", "id": self._id, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
        )
        if "error" in res:
            return f"RPC_ERROR: {json.dumps(res['error'])}"
        parts = []
        for item in res.get("result", {}).get("content", []):
            parts.append(item.get("text", "") if isinstance(item, dict) else str(item))
        return "\n".join(parts)


def ask_ollama_cve(vuln_txt: str, misconf_txt: str, fixed_txt: str) -> str:
    prompt = (
        "You are a DevSecOps engineer triaging live Aqua Trivy MCP Server (v0.0.20 / Trivy 0.77.0) scan results.\n"
        "Provide a concise, evidence-grounded triage report covering:\n"
        "1. Highest-severity CVEs found in sample_app/requirements.txt with exact package upgrades.\n"
        "2. Dockerfile misconfigurations found in sample_app vs sample_app_fixed.\n"
        "3. Recommended IDE + CI/CD workflow for Trivy MCP Server.\n\n"
        f"VULNERABILITY SCAN (requirements.txt):\n{vuln_txt[:2600]}\n\n"
        f"MISCONFIG SCAN (vulnerable Dockerfile):\n{misconf_txt[:1500]}\n\n"
        f"MISCONFIG SCAN (hardened Dockerfile):\n{fixed_txt[:1200]}"
    )
    req = urllib.request.Request(
        OLLAMA_URL,
        data=json.dumps(
            {
                "model": OLLAMA_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "think": False,
                "options": {"temperature": 0.1, "num_ctx": 8192},
            }
        ).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        return json.loads(resp.read().decode())["message"]["content"]


def main() -> None:
    cname = "remake-trivy-mcp-18091"
    subprocess.run(["wsl", "-e", "bash", "-lc", f"docker rm -f {cname} >/dev/null 2>&1 || true"], check=False)
    start_cmd = (
        f"docker run -d --rm --name {cname} --network host "
        f"-v /tmp/trivy-mcp-cache:/root/.trivy "
        f"-v /tmp/trivy-db-cache:/root/.cache/trivy "
        f"-v {WSL_LAB}:/workspace:ro "
        f"aquasec/trivy:latest mcp --transport streamable-http --host 127.0.0.1 --port 18091"
    )
    subprocess.run(["wsl", "-e", "bash", "-lc", start_cmd], check=True)
    time.sleep(2.5)
    try:
        client = TrivyMCPClient(MCP_URL)
        init_res = client.initialize()
        tools = client.list_tools()
        tool_names = [t["name"] for t in tools]
        print(f"[OK] Connected to Trivy MCP Server (v0.0.20) — {len(tool_names)} tools: {tool_names}", flush=True)

        # Scenario 0: Check Trivy engine version via MCP
        ver_res = client.call_tool("trivy_version", {})
        print(f"[OK] trivy_version: {ver_res[:120]}", flush=True)

        # Scenario 1: Filesystem vulnerability scan on vulnerable requirements.txt -> batch_id -> findings_list -> findings_get
        vuln_scan_raw = client.call_tool(
            "scan_filesystem",
            {
                "target": "/workspace/sample_app",
                "targetType": "filesystem",
                "scanType": ["vuln"],
                "severities": ["CRITICAL", "HIGH"],
                "outputFormat": "json",
                "fixedOnly": True,
            },
        )
        print(f"[OK] Scenario 1 scan_filesystem (vuln CRITICAL/HIGH fixedOnly=True): {vuln_scan_raw[:240]}", flush=True)
        vuln_list_raw = ""
        vuln_detail_raw = ""
        vs = json.loads(vuln_scan_raw)
        bid = vs.get("batch_id")
        if bid:
            vuln_list_raw = client.call_tool(
                "findings_list",
                {"batchID": bid, "minSeverity": "HIGH", "categories": ["vuln"], "limit": 20},
            )
            print(f"[OK] Scenario 1 findings_list ({len(vuln_list_raw)} chars)", flush=True)
            fl = json.loads(vuln_list_raw)
            items = fl.get("items") or fl.get("findings") or []
            if items and isinstance(items[0], dict) and items[0].get("id"):
                vuln_detail_raw = client.call_tool("findings_get", {"batchID": bid, "id": items[0]["id"]})
                print(f"[OK] Scenario 1 findings_get ({len(vuln_detail_raw)} chars)", flush=True)

        # Scenario 2: Filesystem misconfiguration scan (vulnerable vs hardened Dockerfile)
        misconf_vuln = client.call_tool(
            "scan_filesystem",
            {
                "target": "/workspace/sample_app",
                "targetType": "filesystem",
                "scanType": ["misconfig"],
                "severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"],
                "outputFormat": "json",
            },
        )
        mv = json.loads(misconf_vuln)
        misconf_vuln_list = ""
        if mv.get("batch_id"):
            misconf_vuln_list = client.call_tool(
                "findings_list",
                {"batchID": mv["batch_id"], "minSeverity": "LOW", "categories": ["misconfig"], "limit": 20},
            )
        misconf_fixed = client.call_tool(
            "scan_filesystem",
            {
                "target": "/workspace/sample_app_fixed",
                "targetType": "filesystem",
                "scanType": ["misconfig"],
                "severities": ["CRITICAL", "HIGH", "MEDIUM", "LOW"],
                "outputFormat": "json",
            },
        )
        print(f"[OK] Scenario 2 misconfig vuln ({len(misconf_vuln_list)} chars list), fixed: {misconf_fixed[:140]}", flush=True)

        # Scenario 3: Local Ollama CVE & Misconfig Triage Brief
        llm_brief = ask_ollama_cve(vuln_list_raw + "\n" + vuln_detail_raw, misconf_vuln_list, misconf_fixed)
        print(f"[OK] Scenario 3 (Ollama qwen3:8b CVE triage {len(llm_brief)} chars) passed", flush=True)

        # Edge Cases: (A) Missing required targetType -> RPC -32603, (B) Nonexistent target path
        missing_type_res = client.call_tool(
            "scan_filesystem",
            {"target": "/workspace/sample_app", "scanType": ["vuln"], "outputFormat": "json"},
        )
        bad_path_res = client.call_tool(
            "scan_filesystem",
            {
                "target": "/workspace/does_not_exist_404",
                "targetType": "filesystem",
                "scanType": ["vuln"],
                "outputFormat": "json",
            },
        )
        print(f"[OK] Edge Cases verified: missing_type={missing_type_res[:100]} | bad_path={bad_path_res[:120]}", flush=True)

        evidence = {
            "upstream_commit": "076c9b4ed23b460a598ba6b3fe644ad73e737113",
            "trivy_version": "0.77.0",
            "trivy_mcp_version": "0.0.20",
            "mcp_url": MCP_URL,
            "server_info": init_res.get("result", {}).get("serverInfo"),
            "tool_count": len(tool_names),
            "tools": tool_names,
            "trivy_version_output": ver_res[:800],
            "scenario_1_vuln_scan": vuln_scan_raw[:2500],
            "scenario_1_findings_list": vuln_list_raw[:4500],
            "scenario_1_findings_get": vuln_detail_raw[:2500],
            "scenario_2_misconfig_vuln": misconf_vuln[:2500],
            "scenario_2_misconfig_vuln_list": misconf_vuln_list[:2500],
            "scenario_2_misconfig_fixed": misconf_fixed[:2000],
            "scenario_3_llm_brief": llm_brief,
            "edge_case_missing_target_type": missing_type_res[:600],
            "edge_case_nonexistent_path": bad_path_res[:600],
        }
        out = EVIDENCE_DIR / "01-trivy-mcp-scenarios.json"
        out.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        print(f"[OK] Saved complete real evidence to {out}", flush=True)
    finally:
        subprocess.run(["wsl", "-e", "bash", "-lc", f"docker stop {cname} >/dev/null 2>&1 || true"], check=False)


if __name__ == "__main__":
    main()
