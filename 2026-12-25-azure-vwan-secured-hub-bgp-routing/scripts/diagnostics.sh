#!/usr/bin/env bash
# 4-Layer Azure Virtual WAN Secured Hub Diagnostics Script
# Usage: SUB_ID="<sub-id>" RG_VWAN="rg-prod-vwan-eastus" RG_SPOKE="rg-prod-spokes" ./diagnostics.sh
set -euo pipefail

SUB_ID="${SUB_ID:?Set SUB_ID to your Azure subscription ID}"
RG_VWAN="${RG_VWAN:-rg-prod-vwan-eastus}"
RG_SPOKE="${RG_SPOKE:-rg-prod-vwan-eastus}"
VHUB_NAME="${VHUB_NAME:-vhub-eastus-sec}"
NIC_NAME="${NIC_NAME:-nic-app-vm01}"
ER_CIRCUIT="${ER_CIRCUIT:-er-eastus-primary}"

echo "=== [1/4] Spoke NIC Effective Routes (Data Plane FIB) ==="
az network nic show-effective-route-table \
  --subscription "$SUB_ID" \
  --resource-group "$RG_SPOKE" \
  --name "$NIC_NAME" \
  --output table

echo "=== [2/4] Secured Virtual Hub defaultRouteTable Effective Routes ==="
az network vhub get-effective-routes \
  --subscription "$SUB_ID" \
  --resource-group "$RG_VWAN" \
  --name "$VHUB_NAME" \
  --resource-type RouteTable \
  --resource-id "/subscriptions/${SUB_ID}/resourceGroups/${RG_VWAN}/providers/Microsoft.Network/virtualHubs/${VHUB_NAME}/hubRouteTables/defaultRouteTable" \
  --output table

echo "=== [3/4] ExpressRoute Primary & Secondary BGP Route Tables ==="
for path in primary secondary; do
  echo "--- Path: ${path} ---"
  az network express-route list-route-tables \
    --subscription "$SUB_ID" \
    --resource-group "$RG_VWAN" \
    --name "$ER_CIRCUIT" \
    --path "$path" \
    --peering-name AzurePrivatePeering \
    --output table || true
done

echo "=== [4/4] Sample KQL Query for Log Analytics (Azure Firewall Structured Logs) ==="
cat <<'KQL'
AZFWNetworkRule
| where TimeGenerated > ago(30m)
| where SourceIp == "10.10.1.10" and DestinationPort == 5432
| project TimeGenerated, Action, SourceIp, DestinationIp, DestinationPort, RuleCollection, Rule
| order by TimeGenerated desc
KQL
