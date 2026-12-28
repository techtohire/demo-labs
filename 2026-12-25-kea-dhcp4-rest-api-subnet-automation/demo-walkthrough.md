# Demo Walkthrough — ISC Kea DHCPv4 Subnet Pool & Control-Agent REST API Automation Lab

> **Viewer Note (Intro CTA):** Before we watch live DHCPv4 DORA packets and Kea JSON-REST API automation, be sure to check out our structured hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for engineering guides and career resources.

---

## Segment 1: Why ISC Kea Replaces Legacy ISC DHCPD
- **Highlight on screen:** `gns3/topology.png`, `configs/kea-dhcp4.conf`, and `configs/kea-ctrl-agent.conf`.
- **Narration cue:** Explain how ISC Kea modernizes IPAM/DHCP automation with native JSON configuration, Unix control sockets bridged via `kea-ctrl-agent` HTTP REST API (`:8000`), and deterministic MAC reservations without daemon restarts.

## Segment 2: 3-Zone Lab Deployment & Air-Gap Enforcement
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  ```
- **Narration cue:** Highlight how `Edge-FRR-FW` shields `Kea-DHCP-Server:8000` from `Guest-Untrusted` (`10.54.30.10`) while allowing `NetAuto-Controller` (`10.54.10.10`) to audit config and counters over routed interfaces.

## Segment 3: Live 6-Check Verification
- **Command:**
  ```bash
  python3 scripts/verify.py | tee captures/verify-output.txt
  ```
- **Narration cue:** Walk through all 6 verified checks:
  1. Air-gapped OOB DOWN & `Guest-Untrusted → :8000` DROPPED by `Edge-FRR-FW`.
  2. `NetAuto-Controller` runs `config-get` over `:8000` confirming live subnet `172.16.54.0/24`.
  3. `DHCP-Client-Dyn` runs `udhcpc` DORA, obtains dynamic pool IP `172.16.54.100` + gateway `.1`, and pings `NetAuto-Controller` (`0%` loss).
  4. `DHCP-Client-Static` (MAC `02:54:54:00:00:22`) obtains exact static reservation `172.16.54.222`.
  5. `NetAuto-Controller` pulls `statistic-get-all` (`pkt4-discover-received >= 2`, `pkt4-ack-sent >= 2`) and verifies both leases in `captures/kea-leases4.csv`.
  6. Wire PCAP (`captures/kea-dhcp4.pcap`) proves live UDP 67/68 DORA frames and TCP 8000 REST calls.

---

> **Viewer Note (Outro CTA):** Thanks for following along with this live ISC Kea DHCPv4 automation lab! For deep-dive hands-on courses in networking, cloud architecture, and security engineering, check out our Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
