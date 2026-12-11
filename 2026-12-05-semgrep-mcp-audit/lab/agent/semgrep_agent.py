#!/usr/bin/env python3
"""An LLM agent (gpt-4.1) acting as an MCP CLIENT of the official Semgrep MCP server.
It scans a SYNTHETIC vulnerable lab repo, triages findings, writes a custom org rule,
fixes the code, and re-scans to 0 with the app's tests passing. All real output; the
scans run through the Semgrep MCP server (stdio). Lab-only; a repo we own."""
import asyncio, json, os, subprocess, sys
from pathlib import Path
from openai import OpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

REPO = Path(os.environ["REPO"])              # ./lab/repo
SRC = REPO / "netinv"
PYBIN = os.environ["PYBIN"]                   # venv python
MODEL = os.environ.get("AGENT_MODEL", "gpt-4.1")
SCAN_FILES = ["app.py", "netconnect.py"]

def _code_files():
    out = []
    for name in SCAN_FILES:
        p = SRC / name
        out.append({"filename": name, "content": p.read_text()})
    return out

def _summarize(result):
    # result: CallToolResult -> structured content (SemgrepScanResult) or text
    data = None
    for c in result.content:
        if getattr(c, "type", None) == "text":
            try: data = json.loads(c.text)
            except Exception: data = c.text
    if isinstance(result.structuredContent, dict):
        data = result.structuredContent
    findings = []
    if isinstance(data, dict):
        for r in data.get("results", []):
            findings.append({
                "file": r.get("path","").split("/")[-1],
                "line": (r.get("start") or {}).get("line"),
                "rule": (r.get("check_id") or "").split(".")[-1],
                "severity": (r.get("extra") or {}).get("severity"),
            })
    return findings

class Bridge:
    def __init__(self, session): self.session = session
    async def scan(self, config):
        res = await self.session.call_tool("semgrep_scan", {"code_files": _code_files(), "config": config})
        f = _summarize(res)
        return {"config": config, "num_findings": len(f), "findings": f}
    async def scan_custom_rule(self, rule):
        res = await self.session.call_tool("semgrep_scan_with_custom_rule", {"code_files": _code_files(), "rule": rule})
        f = _summarize(res)
        return {"num_findings": len(f), "findings": f}

def read_file(path):
    p = SRC / path
    return {"path": path, "content": p.read_text()}
def write_file(path, content):
    p = SRC / path
    p.write_text(content)
    return {"path": path, "bytes": len(content)}
def run_tests():
    r = subprocess.run([PYBIN, "-m", "pytest", "tests/", "-q"], cwd=str(REPO),
                       env={**os.environ, "PYTHONPATH": str(REPO)}, capture_output=True, text=True, timeout=180)
    tail = (r.stdout + r.stderr).strip().splitlines()[-4:]
    return {"exit_code": r.returncode, "passed": r.returncode == 0, "summary": tail}

