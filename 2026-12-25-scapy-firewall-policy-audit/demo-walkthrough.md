# Video & Live Demo Walkthrough — Scapy Firewall Policy, Stateful Filter & uRPF Audit in GNS3

## Opening & Course Callout (0:00 – 0:45)

- **On Screen:** Show `gns3/topology.png` alongside `https://github.com/secdev/scapy` (12,758★).
- **Narration Cue:**
  > "Welcome back! Committing a firewall policy is only half the job — proving every permit, deny, stateful invalid-packet drop, and anti-spoofing uRPF rule works at the packet level is what separates hope from engineering. Today we are using **Scapy** (`secdev/scapy`, over 12,700 stars on GitHub) to run an automated 8-point firewall compliance audit across a 3-zone FRR OSPF + `nftables` network in GNS3. Before we jump into the CLI, check out the full hands-on courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more real-world networking and security labs."

## Section 1 — Three-Zone Architecture & Perimeter-FW Policy (0:45 – 2:30)

- **On Screen:** Walk through `gns3/topology.png` and `configs/Perimeter-FW-nftables.sh`.
- **Narration Cue:**
  > "Here we have three zones: `Scapy-Auditor` sits in the Untrusted WAN (`198.51.100.10/24`), `DMZ-App` (`172.16.30.10/24`) listens on TCP `443`, `8080`, AND an internal admin port `8443`, and `Corp-DB` (`10.30.40.10/24`) sits behind `Corp-R1` over OSPF Area 0. Even though `Perimeter-FW` learns full OSPF routes to `Corp-DB`, its default-drop `nftables` forward chain allows only WAN→DMZ `443/8080` and DMZ→Corp `5432`, while enforcing `ct state invalid counter drop` and strict RFC 3704 uRPF via `fib saddr . iif oif 0 counter drop`."

## Section 2 — Build & Deploy the Live Lab (2:30 – 4:15)

- **On Screen:** Terminal + GNS3 canvas.
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/deploy_lab.py
  ```
- **Highlight on Screen:**
  - All 7 lightweight nodes start in seconds.
  - `Corp-R1` and `Perimeter-FW` reach `OSPF Area 0` FULL adjacency (`10.255.30.0/30`).
  - `Scapy 2.8.0` installs inside `Scapy-Auditor` and `nftables` applies on `Perimeter-FW`.

## Section 3 — Walking Through the 8 Scapy Packet-Level Probes (4:15 – 7:00)

- **On Screen:** Open `scripts/scapy_firewall_audit.py`.
- **Narration Cue:**
  > "Look how cleanly Scapy tests every layer of our perimeter policy: `TCP(dport=8080, flags='S')` checks allowed ports for `SYN-ACK`, `dport=8443` confirms open admin sockets are still filtered at the firewall, `flags='FPU'` and unsolicited `ACK` validate `ct state invalid drop`, `IP(src='10.30.40.99', dst='172.16.30.10')` tests strict uRPF against forged Corporate source IPs arriving on the WAN interface, and `IP(ttl=1/2)/ICMP()` proves the exact L3 hop path."

## Section 4 — Live Automated Audit, Kernel Counters & PCAP Proof (7:00 – 9:30)

- **On Screen:** Run `scripts/verify.py`, show live `nft list ruleset` packet counters, and open `captures/scapy-firewall-audit.pcap`.
- **Commands:**
  ```bash
  python3 scripts/verify.py
  ```
- **Highlight on Screen:**
  - All 8 Scapy probes (`ACL-01`, `ACL-02`, `ACL-03`, `SEG-01`, `STATE-01`, `STATE-02`, `URPF-01`, `PATH-01`) print `[PASS]`.
  - Scroll down to the `PERIMETER-FW NFTABLES HIT COUNTERS` section proving non-zero hardware/kernel drop counts on both `fib saddr . iif oif 0 counter drop` (uRPF!) and `ct state invalid counter drop`!

## Closing & Call to Action (9:30 – 10:00)

- **On Screen:** Show `captures/verify-output.txt` (`OVERALL VERIFICATION: PASSED`) and `captures/scapy-audit-report.json`.
- **Narration Cue:**
  > "Everything is packaged so you can import the `.gns3project` or rebuild the lab with `scripts/build_gns3_lab.py` and plug Scapy directly into your own firewall change-control workflow. For more hands-on networking, automation, and security classes, check out Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**. See you in the next lab!"
