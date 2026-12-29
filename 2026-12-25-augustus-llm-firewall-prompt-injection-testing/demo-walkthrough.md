# Live Demo Walkthrough — Praetorian Augustus LLM Firewall Validation

> **Intro CTA:** Welcome! Before we launch this live AI security GNS3 lab, check out our full networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for career mentorship and architecture labs.

## 1. Architecture & Why AI Gateways Need Continuous Validation
- Review `gns3/topology.png`: `AI-SecOps-Scanner` (`10.119.10.10`) is forced through `LLM-Guardrail-Gateway` (`172.16.119.10:8080`) by `Edge-FRR-FW`; direct connections to `Internal-LLM-Server` (`172.16.120.20:8000`) are dropped.

## 2. Deploy & Run Baseline vs Guarded Augustus Scans
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
cat captures/verify-output.txt
```
- Contrast `captures/augustus-baseline-vuln.jsonl` (passthrough mode: vulnerable to prompt injection & DAN jailbreaks) against `captures/augustus-guarded-pass.jsonl` (enforce mode: 100% mitigated, 0 hijacked prompts at backend, benign eBGP query allowed, and PCAP confirms zero scanner bypass).

> **Outro CTA:** Thanks for watching! Explore all our networking, cloud, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
