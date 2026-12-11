#!/usr/bin/env python3
"""Live Semgrep 1.188.0 official MCP server (stdio) + local Ollama (qwen3:8b) AppSec audit lab (Row 18)."""
import asyncio
import json
import os
import time
import urllib.request
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

LAB_DIR = Path("/mnt/c/Users/superuser/ag-lab/remakes/semgrep-mcp-audit/lab")
EVIDENCE_DIR = Path("/mnt/c/Users/superuser/ag-lab/remakes/semgrep-mcp-audit/evidence")
LAB_DIR.mkdir(parents=True, exist_ok=True)
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)

SEMGREP_BIN = os.path.expanduser("~/remake-semgrep-venv/bin/semgrep")

VULN_APP = '''#!/usr/bin/env python3
"""Synthetic NetOps Inventory App (intentionally vulnerable for local Semgrep MCP lab)."""
import sqlite3
import subprocess
import yaml

API_SECRET = "netops-hardcoded-lab-secret-998877"


def lookup_device(conn: sqlite3.Connection, hostname: str):
    cur = conn.cursor()
    query = f"SELECT hostname, mgmt_ip, role FROM devices WHERE hostname = '{hostname}'"
    cur.execute(query)
    return cur.fetchall()


def ping_device(target: str) -> str:
    proc = subprocess.run(f"ping -c 1 {target}", shell=True, capture_output=True, text=True)
    return proc.stdout


def load_topology(raw_yaml: str):
    return yaml.load(raw_yaml, Loader=yaml.UnsafeLoader)
'''

FIXED_APP = '''#!/usr/bin/env python3
"""Hardened NetOps Inventory App (parameterized SQL, shell=False, yaml.safe_load)."""
import os
import sqlite3
import subprocess
import yaml


def get_api_secret() -> str:
    return os.environ.get("NETOPS_API_SECRET", "")


def lookup_device(conn: sqlite3.Connection, hostname: str):
    cur = conn.cursor()
    cur.execute("SELECT hostname, mgmt_ip, role FROM devices WHERE hostname = ?", (hostname,))
    return cur.fetchall()


def ping_device(target: str) -> str:
    proc = subprocess.run(["ping", "-c", "1", target], shell=False, capture_output=True, text=True)
    return proc.stdout


def load_topology(raw_yaml: str):
    return yaml.safe_load(raw_yaml)
'''

CUSTOM_ORG_RULE = '''rules:
  - id: netops-no-shell-true
    pattern: subprocess.run(..., shell=True, ...)
    message: "NetOps policy violation: subprocess.run with shell=True enables OS command injection; pass an argument list with shell=False."
    languages: [python]
    severity: ERROR
  - id: netops-no-unsafe-yaml
    pattern: yaml.load($DATA, Loader=yaml.UnsafeLoader)
    message: "NetOps policy violation: yaml.UnsafeLoader allows arbitrary object deserialization; use yaml.safe_load()."
    languages: [python]
    severity: ERROR
  - id: netops-no-sqli-fstring
    patterns:
      - pattern: |
          $Q = f"..."
          $CUR.execute($Q)
    message: "NetOps policy violation: string-interpolated SQL query enables SQL injection; use parameterized ? placeholders."
    languages: [python]
    severity: ERROR
'''


