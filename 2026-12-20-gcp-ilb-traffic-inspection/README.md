# GCP ILB Traffic Inspection: Hub-and-Spoke with Internal Passthrough NLB Next Hops

Terraform lab for the lesson **How to Inspect Traffic in GCP Using an Internal Load Balancer (ILB)**.

> Video link will be updated when the replacement lesson publishes.

The lab builds the reference architecture from the lesson: two spoke VPCs exchange east-west
traffic only through a pair of multi-NIC firewall NVAs in a central hub. Custom static routes
point at **Internal Passthrough Network Load Balancers** (`--next-hop-ilb`) instead of a single
firewall VM, so an unhealthy NVA is drained automatically by health checks without editing any
route. By default the lab runs the NVA pair **Active/Standby** (NVA-1 primary, NVA-2 failover on
both ILBs), which keeps every flow symmetric and stateful-safe **without SNAT**.

## Why 2 ILBs & The Asymmetric Routing Caveat (Directional 5-Tuple Hash)

> **Caveat:** running both NVAs Active/Active behind the two ILBs without SNAT or session sync
> breaks stateful inspection for about **half of all flows**. The original lesson did not mention
> this. This lab therefore defaults to Active/Standby ILB failover.

**Why 2 ILBs instead of 1?** An Internal Passthrough Network Load Balancer lives in a single VPC
network. In this multi-NIC design each firewall has one NIC in the Trust VPC and one NIC in the
Untrust VPC, and every NIC of a VM must be in a different VPC. Forward traffic (Spoke A -> Spoke B)
arrives on the Trust side and return traffic (Spoke B -> Spoke A) arrives on the Untrust side, so
you need **one ILB per VPC**: the Forward ILB `10.0.1.50` in the Trust VPC and the Return ILB
`10.0.2.50` in the Untrust VPC. A single ILB is only possible in a one-arm (single-NIC) design
where the NVAs have one interface in one Hub VPC.

**Why tuple hashing still breaks state.** GCP picks a backend with a hash of the connection
5-tuple: `src IP, dst IP, src port, dst port, protocol`. That hash is **directional**: it uses the
fields in the order they appear in the packet. A return packet swaps source and destination
addresses and ports, so it produces a different hash value than the forward packet of the same
flow. The two ILBs are also separate backend services, one in each VPC, so they hash
independently. With both NVAs active and no SNAT, the return packet of a flow inspected by NVA-1
therefore often lands on NVA-2, which has no state for that session. A stateful firewall treats
it as an invalid/unknown connection and drops it (in this lab it is logged as `nva-N-INVALID`),
so the handshake or the flow hangs.

**The 3 real fixes in GCP**

| Fix | How it keeps both directions on the same NVA | Trade-off |
| --- | --- | --- |
| **1. Active/Standby ILB failover** (default in this lab) | NVA-1 is the primary backend and NVA-2 the failover backend (`failover = true`) of **both** ILBs. While NVA-1 is healthy, both ILBs send all traffic to NVA-1; if NVA-1 fails health checks, both fail over to NVA-2. | Fully symmetric, original source IPs preserved (no SNAT), but throughput is limited to one NVA. |
| **2. SNAT on the NVA** | The NVA translates the source to its own egress NIC IP, so the far side replies to that exact NVA NIC and the reply never goes through the other ILB. | Always symmetric and Active/Active, but the original client source IP is lost at L3. |
| **3. Active/Active with stateful session sync** | NVA-1 and NVA-2 replicate connection state (for example `conntrackd`, FortiGate FGSP, Palo Alto HA3) over a dedicated sync link/VPC, so either NVA can handle the return packet. | Active/Active throughput with original source IPs, but needs sync support and configuration on the firewalls. |

The default Active/Standby configuration is in `ilbs.tf`: on both
`google_compute_region_backend_service` resources, NVA-1 is the primary backend, NVA-2 is marked
`failover = true`, and the `failover_policy` uses `failover_ratio = 0.0` (fail over only when no
primary VM is healthy), `drop_traffic_if_unhealthy = false` and
`disable_connection_drain_on_failover = true`. To try Active/Active anyway, set
`nva_ha_mode = "active_active"`, but only after adding SNAT on the NVAs or session sync.

> Validated with `terraform fmt`, `terraform init -backend=false` and `terraform validate` only.
> It has **not** been applied to a live Google Cloud project.

## Architecture

