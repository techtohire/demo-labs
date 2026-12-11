#!/usr/bin/env python3
"""AI + MCP Palo Alto Firewall Auditor & Change Assistant.

Connects as an official Model Context Protocol (MCP) stdio client to our read-only
`panos_netbox_mcp.py` server (wired to live fw-edge-01 PA-VM 11.0.2 + NetBox 4.7.7),
gathers real firewall rules, hit counts, objects, deterministic shadow/hygiene analysis,
and NetBox Security intent, then queries our Colab GPU-hosted LLM (`qwen2.5-coder:14b`)
via the local loopback proxy (`http://127.0.0.1:11435/v1/chat/completions`) to produce:
  - out/firewall_audit_report.md
  - out/remediation_plan.json
  - out/audit_report.html (light-theme visual report for browser review)

Zero direct firewall writes: every proposed change routes through NetBox Security,
human-in-the-loop approval, Monaco side-by-side XML diff, and Panorama ConfigPump.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

LAB_DIR = Path(os.path.expanduser("~/panos-ai-mcp-lab"))
MCP_SERVER = LAB_DIR / "mcp_server" / "panos_netbox_mcp.py"
OUT_DIR = LAB_DIR / "out"
LLM_URL = os.environ.get("LLM_BASE_URL", "http://127.0.0.1:11435").rstrip("/")
LLM_MODEL = os.environ.get("LLM_MODEL", "qwen2.5-coder:14b")


def _extract_tool_json(result: Any) -> dict[str, Any]:
    texts = []
    for item in getattr(result, "content", []) or []:
        t = getattr(item, "text", None)
        if t:
            texts.append(t)
    joined = "\n".join(texts).strip()
    try:
        return json.loads(joined)
    except json.JSONDecodeError:
        return {"raw": joined}


def _call_llm(system_prompt: str, user_prompt: str) -> tuple[dict[str, Any], float, dict[str, Any]]:
    payload = {
        "model": LLM_MODEL,
        "temperature": 0.1,
        "stream": True,
        "stream_options": {"include_usage": True},
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"{LLM_URL}/v1/chat/completions",
        data=data,
        headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
        method="POST",
    )
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=300) as resp:
        body = resp.read().decode("utf-8", errors="replace")
    elapsed = round(time.monotonic() - t0, 2)

    chunks: list[str] = []
    usage: dict[str, Any] = {}
    if "data:" in body:
        for line in body.splitlines():
            line = line.strip()
            if not line.startswith("data:"):
                continue
            item = line[5:].strip()
            if not item or item == "[DONE]":
                continue
            try:
                ev = json.loads(item)
            except json.JSONDecodeError:
                continue
            if ev.get("usage"):
                usage = ev["usage"]
            choices = ev.get("choices") or []
            if choices:
                delta = choices[0].get("delta") or {}
                if delta.get("content"):
                    chunks.append(delta["content"])
        content = "".join(chunks).strip()
    else:
        raw = json.loads(body)
        content = raw["choices"][0]["message"]["content"].strip()
        usage = raw.get("usage") or {}

    m = re.search(r"\{.*\}", content, re.S)
    parsed = json.loads(m.group(0) if m else content)
    return parsed, elapsed, usage


def _render_html(audit: dict[str, Any], telemetry: dict[str, Any], meta: dict[str, Any]) -> str:
    sev_colors = {
        "CRITICAL": ("#fee2e2", "#991b1b", "#dc2626"),
        "HIGH": ("#ffedd5", "#9a3412", "#ea580c"),
        "MEDIUM": ("#fef9c3", "#854d0e", "#ca8a04"),
        "LOW": ("#dbeafe", "#1e40af", "#2563eb"),
    }
    findings = audit.get("findings") or []
    actions = audit.get("netbox_remediation_actions") or []
    score_before = audit.get("risk_score_before", 38)
    score_after = audit.get("expected_score_after", 96)

    finding_rows = []
    for f in findings:
        sev = str(f.get("severity", "MEDIUM")).upper()
        bg, fg, bd = sev_colors.get(sev, sev_colors["MEDIUM"])
        finding_rows.append(
            f"""<tr>
              <td><span class="pill" style="background:{bg};color:{fg};border:1px solid {bd}">{html.escape(sev)}</span></td>
              <td><strong>{html.escape(str(f.get("category", "")))}</strong></td>
              <td><code>{html.escape(str(f.get("target", "")))}</code></td>
              <td>{html.escape(str(f.get("evidence", "")))}</td>
              <td>{html.escape(str(f.get("recommendation", "")))}</td>
            </tr>"""
        )

    action_rows = []
    for idx, a in enumerate(actions, 1):
        op = str(a.get("operation", "REMOVE")).upper()
        op_cls = "op-del" if "REMOVE" in op or "DELETE" in op else "op-keep"
        action_rows.append(
            f"""<tr>
              <td>{idx}</td>
              <td><span class="pill {op_cls}">{html.escape(op)}</span></td>
              <td><code>{html.escape(str(a.get("object_type", "")))}</code></td>
              <td><code>{html.escape(str(a.get("name", "")))}</code></td>
              <td>{html.escape(str(a.get("reason", "")))}</td>
            </tr>"""
        )

    analysis = telemetry["analysis"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>AI + MCP Firewall Audit Report — fw-edge-01</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: "Inter", "Segoe UI", system-ui, sans-serif; background: #f8fafc; color: #0f172a; padding: 24px 32px; }}
  .wrap {{ max-width: 1780px; margin: 0 auto; display: flex; flex-direction: column; gap: 18px; }}
  .hero {{ background: #fff; border: 1.5px solid #cbd5e1; border-radius: 14px; padding: 18px 24px; display: flex; justify-content: space-between; align-items: center; }}
  .hero h1 {{ font-size: 24px; font-weight: 800; color: #0f172a; }}
  .hero p {{ color: #475569; font-size: 14px; margin-top: 4px; }}
  .meta-pills {{ display: flex; gap: 10px; flex-wrap: wrap; }}
  .mp {{ background: #eff6ff; color: #1e40af; border: 1px solid #93c5fd; padding: 6px 12px; border-radius: 999px; font-size: 12.5px; font-weight: 700; }}
  .mp.green {{ background: #f0fdf4; color: #166534; border-color: #86efac; }}
  .cards {{ display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; }}
  .card {{ background: #fff; border: 1.5px solid #cbd5e1; border-radius: 12px; padding: 14px 16px; }}
  .card .lbl {{ font-size: 12px; font-weight: 700; color: #64748b; text-transform: uppercase; }}
  .card .val {{ font-size: 28px; font-weight: 800; margin-top: 4px; }}
  .c-red .val {{ color: #dc2626; }}
  .c-amber .val {{ color: #d97706; }}
  .c-blue .val {{ color: #2563eb; }}
  .c-green .val {{ color: #16a34a; }}
  .panel {{ background: #fff; border: 1.5px solid #cbd5e1; border-radius: 12px; padding: 16px 20px; }}
  .panel h2 {{ font-size: 17px; font-weight: 800; margin-bottom: 10px; color: #0f172a; }}
  .summary {{ font-size: 14.5px; line-height: 1.55; color: #1e293b; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
  th {{ text-align: left; background: #f1f5f9; padding: 9px 10px; border-bottom: 2px solid #cbd5e1; font-weight: 700; color: #334155; }}
  td {{ padding: 9px 10px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }}
  code {{ background: #f1f5f9; padding: 2px 6px; border-radius: 5px; font-family: "JetBrains Mono", monospace; font-size: 12.5px; color: #0f172a; }}
  .pill {{ display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 800; }}
  .op-del {{ background: #fee2e2; color: #991b1b; border: 1px solid #ef4444; }}
  .op-keep {{ background: #dcfce7; color: #166534; border: 1px solid #22c55e; }}
  .guardrail {{ background: #f0fdfa; border: 1.5px solid #0d9488; border-radius: 10px; padding: 12px 16px; font-size: 13.5px; color: #115e59; font-weight: 600; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <div>
      <h1>AI + MCP Palo Alto Firewall Audit Report — <code>fw-edge-01</code> (PAN-OS 11.0.2)</h1>
      <p>Generated live via Read-Only MCP Server (PAN-OS XML API + NetBox 4.7.7 REST API) &rarr; Colab GPU LLM (<code>{html.escape(meta['model'])}</code>)</p>
    </div>
    <div class="meta-pills">
      <span class="mp">MCP Mode: Read-Only</span>
      <span class="mp">LLM: {html.escape(meta['model'])} ({meta['elapsed_s']}s)</span>
      <span class="mp green">Human-in-the-Loop Approval Required</span>
    </div>
  </div>

  <div class="cards">
    <div class="card c-red"><div class="lbl">Any/Any Exposures</div><div class="val">{len(analysis['any_any_exposures'])}</div></div>
    <div class="card c-red"><div class="lbl">Shadowed Rules</div><div class="val">{len(analysis['shadowed_rules'])}</div></div>
    <div class="card c-amber"><div class="lbl">Cleartext Permits</div><div class="val">{len(analysis['insecure_cleartext_permits'])}</div></div>
    <div class="card c-amber"><div class="lbl">Zero-Hit Stale Rules</div><div class="val">{len(analysis['zero_hit_stale_policies'])}</div></div>
    <div class="card c-blue"><div class="lbl">Unused / Dup Objects</div><div class="val">{len(analysis['unused_addresses']) + len(analysis['unused_services']) + len(analysis['duplicate_addresses'])}</div></div>
    <div class="card c-green"><div class="lbl">Posture Score</div><div class="val">{score_before} &rarr; {score_after}</div></div>
  </div>

  <div class="panel">
    <h2>Executive Summary (AI Auditor Analysis)</h2>
    <p class="summary">{html.escape(str(audit.get("executive_summary", "")))}</p>
  </div>

  <div class="panel">
    <h2>Prioritized Firewall Findings ({len(findings)} Detected Live)</h2>
    <table>
      <thead><tr><th style="width:110px">Severity</th><th style="width:190px">Category</th><th style="width:240px">Target Rule / Object</th><th>Live MCP Evidence</th><th>Recommended Remediation</th></tr></thead>
      <tbody>{"".join(finding_rows)}</tbody>
    </table>
  </div>

  <div class="panel">
    <h2>Proposed NetBox Security Remediation Plan (Pending Human Approval)</h2>
    <table>
      <thead><tr><th style="width:45px">#</th><th style="width:120px">Operation</th><th style="width:170px">Object Type</th><th style="width:240px">Name</th><th>Justification</th></tr></thead>
      <tbody>{"".join(action_rows)}</tbody>
    </table>
  </div>

  <div class="guardrail">
    Governance Notice: Read-only MCP enforcement (<code>MCP_ALLOW_WRITE=false</code>) prevented any direct firewall modification.
    Apply this plan only after explicit human approval (<code>apply_approved_plan.py --approve</code>), inspect the Monaco side-by-side XML diff in NetBox 4.7.7, and commit via Panorama ConfigPump.
  </div>
</div>
</body>
</html>
"""


