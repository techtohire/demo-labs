# ntfy v2.39.0 Air-Gapped SecOps Alert Bus & Least-Privilege RBAC Streaming (GNS3 Lab)

**Category:** Security Operations (SecOps)  
**Upstream Repository:** [binwiederhier/ntfy](https://github.com/binwiederhier/ntfy) (`36,340★` at discovery • release `v2.39.0`)  
**GNS3 Project Name:** `ag-demo-ntfy-airgapped-secops-alert-bus`

## Overview & Why ntfy Is Trending
[ntfy](https://github.com/binwiederhier/ntfy) (`36,340★`, actively maintained Go static binary) is one of the most popular self-hosted HTTP pub-sub push notification and incident-alerting buses on GitHub. For **air-gapped, classified, or sovereign on-prem SOC environments** that cannot route security incidents through cloud Slack/PagerDuty APIs, `ntfy` provides a single static binary with **fail-closed `deny-all` RBAC**, **separate `write-only` sensor tokens vs `read-only` analyst tokens**, **SQLite message persistence**, and **real-time NDJSON/SSE/WebSocket streaming**!

## Topology Diagram
![ntfy Air-Gapped SecOps Alert Bus GNS3 Topology](gns3/topology.png)

## Two Ways to Replicate

### Option A: Import Portable GNS3 Project
Import `gns3/ntfy-airgapped-secops-alert-bus.gns3project`, start all nodes, and run `python3 scripts/setup_lab.py`.

### Option B: Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py | tee captures/verify-output.txt
```
Expected summary: `SUMMARY: 6/6 CHECKS PASSED`.  
When done, stop all nodes and close `ag-demo-ntfy-airgapped-secops-alert-bus` in GNS3.
