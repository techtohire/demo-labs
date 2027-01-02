# I Gave an AI a Paragraph — It Built a Network with BGP, OSPF, LISP, VXLAN & EVPN

Watch the demo: https://www.youtube.com/watch?v=eKJSD0XGMWc

## Overview

In this demo I hand an AI agent a single paragraph of requirements and a blank Containerlab topology — and it does the rest. It designs a two-site network (addressing, ASNs, VNIs, VRFs, LISP EID/RLOC plan), builds it from about 20 containers, and configures five routing and overlay technologies end to end: OSPF as the fabric underlay, BGP for the WAN and the EVPN control plane, VXLAN with EVPN for tenant-isolated data center segments, and LISP so a workload keeps its IP address when it moves between sites. Then comes the part most demos skip: operational testing. A full reachability matrix, tenant isolation checks, a live LISP mobility move, and a link failure to prove the design reconverges. Every command runs live on camera, and every result — pass or fail — is shown and explained.

## Contents

- `scripts/ai_net_agent.py`
- `scripts/lab_engine.py`
- `scripts/ops_verify.py`
- `scripts/iol-clab/Dockerfile`
- `scripts/iol-clab/iol-bridge.py`
- `scripts/iol-clab/iol-cli`
- `configs/br-r1.cfg`
- `configs/leaf1.cfg`
- `configs/leaf2.cfg`
- `configs/leaf3.cfg`
- `configs/leaf4.cfg`
- `configs/lisp-msmr.cfg`
- `configs/spine1.cfg`
- `configs/spine2.cfg`
- `configs/wan-r1.cfg`
- `configs/wan-r2.cfg`
- `configs/xtr-site-a.cfg`
- `configs/xtr-site-b.cfg`
- `topology.clab.yml`
- `blank.clab.yml`
- `design_plan.json`
- `requirements.txt`
- `ai-agent-containerlab-multiprotocol-lab-chapters.txt`
- `ai-agent-containerlab-multiprotocol-lab-youtube-description.txt`

These files accompany the video on the Network Technician channel.