```
 Spoke A VPC                      Central Inspection Hub                         Spoke B VPC
 10.10.0.0/16                 Trust VPC 10.0.1.0/24 | Untrust VPC 10.0.2.0/24      10.20.0.0/16
 +----------------+  peering  +---------------------+ +----------------------+  peering  +----------------+
 | vm-a           |-----------| Forward ILB         | | Return ILB           |-----------| vm-b           |
 | 10.10.1.10     |  imports  | 10.0.1.50           | | 10.0.2.50            |  imports  | 10.20.1.20     |
 | subnet         |  custom   |   |          +------+-+------+             |  custom   | subnet         |
 | 10.10.1.0/24   |  routes   |   +--------->| NVA-1 nic0     |<-----------+  routes   | 10.20.1.0/24   |
 +----------------+           |   +--------->| 10.0.1.11      |             |           +----------------+
 route (imported):            |              | NVA-1 nic1     | 10.0.2.11
 10.20.0.0/16 -> 10.0.1.50    |   +--------->| NVA-2 nic0     | 10.0.1.12               route (imported):
                              |   +--------->| NVA-2 nic1     | 10.0.2.12               10.10.0.0/16 -> 10.0.2.50
                              +---------------------+ +----------------------+
```

| Component | Video value | Terraform |
| --- | --- | --- |
| Spoke A VPC / subnet / Workload VM-A | 10.10.0.0/16, 10.10.1.0/24, 10.10.1.10 | `spoke-a-vpc`, `vm-a` |
| Hub Trust side / Forward ILB | 10.0.1.0/24, VIP 10.0.1.50, backends NVA nic0 | `hub-trust-vpc`, `fw-trust-ilb` |
| Hub Untrust side / Return ILB | 10.0.2.0/24, VIP 10.0.2.50, backends NVA nic1 | `hub-untrust-vpc`, `fw-untrust-ilb` |
| NVA-1 | nic0 10.0.1.11, nic1 10.0.2.11, `--can-ip-forward` | `nva-1` (`can_ip_forward = true`) |
| NVA-2 | nic0 10.0.1.12, nic1 10.0.2.12, `--can-ip-forward` | `nva-2` (`can_ip_forward = true`) |
| Spoke B VPC / subnet / Server VM-B | 10.20.0.0/16, 10.20.1.0/24, 10.20.1.20 | `spoke-b-vpc`, `vm-b` |
| Forward route | 10.20.0.0/16 -> ILB 10.0.1.50 | in `hub-trust-vpc`, exported to Spoke A |
| Return route | 10.10.0.0/16 -> ILB 10.0.2.50 | in `hub-untrust-vpc`, exported to Spoke B |
| Health checks | unhealthy after 3 missed probes | TCP health check, `unhealthy_threshold = 3` |
| Global access | required for spokes in other regions | `allow_global_access = true` on both forwarding rules |

### Packet flow (default Active/Standby mode)

1. **Forward:** vm-a (10.10.1.10) sends TCP 443 to vm-b (10.20.1.20). Spoke A's imported route
   10.20.0.0/16 -> Forward ILB 10.0.1.50 wins by longest prefix match. The ILB is L4 passthrough,
   so source and destination IPs are unchanged; while NVA-1 (the primary backend) is healthy, the
   Forward ILB sends the packet to NVA-1 nic0. The NVA checks policy, logs the session and forwards
   out nic1 to vm-b.
2. **Return:** vm-b replies to 10.10.1.10. Spoke B's imported route 10.10.0.0/16 -> Return ILB
   10.0.2.50 sends the reply to the Return ILB. NVA-1 is also the primary backend of the Return
   ILB, so the reply is delivered to NVA-1 nic1, the NVA that holds the session. The NVA matches
   the session and forwards out nic0 to vm-a. (With both NVAs active this would not be guaranteed;
   see the caveat above.)
3. **Policy deny:** TCP 3389 from vm-a follows the same route to NVA-1, which drops it at nic0
   (logged as `nva-1-DENY-3389`). It never reaches vm-b.
4. **Failover:** if NVA-1 fails its health checks (3 missed probes), both ILBs fail over to their
   failover backend NVA-2, and new flows go through NVA-2 in both directions, with no route
   changes. Sessions that were open on NVA-1 must reconnect unless the firewalls sync state.

## Files

| File | Purpose |
| --- | --- |
| `versions.tf` | Terraform >= 1.6, Google provider ~> 6.0 |
| `variables.tf`, `terraform.tfvars.example` | Inputs (video CIDRs and IPs as defaults) |
| `networks.tf` | APIs, four VPC networks and subnets, VPC peering with custom route exchange |
| `nvas.tf` | NVA-1 / NVA-2 multi-NIC VMs, Cloud NAT for package installs, hub firewall rules |
| `ilbs.tf` | Health check, instance groups per NIC, Forward and Return ILBs, ILB next-hop routes |
| `workloads.tf` | vm-a / vm-b test servers (TCP 80, 443, 3389), spoke firewall rules, spoke Cloud NAT |
| `templates/nva_startup.sh.tftpl` | NVA setup: IP forwarding, routes, no SNAT, policy, logging, health listener |
| `outputs.tf` | ILB VIPs, routes, VM details and ready-to-run verification commands |

