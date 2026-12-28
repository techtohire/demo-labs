# Demo Walkthrough — Masscan High-Speed Stateless SYN Perimeter Audit & Hardening Lab

> **Viewer Note (Intro CTA):** Before we dive into the live packets, be sure to check out our full networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** to learn more about hands-on infrastructure and security engineering resources.

---

## Segment 1: Why Masscan Matters in Perimeter Security Audits
- **Highlight on screen:** `gns3/topology.png` and GitHub repo `robertdavidgraham/masscan` (26,238+ stars).
- **Narration cue:** Explain the architectural difference between kernel-socket scanners and Masscan's custom user-space TCP/IP stack. Because Masscan transmits raw Ethernet/IP/TCP SYN probes asynchronously and listens for returning SYN-ACKs without allocating OS socket state, it can validate massive perimeter IP ranges in seconds—making it ideal for automated firewall drift audits and continuous EASM.

## Segment 2: 3-Zone Air-Gapped GNS3 Lab Architecture
- **Highlight on screen:** The 4-node topology (`Recon-Masscan` `10.52.30.10`, `Edge-FRR-FW` `.30.1 / .52.1 / .20.1`, `DMZ-Fleet` `172.16.52.10`, `Internal-Vault` `10.52.20.10`).
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  ```
- **Narration cue:** Point out that temporary OOB provisioning interfaces (`eth1`/`eth3`) are explicitly flushed and shut down before any test runs, guaranteeing every single probe crosses `Edge-FRR-FW` over routed GNS3 links.

## Segment 3: Check 1 — Proving Internal-Vault Segmentation
- **Highlight on screen:** `Recon-Masscan` sweeping `10.52.20.10:8200` and `Edge-FRR-FW` `iptables-nft -L FORWARD -vnx`.
- **Narration cue:** Walk hop-by-hop: `Recon-Masscan` crafts a raw TCP SYN to `10.52.20.10:8200`, forwards it to default gateway `10.52.30.1`, and `Edge-FRR-FW` matches the explicit `DROP` rule for `10.52.20.0/24`. Masscan reports `[]` (zero open ports), proving the internal secrets zone is invisible from WAN.

## Segment 4: Checks 2 & 3 — Phase-1 Firewall Drift Audit
- **Highlight on screen:** `captures/masscan-phase1-exposed.json`.
- **Command:**
  ```bash
  masscan 172.16.52.10 -p80,443,2375,8080,9200 --rate 1000 --wait 2 -e eth0 -oJ /tmp/p1.json
  ```
- **Narration cue:** Under a broad misconfigured DMZ rule (`-p tcp -j ACCEPT`), Masscan immediately flags all 5 open ports: legitimate `:80` and `:443`, plus three dangerous shadow exposures—unauthenticated Docker API `:2375`, internal Admin `:8080`, and Elasticsearch `:9200`. Highlight how structured JSON output (`-oJ`) plugs straight into CI/CD or SIEM pipelines.

## Segment 5: Checks 4 & 5 — Phase-2 Hardening & Application Continuity
- **Highlight on screen:** `Edge-FRR-FW` tightened `iptables-nft` policy (`--dport 80`, `--dport 443`, default `DROP`) and `captures/masscan-phase2-hardened.json`.
- **Command:**
  ```bash
  python3 scripts/verify.py | tee captures/verify-output.txt
  ```
- **Narration cue:** Re-running the identical Masscan sweep proves the exposed attack surface dropped from 5 ports down to strictly `[80, 443]`. Follow up with `curl` to prove legitimate public web traffic on `:80` returns `HTTP 200 OK` while `:2375` is completely `BLOCKED`.

## Segment 6: Check 6 — Wire-Level PCAP Forensics on Edge-FRR-FW
- **Highlight on screen:** `captures/pcap-summary.txt` and `captures/masscan-audit.pcap`.
- **Narration cue:** Inspect `Edge-FRR-FW eth1` packet traces: show the raw TCP `Flags [S]` probes from `10.52.30.10`, the `Flags [S.]` SYN-ACK replies from `172.16.52.10`, and the immediate `Flags [R]` RST teardown packets—confirming Masscan never completes the three-way handshake and leaves zero half-open application sessions behind.

---

> **Viewer Note (Outro CTA):** Thanks for following along with this live Masscan perimeter audit lab! For deep-dive hands-on courses in networking, cloud architecture, and security engineering, check out our Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
