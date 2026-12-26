# Video & Live Demo Walkthrough — NAPALM Transactional eBGP Spine-Leaf Automation in GNS3

## Opening & Course Callout (0:00 – 0:45)

- **On Screen:** Display `gns3/topology.png` alongside `https://github.com/napalm-automation/napalm` (2,532★).
- **Narration Cue:**
  > "Welcome back! When you automate a production data-center spine-leaf fabric, pushing blind CLI commands is risky — you want pre-commit diffs, declarative compliance checks, and instant atomic rollback if anything goes sideways. Today we are using **NAPALM** (`napalm-automation/napalm`) over Arista eAPI to automate a live 3-switch **Arista cEOS** eBGP Clos fabric in GNS3. Before we start, check out the full hands-on networking and automation classes on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more architecture labs."

## Section 1 — Spine-Leaf eBGP Fabric & Out-of-Band eAPI Plane (0:45 – 2:15)

- **On Screen:** Walk through `gns3/topology.png`: `NAPALM-Ctrl (10.98.0.10)` → `Mgmt-SW` → `SPINE-1 (AS 65000)`, `LEAF-1 (AS 65001, Tenant-A 10.61.10.0/24)`, `LEAF-2 (AS 65002, Tenant-B 10.62.20.0/24)`.
- **Narration Cue:**
  > "Every switch runs an isolated eAPI management endpoint on `10.98.0.0/24` while the data plane uses classic eBGP Clos design — one ASN per switch with `maximum-paths 4 ecmp 4` on `SPINE-1`."

## Section 2 — Build & Day-0 eAPI Bootstrap (2:15 – 3:45)

- **On Screen:** Terminal running `build_gns3_lab.py` and `bootstrap_lab.py`.
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/bootstrap_lab.py
  ```

## Section 3 — Live Diff, Commit, Compliance Report & Atomic Rollback (3:45 – 7:30)

- **On Screen:** Run `scripts/verify.py` and walk through each of the 5 phases in `scripts/napalm_workflow.py`.
- **Commands:**
  ```bash
  python3 scripts/verify.py
  ```
- **Highlight on Screen:**
  - **Phase 1:** `load_merge_candidate()` + `compare_config()` prints the exact `+` diff BEFORE `commit_config()` touches the running config.
  - **Phase 2:** `get_facts()` and `get_bgp_neighbors()` return normalized JSON showing both eBGP peers `is_up: true`.
  - **Phase 3:** `compliance_report("configs/compliance-spine1.yaml")` validates `SPINE-1` hostname, vendor, router ID, and both eBGP neighbors (`complies: true`).
  - **Phase 4:** Watch NAPALM commit a test `Loopback999` (`192.0.2.254/32`), confirm it exists via `get_interfaces_ip()`, then invoke **`dev.rollback()`** and prove `Loopback999` vanishes instantaneously!
  - **Phase 5:** `LEAF-1` pings `Tenant-B (10.62.20.1)` sourced from `Tenant-A (10.61.10.1)` across `SPINE-1` via `dev.ping()`.

## Closing & Call to Action (7:30 – 8:15)

- **On Screen:** Show `captures/verify-output.txt` (`5/5 CHECKS PASSED`) and `captures/napalm-compliance-report.json`.
- **Narration Cue:**
  > "You can import `gns3/napalm-ceos-ebgp-fabric.gns3project` or rebuild the entire Arista cEOS Spine-Leaf fabric from scratch with `scripts/build_gns3_lab.py`. For more deep-dive courses on network automation, BGP, and security, check out Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**. See you in the next lab!"
