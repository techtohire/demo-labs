# Demo Walkthrough — Prometheus SNMP Exporter v0.31.0 Multi-Zone SecOps Telemetry Lab

## Opening & Viewer CTA
- Welcome viewers to this hands-on SecOps GNS3 masterclass featuring **Prometheus `snmp_exporter v0.31.0`** (`https://github.com/prometheus/snmp_exporter`, 2,214★).
- Remind viewers to explore comprehensive hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and engineering resources at https://www.techtohire.com/about.

## Step 1 — 4-Zone Zero-Credential-Sprawl Telemetry Architecture
- Walk through `gns3/topology.png` showing `SecOps-Scraper`, `Mgmt-FRR-FW`, `SNMP-Exporter-Hub (:9116)`, `Core-FRR-Router (UDP/161)`, and blocked `WAN-Spoofer`.
- Explain why blocking direct UDP/161 from `SecOps-Scraper` to `Core-FRR-Router` eliminates SNMP credential sprawl across dashboards and scrapers.

## Step 2 — Hardened `snmpd.conf` & `snmp_exporter` `snmp.yml`
- Show `configs/snmpd.conf` locking `rocommunity secops-ro-78` strictly to `172.16.78.10/32`.
- Show `configs/snmp.yml` defining `auths.secops_v2` and the `if_mib_core` module walking `sysUpTime`, `sysName`, `ifAdminStatus`, `ifOperStatus`, `ifInOctets`, and `ifOutOctets`.

## Step 3 — Live Interface Flap Detection (`1 → 2 → 1`) & 6/6 Verification
- Run `python3 scripts/verify.py` to watch `WAN-Spoofer` & direct UDP/161 drops, baseline Prometheus scrape, live `dummy0` shutdown (`ifOperStatus` `1 → 2`), clean recovery (`2 → 1`), `HTTP 400` on invalid auth profile, and wire PCAP proof (`captures/snmp-exporter-telemetry.pcap`).

## Closing & Viewer CTA
- Highlight Option A (portable `.gns3project` import) and Option B (`scripts/build_gns3_lab.py` + `setup_lab.py` + `verify.py`).
- Remind viewers once more to check out hands-on courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
