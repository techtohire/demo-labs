# Recording Walkthrough: CrowdSec Routed IPS & Dynamic nftables Bouncer SecOps Lab

## Intro CTA (Required at Beginning)
> Welcome to Network Technician! In this comprehensive hands-on Security Operations masterclass, we are deploying CrowdSec v1.8.3 and its native Linux nftables firewall bouncer inside a real routed GNS3 enterprise topology with a Cisco IOSv 15.9 WAN edge router and FRR OSPF DMZ gateway. Before we launch our live reconnaissance scan and watch CrowdSec dynamically ban the attacker in kernel space, be sure to check out our structured hands-on engineering courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional guides and career resources.

## Key Demo Sequence
1. Show the 7-node topology (`gns3/topology.svg`) and real `Edge-IOSv` QEMU framebuffer capture (`captures/Edge-IOSv-boot.png`).
2. Highlight cross-vendor OSPF Area 0 (`Cisco IOSv 10.255.255.80` ↔ `FRR CrowdSec-GW 10.255.255.81`).
3. Demonstrate `cscli explain` showing why `crowdsecurity/linux` (`s00-raw/non-syslog`) is mandatory alongside `crowdsecurity/nginx`.
4. Run `python3 scripts/verify.py`:
   - Baseline `HTTP 200 OK` for both `Legit-Client` (`198.51.100.20`) and `Attacker-Host` (`198.51.100.10`).
   - 24-path HTTP sensitive-file & probing scan (`/.env`, `/.git/config`, `/wp-login.php`, `/etc/passwd`, `/id_rsa`).
   - Live `cscli decisions list` showing `crowdsecurity/http-sensitive-files` 4-hour ban on `198.51.100.10`.
   - Live `nft list table ip crowdsec` showing `198.51.100.10` in `@crowdsec-blacklists-crowdsec` with live drop counters (`packets 3 bytes 180`).
   - Zero-collateral IPS verification (`Attacker-Host` timed out vs. `Legit-Client` `HTTP 200 OK`).
   - Live SOC unban (`cscli decisions delete --ip 198.51.100.10`) restoring connectivity cleanly.
5. Inspect `captures/crowdsec-ips-ban.pcap` and `captures/crowdsec-decisions.json`.

## Outro CTA (Required at End)
> Thank you for watching this complete Network Technician CrowdSec SecOps masterclass! For structured hands-on courses in network security, automation, and cloud engineering, check out our Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional guides and career resources. Subscribe, hit the bell, and we will see you in the next live GNS3 masterclass!
