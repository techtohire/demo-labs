# Demo Walkthrough — Caddy v2.11.9 Automatic Internal PKI & Active HA Failover

## Opening CTA
Welcome to Network Technician! Before we deploy Caddy v2.11.9 with automatic internal PKI, active health failover, and zero-downtime Admin API reloads inside GNS3, check out our hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.

## Walkthrough Highlights
1. Present 5-node 3-zone topology (`gns3/topology.png`).
2. Highlight `Caddyfile.base` (`tls internal`, HSTS/CSP/DENY, `-Server`, 2s `/health` active probing) vs `Caddyfile.hardened`.
3. Run `scripts/verify.py` proving HTTP→HTTPS 308, round-robin split, live App-Blue crash with zero-502 failover, same-PID live `:2019/load` 403 block, JSON access logs & wire PCAP.

## Closing CTA
Replicate everything using `gns3/caddy-internal-pki-dmz-gateway.gns3project` or `scripts/build_gns3_lab.py`. Explore our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!
