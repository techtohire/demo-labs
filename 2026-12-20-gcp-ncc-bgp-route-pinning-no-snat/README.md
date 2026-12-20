# GCP NCC Cross-Region BGP Route Pinning (No SNAT) - Multi-Project Inspection (Terraform Lab)

**Video:** [GCP NCC Cross-Region BGP Route Pinning (No SNAT) - Multi-Project Inspection](https://youtu.be/xEa3O7F27jI)

**Website:** [https://www.techtohire.com](https://www.techtohire.com) | **Quizzes:** [https://quiz.techtohire.com](https://quiz.techtohire.com) | **Learn:** [https://learn.techtohire.com](https://learn.techtohire.com)

This lab rebuilds, with Terraform, the exact architecture taught in the video: a multi-project **Network Connectivity Center (NCC) Star hub** where traffic between two edge VPC spokes in different regions is inspected by third-party **Router Appliance NVAs** (Linux + FRRouting) **without Source NAT**. Deterministic **BGP route pinning** makes both the forward and the return path use the same regional NVA, so a stateful firewall sees both directions of every flow and the original client source IP is preserved end to end. If the primary NVA fails, BGP withdrawal automatically moves both directions to the backup NVA.

> Note: this is the architecture from the video, which uses one NVA in **us-central1** (primary) and one NVA in **us-east1** (backup).

## Architecture

~~~text
 REGION A: us-central1                                         REGION B: us-east1
+--------------------------------------+                 +--------------------------------------+
| Project A - Spoke VPC A (EDGE)       |                 | Project C - Spoke VPC C (EDGE)       |
| 10.10.0.0/16                         |                 | 10.30.0.0/16                         |
|  subnet 10.10.1.0/24                 |                 |  subnet 10.30.1.0/24                 |
|  Workload VM A  10.10.1.10 (client)  |                 |  Workload VM C  10.30.1.20 (server)  |
+------------------+-------------------+                 +-------------------+------------------+
                   | NCC VPC spoke (edge)                                    | NCC VPC spoke (edge)
                   v                                                         v
+-----------------------------------------------------------------------------------------------+
|                     NCC STAR HUB (hub project)  -  edge group cannot talk edge-to-edge          |
+-----------------------------------------------------------------------------------------------+
                   ^                                                         ^
                   | Router Appliance spoke (center)                         | Router Appliance spoke (center)
+------------------+-------------------+                 +-------------------+------------------+
| Routing VPC (CENTER) - us-central1   |  Google backbone | Routing VPC (CENTER) - us-east1      |
| Dynamic routing: GLOBAL              |<--------------->| inter-region cost +233               |
| Best path mode: LEGACY / STANDARD    |                 |                                       |
| Cloud Router A  ASN 64512            |                 | Cloud Router B  ASN 64512             |
|   2 redundant BGP interfaces         |                 |   2 redundant BGP interfaces          |
| NVA-Central  192.168.10.2  ASN 65001 |                 | NVA-East  192.168.20.2  ASN 65002     |
|   PRIMARY inspector, FRR, NO SNAT    |                 |   BACKUP inspector, FRR, NO SNAT      |
+--------------------------------------+                 +--------------------------------------+

Forward : VM A (10.10.1.10) -> NVA-Central -> VM C (10.30.1.20)            source IP stays 10.10.1.10
Return  : VM C (10.30.1.20) -> NVA-Central (trombone via backbone) -> VM A source IP stays 10.30.1.20
Failover: NVA-Central down -> its routes withdrawn -> both directions use NVA-East
~~~

~~~mermaid
flowchart LR
  subgraph PA["Project A - Spoke VPC A (edge) - us-central1"]
    VMA["Workload VM A<br/>10.10.1.10"]
  end
  subgraph PC["Project C - Spoke VPC C (edge) - us-east1"]
    VMC["Workload VM C<br/>10.30.1.20"]
  end
  subgraph HUB["Hub project - NCC Star hub - Routing VPC (center, GLOBAL)"]
    NC["NVA-Central<br/>us-central1 - ASN 65001<br/>PRIMARY - no SNAT"]
    NE["NVA-East<br/>us-east1 - ASN 65002<br/>BACKUP - no SNAT"]
  end
  VMA -- "NCC edge spoke" --> NC
  VMC -- "NCC edge spoke" --> NC
  NC -. "backup path" .- NE
  NE -. "failover" .- VMA
  NE -. "failover" .- VMC
~~~

### Components created by Terraform

| Component | Project | Region | Details |
|---|---|---|---|
| NCC Star hub (+ center / edge groups) | Hub | global | Edge spokes A and C cannot exchange routes directly; they reach each other only through the center group NVAs |
| Routing VPC (center VPC spoke) | Hub | us-central1 + us-east1 | GLOBAL dynamic routing, LEGACY or STANDARD best path selection, subnets 192.168.10.0/24 and 192.168.20.0/24 |
| Cloud Router A / B | Hub | us-central1 / us-east1 | ASN 64512, two redundant Router Appliance interfaces and BGP peers each, BFD enabled |
| NVA-Central (primary) | Hub | us-central1 | Debian + FRR, ASN 65001, can_ip_forward, SNAT off |
| NVA-East (backup) | Hub | us-east1 | Debian + FRR, ASN 65002, can_ip_forward, SNAT off |
| Spoke VPC A + Workload VM A | Project A | us-central1 | 10.10.0.0/16, VM 10.10.1.10 |
| Spoke VPC C + Workload VM C | Project C | us-east1 | 10.30.0.0/16, VM 10.30.1.20 (HTTP test server on port 443) |

The routing VPC is attached to the hub as a **center VPC spoke**. This lets it import the NCC subnet routes of spokes A and C. Subnet routes are preferred over dynamic routes, so when an NVA forwards a packet back into the routing VPC, the packet continues to the destination spoke instead of looping back to the NVA.

## Why pinning is needed (the problem state)

If both NVAs advertise 10.10.0.0/16 and 10.30.0.0/16 with the same MED (100):

| Where | Lookup | Candidate | Adjusted priority | Result |
|---|---|---|---|---|
| Spoke A (us-central1) | 10.30.1.20 | NVA-Central (local) | 100 | Forward SYN goes to NVA-Central |
| Spoke A (us-central1) | 10.30.1.20 | NVA-East (remote) | 100 + 233 = 333 | standby |
| Spoke C (us-east1) | 10.10.1.10 | NVA-East (local) | 100 | Return SYN-ACK goes to NVA-East |
| Spoke C (us-east1) | 10.10.1.10 | NVA-Central (remote) | 333 | standby |

The return traffic reaches NVA-East, which never saw the SYN, so the stateful firewall drops it. SNAT would hide the problem by rewriting the source, but it also hides the real client IP. Route pinning fixes symmetry while keeping the original source IPs.

Cloud Router best path order:

1. **Longest-prefix match** always wins first, before any BGP attribute.
2. **LEGACY mode (default):** AS-PATH is ignored across regions; the lowest MED plus inter-region cost wins.
3. **STANDARD mode (RFC 4271):** on a single routing VPC, the shortest AS-PATH is compared across all Cloud Routers and regions before MED, so AS-PATH prepending works.

## Route pinning knobs (variable pinning_strategy)

| pinning_strategy | NVA-Central (primary) | NVA-East (backup) | Works in |
|---|---|---|---|
| more_specific (default, Technique 1) | 10.10.0.0/16 and 10.30.0.0/16, MED 100 | 10.0.0.0/12 summary, MED 100 | LEGACY and STANDARD |
| med (Technique 2A) | 10.10.0.0/16 and 10.30.0.0/16, MED 100 | same /16s, MED 1000 | LEGACY and STANDARD |
| as_path (Technique 2B) | /16s, MED 100, AS-PATH 65001 | /16s, MED 100, AS-PATH 65002 65002 65002 | STANDARD only (Terraform refuses it with LEGACY) |
| none (problem state) | /16s, MED 100 | /16s, MED 100 | asymmetric on purpose |

* **Technique 1 - longest-prefix pinning:** spoke C in us-east1 sees 10.10.0.0/16 via NVA-Central (333) and 10.0.0.0/12 via NVA-East (100). The /16 wins even though it is remote. This is immune to inter-region cost changes.
* **Technique 2A - MED tuning:** the backup MED must be greater than primary MED + inter-region cost (100 + 233 = 333). MED 200 would lose in us-east1 (video knowledge check: backup MED 250 also loses). Use 1000 or more.
* **Technique 2B - AS-PATH prepending:** only when the single routing VPC uses STANDARD best path selection. In LEGACY mode the prepend is ignored across regions.
* **Why SNAT stays off:** the NVAs never rewrite the source address, so servers, firewall logs and audit trails see the real client IP. The startup script flushes the NAT table and never adds MASQUERADE. (Cloud NAT is created only so VMs without external IPs can install packages; it is not on the inspection path.)

## Prerequisites

* Three Google Cloud projects (hub, Project A, Project C) with billing enabled. One project also works: set all three IDs to the same project.
* Terraform 1.6 or newer and credentials with rights to create networks, NCC hubs/spokes and VMs in all three projects (for example `gcloud auth application-default login`).
* APIs (enabled automatically by Terraform): Compute Engine, Network Connectivity, IAP.

## Deploy

~~~bash
cp terraform.tfvars.example terraform.tfvars
# edit terraform.tfvars: hub_project_id, project_a_id, project_c_id

terraform init
terraform plan
terraform apply
~~~

Wait 2-3 minutes after apply for the startup scripts to install FRR and bring up BGP.

Try the other techniques:

~~~bash
terraform apply -var pinning_strategy=med
terraform apply -var pinning_strategy=as_path -var bgp_best_path_selection_mode=STANDARD
terraform apply -var pinning_strategy=none      # reproduce the asymmetric problem state
~~~

## Verify

~~~bash
# BGP sessions on both Cloud Routers (look for Established)
gcloud compute routers get-status ncc-pin-cr-us-central1 --region us-central1 --project HUB_PROJECT
gcloud compute routers get-status ncc-pin-cr-us-east1    --region us-east1    --project HUB_PROJECT

# Routes programmed in the edge spokes: with more_specific, both spokes must
# point 10.10.0.0/16 and 10.30.0.0/16 to NVA-Central, and keep the 10.0.0.0/12
# via NVA-East as backup.
gcloud compute routes list --project PROJECT_A --filter="network:ncc-pin-spoke-vpc-a"
gcloud compute routes list --project PROJECT_C --filter="network:ncc-pin-spoke-vpc-c"

# Hub route table
gcloud network-connectivity hubs route-tables routes list --hub ncc-pin-star-hub --route_table edge

# What each NVA advertises
gcloud compute ssh nva-central --zone us-central1-a --project HUB_PROJECT --tunnel-through-iap   -- sudo vtysh -c "show ip bgp" -c "show ip bgp neighbors advertised-routes"
gcloud compute ssh nva-east --zone us-east1-b --project HUB_PROJECT --tunnel-through-iap   -- sudo vtysh -c "show ip bgp" -c "show ip bgp neighbors advertised-routes"
~~~

### Symmetric traffic with original source IPs (no SNAT)

~~~bash
# On NVA-Central, watch forwarded packets
gcloud compute ssh nva-central --zone us-central1-a --project HUB_PROJECT --tunnel-through-iap   -- sudo tcpdump -ni any -l "tcp port 443 or icmp"

# On NVA-East, the same capture should show NO transit traffic while NVA-Central is healthy
gcloud compute ssh nva-east --zone us-east1-b --project HUB_PROJECT --tunnel-through-iap   -- sudo tcpdump -ni any -l "tcp port 443 or icmp"

# From Workload VM A: ping and HTTP to VM C
gcloud compute ssh workload-vm-a --zone us-central1-a --project PROJECT_A --tunnel-through-iap   -- curl -m 5 http://10.30.1.20:443/
~~~

Expected on NVA-Central: the SYN arrives with source 10.10.1.10 and the SYN-ACK returns with source 10.30.1.20. Neither address is rewritten. Confirm there are no NAT rules:

~~~bash
sudo iptables -t nat -S          # no MASQUERADE / SNAT lines
sudo conntrack -L                # session 10.10.1.10 <-> 10.30.1.20
sudo journalctl -k | grep FWD    # logged forwarded packets with original IPs
~~~

With `pinning_strategy=none`, the return packets show up on NVA-East and are dropped as INVALID, so the curl from VM A times out.

### Failover test

~~~bash
# Stop BGP on the primary (or stop the VM)
gcloud compute ssh nva-central --zone us-central1-a --project HUB_PROJECT --tunnel-through-iap   -- sudo systemctl stop frr

# Within a few seconds (BFD), both spokes move to NVA-East
gcloud compute routes list --project PROJECT_A --filter="network:ncc-pin-spoke-vpc-a"
gcloud compute routes list --project PROJECT_C --filter="network:ncc-pin-spoke-vpc-c"

# New connections succeed through NVA-East, still without SNAT
gcloud compute ssh workload-vm-a --zone us-central1-a --project PROJECT_A --tunnel-through-iap   -- curl -m 5 http://10.30.1.20:443/

# Restore the primary
gcloud compute ssh nva-central --zone us-central1-a --project HUB_PROJECT --tunnel-through-iap   -- sudo systemctl start frr
~~~

Existing TCP sessions that lived only on NVA-Central reset during failover and must reconnect, unless the firewall platform replicates session state.

## Clean up

~~~bash
terraform destroy
~~~

## Files

| File | Purpose |
|---|---|
| versions.tf | Terraform and Google provider versions, provider aliases for the three projects |
| variables.tf | Project IDs, regions, CIDRs, ASNs, pinning_strategy, bgp_best_path_selection_mode |
| terraform.tfvars.example | Placeholder project IDs |
| hub_ncc.tf | APIs, routing VPC (GLOBAL), NCC Star hub, center/edge groups, routing VPC center spoke |
| spokes.tf | Edge VPC spokes A (Project A) and C (Project C) |
| nva_routers.tf | Cloud Routers, redundant Router Appliance interfaces/peers with BFD, NVA VMs, Router Appliance spokes, firewall rules, Cloud NAT |
| workloads.tf | Workload VM A and VM C, spoke firewall rules (IAP SSH, ICMP, HTTP/HTTPS), spoke Cloud NAT |
| templates/nva_startup.sh.tftpl | FRR install, IP forwarding, SNAT off, forwarding logs, stateful INVALID drop, BGP route-map for MED / AS-PATH pinning |
| outputs.tf | Hub, NVA and VM details, effective pinning settings, verification commands |

## Production pitfalls from the video

* Backup MED too small (for example 200 or 250 against inter-region cost 233) lets the local backup NVA steal return traffic.
* AS-PATH prepending in LEGACY mode does nothing across regions.
* REGIONAL dynamic routing on the routing VPC stops remote regions from learning the primary NVA routes.
* Router Appliance spokes need includeImportRanges = ["ALL_IPV4_RANGES"] (set in this lab) to learn spoke subnets; watch Cloud Router learned-route quotas when splitting prefixes.

