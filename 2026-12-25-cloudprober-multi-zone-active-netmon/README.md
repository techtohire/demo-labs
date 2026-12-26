# Cloudprober v0.14.7 Multi-Zone Active Synthetic Network Monitoring in GNS3

- **Featured Open-Source Project:** [`cloudprober/cloudprober`](https://github.com/cloudprober/cloudprober) (**725★**, `v0.14.7`, active synthetic network monitoring software originally created at Google)
- **Category:** Network Monitoring
- **YouTube Channel Validation:** Verified 0 prior videos on `https://www.youtube.com/@networktechnician1141`
- **GNS3 Project:** `ag-demo-cloudprober-multi-zone-active-netmon`

## Overview & Learning Objectives
Passive logs and device CPU graphs rarely catch silent dataplane failures before customers do. Active synthetic probing tests the real routed path end-to-end every second. In this 5-node + L2 switch GNS3 lab, you will:

1. Isolate both `Cloudprober-Monitor` (`10.89.10.10:9313`) and the App DMZ (`172.16.89.10/.20:8080`) behind `Edge-FRR-FW` (`iptables-nft` default-drop `FORWARD`), dropping `WAN-Scanner` (`10.89.30.10`) cold.
2. Run **`cloudprober v0.14.7`** with simultaneous HTTP (`app_service_a_http`, `app_service_b_http`) and TCP (`app_service_b_tcp`) probes exporting Prometheus metrics (`cloudprober_total`, `cloudprober_success`, `cloudprober_latency`) on `:9313/metrics`.
3. Verify 100% baseline health across both services, inject a live outage on `App-Service-B`, prove Cloudprober immediately surfaces failures while `App-Service-A` remains 100% green, restore `App-Service-B` to prove automatic recovery, and verify live routed probes in `captures/cloudprober-netmon.pcap`.

## Topology
![Cloudprober Multi-Zone Active Network Monitoring Topology](gns3/topology.png)

## Replication Paths
### Option A: Import Portable GNS3 Project
Import [`gns3/cloudprober-multi-zone-active-netmon.gns3project`](gns3/cloudprober-multi-zone-active-netmon.gns3project) in GNS3, start nodes, and run `python3 scripts/setup_lab.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Cleanup
Stop all nodes and close `ag-demo-cloudprober-multi-zone-active-netmon` in GNS3 when finished.
