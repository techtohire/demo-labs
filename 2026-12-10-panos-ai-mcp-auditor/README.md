# AI + MCP Palo Alto Firewall Auditor & Change Assistant

A complete hands-on NetSecOps lab that wires an official **read-only Model Context Protocol (MCP) server (`MCPServer`, MCP SDK v2)** to a live **Palo Alto Networks PA-VM 11.0.2** firewall (`fw-edge-01`) and **NetBox 4.7.7** (`netbox-security` + `netbox-panorama-configpump-plugin`), runs an AI firewall audit powered by **`qwen2.5-coder:14b`** on a GPU-backed LLM endpoint, enforces a **human-in-the-loop approval gate**, visualizes exact red/green XML diffs in NetBox's Monaco editor, pushes remediation via **Panorama ConfigPump**, and proves closed attack surfaces with live 3-zone dataplane packet tests.

> **Lab-Only Safety Notice:** All targets in this repository run exclusively inside an isolated local GNS3 lab VM using synthetic RFC 5737 documentation IP addresses (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`). Never point security automation or firewall mutation tools at production or third-party networks without explicit written authorization.

## Architecture Overview

Open [`docs/architecture.html`](docs/architecture.html) in a browser (press keys `1`–`4` to highlight each stage, `0` to reset):

1. **Live Infrastructure & Source of Truth:**
   - **Palo Alto PA-VM 11.0.2 (`fw-edge-01`)** in a 3-zone GNS3 topology (`untrust`, `dmz`, `trust`), seeded with a realistic 10-rule messy brownfield baseline containing an `any/any` exposure (`temp-emergency-any-any`), shadowed allow & deny policies, cleartext Telnet permit (`legacy-allow-telnet-debug`), zero-hit stale policy (`stale-2022-migration-rule`), 2 orphan addresses, 1 duplicate IP address object, and 1 orphan service (`svc-tcp-3389-old`).
   - **NetBox 4.7.7** running `netbox-security` and `netbox-panorama-configpump-plugin`, accessed by the MCP server with a **read-only v1 API token (`write_enabled=False`)**.
2. **Read-Only MCP Server (`mcp_server/panos_netbox_mcp.py`):**
   - Built with the official Python `mcp` SDK v2 (`MCPServer` over stdio).
   - Exposes 6 read-only inspection tools (`panos_get_security_rules`, `panos_get_rule_hit_counts`, `panos_get_objects`, `panos_analyze_rulebase`, `netbox_get_security_intent`, `netbox_get_configpump_status`) plus 1 hard-blocked guardrail tool (`panos_direct_modify_rule`) enforcing `MCP_ALLOW_WRITE=false`.
3. **AI Firewall Auditor (`agent/ai_firewall_auditor.py`):**
   - Connects to `panos_netbox_mcp.py` via `mcp.client.stdio`, gathers 100% live firewall and NetBox JSON telemetry, and sends it to an OpenAI-compatible LLM endpoint (`http://127.0.0.1:11435/v1/chat/completions`, model `qwen2.5-coder:14b`).
   - Produces `out/firewall_audit_report.md`, `out/remediation_plan.json`, and an interactive HTML Audit Dashboard (`out/audit_report.html`).
4. **Human-in-the-Loop Approval & Safe Push (`scripts/apply_approved_plan.py`):**
   - Refuses to apply any changes without `--approve`.
   - With `--approve`, reconciles NetBox Security models, recompiles `ConfigContext`, and runs a ConfigPump Pull so the operator visually inspects the red/green **Monaco Side-by-Side XML Diff** in NetBox before triggering the lock-guarded **Panorama ConfigPump Push**.

## Files Included

- [`docs/architecture.html`](docs/architecture.html) — Interactive 4-stage SVG architecture & zero-trust workflow diagram
- [`mcp_server/panos_netbox_mcp.py`](mcp_server/panos_netbox_mcp.py) — Official `MCPServer` (MCP SDK v2) read-only MCP server for PAN-OS 11.0.2 + NetBox 4.7.7
- [`agent/ai_firewall_auditor.py`](agent/ai_firewall_auditor.py) — MCP stdio client + LLM firewall auditor + HTML/JSON/Markdown report generator
- [`scripts/seed_messy_brownfield.py`](scripts/seed_messy_brownfield.py) — Seeds `fw-edge-01` with the 10-rule brownfield baseline and realistic live traffic hit counts
- [`scripts/apply_approved_plan.py`](scripts/apply_approved_plan.py) — Human-in-the-loop approval gate reconciling NetBox Security intent
- [`scripts/test_dataplane_audit.py`](scripts/test_dataplane_audit.py) — Live 3-zone dataplane packet probe verifying exposure BEFORE and lockdown AFTER remediation

## Quick Start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install mcp httpx

# Export PANOS_HOSTNAME, PANOS_API_KEY, NETBOX_URL, NETBOX_API_TOKEN (read-only),
# LLM_BASE_URL (default http://127.0.0.1:11435), and LLM_MODEL (default qwen2.5-coder:14b)

python scripts/seed_messy_brownfield.py
python scripts/test_dataplane_audit.py
python agent/ai_firewall_auditor.py --list-tools
python agent/ai_firewall_auditor.py --test-guardrail
python agent/ai_firewall_auditor.py --audit
python scripts/apply_approved_plan.py
python scripts/apply_approved_plan.py --approve
```

Then review **fw-edge-01 → Panorama Config Diff** in NetBox, push via **Panorama ConfigPump**, and re-run `scripts/test_dataplane_audit.py` and `agent/ai_firewall_auditor.py --audit`.

## Upstream Links

- Model Context Protocol Python SDK: https://github.com/modelcontextprotocol/python-sdk
- NetBox: https://github.com/netbox-community/netbox
- NetBox Security Plugin: https://github.com/andy-shady-org/netbox-security
- NetBox Panorama ConfigPump Plugin: https://github.com/rautanen-io/netbox-panorama-configpump-plugin
- Ollama: https://github.com/ollama/ollama
