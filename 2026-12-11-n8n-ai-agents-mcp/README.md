# n8n AI Agents + Read-Only MCP Visual Network Triage Canvas (Colab GPU Ollama)

Hands-on lab files for running self-hosted **n8n** visually in Docker (`http://127.0.0.1:5678`) wired to our read-only multi-vendor NetOps MCP/HTTP tool server (`http://127.0.0.1:8765`) and a free Google Colab Tesla T4 GPU Ollama backend (`http://127.0.0.1:11435`, `qwen3:14b`).

## Upstream Project
- n8n: https://github.com/n8n-io/n8n

## Included Files (Lab-Only, No Upstream Clones)
- `docs/architecture.html` — Interactive 4-stage SVG architecture flowchart (keys `1`–`4` focus stages, `0` reset)
- `docker-compose.yml` — Loopback-bound self-hosted `n8nio/n8n:latest` container
- `scripts/netops_mcp_server.py` — Read-only multi-vendor telemetry & audit server with hard-blocked `POST /mutate` -> `HTTP 403 PERMISSION_DENIED`
- `workflows/netops_ai_triage_workflow.json` — Exportable 8-node visual n8n workflow (Webhook -> Read-Only MCP Telemetry -> Colab GPU AI Agent -> Parse Verdict -> Human Approval Risk Gate -> Audit Log -> Webhook Response)

## Safety & Lab Scope
All devices and RFC 5737 subnets (`192.0.2.0/25`, `198.51.100.0/24`, `203.0.113.0/24`) exist strictly inside an isolated local GNS3 lab VM.
