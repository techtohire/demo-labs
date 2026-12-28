# Demo Walkthrough — ProjectDiscovery naabu v2.8.0 Perimeter Port Exposure Audit

## Opening Reminder (Read to Viewers)
Welcome to Network Technician! Before we audit a live three-zone routed GNS3 perimeter firewall with ProjectDiscovery naabu v2.8.0, catch four shadow DMZ and internal database ports wide open on the wire, lock down Edge-FRR-FW with least-privilege iptables-nft rules, and prove 100% elimination on re-scan, be sure to check out our structured hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.

## Step-by-Step Live Lab Cues
1. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py` to spin up `Sec-Auditor`, `Edge-FRR-FW`, `DMZ-Web-App`, and `Internal-DB` with `OOB-NAT` disabled immediately after downloading `naabu_2.8.0_linux_amd64_musl.zip`.
2. **Phase 1 Permissive Baseline Scan:** Highlight `naabu -l /opt/naabu-audit/targets.txt -p 22,80,443,3306,5432,6379,8080,9200 -s c -json` catching all 6 exposed ports (`172.16.31.10:80,443,6379,8080` + `10.31.20.10:5432,9200`).
3. **Firewall Hardening:** Apply `configs/fw_policy.sh hardened` on `Edge-FRR-FW` (`iptables-nft -P FORWARD DROP`, allowlist `172.16.31.10:80,443`, counted `DROP` rules for shadow DMZ and `10.31.20.0/24`).
4. **Phase 2 Hardened Re-Scan & Counters:** Re-run `naabu` and highlight the drop from 6 open ports down to 2 (`:80`, `:443`), healthy `curl http://172.16.31.10:80/`, kernel `DROP` counters in `captures/edge-fw-counters.txt`, and the wire PCAP `captures/naabu-perimeter-audit.pcap`.

## Closing Reminder (Read to Viewers)
Thank you for watching this live GNS3 ProjectDiscovery naabu v2.8.0 perimeter audit masterclass! Be sure to explore our complete networking, cloud security, and automation courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more engineering guides and career resources.
