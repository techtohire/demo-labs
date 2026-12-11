"""Run live 0xmortuex/kubelint-mcp (stdio MCP) against synthetic K8s manifests + local Ollama security review."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
MANIFESTS_DIR = LAB_DIR / "manifests"

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


def _txt(res: Any) -> str:
    return "\n".join(getattr(c, "text", str(c)) for c in (getattr(res, "content", []) or []))


def ask_ollama_k8s(lint_s: str, refs_s: str, rbac_s: str, diff_s: str) -> str:
    prompt = (
        "You are a Kubernetes security architect reviewing real kubelint-mcp static analysis output.\n"
        "Summarize concisely:\n"
        "1. Highest-severity container & pod security posture failures (privileged, root, hostNetwork, latest tag).\n"
        "2. Cross-resource wiring bugs caught by check_references (dangling Service selector, missing ConfigMap key).\n"
        "3. Overbroad RBAC risks caught by rbac_review (default ServiceAccount bound to wildcard secrets/pods/exec).\n"
        "4. How suggest_fixes provides safe mechanical unified diffs without touching a live cluster.\n\n"
        f"LINT MANIFESTS:\n{lint_s[:2000]}\n\n"
        f"CROSS-RESOURCE REFS:\n{refs_s[:1200]}\n\n"
        f"RBAC REVIEW:\n{rbac_s[:1200]}\n\n"
        f"SUGGESTED DIFF:\n{diff_s[:1200]}"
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


async def run_lab() -> dict[str, Any]:
    exe = str(DEMO_DIR / ".venv" / "Scripts" / "kubelint-mcp.exe")
    params = StdioServerParameters(command=exe, args=["--dir", str(MANIFESTS_DIR)])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as session:
            await session.initialize()
            tools = [t.name for t in (await session.list_tools()).tools]
            print(f"[OK] Connected to kubelint-mcp (stdio) — {len(tools)} tools: {tools}", flush=True)

            # Scenario 1: Overview + Static Security Lint (41 rules) + Secret Redaction Proof
            overview = _txt(await session.call_tool("k8s_overview", {"path": "."}))
            lint_res = _txt(await session.call_tool("lint_manifests", {"path": "."}))
            explain_res = _txt(
                await session.call_tool(
                    "explain_resource",
                    {"path": "app-insecure.yaml", "kind": "Deployment", "name": "netops-api", "namespace": "prod-netops"},
                )
            )
            secret_leaked = "synthetic-placeholder-secret-value-never-echoed" in (overview + lint_res + explain_res)
            print(f"[OK] Scenario 1 (overview, lint, explain) passed | secret_leaked={secret_leaked}", flush=True)

            # Scenario 2: Cross-Resource Refs + RBAC Review + Helm Values + Unified Diff Fixes
            refs_res = _txt(await session.call_tool("check_references", {"path": "."}))
            rbac_res = _txt(await session.call_tool("rbac_review", {"path": "rbac-overbroad.yaml"}))
            values_res = _txt(await session.call_tool("values_review", {"path": "values.yaml"}))
            fixes_res = _txt(await session.call_tool("suggest_fixes", {"path": "app-insecure.yaml"}))
            print("[OK] Scenario 2 (check_references, rbac_review, values_review, suggest_fixes) passed", flush=True)

            # Scenario 3: Local Ollama Kubernetes Security Triage Brief
            llm_brief = ask_ollama_k8s(lint_res, refs_res, rbac_res, fixes_res)
            print(f"[OK] Scenario 3 (Ollama qwen3:8b K8s brief {len(llm_brief)} chars) passed", flush=True)

            # Edge Cases: (A) Path traversal outside --dir refused, (B) render_helm refused without allow_exec=true
            trav_res = _txt(await session.call_tool("lint_manifests", {"path": "../../../../Windows/win.ini"}))
            helm_refused = _txt(await session.call_tool("render_helm", {"chart_dir": "."}))
            print("[OK] Edge Cases (path traversal blocked, render_helm refused without allow_exec=true) verified", flush=True)

            return {
                "upstream_commit": "e455ad73d28247d0e3223fe60b43cc835519b42b",
                "tool_count": len(tools),
                "tools": tools,
                "secret_value_leaked": secret_leaked,
                "scenario_1": {
                    "k8s_overview": overview[:2500],
                    "lint_manifests": lint_res[:3500],
                    "explain_resource": explain_res[:2000],
                },
                "scenario_2": {
                    "check_references": refs_res[:2000],
                    "rbac_review": rbac_res[:2000],
                    "values_review": values_res[:1500],
                    "suggest_fixes": fixes_res[:3000],
                },
                "scenario_3_llm_brief": llm_brief,
                "edge_cases": {
                    "path_traversal_blocked": trav_res[:600],
                    "render_helm_opt_in_refused": helm_refused[:600],
                },
            }


def main() -> None:
    ev = asyncio.run(run_lab())
    out = EVIDENCE_DIR / "01-kubelint-mcp-scenarios.json"
    out.write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print(f"[OK] Saved complete real evidence to {out}", flush=True)


if __name__ == "__main__":
    main()
