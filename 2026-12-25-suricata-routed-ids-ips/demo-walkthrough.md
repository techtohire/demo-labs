# Video & Live Demo Walkthrough — Suricata Routed Enterprise IDS/IPS in GNS3

## Opening & Course Callout (0:00 – 0:45)

- **On Screen:** Display `gns3/topology.png` alongside the GitHub repository page `https://github.com/OISF/suricata`.
- **Narration Cue:**
  > "Welcome back! Today we are deploying one of the most popular open-source network security engines on GitHub — **Suricata** (`OISF/suricata`, over 7,000 stars) — directly inside a live, multi-zone GNS3 enterprise network. Before we jump into the CLI, if you want structured deep-dive labs on enterprise networking and security, check out the Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more engineering resources."

## Section 1 — Architecture & Packet Path Overview (0:45 – 2:30)

- **On Screen:** Zoom into `gns3/topology.png` tracing left to right:
  - `WAN-Client (198.51.100.10)` → `Edge-R1 (AS 65100)` → `IDS-FW (AS 65150)` → `Core-R2 (AS 65200)` → `Corp-App (10.10.20.10)`
  - Highlight the DMZ branch off `IDS-FW:eth2` (`172.16.10.0/24` → `DMZ-Web:8080`) and the isolated `OOB-NAT` link on `eth3`.
- **Narration Cue:**
  > "Most tutorials run Suricata offline against a sample PCAP. Here, every packet traverses real FRR eBGP routers and a stateful `nftables` zone firewall on `IDS-FW`. WAN clients can reach the DMZ Web API on TCP 8080, DMZ servers can reach the Corp API on TCP 8000, and direct WAN-to-Corp traffic is dropped at the perimeter."

## Section 2 — Build & Deploy the Live Lab (2:30 – 4:30)

- **On Screen:** Split terminal + GNS3 canvas.
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/deploy_lab.py
  ```
- **Highlight on Screen:**
  - Watch all 7 nodes appear and turn green in GNS3.
  - Point out the `show ip bgp summary` output showing both `Edge-R1 (AS 65100)` and `Core-R2 (AS 65200)` in `Established` state.
  - Point out `suricata -T` passing with all 5 custom signatures loaded from `configs/suricata-local.rules`.

## Section 3 — Custom Suricata Rules & The `http.uri.raw` Gotcha (4:30 – 6:30)

- **On Screen:** Open `configs/suricata-local.rules` and `configs/suricata-lab.yaml`.
- **Narration Cue:**
  > "Look closely at SID 1000002 for directory traversal (`../etc/passwd`). If you write that rule against `http.uri`, Suricata's HTTP parser normalizes the path and strips the dot-dot-slash sequence before matching — so the rule stays silent! Switching that sticky buffer to `http.uri.raw` inspects the raw wire URI and catches the attack immediately."
  > "Also notice `threads: 2` under `af-packet` in `suricata-lab.yaml` — capping worker threads keeps Suricata lightweight inside a GNS3 container even on high-core servers."

## Section 4 — Live Attack Replay & East-West Lateral Movement Detection (6:30 – 8:30)

- **On Screen:** Terminal running `attack_replay.py` and tailing `fast.log` / `eve.json`.
- **Commands:**
  ```bash
  python3 scripts/attack_replay.py
  ```
- **Highlight on Screen:**
  - Step 1: Benign `/api/health` returns `200 OK` with zero false-positive alerts.
  - Steps 2–4: SQL Injection (`SID 1000001`), Path Traversal (`SID 1000002`), and `sqlmap` scanner User-Agent (`SID 1000003`) fire immediately on `eth0`.
  - Step 5: Compromised `DMZ-Web` pulling `/internal/payroll` with `X-Exfil-Token` fires `SID 1000004` on `eth2` (east-west detection!).
  - Step 6: Direct `WAN-Client → Corp-App` TCP SYN probe fires `SID 1000005` on `eth0` and is dropped by the `nftables` zone policy.

## Section 5 — Switching to Inline NFQUEUE IPS Active Blocking (8:30 – 10:30)

- **On Screen:** Terminal running `scripts/verify.py` and showing `configs/IDS-FW-nftables.sh`.
- **Commands:**
  ```bash
  python3 scripts/verify.py
  ```
- **Highlight on Screen:**
  - Show how `IDS-FW-nftables.sh ips` inserts `queue num 0 bypass` before `ct state established,related accept` so Suricata inspects every WAN↔DMZ HTTP packet inline via Linux `NFQUEUE`.
  - Point out the PASS line: `Suricata Inline NFQUEUE IPS Active Drop: clean_http=200, sqli_blocked=True, blocked_eve_events=1` — proving legitimate users stay online while SQL injection is dropped in flight!
  - Open `captures/edge-to-ids-fw.pcap` in Wireshark/tshark to show the real BGP + HTTP attack packets on the wire.

## Closing & Call to Action (10:30 – 11:00)

- **On Screen:** Show the `7/7 CHECKS PASSED` summary from `captures/verify-output.txt` and the repo folder layout.
- **Narration Cue:**
  > "Everything you saw — the portable `.gns3project`, REST API builder script, FRR BGP configs, `nftables` policy, Suricata rules, PCAP capture, and automated verifier — is packaged right in this demo folder so you can replicate it in minutes. For more hands-on cloud, routing, and security courses, check out the Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**. Thanks for watching, and see you in the next lab!"