## Lab choices and GCP constraints

- **Trust and Untrust are two VPC networks.** Compute Engine requires every NIC of a VM to be in a
  different VPC network, so the Trust side (10.0.1.0/24) and Untrust side (10.0.2.0/24) shown in the
  video are `hub-trust-vpc` and `hub-untrust-vpc`. The Forward ILB balances to nic0 and the Return
  ILB to nic1 (selected by the `network` of each unmanaged instance group).
- **Routes live in the hub and are imported by the spokes.** The video describes each spoke as
  "peered to Hub ... (imports custom routes)", which is the documented hub-and-spoke pattern: the
  ILB next-hop route is created in the hub VPC, the hub peering exports custom routes and the spoke
  peering imports them. Peering is not transitive, so Spoke A and Spoke B never learn each other's
  routes directly.
- **One project.** Everything is created in `project_id`. Peering and ILB next hops also work
  across projects, but the lesson does not show separate projects.
- **Regions and zones.** The lesson does not name regions for the topology, so all four networks are
  in `us-central1`; NVA-1 is in `us-central1-a` and NVA-2 in `us-central1-b`. Global access is
  enabled on both ILBs as taught in the lesson. `region_spoke_a` / `region_spoke_b` can place a
  spoke in another region to reproduce the knowledge-check scenario.
- **Symmetry through Active/Standby failover, not hashing.** Matching `session_affinity` (default
  `NONE`, the 5-tuple hash), health checks and backends on both ILBs does **not** guarantee that a
  return packet reaches the NVA that saw the forward packet, because the 5-tuple hash is
  directional (see the caveat at the top). The lab therefore makes NVA-1 the primary and NVA-2 the
  failover backend of both ILBs (`nva_ha_mode = "active_standby"`, the default).
- **Forwarding rule protocol.** The forwarding rules use TCP with `all_ports`; the protocol set on a
  next-hop ILB does not limit it. A forwarding rule with the `L3_DEFAULT` protocol cannot be a
  next-hop.
- **NVAs are Debian VMs acting as stateful firewalls.** They are not a commercial NGFW image. The
  startup script enables IP forwarding, adds routes for Spoke A via nic0 and Spoke B via nic1,
  leaves SNAT off, denies TCP 3389 (configurable with `denied_tcp_ports`), drops conntrack
  `INVALID` packets (stateful behavior, `stateful_inspection`) and logs forwarded packets to the
  kernel log. It also starts a TCP listener on port 80 for the ILB health checks; stopping it
  simulates a firewall failure.
- **No session synchronization between NVA-1 and NVA-2.** Sessions on a failed NVA must reconnect
  unless the firewalls synchronize state. Session sync is also what would make Active/Active safe.
- **Test servers.** vm-a and vm-b run a small HTTP server on TCP 80, 443 and 3389 (plain HTTP on
  each port) that prints the client source IP it sees. The lesson's TCP 443 flow is reproduced with
  `curl http://10.20.1.20:443/`.
- **Cloud NAT** (`enable_cloud_nat`) only gives VMs without external IPs outbound access to install
  packages. It is not on the inspection path, and the NVAs never SNAT inspected traffic.
- **Administration** is over IAP TCP forwarding (firewall rule for 35.235.240.0/20 on TCP 22). No VM
  has an external IP.
- **Cost.** Applying this lab creates billable resources (4 VMs, 2 forwarding rules, Cloud NAT).

## Deploy

```bash
cp terraform.tfvars.example terraform.tfvars
# edit terraform.tfvars and set project_id

terraform init
terraform plan
terraform apply
```

Wait two or three minutes for the startup scripts to finish (they install packages through Cloud
NAT), then check the outputs:

```bash
terraform output
terraform output -raw verification_commands
```

## Verify

Set a convenience variable first: `P=$(grep project_id terraform.tfvars | cut -d'"' -f2)`

### 1. Routes

```bash
gcloud compute routes list --project "$P" \
  --filter="network:(spoke-a-vpc OR spoke-b-vpc OR hub-trust-vpc OR hub-untrust-vpc)"
```

Spoke A must show `10.20.0.0/16` with next hop ILB `10.0.1.50` (a peering route), and Spoke B
must show `10.10.0.0/16` with next hop ILB `10.0.2.50`.

### 2. ILB health

```bash
gcloud compute backend-services get-health fw-trust-ilb-backend --region us-central1 --project "$P"
gcloud compute backend-services get-health fw-untrust-ilb-backend --region us-central1 --project "$P"
```

All four backends (NVA-1 and NVA-2 on each ILB) should be `HEALTHY`.

### 3. Forward and return inspection with tcpdump

Open three shells.

