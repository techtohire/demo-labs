# Owloops/updo v0.6.3 Dual-AS FRR eBGP Multi-Target Uptime & Webhook Alerting Lab

Watch the demo: https://www.youtube.com/watch?v=gjpQdI01LyY

## Overview

GNS3 Live Masterclass #257 — Arista cEOS ↔ Cisco IOSv + Updo + Gatus Status UI

Hands-on GNS3 live lab walkthrough covering Network Monitoring with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/Owloops/updo

The lab deploys updo v0.6.3 in a NOC monitoring LAN probing three application endpoints across a dual-AS FRR eBGP link (AS 65581 ↔ AS 65582), catches an HTTP 503 fault and silent body corruption via body assertions, and delivers authenticated outage and recovery webhooks, with status shown in the Gatus UI.

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — app-cluster.py, core-cisco-ios.cfg, core-frr-bgp.conf, edge-arista-as65581.eos, edge-frr-bgp.conf, edge-frr-fw.sh, gatus-config.yaml, updo-targets.toml, webhook-sink.py
- `gns3/` — topology.json, topology.png, topology.svg, updo-ebgp-multi-target-uptime-alerting-lab.gns3, updo-ebgp-multi-target-uptime-alerting-lab.gns3project
- `demo-walkthrough.md` — the step-by-step lab walkthrough
- `updo-ebgp-multi-target-uptime-alerting-lab-chapters.txt` — video chapters
- `updo-ebgp-multi-target-uptime-alerting-lab-youtube-description.txt` — the video description text

These files accompany the video on the Network Technician channel.
