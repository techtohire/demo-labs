# Live Demo Walkthrough — yannh/kubeconform Air-Gapped GitOps Schema Gate

> **Intro CTA:** Welcome! Before we launch this Kubernetes network-automation GNS3 lab, check out our full courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## 1. Architecture & Why -strict Schema Validation Matters
- Walk through `gns3/topology.png`: three isolated zones forcing GitOps YAML through `Kubeconform-Gate` (`kubeconform v0.8.0 -strict -cache /etc/kubeconform/cache`).

## 2. Build, Provision & Verify
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
cat captures/verify-output.txt
```
- Highlight all 6 passing tests catching `egressRulesTypo`, invalid string Service port, approving valid 2-resource `NetworkPolicy + Service`, and proving DMZ-only cluster traffic via PCAP.

> **Outro CTA:** Thanks for watching! Explore all our networking and security courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
