# CoreDNS v1.15.0 GitOps Split-Horizon DNS, Zero-Restart Zone Hot-Reload & Prometheus Metrics Lab

- **Upstream GitHub Repository:** [coredns/coredns](https://github.com/coredns/coredns) (14,540★, `v1.15.0`, CNCF Graduated)
- **Category:** Network Automation
- **GNS3 Project:** `ag-demo-coredns-gitops-split-horizon-dns`

## Overview
Deploy **CoreDNS v1.15.0** across a 3-zone routed GNS3 topology (`CoreDNS-Srv` ↔ `Core-FRR` ↔ `Internal-Host` & `External-Host`):
1. **Split-Horizon Views (`view internal` vs. `view external`):** Return `172.16.220.50` to internal corporate hosts (`172.16.220.0/24`) and DMZ VIP `10.220.20.50` to external WAN clients (`198.51.100.0/24`) for the exact same hostname `app.corp.example`.
2. **Weighted SRV & TXT Service Discovery:** Resolve `_https._tcp.api.corp.example` (60/40 blue/green weights) and `_policy.corp.example`.
3. **Zero-Restart GitOps Zone Hot-Reload (`reload 2s`):** Bump SOA serial & switch `app.corp.example` to `172.16.220.99` with ZERO CoreDNS restarts (same PID!).
4. **Built-In Prometheus Metrics (`:9153/metrics`)** & live routed UDP/53 wire PCAP!

![Topology](gns3/topology.png)

## Replication Paths
- **Option A:** Import `gns3/coredns-gitops-split-horizon-dns.gns3project` in GNS3, start nodes, run `scripts/deploy_lab.py` & `scripts/verify.py`.
- **Option B:** `python3 scripts/build_gns3_lab.py && python3 scripts/deploy_lab.py && python3 scripts/verify.py`
