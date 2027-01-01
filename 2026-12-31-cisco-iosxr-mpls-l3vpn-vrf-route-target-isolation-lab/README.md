# Cisco IOS XRd 26.1.1 MPLS L3VPN Multi-Tenant Isolation Lab (Overlapping Customer Subnets)

Watch the demo: https://www.youtube.com/watch?v=E08CLAHm5Go

## Overview

Core Networking — Cisco IOS XRd 26.1.1 MPLS L3VPN Multi-Tenant Isolation

Hands-on GNS3 live lab walkthrough covering Core Networking with full automated verification and wire packet capture proof.

This lab proves simultaneous overlapping-IP multi-tenancy across a BGP-free MPLS P-Core: identical customer addressing in VRF RED and VRF BLUE returns distinct tenant sites, wire-captured 2-label MPLS packets with Penultimate Hop Popping, Route-Target fault isolation that breaks one tenant while the other stays up, and Cisco IOS-XR atomic rollback restoring service.

## Contents

- `scripts/` — mpls_l3vpn_portal.py, run_demo_steps.sh, setup_lab.sh, verify.py
- `configs/` — p-core-iosxr.cfg, pe1-iosxr.cfg, pe2-iosxr.cfg, topology.clab.yml
- `gns3/` — topology.json, topology.svg
- `demo-walkthrough.md`
- `cisco-iosxr-mpls-l3vpn-vrf-route-target-isolation-lab-chapters.txt`
- `cisco-iosxr-mpls-l3vpn-vrf-route-target-isolation-lab-youtube-description.txt`

These files accompany the video on the Network Technician channel.
