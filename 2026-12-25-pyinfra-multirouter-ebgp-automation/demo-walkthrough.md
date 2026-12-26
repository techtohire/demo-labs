# Demo Walkthrough: PyInfra Multi-Router 3-AS eBGP Automation & Drift Remediation in GNS3

> **Viewer Intro Reminder:** Welcome! Before we automate a live 3-AS eBGP fabric in GNS3 with PyInfra, be sure to check out our structured hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for additional engineering guides and career resources.

---

## Segment 1 — Why PyInfra for Pure-Python Network Automation
- **Visual:** Show `gns3/topology.png` comparing PyInfra's pure-Python SSH engine (`pyinfra-dev/pyinfra`, 6,185★) against slow YAML playbooks.

## Segment 2 — OOB Automation Plane & 3-AS eBGP Fabric Architecture
- **Visual:** Trace `PyInfra-Ctrl` (`10.140.99.10`) → `Mgmt-SW` → `AS65401-Edge`, `AS65402-Core`, and `AS65403-Branch` over `10.140.99.0/24` alongside eBGP transits `10.140.12.0/30` and `10.140.23.0/30`.

## Segment 3 — Config Deep Dive (`inventory.py`, `frr.conf.j2`, `deploy_ebgp.py`)
- **Highlight:** Walk through typed Python inventory data, `EBGP-POLICY` prefix-list route-maps in `frr.conf.j2`, and conditional reload gating (`if cfg_op.changed:`).

## Segment 4 — Live Deployment, Idempotency, `--dry --diff` Drift Catch & Self-Healing
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/deploy_lab.py
  python3 scripts/verify.py
  ```
- **Visual:** Show `captures/verify-output.txt` (6/6 PASS), `captures/pyinfra-dry-diff.txt` catching `ROGUE-LEAK` solely on `AS65402-Core`, clean automated healing back to 3/3 `No changes`, exact AS paths (`65402 65403` / `65402 65401`), and `captures/pyinfra-ebgp-automation.pcap`.

> **Viewer Outro Reminder:** Thanks for watching! Explore all of our hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more labs and career resources.
