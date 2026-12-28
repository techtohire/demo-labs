# Demo Walkthrough — Squid Zero-Trust Egress Forward Proxy & Domain Allowlist Lab

## Opening & CTA
Welcome to Network Technician! Before we dive into building a 100% air-gapped 3-zone Zero-Trust egress proxy lab with `squid-cache/squid` v5.5 in GNS3, check out our full structured networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and resources.

## Step-by-Step Live Walkthrough
1. **Topology & Firewall Enforcement:** Show `gns3/topology.png` — highlight how `Edge-FRR-FW` enforces default `FORWARD DROP` so `Corp-Client` (`10.45.10.10`) cannot bypass `DMZ-Squid-Proxy` (`172.16.45.10:3128`) to reach `WAN-Sim-Targets` (`198.51.100.10:80`).
2. **Squid Policy Deep Dive:** Walk through `configs/squid.conf` line by line — `corp_lan`, `Safe_ports`, `SSL_ports`, `forbidden_methods`, `allowed_domains`, and the exact evaluation order ending in `http_access deny all`.
3. **Provisioning & Air-Gap:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py`, showing temporary OOB package installation followed by immediate OOB teardown.
4. **Live Verification (`6/6 PASS`):** Run `python3 scripts/verify.py`:
   - Direct WAN bypass blocked (`Edge-FRR-FW` DROP counter increments)
   - Allowlisted `updates.corp.lab` and `api.trusted.lab` pass with `Via` & `X-Forwarded-For`
   - Unlisted `evil-c2.attacker.lab` and `exfil.shadow.lab` return `403` with `0` WAN hits
   - `DELETE` method and `CONNECT :22` tunnel attempt return `403`
   - Forensic `squid-access.log` & `squid-egress.pcap` confirm every flow on disk and on the wire.

## Closing & CTA
Thank you for watching! Replicate this lab locally using `gns3/squid-egress-allowlist-proxy-acl.gns3project` or `scripts/build_gns3_lab.py`. Explore our full hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more engineering labs and career guides!
