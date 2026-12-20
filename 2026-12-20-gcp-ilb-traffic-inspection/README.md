# GCP ILB Traffic Inspection: Trust (Private Spokes) vs. Untrust (Internet)

Terraform lab demonstrating the real-world Google Cloud multi-NIC firewall NVA architecture:

- **Hub Trust VPC (`10.0.1.0/24`) — Private / Inside Zone:** ALL private VPC-to-VPC spokes (**Spoke A** `10.10.0.0/16` and **Spoke B** `10.20.0.0/16`) peer to the **Hub Trust VPC** and use the single **Trust Internal Passthrough NLB** (`10.0.1.50`) as their next hop for east-west inspection and default egress/return (`0.0.0.0/0`). Private spokes **never** attach to Untrust.
- **Hub Untrust VPC (`10.0.2.0/24`) — Internet / Outside Zone:** Strictly for north-south Internet traffic — **External Passthrough NLB** for Internet ingress and **Cloud NAT** for Internet egress, attached to NVA `nic0`.
- **Optional Hub Sync VPC (`10.0.3.0/24`):** Dedicated `nic2` interface for Active/Active stateful session sync (`conntrackd`, FortiGate FGSP, or Palo Alto HA3).

---

## Architecture Overview

| Component | VPC / CIDR | IP / Role |
| --- | --- | --- |
| **Spoke A** (`spoke-a-vpc`) | `10.10.0.0/16` (subnet `10.10.1.0/24`) | Private spoke peered to **Hub Trust VPC**. Workload `vm-a` = `10.10.1.10`. |
| **Spoke B** (`spoke-b-vpc`) | `10.20.0.0/16` (subnet `10.20.1.0/24`) | Private spoke peered to **Hub Trust VPC**. Server `vm-b` = `10.20.1.20`. |
| **Hub Trust VPC** (`hub-trust-vpc`) | `10.0.1.0/24` | Private inside zone. Holds **Trust Internal Passthrough NLB** (`10.0.1.50`) and NVA `nic1`. |
| **Hub Untrust VPC** (`hub-untrust-vpc`) | `10.0.2.0/24` | Internet outside zone. Holds **External Passthrough NLB** (public VIP), **Cloud NAT**, and NVA `nic0`. |
| **NVA-1** (`us-central1-a`) | `nic0` Untrust / `nic1` Trust / [`nic2` Sync] | `10.0.2.11` (Untrust), `10.0.1.11` (Trust), [`10.0.3.11` Sync]. |
| **NVA-2** (`us-central1-b`) | `nic0` Untrust / `nic1` Trust / [`nic2` Sync] | `10.0.2.12` (Untrust), `10.0.1.12` (Trust), [`10.0.3.12` Sync]. |

---

## How Traffic Flows

### 1. East-West (Private Spoke A ↔ Private Spoke B via Single Trust ILB)

Both Spoke A and Spoke B peer to **Hub Trust VPC** and import its custom routes:
- `10.10.0.0/16 -> next-hop-ilb fw-trust-ilb (10.0.1.50)`
- `10.20.0.0/16 -> next-hop-ilb fw-trust-ilb (10.0.1.50)`

Because VPC peering is non-transitive, Spoke A does not learn Spoke B's `/24` subnet directly — it follows the imported `10.20.0.0/16` custom route to the **Trust ILB (`10.0.1.50`)**. The packet arrives on the NVA's Trust interface (`nic1`), is inspected, and hairpins back out `nic1` into Hub Trust VPC, where the more-specific `/24` peered subnet route (`10.20.1.0/24`) delivers it directly to Spoke B without looping.

- **Symmetric Hashing on a Single Trust ILB:** Internal Passthrough NLBs used as route next hops created on or after **June 22, 2021** use **symmetric hashing** in GCP, so forward and return packets of the same east-west flow hash to the same NVA on that single Trust ILB.
- **When east-west drops can still happen:** Legacy forwarding rules created before June 22, 2021, Active/Active backend health-check flaps, or designs that intentionally split private workloads across two separate *private* security-zone VPCs (such as Prod/Trust and DMZ/App — never Untrust).

### 2. North-South Internet Egress (Private Spoke → Internet)

Spoke A sends Internet-bound traffic along the imported default route `0.0.0.0/0` (priority `100`, beating the default Internet gateway priority `1000`) → **Trust ILB (`10.0.1.50`)** → NVA `nic1` (Trust) → inspected & NATed out `nic0` (Untrust) → **Cloud NAT** on Hub Untrust VPC → Internet.

### 3. North-South Internet Ingress — The Real Two-LB Asymmetry Trap!

Inbound traffic from the Internet enters through **two independent load balancers**:
1. **Forward path:** Internet client → **External Passthrough NLB on Untrust** → hashes to **NVA-1** (`nic0` Untrust → `nic1` Trust) → DNAT to `vm-a` (`10.10.1.10`).
2. **Return path:** `vm-a` replies to the Internet client's public IP, matching `0.0.0.0/0` → **Trust Internal Passthrough NLB (`10.0.1.50`)**.
3. **The Trap:** Because the **External Passthrough NLB on Untrust** and the **Internal Passthrough NLB on Trust** are two completely independent load balancers with independent hashes, in Active/Active mode without SNAT or session sync the Trust ILB can hash the return `SYN-ACK` to **NVA-2**. NVA-2 has no session state for that flow, classifies it as `INVALID`, and drops it (`nva-2-INVALID`).

---

## The Three Real Fixes in GCP

| Fix | Configuration in This Lab | How It Works | Trade-Off |
| --- | --- | --- | --- |
| **1. Active/Standby Failover** *(default)* | `nva_ha_mode = "active_standby"` | `NVA-1` is primary and `NVA-2` is `failover = true` (`failover_ratio = 0.0`) on **both** the Trust ILB and the Untrust External NLB. | Symmetric, no Trust-side SNAT (original client IP preserved), single-NVA active throughput. |
| **2. Trust-NIC SNAT for Ingress** | `nva_ha_mode = "active_active"`, `enable_trust_snat = true` | NVA translates ingress source IP to its own Trust NIC IP (`10.0.1.11` or `10.0.1.12`), so `vm-a` replies directly to that NVA and bypasses the Trust ILB on return. | Active/Active throughput, always symmetric; loses client IP at L3 (preserve at L7 with `X-Forwarded-For` or Proxy Protocol). |
| **3. Active/Active + Session Sync** | `nva_ha_mode = "active_active"`, `enable_sync_vpc = true` | Dedicated **Hub Sync VPC** (`10.0.3.0/24`, `nic2`) carries `conntrackd` or firewall vendor HA state sync (FortiGate FGSP, Palo Alto HA3) so either NVA can forward the return packet. | Active/Active throughput + original client IP preserved; requires vendor HA sync configuration. |

---

## Quick Start

```bash
cp terraform.tfvars.example terraform.tfvars
# Edit terraform.tfvars and set project_id

terraform init
terraform plan
terraform apply
```

To reproduce the North-South two-LB ingress asymmetry drop on purpose:

```bash
terraform apply -var="nva_ha_mode=active_active" -var="enable_trust_snat=false" -var="enable_sync_vpc=false"
```

Then curl the `untrust_ext_nlb_ip` output from your workstation and watch `dmesg` / `/var/log/syslog` on `nva-2` for `nva-2-INVALID`.

When finished, destroy all lab resources to avoid ongoing charges:

```bash
terraform destroy
```
