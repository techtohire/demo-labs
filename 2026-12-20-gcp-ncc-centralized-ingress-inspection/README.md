# GCP NCC Centralized Ingress Inspection - Single-Region HA Firewall NVA (Multi-Project) - Terraform Lab

**Video:** [GCP NCC Centralized Ingress Inspection - Single-Region HA Firewall NVA (Multi-Project)](https://youtu.be/cI4k5VDjH_4)

**Website:** [https://www.techtohire.com](https://www.techtohire.com) | **Quizzes:** [https://quiz.techtohire.com](https://quiz.techtohire.com) | **Learn:** [https://learn.techtohire.com](https://learn.techtohire.com)

This lab rebuilds, with Terraform, the centralized **internet ingress inspection** architecture taught in the video. Internet clients connect to an **external VIP** on an **External Passthrough Network Load Balancer** in the **Untrust VPC**. The load balancer delivers each connection, with the original client IP and the VIP as destination, to one of two firewall NVAs in a **single-region high-availability pair**: **NVA-1** in us-central1-a and **NVA-2** in us-central1-b. The NVAs are Debian VMs running FRRouting and iptables, standing in for a stateful multi-NIC firewall appliance. Each NVA applies **DNAT** to the real workload and forwards the traffic out of its Trust NIC into the **Trust VPC**. From there it crosses a multi-project **NCC Star hub** to the web VMs in **VPC-A** (Project A, us-central1) and **VPC-B** (Project B, europe-west1).

The hard part of ingress inspection is the **return path**. A spoke VM replies to the internet client. If it follows its system default route to the internet gateway, the reply never goes back through the firewall, and the stateful firewall drops it. The lab offers two ways to fix this, chosen with the variable called ingress_return_mode:

| ingress_return_mode | Video pattern | How replies get back to the same NVA | Client IP seen by the workload | Spoke system default route |
|---|---|---|---|---|
| snat (default) | Pattern 1: DNAT + Trust-NIC SNAT | The NVA SNATs to its own Trust NIC IP (10.100.1.10 / 10.100.2.10). The spoke learned the Trust subnets over NCC, so the reply returns to that NVA. | NVA Trust IP (keep the client IP at L7 with X-Forwarded-For / Proxy Protocol) | Kept |
| no_snat_default_route | Pattern 2: No SNAT, 0.0.0.0/0 injected into NCC | The NVAs advertise 0.0.0.0/0 into NCC (MED 100 / 200). The spoke system default route is removed, so replies to internet clients follow the NCC default route to the NVAs. | Real internet client IP | Removed (delete_default_routes_on_create = true) |

The HA behaviour of the NVA pair is chosen with ha_mode:

| ha_mode | NVA-1 MED | NVA-2 MED | External NLB (Pattern 2) | Session sync |
|---|---|---|---|---|
| active_standby_med (default) | 100 | 200 | NVA-1 primary, NVA-2 failover | Not needed |
| active_active_ecmp | 100 | 100 | Both NVAs active | conntrackd over a dedicated sync VPC (nic2, 10.100.3.0/24) |

## Architecture

~~~text
                         Internet clients (e.g. 203.0.113.50)
                                      |
                                      v
                    External VIP (regional external IP)
          External Passthrough Network Load Balancer (Untrust VPC)
           TCP health checks :8081 from 35.191.0.0/16, 130.211.0.0/22
                                      |
  Central inspection project - us-central1
 +------------------------------------------------------------------------+
 | Untrust VPC 10.200.0.0/16   subnets 10.200.1.0/24, 10.200.2.0/24        |
 |                                                                        |
 |   ZONE us-central1-a                    ZONE us-central1-b             |
 |   NVA-1  nic0 untrust 10.200.1.10       NVA-2  nic0 untrust 10.200.2.10|
 |          nic1 trust   10.100.1.10              nic1 trust   10.100.2.10 |
 |          DNAT (+ SNAT in Pattern 1)            DNAT (+ SNAT in Pattern 1)|
 |          FRR BGP, MED 100                      FRR BGP, MED 200 (100 ECMP)|
 |                                                                        |
 | Trust VPC 10.100.0.0/16     subnets 10.100.1.0/24, 10.100.2.0/24        |
 |   Cloud Router (BGP with both NVAs, redundant interfaces)              |
 +----------------------------------+-------------------------------------+
                                    | Trust VPC = center VPC spoke
                                    | Router Appliance spokes nva-1, nva-2 (center)
 +----------------------------------v-------------------------------------+
 | NCC STAR HUB                                                           |
 |   CENTER group: Trust VPC + Router Appliance spokes nva-1, nva-2       |
 |   EDGE group  : VPC-A, VPC-B   (no edge-to-edge connectivity)          |
 +----------------+------------------------------------+------------------+
                  | NCC VPC spoke (EDGE)               | NCC VPC spoke (EDGE)
                  v                                    v
  Project A - us-central1                  Project B - europe-west1
 +--------------------------------+       +--------------------------------+
 | VPC-A 10.10.0.0/16             |       | VPC-B 10.20.0.0/16             |
 | subnet 10.10.1.0/24            |       | subnet 10.20.1.0/24            |
 | web-a  10.10.1.10 (VIP :80)    |       | web-b  10.20.1.10 (VIP :8080)  |
 | Pattern 2: PSC for Google APIs |       | Pattern 2: PSC for Google APIs |
 |            10.10.100.100       |       |            10.20.100.100       |
 +--------------------------------+       +--------------------------------+

Pattern 1 (snat)
  in :  client -> VIP | NLB -> NVA-1 nic0 | DNAT to 10.10.1.10 + SNAT to 10.100.1.10 | Trust -> NCC -> web-a
  out:  web-a -> 10.100.1.10 (Trust route via NCC) -> NVA-1 nic1 | un-SNAT/un-DNAT | NVA-1 nic0 -> client

Pattern 2 (no_snat_default_route)
  in :  client -> VIP | NLB -> NVA-1 nic0 | DNAT to 10.10.1.10 (src stays client) | Trust -> NCC -> web-a
  out:  web-a -> client (0.0.0.0/0 via NCC, MED 100) -> NVA-1 nic1 | un-DNAT | NVA-1 nic0 -> client
~~~

## Addressing plan

| Network / resource | Project | Region | CIDR / IP |
|---|---|---|---|
| Untrust VPC | Central inspection | us-central1 | 10.200.0.0/16 |
| Untrust subnet (NVA-1) | Central inspection | us-central1 | 10.200.1.0/24 |
| Untrust subnet (NVA-2) | Central inspection | us-central1 | 10.200.2.0/24 |
| NVA-1 nic0 (untrust) | Central inspection | us-central1-a | 10.200.1.10 |
| NVA-2 nic0 (untrust) | Central inspection | us-central1-b | 10.200.2.10 |
| External VIP | Central inspection | us-central1 | Regional external IP (allocated; the video illustrates 34.120.50.10) |
| Trust VPC | Central inspection | us-central1 | 10.100.0.0/16 |
| Trust subnet (NVA-1) | Central inspection | us-central1 | 10.100.1.0/24 |
| Trust subnet (NVA-2) | Central inspection | us-central1 | 10.100.2.0/24 |
| NVA-1 nic1 (trust) | Central inspection | us-central1-a | 10.100.1.10 |
| NVA-2 nic1 (trust) | Central inspection | us-central1-b | 10.100.2.10 |
| Cloud Router BGP interfaces | Central inspection | us-central1 | 10.100.1.2, 10.100.1.3 (NVA-1) / 10.100.2.2, 10.100.2.3 (NVA-2) |
| HA sync VPC / nic2 (ECMP only) | Central inspection | us-central1 | 10.100.3.0/24, 10.100.3.11 / 10.100.3.12 |
| VPC-A | Project A | us-central1 | 10.10.0.0/16, subnet 10.10.1.0/24, web-a 10.10.1.10 |
| VPC-B | Project B | europe-west1 | 10.20.0.0/16, subnet 10.20.1.0/24, web-b 10.20.1.10 |
| PSC for Google APIs (Pattern 2) | Project A / Project B | global | 10.10.100.100 / 10.20.100.100 |

All CIDRs are non-overlapping. The Trust VPC and both spoke VPCs use **GLOBAL** dynamic routing, so VPC-B in europe-west1 learns routes that the us-central1 Cloud Router receives from the NVAs.

By default the external VIP publishes two services: port **80** goes to web-a (10.10.1.10) and port **8080** goes to web-b (10.20.1.10). That lets you test ingress to both spokes and both regions. Change the mapping with the service_ports variable.

The three project variables can all point to the same project if you want to run the lab in a single project.

## Pattern 1 vs Pattern 2

### Pattern 1: DNAT + Trust-NIC SNAT (snat, default)

This is the most common design for internet ingress.

1. The passthrough NLB delivers client -> VIP to the untrust NIC of NVA-1 or NVA-2.
2. The NVA applies DNAT (VIP -> workload) and SNAT (client -> its own Trust NIC IP, 10.100.1.10 or 10.100.2.10).
3. The workload replies to the NVA Trust IP. The spoke learned 10.100.1.0/24 and 10.100.2.0/24 through NCC, so the reply returns through the hub to the **same** NVA.
4. The NVA reverses both translations and answers the client.

Because each NVA SNATs to its own Trust IP, replies always land on the NVA that owns the session. This works with both NVAs active behind the NLB. The spoke keeps its system default route, so spoke internet egress and Google API access are unchanged.

**Trade-off:** the workload sees the NVA Trust IP instead of the real client. If you need the client IP at the application, pass it at layer 7 with **X-Forwarded-For** or **Proxy Protocol**. For example, run a reverse proxy such as nginx or HAProxy on the NVA or on the workload path that adds the header. The same applies when the front door is a Global External Application Load Balancer with Cloud Armor: the proxy hides the client IP at layer 3, and the client IP travels in X-Forwarded-For or Proxy Protocol.

### Pattern 2: No SNAT, 0.0.0.0/0 injected into NCC (no_snat_default_route)

1. The NVA applies **DNAT only**, so the workload sees the real internet client IP.
2. The NVAs advertise **0.0.0.0/0** into NCC over BGP: NVA-1 with MED 100 and NVA-2 with MED 200 (or the same MED for ECMP).
3. Each spoke VPC is created with **delete_default_routes_on_create = true**. This matters because the system default route to the internet gateway is preferred over a default route learned through NCC, and leaving it in place silently brings back the asymmetric failure (the video's knowledge check).
4. The workload's reply to the client follows the NCC default route back to the NVA pair.

**Symmetry on the internet side:** spoke replies follow the MED preference, so in active_standby_med mode the External Passthrough NLB is also configured **Active/Standby**. NVA-1 is the primary backend and NVA-2 is the failover backend, so inbound connections and replies both use NVA-1 while it is healthy. In active_active_ecmp mode both NVAs are active NLB backends and advertise the same MED. conntrackd then replicates session state over the sync NIC, so a reply that reaches the other NVA is still matched.

**Trade-offs:** the NCC default route also pulls spoke internet **egress** and **Google API** traffic toward the NVAs. The NVAs masquerade spoke egress out of their untrust NIC. Google APIs need special handling, described next.

### Google API reachability in Pattern 2 (PSC for Google APIs)

Once the spoke default route is gone and 0.0.0.0/0 comes from NCC, traffic to Google APIs (*.googleapis.com) would also be sent to the NVAs. The recommended fix is **Private Service Connect for Google APIs**:

- psc_google_apis.tf creates a **PSC endpoint for Google APIs** in each spoke VPC. It is a google_compute_global_address with purpose PRIVATE_SERVICE_CONNECT plus a google_compute_global_forwarding_rule whose target is all-apis (or vpc-sc). The endpoints are 10.10.100.100 in VPC-A and 10.20.100.100 in VPC-B.
- A **Cloud DNS private zone** for googleapis.com in each spoke resolves googleapis.com and *.googleapis.com to that spoke's PSC endpoint. Google API calls then use a VPC-internal route to the PSC endpoint and never depend on the default route. This works for VMs without external IP addresses.
- Both are enabled by default in Pattern 2 (enable_psc_google_apis, enable_psc_private_dns) and are not created in Pattern 1.

A simpler alternative, or a complement, is **static bypass routes**. These are more-specific routes to the default internet gateway, and they win over the NCC 0.0.0.0/0 by longest-prefix match:

- enable_google_api_bypass_routes = true adds 199.36.153.8/30 (private.googleapis.com) and 199.36.153.4/30 (restricted.googleapis.com). Workloads must use those domains.
- enable_health_check_bypass_routes = true adds 35.191.0.0/16 and 130.211.0.0/22. Add these if spoke VMs sit behind a Google Cloud load balancer and must answer its health-check probes directly.

## Files

| File | Purpose |
|---|---|
| versions.tf | Terraform and Google provider (~> 6.0) requirements; providers for the inspection project, Project A and Project B |
| variables.tf | All inputs: projects, ingress_return_mode, ha_mode, CIDRs, IPs, BGP, services, PSC and bypass options |
| vpcs.tf | API enablement, Untrust VPC, Trust VPC, optional sync VPC, spoke VPC-A and VPC-B (default route removal in Pattern 2) |
| ncc.tf | NCC Star hub, center/edge groups, Trust VPC center spoke, VPC-A and VPC-B edge spokes |
| nva.tf | NVA-1 / NVA-2 multi-NIC VMs, Cloud Router, BGP interfaces and peers, Router Appliance spokes, hub Cloud NAT, firewall rules |
| external_nlb.tf | External Passthrough NLB front door: regional external IP, health check, instance groups, backend service (failover in Pattern 2 Active/Standby), forwarding rule |
| psc_google_apis.tf | PSC for Google APIs endpoints, googleapis.com private DNS zones, optional static bypass routes |
| workloads.tf | web-a and web-b test servers (report the client source IP), spoke firewall rules, spoke Cloud NAT (Pattern 1 only) |
| outputs.tf | External VIP, effective settings, NVA and VM details, PSC endpoints, verification commands |
| scripts/nva_startup.sh.tftpl | NVA startup: forwarding, VIP local route, DNAT (+ Trust-NIC SNAT or egress masquerade), stateful rules, health listener, FRR BGP with MED, optional conntrackd |
| terraform.tfvars.example | Example variable values |

## Deploy

~~~bash
cp terraform.tfvars.example terraform.tfvars
# edit terraform.tfvars: set your project IDs and choose ingress_return_mode

terraform init
terraform fmt -check -recursive
terraform validate
terraform plan
terraform apply
~~~

Switching ingress_return_mode recreates the spoke VPCs, because delete_default_routes_on_create only applies when a VPC is created. Switching ha_mode adds or removes the sync NIC.

## Verify

~~~bash
terraform output external_vip
terraform output ingress_settings
terraform output verification_commands

VIP=$(terraform output -raw external_vip)

# Ingress through the external VIP -> NVA -> NCC -> workload
curl -m 10 http://$VIP/        # web-a 10.10.1.10
curl -m 10 http://$VIP:8080/   # web-b 10.20.1.10
# client_source_ip in the response:
#   Pattern 1 -> 10.100.1.10 or 10.100.2.10 (NVA Trust IP)
#   Pattern 2 -> your real public client IP

# NLB backend health
gcloud compute backend-services get-health ncc-ingress-external-nlb-backend --region us-central1 --project <INSPECTION_PROJECT>

# BGP sessions and advertised routes on the NVAs
gcloud compute routers get-status trust-cr-us-central1 --region us-central1 --project <INSPECTION_PROJECT>
gcloud compute ssh nva-1 --zone us-central1-a --project <INSPECTION_PROJECT> --tunnel-through-iap -- sudo vtysh -c "show ip bgp"
gcloud compute ssh nva-1 --zone us-central1-a --project <INSPECTION_PROJECT> --tunnel-through-iap -- sudo iptables -t nat -S

# Spoke routing tables
gcloud compute routes list --project <PROJECT_A> --filter="network:vpc-a"
gcloud compute routes list --project <PROJECT_B> --filter="network:vpc-b"
#   Pattern 1: Trust subnet routes via NCC + the system default route to the internet gateway
#   Pattern 2: 0.0.0.0/0 via NCC (no system default route) + PSC endpoint route 10.10.100.100/32
~~~

### Verify Google API reachability (Pattern 2)

~~~bash
# DNS for Google APIs resolves to the PSC endpoint (10.10.100.100)
gcloud compute ssh web-a --zone us-central1-a --project <PROJECT_A> --tunnel-through-iap -- getent hosts storage.googleapis.com

# Google API call succeeds without the default internet route
gcloud compute ssh web-a --zone us-central1-a --project <PROJECT_A> --tunnel-through-iap -- curl -m 10 -s https://storage.googleapis.com/generate_204 -o /dev/null -w "%{http_code}\n"

gcloud compute ssh web-b --zone europe-west1-b --project <PROJECT_B> --tunnel-through-iap -- getent hosts storage.googleapis.com
~~~

## Failover test (zonal failover)

~~~bash
# Watch the NLB health and keep sending requests
watch -n 2 "curl -m 5 -s http://$VIP/"

# Simulate NVA-1 failure on the internet side: stop its health listener
gcloud compute ssh nva-1 --zone us-central1-a --project <INSPECTION_PROJECT> --tunnel-through-iap -- sudo systemctl stop nva-health
# or stop the VM entirely, which also drops its BGP sessions:
gcloud compute instances stop nva-1 --zone us-central1-a --project <INSPECTION_PROJECT>

# The NLB marks NVA-1 unhealthy and sends new connections to NVA-2 (10.200.2.10).
# BGP/BFD sessions to NVA-1 drop; in Pattern 2, NVA-2's 0.0.0.0/0 (MED 200) is promoted in NCC.
gcloud compute backend-services get-health ncc-ingress-external-nlb-backend --region us-central1 --project <INSPECTION_PROJECT>
gcloud compute routes list --project <PROJECT_A> --filter="network:vpc-a AND destRange:0.0.0.0/0"

# Recover
gcloud compute instances start nva-1 --zone us-central1-a --project <INSPECTION_PROJECT>
~~~

Existing sessions on the failed NVA are usually reset unless the pair synchronizes session state (active_active_ecmp uses conntrackd). New connections keep working through the surviving zone.

## Clean up

~~~bash
terraform destroy
~~~

## Notes

- The lab uses Linux NVAs to demonstrate routing, NAT and stateful behaviour. A production design would use a third-party firewall appliance (Palo Alto Networks, Fortinet, Check Point) or Cloud NGFW Enterprise firewall endpoints, as compared in the video.
- Cloud NAT in the Untrust VPC only lets the NVAs install packages. It is not on the ingress path.
- No credentials are stored in this repository. Authenticate with Application Default Credentials (gcloud auth application-default login) before running Terraform.
- This lab has been checked with terraform fmt, terraform init and terraform validate. It has not been applied to a live project.
