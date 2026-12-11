# kubelint-mcp Hands-On Lab (Offline AI Security Audits for Kubernetes YAML)

Video: https://youtu.be/BWRTKRwSRYA

## Upstream Repository
- **Repo:** https://github.com/0xmortuex/kubelint-mcp
- **Pinned Commit Tested:** `e455ad73d28247d0e3223fe60b43cc835519b42b`
- *(Upstream source is linked only, not vendored in this folder.)*

## What This Lab Proves
- Runs pure-Python `0xmortuex/kubelint-mcp` over `stdio` MCP sandboxed with `--dir ./lab/manifests` exposing all **8 tools** (`k8s_overview`, `lint_manifests`, `check_references`, `rbac_review`, `explain_resource`, `suggest_fixes`, `values_review`, `render_helm`) with zero Kubernetes cluster and zero `kubectl`.
- **Scenario 1:** Catches **18 posture findings** (4 error, 9 warning, 5 info — `K8S1012` hostNetwork, `K8S1005` privileged, `K8S1006` allowPrivilegeEscalation, `K8S1007` root, `K8S1003` `:latest`, `K8S1026` seccomp, `K8S1030` NetworkPolicy) and proves **zero Secret value leakage** (`secret_value_leaked: false`).
- **Scenario 2:** Catches **2 cross-resource bugs** (`K8S2009` missing ConfigMap key, `K8S2002` Service selector typo), **4 RBAC risks** (`K8S3001`, `K8S3005`, `K8S3010`, `K8S3007` on `default` ServiceAccount), **5 Helm values findings** (`K8S4003` redacted password), and generates a **re-linted unified diff** via `suggest_fixes` without modifying disk.
- **Scenario 3:** Local Ollama `qwen3:8b` produces a 2,126-character Kubernetes security review on localhost.
- **Edge Cases:** Path traversal `../../../../Windows/win.ini` blocked by `--dir` sandbox; `render_helm` refused unless `allow_exec=true`.

## Installation & Quick Start (100% Offline, Zero Cluster)
```bash
python -m venv .venv
.venv/Scripts/pip install kubelint-mcp httpx
.venv/Scripts/python -u lab/run_scenarios.py
```

## Contents
- `lab/manifests/` — Synthetic insecure K8s Deployment/Service/Secret, overbroad RBAC, and Helm `values.yaml`.
- `lab/run_scenarios.py` — End-to-end stdio MCP runner + Ollama review + guardrail tests.
- `evidence/01-kubelint-mcp-scenarios.json` — Raw captured MCP tool outputs and guardrail proofs.
