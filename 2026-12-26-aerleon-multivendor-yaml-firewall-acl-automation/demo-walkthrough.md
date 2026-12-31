# Live Demo Walkthrough: Aerleon Multi-Vendor YAML Firewall ACL Automation

## Intro & Viewer Resources
Welcome to this live GNS3 Network Automation lab featuring Aerleon! Before we compile one YAML security policy into iptables, Cisco IOS, and nftables and push it live to our perimeter firewall, be sure to check out our networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Recording Flow
1. **Architecture (`gns3/topology.png`):** Walk through `NetOps-Aerleon` (`10.138.10.10`), `Edge-FRR-FW`, `App-Enclave-Host` (`172.16.138.20`), and `WAN-Attacker` (`198.51.100.20`).
2. **YAML Policy-as-Code (`configs/def/` & `configs/pol/`):** Show how ONE YAML file targets `iptables`, `cisco`, and `nftables` simultaneously.
3. **Compile & Enforce v1 (`T1`–`T3`):** Run `aclgen` on `edge-fw-v1.yaml`, inspect all 3 outputs, push to `Edge-FRR-FW`, and prove `:8080` passes while `:8443`, `:22`, and WAN are dropped.
4. **GitOps v2 Update & Multi-Vendor Parity (`T4`–`T6`):** Compile & push `edge-fw-v2.yaml` adding HTTPS `:8443`, verify `:8443` opens immediately while `:22` & WAN remain blocked, verify Cisco IOS/nftables parity, and inspect `captures/aerleon-app-enclave.pcap` showing zero SSH and zero WAN packets.

## Outro & Next Steps
Thanks for watching this hands-on Aerleon multi-vendor firewall automation lab in GNS3! To master GitOps network automation, BGP, and enterprise firewalls, explore our Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
