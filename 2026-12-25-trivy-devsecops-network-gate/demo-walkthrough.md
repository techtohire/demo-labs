# Video & Live Demo Walkthrough — Trivy DevSecOps Network Gate in GNS3

## Opening & Course Callout (0:00 – 0:45)

- **On Screen:** Show `gns3/topology.png` alongside `https://github.com/aquasecurity/trivy` (41,381★).
- **Narration Cue:**
  > "Welcome back! A security scanner is only effective if nobody can route around it. Today we are pairing **Trivy** (`aquasecurity/trivy`, over 41,000 stars on GitHub) with a 3-zone `nftables` segmented GNS3 network so that ONLY Trivy-verified infrastructure releases can ever reach production! Before we jump into the demo, check out the full hands-on cloud, networking, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more architecture labs."

## Section 1 — Combining Network Segmentation with Automated Security Gating (0:45 – 2:15)

- **On Screen:** Walk through `gns3/topology.png` and `configs/Router-FW-nftables.sh`.
- **Narration Cue:**
  > "Look at `Router-FW`: `Dev-Workstation` (`10.70.10.10`) can upload release bundles to `Git-Artifact-Srv` (`10.70.20.10:8080`), but Rule 30 explicitly drops any direct `Dev → Prod` connection. Rule 20 permits ONLY `Trivy-Gate` (`10.70.20.20`) to reach `Prod-Server` (`10.70.30.10:9000`)."

## Section 2 — Build, Deploy & Inspect Insecure vs. Hardened Bundles (2:15 – 4:15)

- **On Screen:** Run `build_gns3_lab.py` and `deploy_lab.py`, then compare `configs/bundles/v1-insecure/` vs `configs/bundles/v1-hardened/`.
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/deploy_lab.py
  ```

## Section 3 — Live Gate Block & Verified Promotion to Production (4:15 – 7:30)

- **On Screen:** Run `scripts/verify.py` and inspect `captures/trivy-v1-insecure.json`.
- **Commands:**
  ```bash
  python3 scripts/verify.py
  ```
- **Highlight on Screen:**
  - Test 1: Direct `Dev-Workstation → Prod-Server:9000` is blocked at `Router-FW`.
  - Test 2: `v1-insecure.tar.gz` triggers `[GATE BLOCKED]` from `trivy config --severity HIGH,CRITICAL --exit-code 1` catching `0.0.0.0/0` SSH/PostgreSQL Terraform rules, privileged Kubernetes `hostNetwork: true`, and root container config. `Prod-Server` remains `"release": "none"`.
  - Test 3: `v1-hardened.tar.gz` returns `0` HIGH/CRITICAL findings, prints `[GATE PASSED]`, and promotes cleanly across `Router-FW` to `Prod-Server` (`"release": "v1-hardened"`).

## Closing & Call to Action (7:30 – 8:15)

- **On Screen:** Show `captures/verify-output.txt` (`5/5 CHECKS PASSED`) and `captures/trivy-prod-promotion.pcap`.
- **Narration Cue:**
  > "Everything is packaged as a portable GNS3 project with runnable REST API scripts and real Trivy JSON reports so you can replicate it in minutes. For more deep-dive networking, automation, and security classes, check out Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**. See you in the next lab!"
