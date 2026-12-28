# Keepalived VRRP HA Gateway Failover, Health Tracking & Preemption Lab

Watch the demo: https://www.youtube.com/watch?v=O_gPOoGZL_k

Keepalived VRRP HA Gateway Failover + Prometheus v3.2.1 + Grafana OSS v11.5.2 Masterclass (Live Real-Screen GNS3 Lab #38!)

Watch real, un-doctored GNS3 device screens and real Google Chrome Web GUIs as we install Keepalived, Prometheus v3.2.1 (:9090), and Grafana OSS v11.5.2 (:3000) live from the internet! Trigger a live vrrp_script uplink fault dropping GW-Primary priority 150 -> 90, watch GW-Backup promote to MASTER & claim VIP 10.38.10.1 via Gratuitous ARP, tour real Prometheus & Grafana VRRP failover dashboards in Chrome, verify LAN-Host MAC shift & automatic preemption, and test yourself with a 3-question Quiz!

Upstream open-source project: https://github.com/acassen/keepalived

## Contents

- scripts/ — build_gns3_lab.py, setup_lab.py, verify.py
- configs/ — chk_uplink.sh, keepalived-backup.conf, keepalived-primary.conf, upstream_app.py, vrrp_notify.sh
- gns3/ — keepalived-vrrp-ha-gateway-failover.gns3, keepalived-vrrp-ha-gateway-failover.gns3project, topology.json, topology.png, topology.svg
- demo-walkthrough.md
- keepalived-vrrp-ha-gateway-failover-chapters.txt
- keepalived-vrrp-ha-gateway-failover-youtube-description.txt

These files accompany the video on the Network Technician channel.
