# OpenCode Autonomous DevOps & NetOps Coding Agent Lab (Colab GPU Ollama)

Hands-on lab files demonstrating **OpenCode 1.19** (MIT open-source terminal coding agent) wired to a free Google Colab Tesla T4 GPU Ollama backend (`http://127.0.0.1:11435/v1`, `qwen3:14b`) autonomously diagnosing and patching 4 planted bugs in a Git-managed Ansible + Jinja2 + Terraform Palo Alto PAN-OS repository verified by `pytest`.

## Upstream Project
- OpenCode: https://github.com/anomalyco/opencode

## Included Files (Lab-Only, No Upstream Clones)
- `docs/architecture.html` — Interactive 4-stage SVG architecture flowchart (keys `1`–`4` focus stages, `0` reset)
- `opencode.json` — OpenCode custom provider config pointing strictly to local loopback proxy `http://127.0.0.1:11435/v1` (zero paid API keys)
- `scripts/setup_broken_repo.sh` — Seeds a fresh Git repository containing 4 realistic NetOps/SecOps IaC bugs plus a 4-test `pytest` CI verification suite

## Safety & Lab Scope
All files, tests, and RFC 5737 subnets (`192.0.2.0/25`, `198.51.100.0/24`) run strictly inside an isolated local lab VM with zero direct production router/firewall changes.
