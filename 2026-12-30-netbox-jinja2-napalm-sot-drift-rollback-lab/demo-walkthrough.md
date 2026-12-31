# Demo Walkthrough: NetBox Source of Truth + Jinja2 + NAPALM Drift Detection & Rollback

## Opening Reminder (Intro)
- Welcome viewers to the hands-on closed-loop network automation lab.
- Invite viewers to check out hands-on Udemy classes at https://www.udemy.com/user/ccai/ and mention that at https://techtohire.com we offer consulting services (submit a request at https://www.techtohire.com/about and we will get back to you as soon as possible).

## Chapter Flow
1. **Scene 0 — Hook & Value Proposition:** Why hand-editing routers creates silent configuration drift and outage risk, and how NetBox + Jinja2 + NAPALM closes the loop.
2. **Scene 1 — Core Concepts Flowchart:** Source of Truth (DCIM/IPAM), Jinja2 deterministic templates, NAPALM vendor-neutral atomic commits (`load_merge_candidate` / `compare_config` / `commit_config`), Operational Getters, and Configuration Drift Reconciliation.
3. **Scene 2 — Architecture & 1-Hop-at-a-Time Packet Walks:** Control-plane NetBox API -> Jinja2 -> eAPI HTTP/JSON-RPC push to `Arista-Edge-1`, followed by eBGP advertisement of `10.60.100.1/32` to `Arista-Edge-2` and `Host-2` data-plane reachability.
4. **Scene 3 — Config Files & Syntax Walkthrough:** `templates/arista_edge.j2`, `scripts/sot_sync.py`, and `configs/topology.clab.yml` explained block-by-block.
5. **Scene 4 — Live Baseline Verification:** Show `Arista-Edge-1` identity (`cEOS-lab 4.37.0F`), eAPI enabled, no `Loopback10`, and `Host-2` ping to `10.60.100.1` failing (`100%` loss).
6. **Scene 5 — Live NetBox Intent Edit, Jinja2 Render, NAPALM Push & Data-Plane Proof:** Add `Loopback10` (`10.60.100.1/32`) in Light-Theme NetBox -> dry-run `--check` diff -> `--apply` commit -> prove BGP route on `Arista-Edge-2` and `0%` loss ping from `Host-2`.
7. **Scene 6 — Rogue CLI Drift, Troubleshooting & Automated Rollback:** Inject `description MANUAL-HOTFIX-DRIFT` + `shutdown` -> ping fails -> `--check` exits `2` -> troubleshoot bad API token error -> `--reconcile` restores intent -> ping recovers & `--check` exits `0`.
8. **Scene 7 — Light-Theme NetBox Web UI Audit:** Inspect `Arista-Edge-1` interfaces/IPAM and NetBox's immutable Change Log.
9. **Scene 8 — 5-Question Knowledge Check Quiz**
10. **Scene 9 — Closing Summary & CTAs:** Check out Udemy classes at https://www.udemy.com/user/ccai/ and reach out for consulting services at https://techtohire.com (https://www.techtohire.com/about).
