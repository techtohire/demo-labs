# Live Demo Walkthrough — testssl.sh Routed DMZ TLS Hardening Audit

> **Intro CTA:** Welcome! Before we run this TLS security audit in GNS3, check out our full networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## 1. Architecture & Pre/Post-Hardening TLS Audit
- Walk through `gns3/topology.png`: three zones separating `SecOps-TLS-Auditor`, `DMZ-Web-Gateway`, and `WAN-Client`.

## 2. Build, Provision & Verify
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
cat captures/verify-output.txt
```
- Contrast `captures/testssl-legacy-audit.json` (TLS 1.2 offered, TLS 1.3 not offered, no HSTS) vs `captures/testssl-hardened-audit.json` (TLS 1.3 ONLY + HSTS), plus live WAN TLS 1.2 downgrade rejection and PCAP proof.

> **Outro CTA:** Thanks for watching! Explore all our networking and security courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
