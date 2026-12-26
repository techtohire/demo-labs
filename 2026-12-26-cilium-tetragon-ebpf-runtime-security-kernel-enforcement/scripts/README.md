# Cilium Tetragon eBPF Runtime Security & Kernel Enforcement Lab

Practice manifests and offline safety auditor accompanying the Network Technician **Cilium Tetragon Deep Dive** lesson.

## Included Files
- `policies/block-container-escape-sigkill.yaml` — `TracingPolicy` (`cilium.io/v1alpha1`) hooking `security_file_open` (blocking container reads of `/etc/shadow` and Kubernetes service account tokens with synchronous `Sigkill`, while explicitly excluding `host_ns` and trusted system binaries) plus `sys_execve` alerting for privileged containers invoking network utilities.
- `policies/monitor-network-connect-egress.yaml` — `TracingPolicy` hooking `tcp_connect` for non-RFC1918 egress telemetry (`Post`) and `security_socket_connect` blocking reverse shells spawned by `/bin/sh`, `/bin/bash`, or `/usr/bin/python3` inside containers (`Sigkill`).
- `tetragon_policy_auditor.py` — Offline YAML policy auditor + synchronous eBPF verdict simulator enforcing `host_ns` safety guardrails.
- `triage-tetragon.sh` — 4-layer `tetra` CLI troubleshooting reference + automated self-test runner.

## Quick Verification (Runs Offline)
```bash
bash scripts/triage-tetragon.sh
```