def ask_ollama(prompt: str) -> str:
    body = json.dumps(
        {
            "model": "qwen3:8b",
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "think": False,
            "options": {"temperature": 0.1},
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data["message"]["content"]


def extract_text(res) -> str:
    parts = []
    for c in getattr(res, "content", []) or []:
        t = getattr(c, "text", None)
        if t:
            parts.append(t)
    return "\n".join(parts)


async def run_all():
    t0 = time.time()
    # Write synthetic vulnerable and hardened apps to a native WSL /tmp dir for fast scanning
    work_dir = Path("/tmp/remake-semgrep-lab")
    work_dir.mkdir(parents=True, exist_ok=True)
    vuln_path = work_dir / "netops_app.py"
    fixed_path = work_dir / "netops_app_fixed.py"
    vuln_path.write_text(VULN_APP, encoding="utf-8")
    fixed_path.write_text(FIXED_APP, encoding="utf-8")
    (LAB_DIR / "netops_app.py").write_text(VULN_APP, encoding="utf-8")
    (LAB_DIR / "netops_app_fixed.py").write_text(FIXED_APP, encoding="utf-8")
    (LAB_DIR / "netops_rules.yaml").write_text(CUSTOM_ORG_RULE, encoding="utf-8")

    env = os.environ.copy()
    env["SEMGREP_SEND_METRICS"] = "off"

    server_params = StdioServerParameters(
        command=SEMGREP_BIN,
        args=["mcp", "-t", "stdio"],
        env=env,
    )

    report = {
        "upstream_repo": "https://github.com/semgrep/semgrep",
        "upstream_commit": "f769b01",
        "semgrep_version": "1.188.0",
        "transport": "stdio (semgrep mcp -t stdio)",
    }

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools_resp = await session.list_tools()
            tool_names = [t.name for t in tools_resp.tools]
            tool_schemas = {t.name: t.inputSchema for t in tools_resp.tools}
            report["mcp_tools"] = tool_names
            print("Semgrep MCP tools:", tool_names)

            # Scenario 1: Scan vulnerable app with custom org policy rules via MCP
            t1 = time.time()
            scan_tool = "semgrep_scan_with_custom_rule" if "semgrep_scan_with_custom_rule" in tool_names else "semgrep_scan"
            print("Using scan tool:", scan_tool, "schema keys:", list((tool_schemas.get(scan_tool) or {}).get("properties", {}).keys()))

            s1_args = {
                "code_files": [{"path": "netops_app.py", "content": VULN_APP}],
                "rule": CUSTOM_ORG_RULE,
            }
            s1_res = await session.call_tool("semgrep_scan_with_custom_rule", s1_args)
            s1_text = extract_text(s1_res)
            s1_json = json.loads(s1_text) if s1_text.strip().startswith("{") else {"raw": s1_text}
            s1_results = s1_json.get("results", [])
            report["scenario1_vulnerable_custom_rule"] = {
                "elapsed_seconds": round(time.time() - t1, 2),
                "is_error": bool(getattr(s1_res, "isError", False)),
                "findings_count": len(s1_results),
                "findings": [
                    {
                        "check_id": r.get("check_id"),
                        "line": (r.get("start") or {}).get("line"),
                        "severity": (r.get("extra") or {}).get("severity"),
                        "message": (r.get("extra") or {}).get("message"),
                    }
                    for r in s1_results
                ],
                "raw_preview": s1_text[:2500],
            }
            print("S1 findings:", len(s1_results))

            # Scenario 2: AST inspection + supported languages + local Ollama qwen3:8b remediation brief
            t2 = time.time()
            langs_res = await session.call_tool("get_supported_languages", {})
            langs_text = extract_text(langs_res)
            ast_res = await session.call_tool("get_abstract_syntax_tree", {"code": "cur.execute(f'SELECT * FROM devices WHERE hostname = {h}')", "language": "python"})
            ast_text = extract_text(ast_res)
            triage_prompt = (
                "You are a senior AppSec engineer. Summarize these exact Semgrep MCP findings from netops_app.py "
                "and give concise Python fixes for each one (no invented findings):\n"
                + json.dumps(report["scenario1_vulnerable_custom_rule"]["findings"], indent=2)
            )
            triage_brief = ask_ollama(triage_prompt)
            report["scenario2_ast_and_ollama_triage"] = {
                "elapsed_seconds": round(time.time() - t2, 2),
                "supported_languages_count": len(json.loads(langs_text)) if langs_text.strip().startswith("[") else 0,
                "ast_preview": ast_text[:400],
                "ollama_model": "qwen3:8b (127.0.0.1:11434)",
                "triage_brief_chars": len(triage_brief),
                "triage_brief": triage_brief,
            }
            print("S2 langs:", report["scenario2_ast_and_ollama_triage"]["supported_languages_count"], "| Ollama brief chars:", len(triage_brief))

            # Scenario 3: Post-fix rescan of hardened netops_app_fixed.py -> 0 findings!
            t3 = time.time()
            s3_res = await session.call_tool(
                "semgrep_scan_with_custom_rule",
                {"code_files": [{"path": "netops_app_fixed.py", "content": FIXED_APP}], "rule": CUSTOM_ORG_RULE},
            )
            s3_text = extract_text(s3_res)
            s3_json = json.loads(s3_text) if s3_text.strip().startswith("{") else {"raw": s3_text}
            s3_results = s3_json.get("results", [])
            report["scenario3_hardened_rescan"] = {
                "elapsed_seconds": round(time.time() - t3, 2),
                "is_error": bool(getattr(s3_res, "isError", False)),
                "findings_count": len(s3_results),
                "findings": s3_results,
            }
            print("S3 hardened findings:", len(s3_results))

            # Scenario 4 (Guardrail): Invalid custom YAML rule rejected cleanly without crashing server
            t4 = time.time()
            bad_rule = "rules:\n  - id: broken-rule\n    languages: [python]\n    # missing pattern and message\n"
            try:
                s4_res = await session.call_tool(
                    "semgrep_scan_with_custom_rule",
                    {"code_files": [{"path": "netops_app.py", "content": VULN_APP}], "rule": bad_rule},
                )
                s4_text = extract_text(s4_res)
                s4_err = bool(getattr(s4_res, "isError", False))
            except Exception as exc:
                s4_text = str(exc)
                s4_err = True
            report["scenario4_invalid_rule_guardrail"] = {
                "elapsed_seconds": round(time.time() - t4, 2),
                "is_error": s4_err,
                "response_preview": s4_text[:1000],
            }
            print("S4 invalid rule is_error:", s4_err)

    report["total_elapsed_seconds"] = round(time.time() - t0, 2)
    out = EVIDENCE_DIR / "01-semgrep-mcp-scenarios.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {out}")


if __name__ == "__main__":
    asyncio.run(run_all())
