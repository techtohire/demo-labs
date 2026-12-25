# Practice Scripts — Azure Virtual WAN Secured Hub & BGP Routing Intent

This folder contains runnable, validated Infrastructure-as-Code and CLI diagnostic scripts matching the **Network Technician** deep-dive video.

## Contents
- `terraform/versions.tf`, `terraform/variables.tf`, `terraform/main.tf`:
  Deploys an Azure Virtual WAN (`Standard`), Secured Virtual Hub (`10.100.0.0/23`, `hub_routing_preference = "ExpressRoute"`), Azure Firewall Premium (`AZFW_Hub`) with `IANAPrivateRanges` + `100.64.0.0/10` No-SNAT protection, `azurerm_virtual_hub_routing_intent` (`PrivateTrafficPolicy` + `InternetTrafficPolicy`), and two spoke VNets (`10.10.0.0/16` and `10.20.0.0/16`).
- `diagnostics.sh`:
  Four-layer Azure CLI verification workflow covering spoke NIC effective routes, Virtual Hub `defaultRouteTable` effective routes, ExpressRoute BGP tables, and structured Azure Firewall KQL queries.

## Quick Validation
```bash
cd terraform
terraform init -backend=false
terraform validate
```

## Learn More
- Udemy Classes: https://www.udemy.com/user/ccai/
- Hands-On Architecture Help: https://www.techtohire.com/about
