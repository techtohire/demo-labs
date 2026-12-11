# k8sgpt v0.4.19 Local Kubernetes Diagnostics Lab

Video: https://youtu.be/om9kJN2H7w0

**Upstream Project:** [k8sgpt-ai/k8sgpt](https://github.com/k8sgpt-ai/k8sgpt) (tested with official `ghcr.io/k8sgpt-ai/k8sgpt:latest` v0.4.19, upstream commit `4678f1f`)

This lab reproduces three real Kubernetes failures on an isolated single-node loopback `rancher/k3s:v1.31.4-k3s1` cluster (`127.0.0.1:16443`), diagnoses them deterministically with `k8sgpt analyze`, generates local AI explanations using Ollama (`llama3.1:8b`) via k8sgpt's `localai` backend, verifies `--anonymize` base64 masking, applies declarative fixes, and confirms a clean zero-problem rescan.

> **Upstream Repo Note:** Per repository policy, this folder contains only our own lab manifests, harness, evidence, and documentation — no copy of the upstream repository is included. Install or pull `k8sgpt` directly from [https://github.com/k8sgpt-ai/k8sgpt](https://github.com/k8sgpt-ai/k8sgpt) or `ghcr.io/k8sgpt-ai/k8sgpt:latest`.

## Architecture

- **Cluster:** Single-node `rancher/k3s:v1.31.4-k3s1` bound strictly to `127.0.0.1:16443` (`--node-name=k3s-lab-node`, Traefik/ServiceLB/metrics-server disabled).
- **Diagnostics Engine:** Official `ghcr.io/k8sgpt-ai/k8sgpt:latest` (`v0.4.19`), invoked with `XDG_CONFIG_HOME=/k8sgpt-cfg` and `XDG_CACHE_HOME=/k8sgpt-cfg/cache` (required because the official image runs as a non-root distroless user).
- **Local LLM Backend:** Ollama on `http://127.0.0.1:11434/v1` serving `llama3.1:8b` via `k8sgpt auth add --backend localai`.

## Files

- [`lab/broken.yaml`](lab/broken.yaml) — Deploys namespace `lab-broken` with three failures: `netops-api` (`CrashLoopBackOff`), `bad-image-app` (`ErrImagePull`), and `netops-api-svc` (selector typo `app=netops-api-typo` causing zero endpoints).
- [`lab/fixed.yaml`](lab/fixed.yaml) — Declarative fix restoring both Deployments to `1/1 Running` and fixing `netops-api-svc` selector to `app=netops-api`.
- [`lab/run_scenarios.py`](lab/run_scenarios.py) — Automated scenario runner that boots k3s, applies `broken.yaml`, runs deterministic `k8sgpt analyze`, runs `--explain --backend localai`, tests `--anonymize`, applies `fixed.yaml`, and verifies `problems: 0` (`status: OK`).
- [`evidence/01-k8sgpt-scenarios.json`](evidence/01-k8sgpt-scenarios.json) — Raw captured JSON and `kubectl` outputs from the live lab run.

## Observed Live Results

| Scenario | Command | Observed Result |
| :--- | :--- | :--- |
| **Scenario 1 (Deterministic Scan)** | `k8sgpt analyze --namespace lab-broken --filter Pod,Deployment,Service --output json` | `status: "ProblemDetected"`, `problems: 5` (2 Deployments, 1 Service with zero endpoints, 1 `ErrImagePull` Pod, 1 `CrashLoopBackOff` Pod) |
| **Scenario 2 (Local AI Explain)** | `k8sgpt analyze --namespace lab-broken --filter Pod,Deployment,Service --explain --backend localai --output json` | Real `Error:` + numbered `Solution:` remediation blocks from local Ollama `llama3.1:8b` for all 5 problems |
| **Edge Case (`--anonymize`)** | `k8sgpt analyze --namespace lab-broken --filter Pod,Deployment,Service --anonymize --output json` | Base64 masks generated in `Sensitive` array for namespace/resource/selector names (`lab-broken`, `bad-image-app`, `netops-api`, `netops-api-typo`); raw Pod image URL strings reported `Sensitive: []` |
| **Scenario 3 (Post-Fix Rescan)** | `kubectl apply -f lab/fixed.yaml` then `k8sgpt analyze ...` | Both pods `1/1 Running`, `endpoints/netops-api-svc 10.42.0.6:8080`, `k8sgpt` returns `status: "OK"`, `problems: 0`, `results: null` |

## Quickstart (WSL / Linux with Docker + Ollama)

```bash
# 1. Ensure Ollama is running locally with llama3.1:8b
ollama pull llama3.1:8b

# 2. Run the full isolated k3s + k8sgpt scenario harness
python3 lab/run_scenarios.py
```

When finished, stop and remove the temporary `remake-k3s-k8sgpt` container (`docker rm -f remake-k3s-k8sgpt`).
