#!/usr/bin/env bash
# 4-Layer ZTNA & Cilium eBPF mTLS Microsegmentation Verification Playbook
set -euo pipefail

NAMESPACE="${NAMESPACE:-payments}"
CILIUM_POD="${CILIUM_POD:-$(kubectl -n kube-system get pod -l k8s-app=cilium -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || echo cilium-agent-0)}"

echo "=== Layer 1: Cilium eBPF Datapath & Identity Map Verification ==="
kubectl -n kube-system exec "${CILIUM_POD}" -- cilium-dbg status --brief
kubectl -n kube-system exec "${CILIUM_POD}" -- cilium-dbg identity list | grep -E "payments|checkout-api|ledger-api" || true
kubectl -n kube-system exec "${CILIUM_POD}" -- cilium-dbg bpf policy get --all | head -n 40

echo "=== Layer 2: SPIFFE X.509 SVID & mTLS Handshake Inspection ==="
openssl s_client -connect ledger.payments.svc.cluster.local:8443 \
  -cert /run/spire/certs/svid.pem \
  -key /run/spire/certs/svid_key.pem \
  -CAfile /run/spire/certs/bundle.pem \
  -tls1_3 -servername ledger.payments.svc.cluster.local </dev/null 2>/dev/null \
  | openssl x509 -noout -subject -dates -ext subjectAltName || true

echo "=== Layer 3: Hubble Real-Time L3/L4/L7 Verdict & Drop Telemetry ==="
hubble observe --namespace "${NAMESPACE}" --verdict DROPPED --last 25
hubble observe --namespace "${NAMESPACE}" --protocol http --last 25

echo "=== Layer 4: Envoy RBAC & TLS Counters ==="
curl -s http://127.0.0.1:9901/stats | grep -E "rbac\.(allowed|denied)|ssl\.handshake|ssl\.fail_verify" || true
