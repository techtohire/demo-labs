# osrg/gobgp v4.12.0 Programmatic BGP RTBH DDoS Mitigation & Self-Healing Lab

Watch the demo: https://www.youtube.com/watch?v=xaQUHSF0qR8

## Overview

Watch real, un-doctored GNS3 device screens and real Google Chrome Web GUIs as we install osrg/gobgp v4.12.0, Prometheus v3.2.1 (:9090), and Grafana OSS v11.5.2 (:3000) live from the internet! Peer GoBGP AS 65400 with FRRouting AS 65401, programmatically inject a surgical /32 RTBH blackhole tagged with community 65400:666, watch live RED RTBH status in Prometheus & Grafana, prove VIP .100 drops cleanly while sibling .10 stays 200 OK, trigger instant BGP withdrawal recovery, and test yourself with a 3-question Quiz!

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — frr-rtbh.conf, gobgpd.toml
- `gns3/` — gobgp-programmatic-rtbh-bgp-automation.gns3, gobgp-programmatic-rtbh-bgp-automation.gns3project, topology.json, topology.png, topology.svg
- `demo-walkthrough.md`
- `gobgp-programmatic-rtbh-bgp-automation-chapters.txt`
- `gobgp-programmatic-rtbh-bgp-automation-youtube-description.txt`

These files accompany the video on the Network Technician channel.
