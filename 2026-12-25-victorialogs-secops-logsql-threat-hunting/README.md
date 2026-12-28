# VictoriaLogs v1.57.0 — Air-Gapped SecOps Ingestion & LogsQL Threat-Hunting Lab (GNS3)

- **Upstream Repository:** [VictoriaMetrics/VictoriaLogs](https://github.com/VictoriaMetrics/VictoriaLogs) (`2,682★` at discovery, `v1.57.0` static Linux binary)
- **Category:** Security Operations (SecOps)
- **GNS3 Project:** `ag-demo-victorialogs-secops-logsql-threat-hunting`

## Overview & Learning Objectives
Traditional Elasticsearch clusters consume gigabytes of JVM RAM before indexing a single security log. **VictoriaLogs** delivers a zero-dependency single-binary structured log database with an ultra-fast **LogsQL** query language that runs effortlessly on tiny Alpine nodes while indexing high-cardinality security events! In this 3-zone routed GNS3 SecOps lab, you will:
1. Deploy an air-gapped **VictoriaLogs v1.57.0** SIEM node (`10.32.10.10:9428`, `OOB-NAT eth1=down`).
2. Enforce perimeter isolation on `Edge-FRR-FW` (`iptables-nft`) blocking direct `Attacker-WAN -> SOC:9428` tampering.
3. Launch a live 3-stage routed attack (`T1046` firewall drops, `T1110` 18x `/api/login` brute-force `401`, `T1190` 12x SQLi/traversal WAF `403` + normal `200 OK` traffic) streaming structured NDJSON from BOTH `Edge-FRR-FW` and `DMZ-App-GW` into VictoriaLogs.
4. Hunt across both sensors using live **LogsQL** (`mitre_id:in(T1046,T1110,T1190) | stats by (mitre_id, service, src_ip) count() as events`), verify indexed schema fields, and archive the wire ingestion PCAP!

## Topology
![Topology](gns3/topology.png)

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** `File -> Import portable project` -> `gns3/victorialogs-secops-logsql-threat-hunting.gns3project`
- **Option B (Automated REST API Build):**
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Cleanup
Run `python3 scripts/verify.py` and confirm `SUMMARY: 6/6 CHECKS PASSED`. Real outputs are written to `captures/verify-output.txt`, `captures/logsql-mitre-summary.jsonl`, `captures/logsql-triage-report.json`, and `captures/victorialogs-secops-ingest.pcap`. Stop all nodes and close the GNS3 project when finished.
