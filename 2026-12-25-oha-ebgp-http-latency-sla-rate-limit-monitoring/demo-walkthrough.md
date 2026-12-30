# Live Demo Walkthrough — hatoo/oha Routed eBGP HTTP Latency SLA & Rate-Limit Monitor

> **Intro CTA:** Welcome! Before we launch this live GNS3 monitoring lab, explore our full networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering mentorship.

## 1. Architecture & eBGP Fabric
- Show `gns3/topology.png`: 5-node FRR eBGP topology (`AS 65341 ↔ AS 65342`) isolating `WAN-Attacker` while routing active `oha` HTTP probes from `10.121.10.10` to `172.16.121.20:8080`.

## 2. Build, Provision & Verify
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
cat captures/verify-output.txt
```
- Contrast `captures/oha-baseline.json`, `captures/oha-netem-breach.json` (45 ms `tc netem` SLA breach), and `captures/oha-burst-429.json` (HTTP `429` rate-limit detection), backed by `captures/oha-ebgp-sla.pcap`.

> **Outro CTA:** Thanks for watching! Check out our full networking and security courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
