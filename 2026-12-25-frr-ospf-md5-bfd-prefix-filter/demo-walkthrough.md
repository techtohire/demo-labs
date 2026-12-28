# Demo Walkthrough — FRRouting OSPF MD5 Auth, BFD Sub-Second Failover & Prefix-List Filtering Lab

## Opening & CTA
Welcome to Network Technician! Before we build and verify a live 4-router FRRouting diamond fabric with OSPF MD5 authentication, BFD 300ms sub-second failover, and RIB prefix-list route filtering in GNS3, check out our full structured networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and resources.

## Step-by-Step Live Walkthrough
1. **Diamond Fabric Topology:** Review `gns3/topology.png` showing `R1-Branch`, `R2-Core-Primary` (cost 10), `R3-Core-Backup` (cost 100), and `R4-DC-Edge` enforcing `OSPF-RIB-FILTER`.
2. **FRR Config Deep Dive:** Walk through `configs/r1-branch.conf` through `configs/r4-dc-edge.conf` highlighting `area 0 authentication message-digest`, `bfd profile fast-failover`, and `ip protocol ospf route-map OSPF-RIB-FILTER`.
3. **Provision & Air-Gap:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py`.
4. **Live Verification (`6/6 PASS`):** Run `python3 scripts/verify.py`:
   - 2/2 OSPF MD5 Full + 2/2 BFD Up
   - Primary cost-10 preference via `172.16.46.2`
   - Secret `10.46.100.0/24` filtered out of `R4` RIB while corp `10.46.10.0/24` installs
   - Rogue MD5 key rejected & valid key restored
   - Sub-second BFD failover `172.16.46.2 -> 172.16.46.6` & automatic recovery
   - Wire PCAP (`captures/frr-ospf-bfd.pcap`) proving OSPFv2 MD5 + BFD UDP/3784 on the link.

## Closing & CTA
Thank you for watching! Replicate this lab locally using `gns3/frr-ospf-md5-bfd-prefix-filter.gns3project` or `scripts/build_gns3_lab.py`. Explore our full hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more engineering guides!
