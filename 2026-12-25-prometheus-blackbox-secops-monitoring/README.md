# Prometheus v3.17.0 + Blackbox Exporter v0.30.0 SecOps Network SLA Monitoring Lab in GNS3

- **Featured Open-Source Projects:** [prometheus/prometheus](https://github.com/prometheus/prometheus) (**68,444★**) & [prometheus/blackbox_exporter](https://github.com/prometheus/blackbox_exporter) (**6,015★**)
- **Category:** Security Operations (SecOps)
- **Date:** 2026-12-25
- **GNS3 Project Name:** `ag-demo-prometheus-blackbox-secops-monitoring`

## Overview & Learning Objectives

Proactive Security Operations and Network Operations teams rely on continuous synthetic probing to detect silent outages, firewall misconfigurations, and broken routing paths in seconds. In this hands-on GNS3 lab, you deploy **Prometheus v3.17.0** and **Blackbox Exporter v0.30.0** over a multi-segment **OSPF Area 0** enterprise network:
- Monitor three live synthetic SLA probes across routed segments: DMZ HTTP `2xx` (`http://172.16.160.10:8080/health`), DMZ TCP connect (`172.16.160.10:8080`), and remote Branch ICMP reachability (`172.16.161.10`).
- Validate configs with `promtool check config` and verify a clean healthy baseline (`probe_success == 1` across all 3 jobs, `0` firing alerts).
- Inject two simultaneous live network/service faults (stopping `DMZ-App` HTTP + shutting `Branch-FRR eth1`) and verify Prometheus PromQL alerting rules fire BOTH `DMZEndpointDown` and `BranchLinkUnreachable` (`state == firing`).
- Remediate both faults live and verify automated alert resolution back to `probe_success == 1` and `0` firing alerts, backed by live PCAP wire evidence.

## Lab Topology

![Prometheus + Blackbox SecOps Monitoring Topology](gns3/topology.png)

## Replication Paths

### Option A: Import the Portable GNS3 Project
1. In GNS3, select **File → Import portable project** and open `gns3/prometheus-blackbox-secops-monitoring.gns3project`.
2. Start all nodes and run `python3 scripts/deploy_lab.py` then `python3 scripts/verify.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/deploy_lab.py
python3 scripts/verify.py
```

## Cleanup

Stop all nodes and close the GNS3 project (`ag-demo-prometheus-blackbox-secops-monitoring`) when finished.
