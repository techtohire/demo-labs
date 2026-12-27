# Grafana Loki v3.7.11 SecOps LogQL Ingestion & Automated Ruler Alerting Lab

- **Upstream GitHub Repository:** [grafana/loki](https://github.com/grafana/loki) (29,685★, `v3.7.11`)
- **Category:** Security Operations (SecOps)
- **GNS3 Project:** `ag-demo-loki-secops-logql-alerting`

## Overview
Deploy **Grafana Loki v3.7.11** (TSDB v13 + embedded LogQL **Ruler**) in a 3-zone routed GNS3 topology (`SOC-Loki` ↔ `Core-FRR` ↔ `DMZ-App` & `WAN-Attacker`). Stream live JSON security events across `Core-FRR` via `/loki/api/v1/push`, replay 25 credential-stuffing `401` attacks + 10 SQL injection `403` probes, aggregate exact counts via LogQL JSON pipeline queries, and watch Loki Ruler automatically fire BOTH `AuthBruteForceSpike` (MITRE T1110) and `SQLiProbeBurst` (MITRE T1190)!

![Topology](gns3/topology.png)

## Replication Paths
- **Option A:** Import `gns3/loki-secops-logql-alerting.gns3project` in GNS3, start nodes, run `scripts/deploy_lab.py` & `scripts/verify.py`.
- **Option B:** `python3 scripts/build_gns3_lab.py && python3 scripts/deploy_lab.py && python3 scripts/verify.py`
