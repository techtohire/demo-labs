# Headscale v0.29.9 Self-Hosted Mesh Control Plane, HuJSON ACLs & Perimeter Shield Lab (GNS3)

- **Featured GitHub Project:** [juanfont/headscale](https://github.com/juanfont/headscale) (**47,378★**, open-source self-hosted Tailscale WireGuard control server, `v0.29.9`)
- **Category:** Network Security
- **GNS3 Project:** `ag-demo-headscale-mesh-control-plane-acl-shield`

## Overview & Learning Objectives

Running a self-hosted WireGuard mesh coordination server gives organizations complete sovereign control over node identity, Noise keys, and zero-trust tag ACLs — provided internal gRPC and metrics surfaces stay shielded from untrusted networks. In this 3-zone air-gapped GNS3 lab, you will:

1. Deploy **Headscale `v0.29.9`** in air-gapped single-binary SQLite mode (`172.16.75.10`) exposing its Noise/REST control plane (`:8080`), Prometheus metrics (`:9090`), and gRPC admin port (`:50443`).
2. Enforce perimeter isolation on `Edge-FRR-FW` (`iptables-nft FORWARD DROP`) blocking `WAN-Untrusted` (`10.75.30.10`) from `:9090` and `:50443` while proving unauthenticated WAN calls to `/api/v1/user` receive **`HTTP 401 Unauthorized`**.
3. Authenticate from `Corp-Admin` (`10.75.10.10`) with a scoped Headscale Bearer API key to list tailnet users (`netops`, `secops`), mint an expiring **ephemeral pre-auth key**, inspect the live **HuJSON tag ACL policy** (`tag:netops -> tag:routers:22`), and scrape `headscale_*` Prometheus metrics.
4. Capture real `:8080` and `:9090` control-plane wire packets into `captures/headscale-control-plane.pcap`.

## Topology

![Headscale Control Plane & ACL Shield Topology](gns3/topology.png)

## Replication Paths

### Option A: Import Portable GNS3 Project
1. **File -> Import portable project** -> `gns3/headscale-mesh-control-plane-acl-shield.gns3project`.
2. Start nodes and run `python3 scripts/setup_lab.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Cleanup

Stop all nodes and close the GNS3 project after verification.
