#!/usr/bin/env bash
# 4-Layer Cilium Tetragon Runtime Security CLI Triage Playbook
set -euo pipefail

echo "=== Running Offline Tetragon TracingPolicy Safety Audit & Kernel Simulator ==="
python3 "$(dirname "$0")/tetragon_policy_auditor.py" --self-test

cat <<'EOF'

=== Live Cluster 4-Layer Tetragon Triage Commands ===
# Layer 1: Verify Tetragon DaemonSet, Kernel BTF Support & Loaded eBPF Sensors
kubectl -n kube-system get pods -l app.kubernetes.io/name=tetragon
kubectl -n kube-system exec ds/tetragon -c tetragon -- tetra status

# Layer 2: List Active TracingPolicies & Inspect Per-Policy Hit Counters
kubectl get tracingpolicies.cilium.io
kubectl -n kube-system exec ds/tetragon -c tetragon -- tetra tracingpolicy list

# Layer 3: Stream Real-Time Process, File & Socket Events With Pod + Parent Lineage
kubectl -n kube-system exec ds/tetragon -c tetragon -- \
  tetra getevents -o compact --namespace prod --process-pod payments-api

# Layer 4: Export Structured JSON Events & Audit In-Kernel SIGKILL Enforcements
kubectl -n kube-system exec ds/tetragon -c tetragon -- \
  tetra getevents -o json | jq 'select(.process_kprobe.action == "KPROBE_ACTION_SIGKILL")'
EOF
