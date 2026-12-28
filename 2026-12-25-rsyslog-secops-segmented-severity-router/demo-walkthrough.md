# Demo Walkthrough: Rsyslog 8.2204.1 SecOps Multi-Severity Log Router & Anti-Spoof Shield

## Intro & Course Resources
Welcome to this hands-on GNS3 SecOps engineering walkthrough! Before we build a segmented TCP/514 syslog routing pipeline with Rsyslog RainerScript and anti-spoof perimeter filtering, check out our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## 1. Architecture & RainerScript Policy
- Walk through `gns3/topology.png`: `Prod-App` (`10.74.10.10`), `Edge-FRR-FW` (drops `WAN-Spoofer` `:514`), `Rsyslog-SecOps-Hub` (`172.16.74.10:514`), and `WAN-Spoofer` (`10.74.30.10`).
- Inspect `configs/rsyslog-secops.conf` (`imtcp`, `SecOpsLine` RFC 3339 template, severity `<= 3` -> `critical.log`, `authpriv`/`local0` -> `audit.log`).

## 2. Live Provisioning & 6-Test Verification
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```
- Show all 6 passing tests: `WAN-Spoofer` blocked on TCP/514, 4 mixed-severity events transmitted from `Prod-App`, `critical.log` containing only crit/err, `audit.log` containing only `authpriv`/`local0`, `all.log` holding 4/4 authorized events with 0 forged lines, and live TCP/514 wire PCAP.

## Outro & Next Steps
You now have a complete, repeatable GNS3 blueprint for high-performance Rsyslog SecOps routing and anti-spoof log protection. Check out our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs.