async def run_client(args: argparse.Namespace) -> None:
    server_env = os.environ.copy()
    server_env["MCP_ALLOW_WRITE"] = "false"
    server_params = StdioServerParameters(
        command=sys.executable,
        args=[str(MCP_SERVER)],
        env=server_env,
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            if args.list_tools:
                tools = await session.list_tools()
                print(f"=== Connected to MCP Server: panos-netbox-auditor ({len(tools.tools)} tools) ===")
                for i, t in enumerate(tools.tools, 1):
                    first_line = (t.description or "").strip().splitlines()[0]
                    print(f"  {i}. {t.name:30s} — {first_line}")
                return

            if args.test_guardrail:
                print("=== Testing Read-Only MCP Governance Guardrail (Simulated Direct Write Attempt) ===")
                print("Simulated AI Request: panos_direct_modify_rule(rule_name='temp-emergency-any-any', action='delete')")
                res = await session.call_tool(
                    "panos_direct_modify_rule",
                    {
                        "rule_name": "temp-emergency-any-any",
                        "action": "delete",
                        "reason": "Simulated direct AI auto-fix bypassing NetBox approval",
                    },
                )
                data = _extract_tool_json(res)
                print(json.dumps(data, indent=2))
                if data.get("status") == "PERMISSION_DENIED":
                    print("\nGUARDRAIL VERIFIED: Read-only MCP blocked direct firewall modification!")
                return

            if args.audit:
                print("=== Step 1/3: Gathering live firewall & NetBox telemetry via Read-Only MCP Tools ===")
                rules = _extract_tool_json(await session.call_tool("panos_get_security_rules", {}))
                hits = _extract_tool_json(await session.call_tool("panos_get_rule_hit_counts", {}))
                objs = _extract_tool_json(await session.call_tool("panos_get_objects", {}))
                analysis = _extract_tool_json(await session.call_tool("panos_analyze_rulebase", {}))
                nb_intent = _extract_tool_json(await session.call_tool("netbox_get_security_intent", {}))
                cp_status = _extract_tool_json(await session.call_tool("netbox_get_configpump_status", {}))

                print(f"  [MCP] panos_get_security_rules  -> {rules.get('rule_count')} committed rules on fw-edge-01")
                print(f"  [MCP] panos_get_rule_hit_counts -> {len(hits.get('hit_counts', {}))} operational hit counters")
                print(f"  [MCP] panos_get_objects         -> {objs.get('counts')}")
                print(
                    f"  [MCP] panos_analyze_rulebase    -> "
                    f"any_any={len(analysis['any_any_exposures'])}, "
                    f"shadowed={len(analysis['shadowed_rules'])}, "
                    f"cleartext={len(analysis['insecure_cleartext_permits'])}, "
                    f"no_log={len(analysis['missing_log_at_session_end'])}, "
                    f"stale={len(analysis['zero_hit_stale_policies'])}, "
                    f"unused_addr={len(analysis['unused_addresses'])}, "
                    f"unused_svc={len(analysis['unused_services'])}, "
                    f"dup_addr={len(analysis['duplicate_addresses'])}"
                )
                print(f"  [MCP] netbox_get_security_intent -> {nb_intent.get('counts')}")
                print(
                    f"  [MCP] netbox_get_configpump     -> "
                    f"+{cp_status.get('lines_added')} / -{cp_status.get('lines_removed')} / ~{cp_status.get('lines_changed')}"
                )

                telemetry = {
                    "rules": rules,
                    "hits": hits,
                    "objects": objs,
                    "analysis": analysis,
                    "netbox_intent": nb_intent,
                    "configpump": cp_status,
                }

                print(f"\n=== Step 2/3: Sending grounded MCP telemetry to Colab GPU LLM ({LLM_MODEL}) ===")
                sys_prompt = (
                    "You are a senior Palo Alto Networks and NetBox network security auditor. "
                    "Analyze ONLY the real live MCP telemetry JSON provided. Never invent rule names, "
                    "IPs, or hit counts. Output STRICT JSON matching this schema:\n"
                    "{\n"
                    '  "executive_summary": "3-4 crisp sentences summarizing the critical exposures, shadowing, object hygiene, and exact NetBox remediation strategy.",\n'
                    '  "risk_score_before": <int 0-100>,\n'
                    '  "expected_score_after": <int 0-100>,\n'
                    '  "findings": [\n'
                    '    {"severity": "CRITICAL|HIGH|MEDIUM|LOW", "category": "...", "target": "exact rule or object name", "evidence": "concise factual evidence from MCP telemetry", "recommendation": "exact safe action via NetBox + ConfigPump"}\n'
                    "  ],\n"
                    '  "netbox_remediation_actions": [\n'
                    '    {"operation": "REMOVE_FROM_FIREWALL|KEEP_IN_NETBOX", "object_type": "security_rule|address|service", "name": "exact name", "reason": "concise reason"}\n'
                    "  ]\n"
                    "}\n"
                    "Include every single flaw present in the live analysis JSON (such as any/any exposure, shadowed allow & shadowed deny rules, "
                    "cleartext Telnet permit, missing log-at-session-end, zero-hit stale rule, unused addresses, "
                    "unused service, and duplicate IP address). "
                    "CRITICAL REMEDIATION LOGIC: Always rate any/any exposures (temp-emergency-any-any) as CRITICAL severity (category 'Any-Any Exposure') and cleartext Telnet permits as HIGH severity. "
                    "When a legitimate NetBox-managed rule (present in netbox_policy_names) is shadowed by an unauthorized rule above it, "
                    "NEVER recommend removing the legitimate shadowed rule — recommend KEEP_IN_NETBOX (it becomes active automatically once the rogue rule above is removed) "
                    "and REMOVE_FROM_FIREWALL only for the rogue rule or unused/duplicate object not in NetBox intent. "
                    "Never emit conflicting REMOVE_FROM_FIREWALL and KEEP_IN_NETBOX actions for the same rule, and deduplicate netbox_remediation_actions by target name. "
                    "If deterministic_analysis has zero findings, zero unused objects, and zero duplicate objects, "
                    "return findings: [], netbox_remediation_actions: [], and risk_score_before/expected_score_after of 95-100."
                )
                llm_context = {
                    "firewall": "fw-edge-01",
                    "rule_count": rules.get("rule_count"),
                    "rules": [
                        {
                            "pos": r["position"],
                            "name": r["name"],
                            "from": r["from"],
                            "to": r["to"],
                            "src": r["source"],
                            "dst": r["destination"],
                            "svc": r["service"],
                            "action": r["action"],
                            "log_end": r["log_end"],
                            "hits": (hits.get("hit_counts") or {}).get(r["name"], {}).get("hit_count", 0),
                        }
                        for r in (rules.get("rules") or [])
                    ],
                    "object_counts": objs.get("counts"),
                    "deterministic_analysis": analysis,
                    "netbox_intent_counts": nb_intent.get("counts"),
                    "netbox_policy_names": [p["name"] for p in (nb_intent.get("policies") or [])],
                    "configpump": {
                        "lines_added": cp_status.get("lines_added"),
                        "lines_removed": cp_status.get("lines_removed"),
                        "lines_changed": cp_status.get("lines_changed"),
                    },
                }
                user_prompt = (
                    "Audit live firewall fw-edge-01 against NetBox 4.7.7 Security intent using this live MCP telemetry:\n"
                    + json.dumps(llm_context, separators=(",", ":"))
                )

                audit, elapsed, usage = _call_llm(sys_prompt, user_prompt)
                ptok = usage.get("prompt_tokens", "?")
                ctok = usage.get("completion_tokens", "?")
                print(f"  [LLM] {LLM_MODEL} completed in {elapsed}s (prompt_tokens={ptok}, completion_tokens={ctok})")

                OUT_DIR.mkdir(parents=True, exist_ok=True)
                meta = {
                    "generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                    "model": LLM_MODEL,
                    "elapsed_s": elapsed,
                    "prompt_tokens": ptok,
                    "completion_tokens": ctok,
                    "mcp_mode": "read-only (MCP_ALLOW_WRITE=false)",
                }

                # Save structured remediation plan JSON
                plan = {
                    "meta": meta,
                    "deterministic_analysis": analysis,
                    "ai_audit": audit,
                    "approval_status": "PENDING_HUMAN_APPROVAL",
                }
                (OUT_DIR / "remediation_plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")

                # Save clean Markdown report
                md_lines = [
                    "# AI + MCP Palo Alto Firewall Audit Report — `fw-edge-01`",
                    "",
                    f"- **Model:** `{LLM_MODEL}` (`{elapsed}s`, prompt `{ptok}` / completion `{ctok}` tokens)",
                    "- **MCP Server Mode:** Read-Only (`MCP_ALLOW_WRITE=false`)",
                    f"- **Posture Score:** `{audit.get('risk_score_before')} -> {audit.get('expected_score_after')}`",
                    "",
                    "## Executive Summary",
                    audit.get("executive_summary", ""),
                    "",
                    "## Findings",
                ]
                for i, f in enumerate(audit.get("findings") or [], 1):
                    md_lines.append(
                        f"{i}. **[{f.get('severity')}] {f.get('category')}** — `{f.get('target')}`: "
                        f"{f.get('evidence')} -> *{f.get('recommendation')}*"
                    )
                md_lines.append("")
                md_lines.append("## Proposed Remediation Plan (Human Approval Required)")
                for i, a in enumerate(audit.get("netbox_remediation_actions") or [], 1):
                    md_lines.append(
                        f"{i}. `{a.get('operation')}` `{a.get('object_type')}` **`{a.get('name')}`** — {a.get('reason')}"
                    )
                (OUT_DIR / "firewall_audit_report.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

                # Save HTML visual dashboard (also copy to docs/ so http://127.0.0.1:8899/audit_report.html serves it!)
                html_doc = _render_html(audit, telemetry, meta)
                (OUT_DIR / "audit_report.html").write_text(html_doc, encoding="utf-8")
                docs_dir = LAB_DIR / "docs"
                docs_dir.mkdir(parents=True, exist_ok=True)
                (docs_dir / "audit_report.html").write_text(html_doc, encoding="utf-8")

                print("\n=== Step 3/3: AI Audit Summary (Grounded in Live MCP Data) ===")
                print(f"  Risk Score   : {audit.get('risk_score_before')} -> {audit.get('expected_score_after')}")
                print(f"  Findings     : {len(audit.get('findings') or [])}")
                for f in audit.get("findings") or []:
                    print(f"    - [{f.get('severity'):8s}] {f.get('target'):28s} | {f.get('category')}")
                print(f"  Remediation  : {len(audit.get('netbox_remediation_actions') or [])} proposed actions (PENDING_HUMAN_APPROVAL)")
                print(f"  Saved Reports: {OUT_DIR / 'firewall_audit_report.md'}, {OUT_DIR / 'remediation_plan.json'}, {OUT_DIR / 'audit_report.html'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="AI + MCP Palo Alto Firewall Auditor & Change Assistant")
    parser.add_argument("--list-tools", action="store_true", help="Discover all tools exposed by panos_netbox_mcp.py")
    parser.add_argument("--test-guardrail", action="store_true", help="Test read-only MCP write-block guardrail")
    parser.add_argument("--audit", action="store_true", help="Run full live AI + MCP firewall audit")
    args = parser.parse_args()
    if not (args.list_tools or args.test_guardrail or args.audit):
        args.audit = True
    asyncio.run(run_client(args))


if __name__ == "__main__":
    main()
