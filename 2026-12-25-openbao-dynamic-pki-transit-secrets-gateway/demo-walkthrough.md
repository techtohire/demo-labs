# Live Demo Walkthrough — OpenBao Dynamic PKI & Transit Encryption Gateway

> **Intro CTA:** Welcome! Before we build this OpenBao dynamic secrets GNS3 lab, check out our full networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## 1. Architecture & Dynamic Secrets Security
- Walk through `gns3/topology.png`: three isolated zones protecting `OpenBao-Secrets-GW` (`172.16.132.10:8200`) from WAN while serving least-privilege workloads.

## 2. Build, Provision & Verify
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
cat captures/verify-output.txt
```
- Highlight all 6 passing tests: WAN probe dropped, 15-minute dynamic X.509 cert minted, Transit `vault:v1:...` encrypt/decrypt verified, HCL policy denying `admin-root-keys` (`403`), invalid token rejected (`403`), and DMZ PCAP proving zero WAN traffic.

> **Outro CTA:** Thanks for watching! Explore all our networking and security courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
