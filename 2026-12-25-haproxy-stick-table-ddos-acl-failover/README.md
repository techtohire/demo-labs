# HAProxy — L7 Edge Defense: Stick-Table Per-IP DDoS Rate Limit, ACLs & Live Failover (GNS3)

- **Upstream Repository:** [haproxy/haproxy](https://github.com/haproxy/haproxy) (`7,086★` at discovery)
- **Category:** Network Security
- **GNS3 Project:** `ag-demo-haproxy-stick-table-ddos-acl-failover`

## Overview & Learning Objectives
**HAProxy** (`haproxy/haproxy`, 7,086★) is the gold-standard open-source Layer 4/7 reverse proxy and edge defense engine. In this live 6-node routed GNS3 lab, you will:
1. Deploy an air-gapped **HAProxy** edge proxy (`172.16.37.10:80`, `:8404/stats;csv`, `OOB-NAT eth1=down`) behind `Edge-FRR-FW` blocking direct `Client-Attacker -> Backend-A/B` bypasses.
2. Verify clean round-robin balancing across `Backend-A` (`10.37.20.10:8080`) and `Backend-B` (`10.37.21.10:8080`).
3. Enforce L7 Security ACLs blocking `/admin`, `/.env`, and SQLi probes with **HTTP `403 Forbidden`**.
4. Prove surgical **per-IP stick-table DDoS rate limiting** (`sc_http_req_rate(0) gt 8`): flooding from attacker IP `10.37.30.10` returns **HTTP `429 Too Many Requests`** while benign user IP `10.37.30.20` simultaneously receives **HTTP `200 OK`**!
5. Crash `Backend-A` live and prove active `/health` check failover routes 100% of traffic cleanly to `Backend-B` (`backend-a=DOWN, backend-b=UP` in CSV stats + wire PCAP)!

## Topology
![Topology](gns3/topology.png)

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** `File -> Import portable project` -> `gns3/haproxy-stick-table-ddos-acl-failover.gns3project`
- **Option B (Automated REST API Build):**
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Cleanup
Run `python3 scripts/verify.py` and confirm `SUMMARY: 6/6 CHECKS PASSED`. Real outputs are written to `captures/verify-output.txt`, `captures/haproxy-stick-table.txt`, `captures/haproxy-stats.csv`, `captures/haproxy-audit.json`, and `captures/haproxy-edge-defense.pcap`. Stop all nodes and close the GNS3 project when finished.
