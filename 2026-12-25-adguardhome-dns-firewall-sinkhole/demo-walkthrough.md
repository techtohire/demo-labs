# Demo Walkthrough: AdGuard Home v1.0.3 Enterprise DNS Firewall & Anti-Bypass Lab in GNS3

> **Viewer Intro Reminder:** Welcome! Before we build and test this enterprise DNS firewall lab live in GNS3, be sure to check out our hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for additional guides and career resources.

---

## Segment 1 — Why DNS Firewalls Must Be Paired with Anti-Bypass Perimeter Controls
- **Visual:** Show `gns3/topology.png` and explain how malware abuses DNS for C2 beaconing, ransomware exfiltration, and rogue resolver bypass (`8.8.8.8` / DoT 853).
- **Narration cue:** Introduce `AdguardTeam/AdGuardHome` (39,560★ on GitHub, v1.0.3 static Go binary) as a fast, API-driven enterprise DNS firewall & sinkhole.

## Segment 2 — 5-Node Cross-Vendor OSPF Area 0 Topology
- **Visual:** Trace `Corp-Client` (`172.16.130.10`) → `Edge-FRR` (`172.16.130.1` / `10.130.20.1` / `10.130.12.1`) → `AdGuard-DNS` (`10.130.20.53`) → `WAN-IOSv` (`10.130.12.2` / `198.51.100.1`, Cisco IOSv 15.9 QEMU) → `Upstream-DNS` (`198.51.100.53`).

## Segment 3 — Config Deep Dive (`AdGuardHome.yaml` & `edge-frr-nftables.conf`)
- **Highlight:** Walk through `user_rules` (`||evil-c2.example^`, `||ransomware.example^`, `||cryptominer.example^`, `||phish-login.example^`), internal `rewrites` (`erp.corp.internal`, `siem.soc.internal`), and `table inet dns_guard` dropping rogue LAN→WAN UDP/53, TCP/53, and DoT TCP/853 while allowing `10.130.20.53`.

## Segment 4 — Live Deployment, QEMU Capture & 6/6 Verification Proof
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/deploy_lab.py
  python3 scripts/verify.py
  ```
- **Visual:** Show `captures/WAN-IOSv-boot.png` (QEMU `gns3-mcp` framebuffer), `captures/verify-output.txt` (6/6 PASS), `captures/adguard-stats.json`, `captures/adguard-querylog.json`, `Edge-FRR` `nft list table inet dns_guard` counters, and `captures/adguard-dns-firewall.pcap`.

## Segment 5 — Production Scale & Outro
- **Takeaways:** Run active-active redundant AdGuard Home pairs via Anycast BGP/ECMP, enforce DoH/DoT egress blocking at perimeter firewalls, and ship AdGuard Home JSON query logs straight into your SIEM or Vector pipeline!

> **Viewer Outro Reminder:** Thanks for watching! Explore all of our hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more labs and career resources.
