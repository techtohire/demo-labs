#!/usr/bin/env bash
# 4-Layer AWS Direct Connect SiteLink Verification & BGP Triage Playbook
set -euo pipefail

echo "=== AWS Direct Connect SiteLink 4-Layer CLI Diagnostics ==="
cat <<'EOF'
# Layer 1: Verify SiteLink Status on Every Private & Transit VIF
aws directconnect describe-virtual-interfaces \
  --query 'virtualInterfaces[*].{ID:virtualInterfaceId,Name:virtualInterfaceName,State:virtualInterfaceState,SiteLink:siteLinkEnabled,ASN:asn,MTU:mtu}' \
  --output table

# Layer 2: Verify Both VIFs Attach to the SAME Direct Connect Gateway (DXGW)
aws directconnect describe-direct-connect-gateway-attachments \
  --direct-connect-gateway-id <DXGW-ID> \
  --query 'directConnectGatewayAttachments[*].{VIF:virtualInterfaceId,Region:virtualInterfaceRegion,State:attachmentState}' \
  --output table

# Layer 3: Check Customer Edge BGP Session, Received Remote Prefixes & AS-PATH
vtysh -c 'show bgp ipv4 unicast summary' \
      -c 'show bgp ipv4 unicast 10.20.0.0/16' \
      -c 'show bfd peers brief'

# Layer 4: Confirm Shortest-Path PoP-to-PoP Latency & 9001-Byte Private VIF Jumbo Path MTU
# (8973 payload + 20 IP + 8 ICMP = 9001 bytes; use -s 8472 for 8500-byte Transit VIFs)
ping -M do -s 8973 -c 5 10.20.1.10
traceroute -n -I 10.20.1.10
EOF
