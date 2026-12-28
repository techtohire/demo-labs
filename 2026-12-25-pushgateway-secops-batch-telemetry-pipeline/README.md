# Prometheus Pushgateway SecOps Batch Telemetry & Stale-Metric Hygiene Lab

- **Featured Open-Source Project:** [prometheus/pushgateway](https://github.com/prometheus/pushgateway) (**3,378 stars**, `v1.11.4`)
- **Category:** Security Operations (SecOps)
- **Lab Architecture:** 4-node, 3-zone air-gapped GNS3 topology (`SecOps-Batch-Runner` & `WAN-Untrusted` → `Edge-FRR-FW` → `SOC-Pushgateway`)

## Overview & Learning Objectives

[Prometheus Pushgateway](https://github.com/prometheus/pushgateway) (3,378+ stars on GitHub) enables ephemeral, short-lived SecOps batch jobs (CIS benchmark compliance scans, TLS certificate expiry checks, nightly vulnerability sweeps) to push Prometheus gauges before exiting. Because Pushgateway exposes an unauthenticated HTTP endpoint (`:9091`) by default and retains pushed groups until explicitly deleted, production SecOps deployments must enforce strict firewall isolation against metric poisoning AND automated stale-job `DELETE` hygiene.

In this hands-on GNS3 lab you will:
1. Block untrusted WAN metric-poisoning attempts (`PUT /metrics/job/spoofed`) at `Edge-FRR-FW` while permitting strictly `SecOps-Batch-Runner` (`10.57.10.10`) to reach `SOC-Pushgateway:9091`.
2. Push baseline CIS & TLS certificate expiry metrics via `configs/push_cis_audit.sh` (`cis_failed=3`, `cert_days=42`), then push an urgent compliance spike (`3 → 9` failures, `42 → 5` days remaining) proving atomic group updates.
3. Verify independent multi-job grouping (`cis_audit` + `vuln_sweep`) via `/api/v1/metrics` JSON, execute stale-metric hygiene via `HTTP DELETE` (`202 Accepted`), and inspect live `:9091` traffic in `captures/pushgateway-secops.pcap`.

## Topology Diagram

![Prometheus Pushgateway SecOps Batch Telemetry Lab Topology](gns3/topology.png)

## Replication Paths

### Option A — Import Portable GNS3 Project
Import `gns3/pushgateway-secops-batch-telemetry-pipeline.gns3project` in GNS3, then run:
```bash
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

### Option B — Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py | tee captures/verify-output.txt
```

## Cleanup
Stop all nodes and close `ag-demo-pushgateway-secops-batch-telemetry-pipeline` in GNS3 when finished.
