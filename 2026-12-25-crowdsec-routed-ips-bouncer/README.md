# CrowdSec Routed IPS & Dynamic nftables Bouncer SecOps Lab (Cisco IOSv + FRR OSPF + Nginx)

Watch the demo: https://www.youtube.com/watch?v=n5HYjFRkvTY

## Overview

Comprehensive hands-on live Security Operations (SecOps) masterclass in GNS3 powered by CrowdSec (crowdsecurity/crowdsec — 16,328+ stars on GitHub)! Deploy CrowdSec v1.8.3 + crowdsec-firewall-bouncer v0.0.38 on a real routed DMZ gateway peering OSPF Area 0 with a Cisco IOSv 15.9 QEMU WAN edge router, launch a live 24-path HTTP reconnaissance scan, watch CrowdSec overflow its behavioral leaky bucket and dynamically program kernel nftables drop rules in under 2 seconds, and verify zero-collateral IPS blocking!

What You Will Master & Replicate:
• 7-node routed GNS3 topology mixing Cisco IOSv 15.9 QEMU (`Edge-IOSv`) + FRR OSPF (`CrowdSec-GW`) + Nginx reverse proxy + `DMZ-WebApp`
• Live CrowdSec v1.8.3 + `crowdsec-firewall-bouncer` v0.0.38 deployment on native Linux `nftables` (`input` + `forward` hooks at priority -10)
• Crucial real-world CrowdSec gotcha solved via `cscli explain`: why installing `crowdsecurity/linux` (`s00-raw/non-syslog`) is mandatory alongside `crowdsecurity/nginx`
• Live 24-path sensitive-file recon scan (`/.env`, `/.git/config`, `/wp-login.php`, `/etc/passwd`, `/id_rsa`) triggering `crowdsecurity/http-sensitive-files` 4-hour ban
• Live kernel proof: `198.51.100.10` inserted into `@crowdsec-blacklists-crowdsec` with `packets 3 bytes 180` drop counter — `Attacker-Host` timed out while `Legit-Client` stays HTTP 200 OK!
• Live SOC unban (`cscli decisions delete --ip 198.51.100.10`), `tshark` transit PCAP forensics (`crowdsec-ips-ban.pcap`) & distributed enterprise CrowdSec architecture!

Upstream Open-Source Project:
• CrowdSec on GitHub: https://github.com/crowdsecurity/crowdsec

## Contents

- README.md — this file
- demo-walkthrough.md
- scripts/ — build_gns3_lab.py, capture_iosv_screens.py, deploy_lab.py, verify.py
- configs/ — CrowdSec-GW-frr.conf, Edge-IOSv.cfg, acquis.yaml, crowdsec-firewall-bouncer.yaml, dmz_webapp.py, nginx-dmz-proxy.conf
- gns3/ — crowdsec-routed-ips-bouncer.gns3, crowdsec-routed-ips-bouncer.gns3project, topology.json, topology.svg

These files accompany the video on the Network Technician channel.
