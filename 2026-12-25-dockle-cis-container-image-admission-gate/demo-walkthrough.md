# Live Demo Walkthrough — GoodwithTech Dockle CIS Container Image Admission Gate

> **Intro CTA:** Welcome! Before we build this container security GNS3 lab, check out our full networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## 1. Architecture & CIS Container Hygiene
- Walk through `gns3/topology.png`: `Build-CI-Runner` cannot bypass `Dockle-Gate` to reach `Prod-Image-Registry`.

## 2. Build, Provision & Verify
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
cat captures/verify-output.txt
```
- Highlight `CIS-DI-0010` (FATAL secret/SSH key), `CIS-DI-0001` (WARN root user), and zero-violation promotion of `hardened-netops-app.tar` backed by `captures/dockle-prod-registry.pcap`.

> **Outro CTA:** Thanks for watching! Explore all our networking and security courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
