# Demo Walkthrough — ZMap Single-Packet Subnet Perimeter Audit & Hardening Lab

> **Viewer Note (Intro CTA):** Before we sweep our multi-IP DMZ subnet with ZMap, be sure to check out our structured hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for engineering guides and career resources.

---

## Segment 1: Horizontal Single-Packet Auditing With ZMap
- **Highlight on screen:** `gns3/topology.png` and GitHub repo `zmap/zmap` (6,551+ stars).
- **Narration cue:** Contrast ZMap's horizontal single-port-across-many-IPs design (cyclic multiplicative group permutation) with Nmap's deep per-host service fingerprinting. Point out ZMap's built-in RFC 1918 blocklist safety feature and why authorized private lab audits explicitly pass `-b /tmp/empty-blocklist.conf`.

## Segment 2: 3-Zone Multi-IP DMZ Lab Deployment
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  ```
- **Narration cue:** Highlight `DMZ-Subnet-Fleet` holding three live IPv4 addresses (`172.16.56.10`, `.11`, `.12`) exposing both public `:8080` and shadow Redis `:6379`.

## Segment 3: Live 6-Check Verification
- **Command:**
  ```bash
  python3 scripts/verify.py | tee captures/verify-output.txt
  ```
- **Narration cue:** Walk through all 6 verified checks:
  1. Air-gapped OOB DOWN & `Internal-Core` `:6379` sweep DROPPED (`0` hits).
  2. Phase-1 ZMap `-p 6379` catches all 3 shadow Redis IPs (`[.10, .11, .12]`).
  3. Phase-1 ZMap `-p 8080` maps all 3 public web IPs (`[.10, .11, .12]`).
  4. Phase-2 `Edge-FRR-FW` hardening cuts Redis exposure `3 → 0` (`[]`).
  5. Public `:8080` stays `3/3` reachable with `HTTP 200 OK`.
  6. Wire PCAP (`captures/zmap-audit.pcap`) confirms live single-packet SYN probes across all 3 DMZ IPs.

---

> **Viewer Note (Outro CTA):** Thanks for following along with this live ZMap subnet perimeter audit lab! For deep-dive hands-on courses in networking, cloud architecture, and security engineering, check out our Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
