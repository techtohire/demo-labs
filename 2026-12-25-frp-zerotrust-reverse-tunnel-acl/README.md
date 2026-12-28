# FRP Zero-Inbound-Firewall Reverse Tunnel, Forced TLS & allowPorts Security Lab

Watch the demo: https://www.youtube.com/watch?v=Lm24cTsZ0PU

## Overview

Build and verify a live-internet 3-zone zero-inbound reverse-tunnel lab in GNS3 featuring fatedier/frp v0.72.1. Watch real GNS3 consoles install frps and frpc live, explore the FRP Admin Dashboard Web GUI, block direct WAN access at the edge firewall, expose a loopback-only private app via an outbound forced-TLS tunnel, and verify rogue port rejection by the frps allowPorts guardrail.

Upstream open-source project: fatedier/frp — https://github.com/fatedier/frp

## Contents

- scripts/ — build_gns3_lab.py, setup_lab.py, verify.py
- configs/ — frpc.toml, frps.toml, private_app.py
- gns3/ — frp-zerotrust-reverse-tunnel-acl.gns3, frp-zerotrust-reverse-tunnel-acl.gns3project, topology.json, topology.png, topology.svg
- demo-walkthrough.md
- frp-zerotrust-reverse-tunnel-acl-chapters.txt
- frp-zerotrust-reverse-tunnel-acl-youtube-description.txt

These files accompany the video on the Network Technician channel.
