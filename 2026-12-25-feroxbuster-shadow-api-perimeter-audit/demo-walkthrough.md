# Demo Walkthrough: Feroxbuster Shadow API & Perimeter Lockout Audit

## Intro & Course Resources
Welcome to this hands-on GNS3 security engineering walkthrough! Before we dive into the topology and live packet captures, be sure to check out our full networking and cloud security Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about to learn more about our career and training resources.

## 1. Architecture & Scope Containment
- Highlight the 3-zone topology (`gns3/topology.png`): `Sec-Scanner` (`10.68.10.10`), `Edge-FRR-FW` (`10.68.10.1` / `172.16.68.1` / `10.68.30.1`), `DMZ-API-Gateway` (`172.16.68.10:80`), and `Internal-DB` (`10.68.30.10:5432`).
- Show `configs/edge-firewall.sh`: default `FORWARD DROP`, explicit drop rule for `Internal-DB`, and scoped allowlist for `Sec-Scanner -> DMZ-API-Gateway:80`.

## 2. Live Provisioning & Baseline Verification
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
```
- Confirm `Edge-FRR-FW` blocks `curl --max-time 2 http://10.68.30.10:5432/` and increments the `iptables-nft` DROP counter.

## 3. Phase 1: Recursive Shadow API Discovery with Feroxbuster v2.14.0
```bash
feroxbuster -u http://172.16.68.10 -w /etc/ferox-wordlist.txt \
  --depth 2 --threads 8 --timeout 5 --silent --no-state --json -o /tmp/ferox-phase1.json
```
- Highlight how Feroxbuster detects `301` redirects on `/internal`, `/admin`, and `/backup` and automatically recurses into depth 2 to uncover `/internal/debug`, `/internal/metrics`, `/admin/tokens`, and `/backup/db.sql`.

## 4. Phase 2: NGINX Allowlist Lockout & Re-Audit
- Apply `configs/nginx-phase2-hardened.conf` (`server_tokens off`, explicit `location = /` and `location = /health`, catch-all `404`).
- Re-run `feroxbuster` and run `python3 scripts/verify.py` to prove **6/6 PASS**, shadow exposures slashed from **4 -> 0**, and live HTTP telemetry captured in `captures/ferox-dmz-audit.pcap`.

## Outro & Next Steps
You now have a complete, repeatable GNS3 blueprint for automating recursive shadow API audits with Feroxbuster and verifying NGINX perimeter lockouts from the wire up. For deeper hands-on courses in cloud networking, firewalls, and security engineering, check out our Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
