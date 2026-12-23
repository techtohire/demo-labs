# AWS GWLB + Palo Alto VM-Series Overlay Routing Lab

Illustrative Terraform reference lab accompanying the **Network Technician** animated lesson on AWS Gateway Load Balancer (GWLB) with Palo Alto VM-Series Overlay Routing (multi-spoke east-west, centralized egress, and Spoke IGW edge-associated ingress).

## What This Lab Deploys
- **Security VPC (`10.100.0.0/16`)**: GWLB, GENEVE (UDP 6081) target group, VPC Endpoint Service, Security VPC IGW, and a VM-Series instance with `mgmt-interface-swap=enable`, `source_dest_check = false` on dataplane ENIs, and untrust Elastic IP.
- **Spoke VPCs A (`10.10.0.0/16`), B (`10.20.0.0/16`) and C (`10.30.0.0/16`)**, each with its **own GWLB endpoint** (`vpce-spoke-a`, `vpce-spoke-b`, `vpce-spoke-c`) and separate Workload, GWLBe, and TGW Attachment subnets. For every spoke:
  - Workload RT steers `0.0.0.0/0` and both peer spoke CIDRs to that spoke's local GWLBe
  - GWLBe RT (consulted after the firewall returns the packet to the originating endpoint) sends peer spoke CIDRs to the Transit Gateway underlay; Spoke A's GWLBe RT also sends `0.0.0.0/0` to the Spoke A IGW for ingress return traffic
  - TGW Attachment RT steers traffic arriving from the TGW for the spoke's workload subnet to that spoke's local GWLBe, so east-west traffic is inspected in the source spoke **and again** in the destination spoke (double inspection, possibly on different firewalls because GWLB hashes each endpoint independently)
- **Spoke A IGW Edge-Associated Route Table** redirecting inbound `10.10.1.0/24` to `vpce-spoke-a`.
- **Transit Gateway Underlay** for symmetric spoke-to-spoke east-west connectivity.

## Required PAN-OS Configuration (After Boot)
1. Enable overlay routing (if not bootstrapped):
   ```
   request plugins vm_series aws gwlb overlay-routing enable yes
   ```
2. Optionally associate each spoke endpoint ID with a subinterface, for example Spoke A on `ethernet1/1.101`, Spoke B on `ethernet1/1.102`, Spoke C on `ethernet1/1.103` (VLAN tag 1–4094 required by syntax, not used on AWS wire):
   ```
   request plugins vm_series aws gwlb associate vpc-endpoint <vpce-spoke-a-id> interface ethernet1/1.101
   ```
3. **Trust (`ethernet1/1`)**: Layer 3, DHCP Client, **uncheck** *Automatically create default route*.
4. **Untrust (`ethernet1/2`)**: Layer 3, zone `untrust`, DHCP Client, **check** *Automatically create default route*.
5. **Virtual Router**: Add `ethernet1/1`, `ethernet1/1.101`, `ethernet1/2`; add static route `10.0.0.0/8` → `ethernet1/1` via trust subnet gateway.
6. **NAT Policy**: DIPP Source NAT (Source Zone: any → Dest Zone: `untrust` → Interface Address `ethernet1/2`).
7. **Security Policy**: Allow spoke zones → `untrust` (egress) and spoke zones → spoke zones (same-parent east-west & ingress).

## Validation
```bash
terraform init -backend=false
terraform validate
```

> **Note:** Replace `var.vmseries_ami_id` with your subscribed Palo Alto Networks VM-Series Marketplace AMI ID (PAN-OS 10.0.5+) and `var.mgmt_allowed_cidr` with your own admin `/32` before running `terraform apply`.
