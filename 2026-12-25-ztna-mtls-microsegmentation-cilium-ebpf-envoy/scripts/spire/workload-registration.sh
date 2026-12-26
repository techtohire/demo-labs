#!/usr/bin/env bash
# Register SPIFFE Workload Identities in SPIRE Server (short-lived 1-hour X.509 SVIDs)
set -euo pipefail

TRUST_DOMAIN="${TRUST_DOMAIN:-prod.internal}"
SPIRE_SERVER_POD="${SPIRE_SERVER_POD:-spire-server-0}"
SPIRE_NS="${SPIRE_NS:-spire}"
PARENT_ID="spiffe://${TRUST_DOMAIN}/spire/agent/k8s_psat/prod-cluster"

echo "=== Registering checkout-api SPIFFE Identity (TTL 3600s) ==="
kubectl -n "${SPIRE_NS}" exec "${SPIRE_SERVER_POD}" -- \
  /opt/spire/bin/spire-server entry create \
    -spiffeID "spiffe://${TRUST_DOMAIN}/ns/payments/sa/checkout-api" \
    -parentID "${PARENT_ID}" \
    -selector "k8s:ns:payments" \
    -selector "k8s:sa:checkout-api" \
    -x509SVIDTTL 3600

echo "=== Registering ledger-api SPIFFE Identity (TTL 3600s) ==="
kubectl -n "${SPIRE_NS}" exec "${SPIRE_SERVER_POD}" -- \
  /opt/spire/bin/spire-server entry create \
    -spiffeID "spiffe://${TRUST_DOMAIN}/ns/payments/sa/ledger-api" \
    -parentID "${PARENT_ID}" \
    -selector "k8s:ns:payments" \
    -selector "k8s:sa:ledger-api" \
    -x509SVIDTTL 3600

echo "=== Verifying Registered SPIRE Entries ==="
kubectl -n "${SPIRE_NS}" exec "${SPIRE_SERVER_POD}" -- \
  /opt/spire/bin/spire-server entry show
