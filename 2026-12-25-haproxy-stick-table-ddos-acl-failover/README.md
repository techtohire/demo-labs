# HAProxy L7 Edge Defense: Stick-Table Per-IP DDoS Rate Limit, ACLs & Live Failover

Watch the demo: https://www.youtube.com/watch?v=XP3C6gvbzbo

## Overview

Build a 6-node routed Layer 7 edge defense lab LIVE in GNS3 using HAProxy (7,086★)! Watch the real live installation, block direct backend bypasses at Edge-FRR-FW, reject /admin, /.env & SQLi probes with HTTP 403, rate-limit HTTP flooders surgically per source IP (HTTP 429) while benign users stay 200 OK, and watch Backend-A turn RED/DOWN live inside the REAL HAProxy Stats Web GUI (:8404/stats) in Google Chrome during automatic failover!

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — backend_app.py, haproxy.cfg
- `gns3/` — haproxy-stick-table-ddos-acl-failover.gns3, haproxy-stick-table-ddos-acl-failover.gns3project, topology.json, topology.png, topology.svg
- `demo-walkthrough.md`
- `haproxy-stick-table-ddos-acl-failover-chapters.txt`
- `haproxy-stick-table-ddos-acl-failover-youtube-description.txt`

These files accompany the video on the Network Technician channel.
