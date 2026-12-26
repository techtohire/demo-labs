#!/usr/bin/env bash
# 4-Layer GCP NCC, Cloud Router BGP & Cloud NAT Diagnostics Script
set -euo pipefail

PROJECT="${PROJECT:?Set PROJECT to your GCP project ID}"
REGION="${REGION:-us-central1}"
ROUTER="${ROUTER:-cr-usc1-hybrid}"
HUB="${HUB:-ncc-hub-prod-global}"
VPC="${VPC:-vpc-spoke-app}"

echo "=== [1/4] NCC Hub Route Table & Active Spokes ==="
gcloud network-connectivity hubs list-spokes "$HUB" --project="$PROJECT"
gcloud network-connectivity hubs route-tables routes list \
  --hub="$HUB" --route-table=default --project="$PROJECT"

echo "=== [2/4] Cloud Router BGP Peer Status & Learned/Advertised Routes ==="
gcloud compute routers get-status "$ROUTER" --region="$REGION" --project="$PROJECT" \
  --format="yaml(result.bgpPeerStatus,result.bestRoutesForRouter)"

echo "=== [3/4] VPC Dynamic & Peered Effective Routes ==="
gcloud compute routes list --filter="network:(${VPC})" --project="$PROJECT"

echo "=== [4/4] Cloud NAT Dynamic Port Allocation & Exhaustion Status ==="
gcloud compute routers get-nat-mapping-info "$ROUTER" --region="$REGION" --project="$PROJECT"
