# GCP NCC Single-Region HA Firewall NVA (No SNAT) - Multi-Project Inspection (Terraform Lab)

**Video:** [GCP NCC Single-Region HA Firewall NVA (No SNAT) - Multi-Project Inspection](https://youtu.be/6TZS8-AYUa0)

**Website:** [https://www.techtohire.com](https://www.techtohire.com) | **Quizzes:** [https://quiz.techtohire.com](https://quiz.techtohire.com) | **Learn:** [https://learn.techtohire.com](https://learn.techtohire.com)

This lab rebuilds, with Terraform, the architecture taught in the video: a multi-project **Network Connectivity Center (NCC) Star hub** where traffic between **VPC-A** (Project A, us-central1) and **VPC-B** (Project B, europe-west1) is inspected by a **single-region high-availability pair of firewall NVAs** in us-central1 (**NVA-1** in us-central1-a and **NVA-2** in us-central1-b). All VPCs use **non-overlapping CIDRs** and **GLOBAL dynamic routing**, and the NVAs (Linux + FRRouting, standing in for a stateful firewall appliance) **never apply Source NAT**, so the original client source IP is preserved end to end and visible in every NVA log.

Two HA patterns are selectable with the `ha_mode` variable:

| ha_mode | Video pattern | NVA-1 MED | NVA-2 MED | Session sync |
|---|---|---|---|---|
| `active_standby_med` (default) | Pattern 1: Active/Standby with BGP MED | 100 | 200 | Not needed |
| `active_active_ecmp` | Pattern 2: Active/Active ECMP | 100 | 100 | conntrackd over the HA sync NIC (10.100.3.0/24) |

## Architecture

~~~text
 Project A - us-central1                               Project B - europe-west1
+----------------------------------+                  +----------------------------------+
| VPC-A  10.10.0.0/16              |                  | VPC-B  10.20.0.0/16              |
| subnet 10.10.1.0/24              |                  | subnet 10.20.1.0/24              |
| VM-A   10.10.1.10                |                  | VM-B   10.20.1.10                |
| routing mode GLOBAL              |                  | routing mode GLOBAL              |
+----------------+-----------------+                  +----------------+-----------------+
                 | NCC VPC spoke (EDGE group)                          | NCC VPC spoke (EDGE group)
                 v                                                     v
+----------------------------------------------------------------------------------------+
|  NCC STAR HUB - EDGE group: VPC-A, VPC-B (no edge-to-edge)                               |
|               - CENTER group: Inspection-VPC + Router Appliance spokes nva-1, nva-2      |
+----------------------------------------------------------------------------------------+
                 ^
                 | Inspection-VPC center VPC spoke
+----------------+-----------------------------------------------------------------------+
| Hub / Inspection project - Inspection-VPC 10.100.0.0/16 (us-central1) - routing GLOBAL  |
|   data subnet 10.100.1.0/24 | mgmt 10.100.2.0/24 | HA sync 10.100.3.0/24                |
|   Regional HA Cloud Router (cr-if0, cr-if1) - 4 redundant BGP sessions                  |
|                                                                                          |
|   ZONE us-central1-a                         ZONE us-central1-b                          |
|   NVA-1  data 10.100.1.11                    NVA-2  data 10.100.1.12                      |
|          mgmt 10.100.2.11  sync 10.100.3.11         mgmt 10.100.2.12  sync 10.100.3.12   |
|          FRR, NO SNAT, stateful                     FRR, NO SNAT, stateful               |
|          MED 100 (active / ECMP)                    MED 200 (standby) or 100 (ECMP)       |
|                    <--------- HA session sync 10.100.3.0/24 (Pattern 2) --------->        |
+----------------------------------------------------------------------------------------+

Forward : VM-A (10.10.1.10) -> NCC hub -> NVA-1 -> NCC hub -> VM-B (10.20.1.10)   src stays 10.10.1.10
Return  : VM-B (10.20.1.10) -> NCC hub -> NVA-1 -> NCC hub -> VM-A (10.10.1.10)   src stays 10.20.1.10
Failover: nva-1 stopped -> its BGP sessions drop -> MED 100 routes withdrawn ->
          VPC-A and VPC-B both promote NVA-2 (MED 200) through Global dynamic routing
~~~

~~~mermaid
flowchart LR
  subgraph PA["Project A - VPC-A 10.10.0.0/16 (edge) - us-central1"]
    VMA["VM-A<br/>10.10.1.10"]
  end
  subgraph PB["Project B - VPC-B 10.20.0.0/16 (edge) - europe-west1"]
    VMB["VM-B<br/>10.20.1.10"]
  end
  subgraph HUB["NCC Star Hub"]
    EDGE["Edge group"]
    CENTER["Center group"]
  end
  subgraph INS["Inspection project - Inspection-VPC 10.100.0.0/16 - us-central1 - GLOBAL"]
    CR["Regional HA Cloud Router<br/>cr-if0 + cr-if1"]
    N1["NVA-1 us-central1-a<br/>10.100.1.11"]
    N2["NVA-2 us-central1-b<br/>10.100.1.12"]
  end
  VMA --> EDGE
  VMB --> EDGE
  EDGE -. no edge-to-edge .-> EDGE
  EDGE --> CENTER
  CENTER --> N1
  CENTER --> N2
  CR -. BGP .-> N1
  CR -. BGP .-> N2
  N1 <-. HA sync 10.100.3.0/24 .-> N2
~~~

### How symmetry works without SNAT

* **Non-overlapping CIDRs** (10.10.0.0/16, 10.20.0.0/16, 10.100.0.0/16) remove any need for address translation.
* **Star topology**: VPC-A and VPC-B are edge spokes and cannot exchange routes directly, so every cross-project packet is delivered to a center Router Appliance NVA.
* **Global dynamic routing** on all three VPCs programs the BGP routes learned by the us-central1 Cloud Router into europe-west1 as well.
* **Pattern 1**: both NVAs live in the same region, so they get the same inter-region cost toward europe-west1. NVA-1's MED 100 therefore beats NVA-2's MED 200 in **both** VPC-A and VPC-B, and forward and return packets hit the same firewall.
* **Pattern 2**: equal MED 100 makes both NVAs ECMP next hops. A forward packet can land on NVA-1 and its return on NVA-2, so conntrackd replicates connection state between 10.100.3.11 and 10.100.3.12.

### Addressing and BGP values

| Item | Value | Source |
|---|---|---|
| VPC-A / subnet / VM-A | 10.10.0.0/16 / 10.10.1.0/24 / 10.10.1.10 | video |
| VPC-B / subnet / VM-B | 10.20.0.0/16 / 10.20.1.0/24 / 10.20.1.10 | video |
| Inspection-VPC | 10.100.0.0/16: data 10.100.1.0/24, mgmt 10.100.2.0/24, HA sync 10.100.3.0/24 | video |
| NVA-1 (us-central1-a) | data 10.100.1.11, mgmt 10.100.2.11, sync 10.100.3.11 | video |
| NVA-2 (us-central1-b) | data 10.100.1.12, mgmt 10.100.2.12, sync 10.100.3.12 | video |
| MED | 100 (active / ECMP), 200 (standby) | video |
| Cloud Router interfaces | cr-if0 10.100.1.2, cr-if1 10.100.1.3 | lab choice (video shows the names only) |
| ASNs | Cloud Router 64512, NVA-1 65001, NVA-2 65002 | lab choice (video does not show ASNs) |

> **Multi-NIC note.** Compute Engine requires each NIC of a VM to attach to a **different VPC network**. The video draws the data, management and HA sync /24s as three subnets of one Inspection-VPC, but a VM cannot have NICs in three subnets of the same VPC. With `separate_nic_vpcs = true` (default) the lab keeps the data subnet in Inspection-VPC and puts the same 10.100.2.0/24 and 10.100.3.0/24 ranges in `inspection-mgmt-vpc` and `inspection-sync-vpc`, so each NVA has the three NICs shown in the video. With `separate_nic_vpcs = false` all three /24s are subnets of Inspection-VPC as drawn, and the NVAs use only the data NIC (session sync is then not configured).

## Prerequisites

* Three Google Cloud projects (hub/inspection, Project A, Project B) with billing enabled.
* Terraform >= 1.6 and the Google provider ~> 6.0.
* Google Cloud CLI (`gcloud`) authenticated with rights to create networks, NCC hubs/spokes and VMs in all three projects, and permission to use IAP TCP forwarding.
* Your workstation identity needs `roles/iap.tunnelResourceAccessor` to SSH with `--tunnel-through-iap`.

## Deploy

~~~bash
cp terraform.tfvars.example terraform.tfvars
# edit terraform.tfvars: set hub_project_id, project_a_id, project_b_id

terraform init
terraform plan
terraform apply
~~~

Switch to Pattern 2 (Active/Active ECMP with session sync):

~~~bash
terraform apply -var ha_mode=active_active_ecmp
~~~

The NVAs install FRR through Cloud NAT at boot, so allow 2-3 minutes after `apply` before the BGP sessions come up. Cloud NAT is only for package downloads; it is not on the inspection path.

## Verify

Print the ready-made commands with `terraform output verification_commands`.

1. **Four BGP sessions Established** on the regional Cloud Router (each NVA peers with cr-if0 and cr-if1):

   ~~~bash
   gcloud compute routers get-status inspection-cr-us-central1 --region us-central1 --project HUB_PROJECT
   ~~~

2. **Routes learned through Global dynamic routing.** VPC-A must show 10.20.0.0/16 via NVA-1 (10.100.1.11), and VPC-B in europe-west1 must show 10.10.0.0/16 via NVA-1. In Pattern 2 both NVAs appear as ECMP next hops.

   ~~~bash
   gcloud compute routes list --project PROJECT_A --filter="network:vpc-a"
   gcloud compute routes list --project PROJECT_B --filter="network:vpc-b"
   ~~~

   If VPC-B shows no dynamic route for 10.10.0.0/16, check that VPC-B and Inspection-VPC use GLOBAL dynamic routing mode (the video's knowledge check).

3. **Advertised MED on the NVAs:**

   ~~~bash
   gcloud compute ssh nva-1 --zone us-central1-a --project HUB_PROJECT --tunnel-through-iap -- sudo vtysh -c "show ip bgp"
   gcloud compute ssh nva-2 --zone us-central1-b --project HUB_PROJECT --tunnel-through-iap -- sudo vtysh -c "show ip bgp"
   ~~~

4. **Connectivity and original source IP (no SNAT).** Start captures first, then test from VM-A:

   ~~~bash
   # terminal 1: which NVA inspects the flow, with original source IPs
   gcloud compute ssh nva-1 --zone us-central1-a --project HUB_PROJECT --tunnel-through-iap -- sudo tcpdump -ni any -l "icmp or tcp port 80"
   # terminal 2: what VM-B sees as the client
   gcloud compute ssh vm-b --zone europe-west1-b --project PROJECT_B --tunnel-through-iap -- sudo tcpdump -ni any -l "icmp or tcp port 80"
   # terminal 3
   gcloud compute ssh vm-a --zone us-central1-a --project PROJECT_A --tunnel-through-iap -- ping -c 4 10.20.1.10
   gcloud compute ssh vm-a --zone us-central1-a --project PROJECT_A --tunnel-through-iap -- curl -m 5 http://10.20.1.10/
   ~~~

   Expected: tcpdump on NVA-1 shows `10.10.1.10 > 10.20.1.10` and the replies `10.20.1.10 > 10.10.1.10`; VM-B sees source 10.10.1.10; `curl` prints `client_source_ip=10.10.1.10`. The NVA forwarding log also records original addresses: `sudo journalctl -k | grep FWD`. Confirm SNAT is off with `sudo iptables -t nat -S` (empty NAT table).

   Test the reverse direction from VM-B to VM-A the same way.

5. **Pattern 2 session sync:**

   ~~~bash
   gcloud compute ssh nva-2 --zone us-central1-b --project HUB_PROJECT --tunnel-through-iap -- sudo conntrackd -s
   ~~~

## Zonal failover test

~~~bash
# Keep a ping running from VM-A to VM-B in one terminal
gcloud compute ssh vm-a --zone us-central1-a --project PROJECT_A --tunnel-through-iap -- ping 10.20.1.10

# Simulate the loss of NVA-1 or the whole us-central1-a zone
gcloud compute instances stop nva-1 --zone us-central1-a --project HUB_PROJECT
~~~

Watch the Cloud Router withdraw NVA-1's MED 100 routes and both VPC-A and VPC-B promote NVA-2's MED 200 route (`gcloud compute routes list`). With BFD enabled (default) detection takes seconds; without BFD it can take up to the 60 second BGP hold timer. tcpdump on NVA-2 now shows the flow with original source IPs. Existing TCP sessions reset and reconnect unless session state is replicated.

Restore:

~~~bash
gcloud compute instances start nva-1 --zone us-central1-a --project HUB_PROJECT
~~~

After NVA-1's BGP sessions re-establish it becomes the preferred path again (MED 100).

## Trade-offs shown in the video

* Cross-region tromboning: traffic between two spokes in europe-west1 would cross to us-central1 and back.
* Inter-region data transfer charges for remote-region traffic inspected in us-central1.
* No regional disaster recovery: a full us-central1 regional outage takes inspection down.

## Clean up

~~~bash
terraform destroy
~~~

## Files

| File | Purpose |
|---|---|
| versions.tf | Terraform and Google provider versions, provider aliases for the three projects |
| variables.tf | Project IDs, regions, zones, CIDRs, NVA NIC IPs, ASNs, ha_mode, MED values, separate_nic_vpcs |
| terraform.tfvars.example | Placeholder project IDs and video defaults |
| hub_ncc.tf | APIs, Inspection-VPC (GLOBAL) with data/mgmt/sync subnets, NCC Star hub, center/edge groups, Inspection-VPC center spoke |
| spokes.tf | Edge VPC spokes VPC-A (Project A) and VPC-B (Project B) |
| nva_routers.tf | Regional Cloud Router, cr-if0/cr-if1, four Router Appliance BGP peers with BFD, nva-1 and nva-2, Router Appliance spokes, firewall rules, Cloud NAT |
| workloads.tf | VM-A and VM-B with an HTTP test server that reports the client source IP, spoke firewall rules (IAP SSH, ICMP, HTTP/HTTPS), spoke Cloud NAT |
| templates/nva_startup.sh.tftpl | FRR install, IP forwarding, SNAT off, forwarding logs, stateful INVALID drop, MED route-map, conntrackd session sync for Pattern 2 |
| outputs.tf | Hub, HA settings, NVA and VM details, verification commands |
