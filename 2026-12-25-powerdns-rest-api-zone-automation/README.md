# PowerDNS Authoritative REST API Zone Automation & AXFR ACL Lab

Watch the demo: https://www.youtube.com/watch?v=vHvU1HPihto

## Overview

Celebrate our 50th GNS3 masterclass by building a live-internet 3-zone DNS automation lab featuring PowerDNS/pdns (4,558★), Prometheus v3.2.1, and Grafana OSS v11.5.2! Watch real un-doctored GNS3 consoles install all three products live over GNS3 NAT, shield REST API :8081 on Edge-FRR-FW, automate corp.lab. zone creation (HTTP 201) & live blue/green PATCH cutover (.100 -> .200 + canary .201), explore ALL THREE Web GUIs in Google Chrome (PowerDNS :8081, Prometheus :9090, Grafana :3000), prove strict AXFR ACL enforcement, and test your knowledge with a 3-question Quiz!

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — pdns-schema.sql, pdns.conf
- `gns3/` — powerdns-rest-api-zone-automation.gns3, powerdns-rest-api-zone-automation.gns3project, topology.json, topology.png, topology.svg
- `README.md` (this file)
- `demo-walkthrough.md`
- `powerdns-rest-api-zone-automation-chapters.txt`
- `powerdns-rest-api-zone-automation-youtube-description.txt`

These files accompany the video on the Network Technician channel.
