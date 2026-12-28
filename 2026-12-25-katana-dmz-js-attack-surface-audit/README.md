# ProjectDiscovery Katana v1.9.0 Routed DMZ JS/API Attack-Surface Audit & Hardening (GNS3 Lab)

**Category:** Open-Source Security Tools  
**Upstream Repository:** [projectdiscovery/katana](https://github.com/projectdiscovery/katana) (`18,045★` at discovery • release `v1.9.0`)  
**GNS3 Project Name:** `ag-demo-katana-dmz-js-attack-surface-audit`

## Overview & Why Katana Is Trending
[ProjectDiscovery Katana](https://github.com/projectdiscovery/katana) (`18,045★`, actively updated daily) is a next-generation Go web crawling and spidering framework built specifically for AppSec, bug bounty, and continuous External Attack Surface Management (EASM). Unlike legacy HTML-only spiders, Katana's `-jc` (JavaScript endpoint parser) and `-kf all` (`robots.txt` + `sitemap.xml` parser) automatically extract hidden internal APIs, GraphQL debug endpoints, and OpenAPI schemas buried inside minified frontend JS bundles!

In this hands-on GNS3 lab, you run `katana v1.9.0` across a routed `Edge-FRR` perimeter against `DMZ-Portal` (`172.16.27.10:8080`) BEFORE hardening (catching **5/5 exposed internal/debug endpoints** in JSONL) and AFTER hardening (proving **0/5 leaks remain** and all 5 direct routes return `403 Forbidden` while public `/health` & `/docs` stay `200 OK`).

## Topology Diagram
![Katana DMZ Attack-Surface Audit GNS3 Topology](gns3/topology.png)

## IP Addressing & Interface Table

| Node | GNS3 Template | Interface | IP Address / Mask | Zone / Role |
|------|---------------|-----------|-------------------|-------------|
| `Recon-Katana` | `FRR - LabForge` | `eth0` | `10.27.10.10/24` | Katana `v1.9.0` AppSec scanner (gw `10.27.10.1`) |
| `Recon-Katana` | `FRR - LabForge` | `eth1` | DHCP (OOB-NAT) | Bootstrap download only (`DOWN` during tests) |
| `Edge-FRR` | `FRR - LabForge` | `eth0 / eth1` | `10.27.10.1`, `172.16.27.1` | Routed L3 perimeter + GNS3 wire PCAP tap |
| `DMZ-Portal` | `FRR - LabForge` | `eth0` | `172.16.27.10/24` | DMZ Corp Portal (`:8080`, vulnerable → hardened) |

## Two Ways to Replicate

### Option A: Import Portable GNS3 Project
Import `gns3/katana-dmz-js-attack-surface-audit.gns3project`, start all nodes, and run `python3 scripts/setup_lab.py`.

### Option B: Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py | tee captures/verify-output.txt
```
Expected summary: `SUMMARY: 6/6 CHECKS PASSED`.  
When done, stop all nodes and close `ag-demo-katana-dmz-js-attack-surface-audit` in GNS3.
