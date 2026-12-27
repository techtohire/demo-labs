# AWS Direct Connect SiteLink Global Private WAN & BGP Lab

Validated Terraform (`hashicorp/aws ~> 5.100.0`) and Customer Edge BGP configuration accompanying the Network Technician **AWS Direct Connect SiteLink Deep Dive** lesson.

## Included Files
- `terraform/main.tf` — Provisions a global `aws_dx_gateway` plus SiteLink-enabled NYC (`AS 65101`) and Frankfurt (`AS 65202`) `aws_dx_private_virtual_interface` resources (`sitelink_enabled = true`, `mtu = 9001`) and an optional `aws_dx_transit_virtual_interface` (`mtu = 8500`).
- `bgp/nyc-ce-sitelink-bgp.conf` — Production FRRouting / IOS-XE BGP policy with BFD failover, primary/backup AS-PATH prepending + MED, distinct site ASNs (preventing BGP AS-PATH loop drops), and `maximum-prefix 95` safety guard (staying under the 100-prefix Private VIF limit).
- `triage-sitelink.sh` — 4-layer AWS CLI + `vtysh` + MTU/latency troubleshooting reference.

## Offline Validation
```bash
cd scripts/terraform
terraform init -backend=false
terraform validate
bash ../triage-sitelink.sh
```
