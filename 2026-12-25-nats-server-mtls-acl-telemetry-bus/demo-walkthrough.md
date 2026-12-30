# Live Demo Walkthrough — NATS Server TLS 1.3 & Subject-ACL Telemetry Bus

> **Intro CTA:** Welcome! Before we jump into this live NATS telemetry GNS3 lab, check out our full networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## 1. Architecture & Zero-Trust Telemetry Messaging
- Walk through `gns3/topology.png`: 4 isolated zones enforcing TLS 1.3 transport encryption and per-subject NATS RBAC.

## 2. Build, Provision & Verify
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
cat captures/verify-output.txt
```
- Highlight all 6 passing tests: WAN probe dropped, plaintext client rejected, TLS 1.3 telemetry delivered end-to-end, unauthorized `admin.firewall.override` publish blocked with `Permissions Violation`, `/varz` broker telemetry verified, and PCAP proving zero plaintext secret bytes on the wire.

> **Outro CTA:** Thanks for watching! Explore all our networking and security courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
