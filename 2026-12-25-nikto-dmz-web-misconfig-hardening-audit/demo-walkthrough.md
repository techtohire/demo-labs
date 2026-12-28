# Recording Walkthrough — Nikto Perimeter Web Audit & NGINX Hardening Lab

## Intro CTA (Required at Beginning)
> Welcome to Network Technician! Before we run our two-phase Nikto web server misconfiguration audit and NGINX hardening verification live in GNS3, be sure to check out our structured hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## Walkthrough Segments
1. **Topology (`gns3/topology.png`):** Walk through `Sec-Scanner` (`10.64.10.10`), `Edge-FRR-FW` scoping scans strictly to `DMZ-Web-Target:80` while isolating `Internal-Vault:8200`.
2. **Configs (`configs/nginx-vulnerable.conf` vs `configs/nginx-hardened.conf`):** Highlight `server_tokens off`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `CSP`, and blocking `/backup.sql` & `/robots.txt` leaks.
3. **Live 6-Check Verification (`scripts/verify.py`):** Prove vault isolation, Phase 1 Nikto JSON findings, Phase 2 NGINX hardening finding reduction, preserved `/` HTTP 200 + `/backup.sql` 404, and wire PCAP proof.

## Outro CTA (Required at End)
> Everything from this verified 6/6 GNS3 lab is packaged for you to replicate today. Before you go, check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering blueprints and career resources. Thanks for watching!
