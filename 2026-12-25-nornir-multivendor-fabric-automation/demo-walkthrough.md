# Demo Walkthrough — Nornir v3.7.0 Concurrent 3-Vendor OSPF Automation

## Opening CTA
Welcome to Network Technician! Before we launch Nornir v3.7.0 across Cisco IOSv, Arista cEOS, and FRRouting simultaneously inside GNS3, check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering resources.

## Recording Flow
1. **3-Vendor Topology (`gns3/topology.png`):** Show isolated OOB management (`10.180.99.0/24`) vs. the OSPF Area 0 data plane (`Cisco-IOSv-R1` ↔ `Arista-cEOS-R2` ↔ `FRR-R3`).
2. **Nornir Inventory (`configs/config.yaml`, `hosts.yaml`, `groups.yaml`, `defaults.yaml`):** Highlight the `threaded` runner (`num_workers: 10`) and vendor platform abstraction.
3. **Vendor Jinja2 Templates (`configs/templates/*.j2`):** Show cross-vendor `ip ospf network point-to-point` and `ip ospf mtu-ignore` normalization.
4. **Live Parallel Execution (`scripts/verify.py`):** Show concurrent 3-vendor provisioning, OSPF FULL convergence across Cisco/Arista/FRR, Git config backup, live rogue drift injection (`192.0.2.99` & `Loopback99`), automated parallel drift detection, surgical remediation, QEMU `Cisco-IOSv-R1` console captures, and OOB SSH wire PCAP.

## Closing CTA
Replicate the entire lab using `gns3/nornir-multivendor-fabric-automation.gns3project` or `scripts/build_gns3_lab.py`. Be sure to explore our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!
