# GoAccess Real-Time Perimeter Access Log Security Forensics Lab (GNS3 Demo #51)

Build and verify a 100% air-gapped 3-zone SecOps web-log analytics lab in GNS3 using **[allinurl/goaccess](https://github.com/allinurl/goaccess)** (21,239★ on GitHub).

## Learning Objectives
- Isolate the GoAccess SOC analytics portal (`:8090`) behind `Edge-FRR-FW` so untrusted WAN hosts cannot access security dashboards while authorized `SOC-Analyst` pulls live HTML and JSON reports.
- Generate realistic routed WAN HTTP traffic (`20× 200 OK`, `15× 403 Forbidden` sensitive probes `/.env`, `/admin/config`, `/wp-login.php`, and `10× 404 Not Found` path scans `/backup.sql`, `/debug/pprof`) through `Edge-FRR-FW` into NGINX.
- Parse live Combined logs with GoAccess into interactive HTML (`report.html`) and structured JSON (`report.json`) attributing exact status breakdowns and scanner IP `10.51.30.10`.
- Capture real WAN `:80` and SOC `:8090` packets on `Edge-FRR-FW eth1`.

## Topology & IP Plan

![Topology](gns3/topology.png)

## Two Replication Paths
- **Option A:** Import `gns3/goaccess-secops-realtime-access-log-forensics.gns3project` in GNS3, then run `python3 scripts/setup_lab.py && python3 scripts/verify.py`.
- **Option B:** Run `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py && python3 scripts/verify.py`.

## Cleanup
Stop all nodes and close project `ag-demo-goaccess-secops-realtime-access-log-forensics` in GNS3 when finished.
