# Prometheus Alertmanager v0.35.1 — Air-Gapped SecOps Routing, Inhibition & Silencing Lab (GNS3)

- **Upstream Repository:** [prometheus/alertmanager](https://github.com/prometheus/alertmanager) (`8,768★` at discovery, `v0.35.1` static Linux binaries)
- **Category:** Security Operations (SecOps)
- **GNS3 Project:** `ag-demo-alertmanager-secops-routing-inhibit-silence`

## Overview & Learning Objectives
Alert fatigue kills SOC response speed: when an active intrusion triggers 50 duplicate alerts and secondary warning noise simultaneously, analysts miss the root-cause P0 incident. **Prometheus Alertmanager** (`prometheus/alertmanager`, 8,768★) solves this with deterministic grouping, severity-based routing, anti-storm **inhibition rules**, and dynamic **maintenance-window silences**! In this 3-zone routed GNS3 SecOps lab, you will:
1. Deploy an air-gapped **Alertmanager v0.35.1** (`:9093`) + `amtool` node (`OOB-NAT eth1=down`) behind `Edge-FRR-FW` (blocking direct `Alert-Sensor -> Pager` bypasses).
2. Fire `3x` duplicate P0 `severity=critical` (`zone=dmz`) alerts + `1x` `severity=warning` (`zone=core`) alert and verify grouping into **1 P0 webhook (`:9101`)** and **1 Triage webhook (`:9102`)**.
3. Prove live **anti-alert-storm inhibition**: firing `DMZPortScanNoise` (`severity=warning`, `zone=dmz`) while the critical DMZ incident is active automatically inhibits the warning (`inhibitedBy` set, 0 spam webhooks sent!).
4. Create a live maintenance-window **silence** via `POST /api/v2/silences` (`service=patch-host`), verify `PatchHostReboot` is silenced cleanly (`silencedBy` matched, 0 noise), and archive the wire PCAP + `amtool` audit!

## Topology
![Topology](gns3/topology.png)

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** `File -> Import portable project` -> `gns3/alertmanager-secops-routing-inhibit-silence.gns3project`
- **Option B (Automated REST API Build):**
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Cleanup
Run `python3 scripts/verify.py` and confirm `SUMMARY: 6/6 CHECKS PASSED`. Real outputs are written to `captures/verify-output.txt`, `captures/p0-pager-webhooks.jsonl`, `captures/triage-webhooks.jsonl`, `captures/amtool-alerts.txt`, `captures/alertmanager-audit.json`, and `captures/alertmanager-secops-routing.pcap`. Stop all nodes and close the GNS3 project when finished.
