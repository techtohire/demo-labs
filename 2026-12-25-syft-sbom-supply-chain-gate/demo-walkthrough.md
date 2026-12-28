# Demo Walkthrough — Anchore Syft v1.58.0 SBOM Supply-Chain Gate Lab

## Opening & Viewer CTA
- Welcome viewers to this hands-on Open-Source Security Tools GNS3 masterclass featuring **Anchore Syft `v1.58.0`** (`https://github.com/anchore/syft`, 10,129★).
- Remind viewers to explore comprehensive hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and engineering resources at https://www.techtohire.com/about.

## Step 1 — 3-Zone Segmented DevSecOps Architecture
- Walk through `gns3/topology.png`: `Build-Runner (10.77.10.10/24)` → `Edge-FRR-FW` → `Release-Gate-Hub (172.16.77.10/24)` with `WAN-Untrusted (10.77.30.10/24)` strictly isolated on `eth2`.
- Highlight `configs/edge-firewall.sh`: default `FORWARD DROP`, explicit `DROP` counter on `eth2 -> eth1 :8080`, and scoped `ACCEPT` solely for `10.77.10.10 -> 172.16.77.10:8080`.

## Step 2 — Dual SBOM Generation with Anchore Syft v1.58.0
- Run `syft dir:/opt/builds/release-v1-uncompliant -o cyclonedx-json=/tmp/v1-cdx.json` and `-o spdx-json=/tmp/v1-spdx.json` on `Build-Runner`.
- Inspect `captures/release-v1-cyclonedx.json` and `captures/release-v1-spdx.json` to show exact package PURLs and versions (`Flask==3.0.3`, `requests==2.32.3`, `cryptography==43.0.1`, `PyYAML==3.13`).

## Step 3 — Automated Policy Gate Denial (Phase 1) & Hardened Approval (Phase 2)
- Walk through `configs/policy.json` (blocking `pyyaml <= 5.3.1` due to CVE-2020-14343) and `configs/release_gate_server.py`.
- Show `HTTP 401` on missing Bearer token, `HTTP 403 DENIED` on `release-v1-uncompliant`, and `HTTP 200 APPROVED` with SHA-256 digest on `release-v2-hardened` (`PyYAML==6.0.2`).

## Step 4 — Automated 6/6 Verification & Wire PCAP Proof
- Run `python3 scripts/verify.py` and highlight all 6 passing checks in `captures/verify-output.txt`, `captures/sbom-gate-ledger.json`, and `captures/syft-sbom-gate.pcap`.

## Closing & Viewer CTA
- Recap the two viewer replication paths (portable `.gns3project` import vs. `scripts/build_gns3_lab.py` + `setup_lab.py` + `verify.py`).
- Remind viewers once more to check out hands-on courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