```bash
# NVA-1
gcloud compute ssh nva-1 --zone us-central1-a --project "$P" --tunnel-through-iap \
  -- sudo tcpdump -ni any -l "tcp port 443 or tcp port 3389 or icmp"

# NVA-2
gcloud compute ssh nva-2 --zone us-central1-b --project "$P" --tunnel-through-iap \
  -- sudo tcpdump -ni any -l "tcp port 443 or tcp port 3389 or icmp"

# vm-b
gcloud compute ssh vm-b --zone us-central1-a --project "$P" --tunnel-through-iap \
  -- sudo tcpdump -ni any -l "tcp port 443 or icmp"
```

From vm-a:

```bash
gcloud compute ssh vm-a --zone us-central1-a --project "$P" --tunnel-through-iap \
  -- curl -m 5 http://10.20.1.20:443/
```

Expected:

- The response is `server=10.20.1.20 port=443 client_source_ip=10.10.1.10`: the ILB and NVA did
  not change the addresses.
- tcpdump shows the flow on exactly one NVA (NVA-1 by default), and on **both** nic0 and nic1 of that NVA, in both
  directions (symmetric). vm-b sees the request sourced from 10.10.1.10.
- The NVA kernel log shows the forwarded packets:
  `gcloud compute ssh nva-1 --zone us-central1-a --project "$P" --tunnel-through-iap -- sudo journalctl -k --grep FWD`

Also test the reverse direction (Spoke B -> Spoke A):

```bash
gcloud compute ssh vm-b --zone us-central1-a --project "$P" --tunnel-through-iap \
  -- curl -m 5 http://10.10.1.10:443/
```

ICMP works too: `ping -c 4 10.20.1.20` from vm-a.

### 4. Policy deny (TCP 3389)

```bash
gcloud compute ssh vm-a --zone us-central1-a --project "$P" --tunnel-through-iap \
  -- curl -m 5 http://10.20.1.20:3389/
```

The connection times out. tcpdump on NVA-1 shows the SYN arriving on nic0 but nothing leaving
nic1, vm-b sees nothing, and the NVA log shows `nva-1-DENY-3389`:

```bash
gcloud compute ssh nva-1 --zone us-central1-a --project "$P" --tunnel-through-iap -- sudo journalctl -k --grep DENY
```

### 5. NVA health-check failover

Keep a loop running on vm-a:

```bash
gcloud compute ssh vm-a --zone us-central1-a --project "$P" --tunnel-through-iap \
  -- 'for i in $(seq 1 60); do curl -s -m 3 http://10.20.1.20:443/ || echo FAIL; sleep 2; done'
```

Simulate a firewall failure on NVA-1 by stopping its health-check listener (or stop the VM):

```bash
gcloud compute ssh nva-1 --zone us-central1-a --project "$P" --tunnel-through-iap -- sudo systemctl stop nva-health
# or: gcloud compute instances stop nva-1 --zone us-central1-a --project "$P"
```

After 3 missed probes (about 15 seconds) both backend services show NVA-1 `UNHEALTHY` and fail
over to NVA-2, and new connections from vm-a succeed through NVA-2 in both directions (tcpdump on
NVA-2 shows them). Bring NVA-1 back:

```bash
gcloud compute ssh nva-1 --zone us-central1-a --project "$P" --tunnel-through-iap -- sudo systemctl start nva-health
```

When NVA-1 is healthy again, both ILBs fail back to it. Check the failover roles with:

```bash
gcloud compute backend-services describe fw-trust-ilb-backend --region us-central1 --project "$P" \
  --format="yaml(backends,failoverPolicy)"
gcloud compute backend-services describe fw-untrust-ilb-backend --region us-central1 --project "$P" \
  --format="yaml(backends,failoverPolicy)"
```

The NVA-2 instance group should show `failover: true` on both backend services.

### 6. Troubleshooting checks from the lesson

- Cross-region spoke cannot reach the ILB: confirm `allowGlobalAccess` is true:
  `gcloud compute forwarding-rules describe fw-trust-ilb --region us-central1 --project "$P"`
- Packets arrive at the NVA but never leave: confirm `canIpForward` is true:
  `gcloud compute instances describe nva-1 --zone us-central1-a --project "$P" --format="value(canIpForward)"`
- Traffic bypasses inspection: look for more specific subnet or peering routes with
  `gcloud compute routes list`.
- Handshake hangs after the SYN-ACK: look for asymmetric routing (reply on the other NVA shows up
  as `nva-N-INVALID` in its kernel log).

## Cleanup

```bash
terraform destroy
```

## Links

- Video: link will be updated when the replacement lesson publishes
- Website: https://www.techtohire.com
- Quizzes: https://quiz.techtohire.com
- Learn: https://learn.techtohire.com