TOOLS = [
 {"type":"function","function":{"name":"scan","description":"Run the Semgrep MCP server over the CURRENT repo files with a registry config. Use 'auto' for general code rules and 'p/gitleaks' for hardcoded-secret detection.","parameters":{"type":"object","properties":{"config":{"type":"string","description":"'auto', or a registry pack like 'p/gitleaks' / 'p/python'"}},"required":["config"]}}},
 {"type":"function","function":{"name":"scan_custom_rule","description":"Run the Semgrep MCP server over the CURRENT repo files with a CUSTOM Semgrep YAML rule (for an org-specific pattern not covered by registry rules).","parameters":{"type":"object","properties":{"rule":{"type":"string","description":"A full Semgrep rule YAML document (rules: ...)"}},"required":["rule"]}}},
 {"type":"function","function":{"name":"read_file","description":"Read a source file in the repo (netinv/<path>).","parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}},
 {"type":"function","function":{"name":"write_file","description":"Overwrite a source file in the repo (netinv/<path>) with fixed content.","parameters":{"type":"object","properties":{"path":{"type":"string"},"content":{"type":"string"}},"required":["path","content"]}}},
 {"type":"function","function":{"name":"run_tests","description":"Run the app's pytest suite. Returns pass/fail.","parameters":{"type":"object","properties":{}}}},
]

SYS = (
 "You are an application-security agent. You are an MCP CLIENT of the official Semgrep MCP server; "
 "you scan ONLY through its tools. The target is a SYNTHETIC vulnerable lab repo that WE OWN (a small "
 "'network inventory' Flask app) - a lab, not production. Work in this order and narrate briefly as you go:\n"
 "1) Scan with config 'auto' to find code vulnerabilities; then scan with 'p/gitleaks' to find hardcoded secrets.\n"
 "2) Triage: for each finding say whether it is a TRUE positive or a FALSE positive and why (one line each).\n"
 "3) The file netconnect.py calls Netmiko's ConnectHandler with a hardcoded password literal - no registry "
 "rule catches that org-specific pattern. WRITE a custom Semgrep rule and run scan_custom_rule to catch it. "
 "Semgrep pattern tips: a string-literal ellipsis matches any string, so the pattern "
 "ConnectHandler(..., password=\"...\", ...) matches a hardcoded password while leaving password=os.environ[...] "
 "alone. A valid rule is: rules:\\n  - id: netinv-netmiko-hardcoded-password\\n    languages: [python]\\n    "
 "severity: ERROR\\n    message: ...\\n    patterns:\\n      - pattern: ConnectHandler(..., password=\"...\", ...) . "
 "You MUST run scan_custom_rule on the CURRENT (unfixed) code and confirm it reports at least ONE finding on "
 "netconnect.py before you fix anything; if it reports 0, your rule is wrong - refine it until it fires.\n"
 "4) Fix every TRUE-positive by editing the files with write_file. Keep the app functional: validate input and "
 "run subprocess without a shell; use a parameterized SQL query; use yaml.safe_load and return 400 on bad YAML; "
 "enable TLS verification; move secrets/credentials to os.environ; replace MD5 with a salted PBKDF2-SHA256 hash.\n"
 "5) Re-run scan 'auto', scan 'p/gitleaks', and scan_custom_rule until ALL report 0 findings.\n"
 "6) Run the tests and confirm they pass.\n"
 "Finish with a short report: findings before, what you fixed, the custom rule, findings after (0), tests passing. "
 "Everything you report must come from real tool output. Do not fabricate."
)

async def main():
    task = "Audit and remediate the netinv lab repo end to end, then report."
    params = StdioServerParameters(command=PYBIN, args=["-m","semgrep_mcp","-t","stdio"], env=dict(os.environ))
    client = OpenAI()
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w) as session:
            await session.initialize()
            br = Bridge(session)
            msgs=[{"role":"system","content":SYS},{"role":"user","content":task}]
            for step in range(1,28):
                resp = await asyncio.to_thread(lambda: client.chat.completions.create(model=MODEL,messages=msgs,tools=TOOLS,temperature=0))
                m = resp.choices[0].message
                msgs.append(m.model_dump(exclude_none=True))
                if not m.tool_calls:
                    print("\n===== AGENT REPORT =====\n"); print(m.content); return
                for tc in m.tool_calls:
                    a = json.loads(tc.function.arguments or "{}")
                    name = tc.function.name
                    if name=="scan":
                        print(f"\n[agent] semgrep MCP: scan config={a['config']}")
                        out = await br.scan(a["config"])
                        print(f"        -> {out['num_findings']} findings")
                        for f in out["findings"][:12]: print(f"           {f['file']}:{f['line']} [{f['severity']}] {f['rule']}")
                    elif name=="scan_custom_rule":
                        print(f"\n[agent] semgrep MCP: scan_custom_rule (custom YAML)")
                        out = await br.scan_custom_rule(a["rule"])
                        print(f"        -> {out['num_findings']} findings")
                        for f in out["findings"][:12]: print(f"           {f['file']}:{f['line']} [{f['severity']}] {f['rule']}")
                    elif name=="read_file":
                        print(f"\n[agent] read_file {a['path']}")
                        out = read_file(a["path"])
                    elif name=="write_file":
                        print(f"\n[agent] write_file {a['path']} ({len(a['content'])} bytes)")
                        out = write_file(a["path"], a["content"])
                    elif name=="run_tests":
                        print(f"\n[agent] run_tests")
                        out = run_tests()
                        print(f"        -> exit={out['exit_code']} passed={out['passed']} :: {out['summary'][-1] if out['summary'] else ''}")
                    else:
                        out = {"error":"unknown tool"}
                    msgs.append({"role":"tool","tool_call_id":tc.id,"content":json.dumps(out)[:9000]})
            print("\n[agent] step budget reached.")

if __name__=="__main__":
    asyncio.run(main())
