# Demo Walkthrough — Nmap SYN, Service-Version & NSE Perimeter Firewall Audit Lab

## Opening & CTA
Welcome to Network Technician! Before we audit a live 3-zone GNS3 perimeter firewall with `nmap/nmap` (14,373★) using stealth SYN scans, `-sV` service detection, and NSE scripts, check out our full structured networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and resources.

## Step-by-Step Live Walkthrough
1. **Topology & Firewall Segmentation:** Review `gns3/topology.png` showing `Recon-Nmap` (`10.47.30.10`), `Edge-FRR-FW`, `DMZ-Services` (`:8080/:2222/:6379/:9000`), and `Internal-Core` (`:5432`).
2. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py`.
3. **Live Before/After Verification (`6/6 PASS`):** Run `python3 scripts/verify.py`:
   - Internal-Core `:5432` reports `filtered` with FW DROP counter incremented
   - Phase 1 Nmap `-sS -sV --script http-title,banner` exposes all 4 DMZ ports and fingerprints `Corp Public Portal`, OpenSSH `:2222`, and Redis `:6379`
   - Phase 2 firewall hardening cuts exposure `4 -> 1` (`[8080]` open; `[2222, 6379, 9000]` filtered) while public `:8080` stays `200 OK`
   - Live DMZ wire PCAP (`captures/nmap-audit.pcap`) + XML reports (`nmap-phase1-exposed.xml`, `nmap-phase2-hardened.xml`) document the entire remediation.

## Closing & CTA
Thank you for watching! Replicate this lab locally using `gns3/nmap-syn-nse-perimeter-firewall-audit.gns3project` or `scripts/build_gns3_lab.py`. Check out our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!
