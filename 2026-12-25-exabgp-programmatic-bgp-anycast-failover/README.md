# ExaBGP Programmatic BGP Anycast Health-Watchdog Failover Lab

Watch the demo: https://www.youtube.com/watch?v=IptJcfk5jmw

## Overview

ExaBGP Programmatic BGP Anycast Failover + Prometheus v3.2.1 + Grafana OSS v11.5.2 Masterclass (Live Real-Screen GNS3 Lab #42!)

Watch real, un-doctored GNS3 device screens and real Google Chrome Web GUIs as we install ExaBGP, Prometheus v3.2.1 (:9090), and Grafana OSS v11.5.2 (:3000) live from the internet! Peer dual Anycast edge nodes with FRRouting AS 65420, trigger a live health fault that withdraws 198.51.100.42/32 from Primary Edge-A, watch the live Edge-A -> Edge-B crossover in Prometheus & Grafana, prove zero-touch client continuity & automatic failback, and test yourself with a 3-question Quiz!

Upstream Open-Source Project:
- Exa-Networks/exabgp: https://github.com/Exa-Networks/exabgp

## Contents

- README.md
- demo-walkthrough.md
- exabgp-programmatic-bgp-anycast-failover-chapters.txt
- exabgp-programmatic-bgp-anycast-failover-youtube-description.txt
- configs/anycast_app.py
- configs/anycast_watchdog.py
- configs/exabgp-edge-a.conf
- configs/exabgp-edge-b.conf
- configs/frr-core.conf
- gns3/exabgp-programmatic-bgp-anycast-failover.gns3
- gns3/exabgp-programmatic-bgp-anycast-failover.gns3project
- gns3/topology.json
- gns3/topology.png
- gns3/topology.svg
- scripts/build_gns3_lab.py
- scripts/setup_lab.py
- scripts/verify.py

These files accompany the video on the Network Technician channel.
