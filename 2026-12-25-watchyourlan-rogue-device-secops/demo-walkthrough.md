# Video & Live Demo Walkthrough — WatchYourLAN SecOps Rogue-Host Detection & Auto-Quarantine in GNS3

## Opening & Course Callout (0:00 – 0:45)

- **On Screen:** Display `gns3/topology.png` alongside `https://github.com/aceberg/WatchYourLAN` (7,684★).
- **Narration Cue:**
  > "Welcome back! What happens the moment an unauthorized laptop plugs into an office switch port on your corporate network? Today we are building a closed-loop SecOps lab in GNS3 using **WatchYourLAN** (`aceberg/WatchYourLAN`, over 7,600 stars on GitHub) to continuously scan multiple L2 broadcast domains, fire a live webhook alert when a rogue host appears, and automatically quarantine that IP at our core router! Before we jump into the demo, check out the full networking and security classes on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more hands-on labs."

## Section 1 — Dual-Segment Visibility & Closed-Loop SecOps Architecture (0:45 – 2:15)

- **On Screen:** Highlight `User-SW (10.40.10.0/24)`, `Server-SW (10.40.20.0/24)`, `Core-Router`, and the dual-homed `WYL-Sensor` in `gns3/topology.png`.
- **Narration Cue:**
  > "Notice why `WYL-Sensor` has interfaces on BOTH `User-SW` (`eth0`) and `Server-SW` (`eth1`). ARP does not cross Layer 3 routers — so by dual-homing WatchYourLAN with `ifaces: 'eth0 eth1'`, a single lightweight Go sensor watches both segments simultaneously without deploying agents on endpoints."

## Section 2 — Build, Deploy & Baseline Authorized Assets (2:15 – 4:15)

- **On Screen:** Split GNS3 canvas + terminal.
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/deploy_lab.py
  ```
- **Highlight on Screen:**
  - `Rogue-Laptop` starts offline (`eth0 down`).
  - WatchYourLAN scans `eth0` and `eth1`, discovers `Core-Router`, `Workstation-1 (10.40.10.11)`, and `App-Server-1 (10.40.20.11)`, and marks them `Known=1` via the REST API.

## Section 3 — Rogue Plug-In, Live Webhook Alert & Automated PBR Quarantine (4:15 – 7:30)

- **On Screen:** Run `scripts/verify.py` and inspect `captures/watchyourlan-api-hosts.json` + `captures/soc-webhook-alerts.jsonl`.
- **Commands:**
  ```bash
  python3 scripts/verify.py
  ```
- **Highlight on Screen:**
  - Before containment, `Rogue-Laptop (10.40.10.99)` successfully reaches `App-Server-1 (10.40.20.11:8000)` — proving real lateral exposure!
  - Within seconds, WatchYourLAN detects `10.40.10.99` on `eth0` with `Known=0`, exports it to Prometheus `/metrics`, and fires a Shoutrrr HTTP alert to our SOC webhook receiver on port `9900`.
  - `scripts/soc_quarantine_rogue.py` queries `/api/all`, spots `Known == 0`, and pushes `ip rule add from 10.40.10.99/32 priority 100 blackhole` on `Core-Router`.
  - Immediately after quarantine, `Rogue-Laptop → App-Server-1` fails while `Workstation-1 → App-Server-1` stays `HTTP 200 OK`!

## Closing & Call to Action (7:30 – 8:15)

- **On Screen:** Show `captures/verify-output.txt` (`6/6 CHECKS PASSED`) and `captures/arp-rogue-discovery.pcap`.
- **Narration Cue:**
  > "That is full-cycle open-source SecOps — continuous asset discovery, webhook alerting, Prometheus metrics, and automated router containment — packaged as a portable GNS3 project you can import or rebuild from scratch. For more deep-dive networking, automation, and security courses, check out Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**. Thanks for watching!"
