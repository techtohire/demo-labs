#!/usr/bin/env bash
# 4-Layer AWS Cloud WAN Core Network & Service Insertion Diagnostics Playbook
set -euo pipefail

CORE_ID="${CORE_ID:-core-network-0123456789abcdef0}"
GLOBAL_ID="${GLOBAL_ID:-global-network-0123456789abcdef0}"
EDGE_REGION="${EDGE_REGION:-us-east-1}"

echo "=== Layer 1: Verify Live Core Network Policy Version & Pending Change Set ==="
aws networkmanager get-core-network-policy \
  --core-network-id "${CORE_ID}" \
  --alias LIVE \
  --query 'CoreNetworkPolicy.{Version:PolicyVersionId,Alias:Alias,Errors:PolicyErrors}'

echo "=== Layer 2: Audit VPC & NFG Attachments (Check PENDING_ATTACHMENT_ACCEPTANCE) ==="
aws networkmanager list-attachments \
  --core-network-id "${CORE_ID}" \
  --query 'Attachments[*].{Id:AttachmentId,Type:AttachmentType,Seg:SegmentName,Edge:EdgeLocation,State:State}' \
  --output table

echo "=== Layer 3: Inspect Compiled Segment Route Table in ${EDGE_REGION} ==="
aws networkmanager get-network-routes \
  --global-network-id "${GLOBAL_ID}" \
  --route-table-identifier "CoreNetworkSegmentEdge={CoreNetworkId=${CORE_ID},SegmentName=prod,EdgeLocation=${EDGE_REGION}}" \
  --query 'NetworkRoutes[*].{Prefix:DestinationCidrBlock,State:State,Type:Type,NextHop:Destinations[0].CoreNetworkAttachmentId}' \
  --output table

echo "=== Layer 4: Verify Inspection VPC Appliance-Mode & AWS Network Firewall Drops ==="
echo "Check VPC attachment options -> ApplianceModeSupport = enable (prevents cross-AZ asymmetry!)"
aws networkmanager get-vpc-attachment --attachment-id "${INSPECTION_ATT_ID:-attachment-example}" \
  --query 'VpcAttachment.Options' || true
