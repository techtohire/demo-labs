# ProjectDiscovery httpx v1.13.1 Routed DMZ Attack-Surface Discovery & Hardening Audit Lab in GNS3

- **Featured Open-Source Project:** [projectdiscovery/httpx](https://github.com/projectdiscovery/httpx) (**10,784★** on GitHub at discovery, actively maintained Go HTTP security prober, v1.13.1)
- **Category:** Open-Source Security Tools
- **Date:** 2026-12-25
- **GNS3 Project Name:** `ag-demo-httpx-dmz-attack-surface-audit`

## Overview & Learning Objectives

Shadow HTTP services, forgotten legacy admin portals (`Apache/2.4.49`), internal Swagger docs (`:8080`), and exposed Prometheus debug endpoints (`:9090`) are among the fastest ways external attackers breach enterprise DMZs. **ProjectDiscovery `httpx`** automates high-speed HTTP probing, status/title/server/technology fingerprinting, and TLS certificate extraction (`-tls-grab`) across routed networks.

In this hands-on GNS3 lab, you run `httpx v1.13.1` from an external WAN recon host across an **OSPF Area 0** perimeter (`Edge-FRR` + **Cisco IOSv 15.9.3-M12 QEMU** `Core-IOSv`) targeting a 4-service DMZ server (`172.16.150.10`):
- **Pre-Hardening Audit:** Discover all 4 exposed DMZ ports (`:80`, `:8080`, `:8443`, `:9090`) with structured JSON telemetry (`-sc -title -server -td -cl -tls-grab -json`).
- **TLS Certificate Fingerprinting:** Extract exact X.509 `CN=dmz-portal.corp.example` and Subject Alternative Names directly from `:8443`.
- **Live Perimeter Hardening:** Apply `Edge-FRR` `nftables` policy permitting ONLY hardened HTTPS (`:8443`) while dropping & counting shadow ports `{80, 8080, 9090}`.
- **Post-Hardening Re-Audit:** Prove a **75% attack-surface reduction (4 → 1 port)** via `httpx` JSON diff, kernel `nftables` drop counters, and live PCAP wire evidence.

## Lab Topology

![ProjectDiscovery httpx DMZ Audit Topology](gns3/topology.png)

## Replication Paths

### Option A: Import the Portable GNS3 Project
1. In GNS3, select **File → Import portable project** and open `gns3/httpx-dmz-attack-surface-audit.gns3project`.
2. Start all nodes and run `python3 scripts/deploy_lab.py` then `python3 scripts/verify.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/deploy_lab.py
python3 scripts/verify.py
```

## Cleanup

Stop all nodes and close the GNS3 project (`ag-demo-httpx-dmz-attack-surface-audit`) when finished.
