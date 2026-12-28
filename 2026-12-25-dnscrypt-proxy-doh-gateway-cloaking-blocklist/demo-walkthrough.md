# Recording Walkthrough — DNSCrypt-Proxy Zero-Bypass DoH Gateway Lab

## Intro CTA (Required at Beginning)
> Welcome to Network Technician! Before we build and verify our air-gapped DNSCrypt-Proxy encrypted DNS-over-HTTPS gateway, domain cloaking, and C2 blocklist lab live in GNS3, be sure to check out our structured hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## Walkthrough Segments
1. **Topology (`gns3/topology.png`):** Show `Corp-Client` (`10.66.10.10`), `Edge-FRR-FW` enforcing zero bypass and TCP/443-only upstream egress, `DMZ-DNSCrypt-Proxy` (`172.16.66.10`), and `Upstream-DoH-DNS` (`10.66.30.10:443`).
2. **Configs (`configs/dnscrypt-proxy.toml`, `cloaking-rules.txt`, `blocked-names.txt`, `edge-firewall.sh`):** Show pinned `sdns://` DoH stamp, local cloaking, wildcard C2 blocklist, and zero-bypass rules.
3. **Live 6-Check Verification (`scripts/verify.py`):** Show direct bypass dropped, encrypted DoH resolution, local cloaking, C2 blocking + `blocked.log`, `query.log`, and encrypted `eth2` PCAP (`p53=0`, `cleartext_leak=False`).

## Outro CTA (Required at End)
> Everything from this verified 6/6 GNS3 lab is ready for you to replicate today. Before you go, check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering blueprints and career resources. Thanks for watching!
