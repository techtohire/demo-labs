# Demo Walkthrough — FRP Zero-Inbound Reverse Tunnel & allowPorts Security Lab

> **Viewer Note (Intro CTA):** Before we publish an internal loopback app across a zero-inbound firewall using FRP, be sure to check out our structured hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for engineering guides and career resources.

---

## Segment 1: Zero-Inbound Reverse Tunnels With Hardened FRP (`frps` + `frpc`)
- **Highlight on screen:** `gns3/topology.png`, `configs/frps.toml`, and `configs/frpc.toml`.
- **Narration cue:** Explain how `Private-App-Host` binds its web service strictly to `127.0.0.1:8080` with ZERO inbound firewall rules, dialing outbound over forced TLS to `DMZ-FRP-Edge:7000` while `allowPorts` prevents rogue port publishing.

## Segment 2: 3-Zone Air-Gapped Lab Deployment
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  ```

## Segment 3: Live 6-Check Verification
- **Command:**
  ```bash
  python3 scripts/verify.py | tee captures/verify-output.txt
  ```
- **Narration cue:** Walk through all 6 verified checks:
  1. Direct `WAN-User → Private-App-Host` AND `WAN-User → frps :7000` BOTH DROPPED by `Edge-FRR-FW`.
  2. `WAN-User` reaches `127.0.0.1:8080` seamlessly via `DMZ-FRP-Edge:18080` (`FRP_TUNNELED_INTERNAL_APP_57`).
  3. Rogue invalid-token `frpc` rejected immediately by `frps`.
  4. `allowPorts` (`18080–18090`) rejects rogue port `2222` publishing.
  5. Stopping `frpc` closes `:18080` fail-closed (`CLOSED`); restarting restores `HTTP 200`.
  6. Wire PCAP (`captures/frp-tunnel.pcap`) captures live encrypted `:7000` TLS tunnel and `:18080` ingress traffic.

---

> **Viewer Note (Outro CTA):** Thanks for following along with this live FRP reverse-tunnel security lab! For deep-dive hands-on courses in networking, cloud architecture, and security engineering, check out our Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
