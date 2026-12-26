# Video & Live Demo Walkthrough — Slack Nebula Zero-Trust Overlay Mesh in GNS3

## Opening & Course Callout (0:00 – 0:45)

- **On Screen:** Display `gns3/topology.png` alongside `https://github.com/slackhq/nebula` (18,676★).
- **Narration Cue:**
  > "Welcome back! Today we are building a true **Zero-Trust Encrypted Overlay Mesh** across an untrusted multi-site WAN in GNS3 using **Slack Nebula** (`slackhq/nebula`, nearly 19,000 stars on GitHub). Instead of trusting IP addresses or static site-to-site VPN tunnels, every node authenticates with a CA-signed Ed25519 certificate carrying cryptographic identity groups. Before we dive in, check out the full hands-on networking and security classes on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more engineering labs."

## Section 1 — Untrusted WAN Underlay vs. Cryptographic Overlay (0:45 – 2:15)

- **On Screen:** Walk through `gns3/topology.png` showing `ISP-Core` in the center and the 4 WAN-connected endpoints (`Lighthouse`, `App-Web`, `DB-Vault`, `Contractor-VM`).
- **Narration Cue:**
  > "Notice that `App-Web`, `DB-Vault`, and `Contractor-VM` sit on completely separate public WAN subnets (`203.0.113.0/24`, `192.0.2.0/24`, `198.18.0.0/24`). Even better, `DB-Vault` binds its database service strictly to its Nebula overlay IP `10.200.0.20:5432` — so it does not even exist on the raw public WAN!"

## Section 2 — Build, Mint Ed25519 Certs & Launch the Mesh (2:15 – 4:15)

- **On Screen:** Terminal running `build_gns3_lab.py` and `deploy_lab.py`, plus `captures/nebula-certs-inspect.txt`.
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/deploy_lab.py
  ```
- **Highlight on Screen:**
  - Show `nebula-cert print` output highlighting the embedded `Groups: [web]`, `Groups: [db]`, and `Groups: [contractor]` claims signed by `LabZeroTrustCA`.
  - Show `configs/nebula-db-vault.yaml` where inbound port `5432` and `icmp` are permitted ONLY for `group: web`.

## Section 3 — Live Cryptographic Micro-Segmentation & Wire Encryption Proof (4:15 – 7:30)

- **On Screen:** Run `scripts/verify.py`, then inspect `captures/nebula-encrypted-wan.pcap` on the untrusted `ISP-Core ↔ DB-Vault` WAN link.
- **Commands:**
  ```bash
  python3 scripts/verify.py
  ```
- **Highlight on Screen:**
  - `App-Web (group: web)` → `DB-Vault (10.200.0.20:5432)` succeeds with `HTTP 200` and ICMP ping replies.
  - `Contractor-VM (group: contractor)` → `App-Web (10.200.0.10:8080)` succeeds (`group: contractor` is allowed on `App-Web`), proving `Contractor-VM` has a valid CA-signed mesh certificate!
  - `Contractor-VM` → `DB-Vault (10.200.0.20:5432 & ICMP)` is **cryptographically dropped** by `DB-Vault`'s Nebula firewall!
  - Check `captures/nebula-encrypted-wan.pcap` — every single packet crossing `ISP-Core` is encrypted `UDP/4242` Noise ciphertext with ZERO occurrences of the plaintext marker `SECRET_MARKER_ZERO_TRUST`!

## Closing & Call to Action (7:30 – 8:15)

- **On Screen:** Show `captures/verify-output.txt` (`5/5 CHECKS PASSED`) and exported `gns3/nebula-zerotrust-overlay-mesh.gns3project`.
- **Narration Cue:**
  > "Everything is packaged so you can import the portable `.gns3project` or rebuild the entire Zero-Trust mesh from scratch with `scripts/build_gns3_lab.py`. For more deep-dive networking, security, and cloud courses, check out Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**. See you in the next demo!"
