# OWASP Coraza Layer 7 WAF & Core Rule Set (CRS v4) Routed DMZ Protection Lab (FRR eBGP + Caddy)

Watch the demo: https://www.youtube.com/watch?v=LBzeKJ2uZd0

## Overview

Comprehensive hands-on live Network Security masterclass in GNS3 powered by OWASP Coraza WAF (corazawaf/coraza — 4,145+ stars on GitHub) embedded in Caddy v2.11.9 with the full OWASP Core Rule Set v4.31.0! Build a routed FRR eBGP perimeter (AS 65090 <-> AS 65091) with an un-bypassable Linux nftables anti-bypass firewall, block 5 real OWASP Top 10 exploit categories (SQLi, XSS, LFI, RCE, Log4Shell) with HTTP 403 Forbidden, and prove mathematically via dual-side telemetry that ZERO malicious payloads ever reach App-Backend!

What You Will Master & Replicate:
• 5-node FRR eBGP perimeter (`Edge-BGP` AS 65090 ↔ `WAF-GW` AS 65091) protecting `App-Backend` (172.16.90.10:8080)
• Un-bypassable `nftables` forward policy (`table inet waf_perimeter`) blocking direct `WAN-Client -> App-Backend:8080` bypasses (`packets 9 bytes 540`)
• Single-binary Caddy v2.11.9 + `coraza-caddy/v2` (`http.handlers.waf`) + embedded `OWASP_CRS/4.31.0` with JSON audit logging
• Live blocking of 5 OWASP Top 10 attack classes: SQLi (`942xxx`), XSS (`941xxx`), Path Traversal/LFI (`930xxx`), OS Command Injection (`932160`) & Log4Shell JNDI (`944150`)
• Dual-side proof: `App-Backend /api/stats` confirms `total_hits: 2` (only the 2 clean requests!), 15 triggered CRS Rule IDs archived in `coraza-audit.jsonl`, plus live transit PCAP forensics!

Upstream Open-Source Projects:
• OWASP Coraza WAF on GitHub: https://github.com/corazawaf/coraza
• Caddy Web Server on GitHub: https://github.com/caddyserver/caddy

## Contents

- README.md — this file
- demo-walkthrough.md
- scripts/ — build_gns3_lab.py, deploy_lab.py, verify.py
- configs/ — Caddyfile, Edge-BGP-frr.conf, WAF-GW-frr.conf, WAF-GW-nftables.sh, app_backend.py
- gns3/ — coraza-owasp-waf-dmz.gns3, coraza-owasp-waf-dmz.gns3project, topology.json, topology.svg

These files accompany the video on the Network Technician channel.
