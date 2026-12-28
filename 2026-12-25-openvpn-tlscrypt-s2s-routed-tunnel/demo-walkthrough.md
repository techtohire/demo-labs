# Demo Walkthrough — OpenVPN TLS-Crypt & AES-256-GCM Site-to-Site VPN Lab

> **Viewer Note (Intro CTA):** Before we establish our hardened OpenVPN TLS-Crypt tunnel across a blind ISP router, be sure to check out our structured hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for engineering guides and career resources.

---

## Segment 1: Hardened OpenVPN Architecture (`tls-crypt` + `AES-256-GCM` + `iroute`)
- **Highlight on screen:** `gns3/topology.png`, `configs/server.conf`, and `configs/client.conf`.
- **Narration cue:** Explain why `--tls-crypt` improves upon legacy `--tls-auth`: it encrypts AND HMAC-authenticates the TLS control channel itself, defeating passive certificate fingerprinting and unauthenticated handshake DoS probes across untrusted ISPs.

## Segment 2: 5-Node Air-Gapped Lab Build & PKI Provisioning
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  ```
- **Narration cue:** Emphasize that `ISP-WAN-Router` knows ONLY public transit subnets `198.51.100.0/24` and `203.0.113.0/24` — zero routes to `10.55.10.0/24` or `10.55.20.0/24`.

## Segment 3: Live 6-Check Verification & Zero-Cleartext PCAP Proof
- **Command:**
  ```bash
  python3 scripts/verify.py | tee captures/verify-output.txt
  ```
- **Narration cue:** Walk through all 6 verified checks:
  1. Air-gapped OOB DOWN & `ISP-WAN-Router` blind (zero private routes).
  2. OpenVPN `tun0` UP on both gateways with `AES-256-GCM` and `branch-gw` in `status.log`.
  3. `Branch-Client → HQ-App-Host` encrypted ping (`0%` loss) + confidential `SECRET_OPENVPN_PAYLOAD_54` HTTP 200 delivery.
  4. Encrypted `rx`/`tx` byte counters verified in `captures/openvpn-status.log`.
  5. Fail-closed teardown immediately isolates `Branch-Client` (`ISOLATED`), and restarting OpenVPN restores `HTTP 200`.
  6. Wire PCAP on `ISP-WAN-Router eth0` (`captures/isp-openvpn.pcap`) proves encrypted UDP `1194` traffic with **zero cleartext payload leaks**.

---

> **Viewer Note (Outro CTA):** Thanks for following along with this live OpenVPN TLS-Crypt VPN lab! For deep-dive hands-on courses in networking, cloud architecture, and security engineering, check out our Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
