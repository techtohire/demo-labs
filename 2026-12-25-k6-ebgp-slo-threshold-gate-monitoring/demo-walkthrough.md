# Live Demo Walkthrough — Grafana k6 Routed eBGP SLO Threshold Gate

> **Intro CTA:** Welcome! Before we launch this live Grafana k6 GNS3 lab, check out our full networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## 1. Architecture & Automated SLO Threshold Gates
- Show `gns3/topology.png`: 5-node FRR eBGP fabric (`AS 65351 ↔ AS 65352`) isolating `WAN-Flood` while running scripted `k6` SLO checks (`p(95)<35ms`, `rate<0.01`).

## 2. Build, Provision & Verify
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
cat captures/verify-output.txt
```
- Highlight `exit 0` baseline pass, `exit 99` latency breach under `55ms tc netem`, `exit 99` error-budget breach under `/fault` 503 injection, `exit 0` recovery, and zero-WAN PCAP proof.

> **Outro CTA:** Thanks for watching! Explore all our networking and security courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
