# Recording Walkthrough: dnsx Split-Horizon DNS Recon & Leak Remediation (GNS3)

## Intro Reminder (Viewer CTA)
- Welcome viewers to this live hands-on GNS3 Open-Source Security Tools masterclass featuring **[projectdiscovery/dnsx](https://github.com/projectdiscovery/dnsx)** (2,951 GitHub stars, `v1.3.1`).
- Remind viewers at the start to check out full hands-on networking and security courses on Udemy at **https://www.udemy.com/user/ccai/** and explore practical engineering guides at **https://www.techtohire.com/about**.

## Segment 1 — Split-Horizon DNS Threat Model & Topology
- Walk through `gns3/topology.png`: `Audit-Scanner` (`10.39.30.10`, WAN) -> `Edge-FRR-FW` (`iptables-nft` default-DROP) -> `DMZ-DNS` (`172.16.39.10`, allowed `:53`) vs `Internal-DNS` (`10.39.20.10`, dropped from WAN!).
- Explain why perimeter firewalls alone do NOT stop internal infrastructure leaks when DNS split-horizon views accidentally publish RFC-1918 A records and debug TXT records into the public DMZ zone.

## Segment 2 — Phase 1 Leaky DMZ Audit with dnsx
- Show `configs/dnsmasq-leaky.conf` and `configs/wordlist.txt`.
- Run `dnsx -silent -l /etc/wordlist.txt -r 172.16.39.10:53 -a -txt -resp -json` from `Audit-Scanner`.
- Highlight the structured JSON telemetry exposing `vault.corp.lab -> 10.39.20.50`, `db-prod.corp.lab -> 10.39.20.51`, `k8s-api.corp.lab -> 10.39.20.52`, and `debug.corp.lab` TXT `"internal-staging-token=lab-leak-39"`.

## Segment 3 — Phase 2 Hardened Split-Horizon Remediation
- Deploy `configs/dnsmasq-hardened.conf` on `DMZ-DNS`, stripping all internal RFC-1918 and staging TXT records.
- Re-run `dnsx` and verify exposure drops cleanly **`7 -> 3`** (only `www`, `api`, `mail` public records remain; zero internal leaks!).
- Verify `Internal-DNS` (`10.39.20.10`) continues serving private records exclusively inside `10.39.20.0/24`.

## Segment 4 — Wire PCAP & Automated 6/6 Proof
- Inspect `captures/verify-output.txt` and `captures/pcap-summary.txt` proving real routed UDP/53 queries across `Edge-FRR-FW`.

## Outro Reminder (Viewer CTA)
- Recap all 6 passing verification checks and point viewers to the portable `.gns3project` and scripts.
- Remind viewers one final time to check out our Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
