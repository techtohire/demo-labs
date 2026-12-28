# Recording Walkthrough: ExaBGP Programmatic BGP Anycast Failover (GNS3)

## Intro Reminder (Viewer CTA)
- Welcome viewers to this live hands-on GNS3 Network Automation masterclass featuring **[Exa-Networks/exabgp](https://github.com/Exa-Networks/exabgp)** (`2,326★`, `v5.0.15`).
- Remind viewers at the beginning to check out full hands-on networking and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for practical engineering guides.

## Segment 1 — BGP Anycast Architecture & AS-Path Preference
- Walk through `gns3/topology.png`: `Client-Host` (`10.42.10.10`) queries unchanging Anycast VIP `198.51.100.42:8080/node` through `Core-FRR-Router` (`AS 65420`).
- Explain how `Anycast-Edge-A` (`AS 65421`, 1-hop AS-path, dynamic watchdog) beats `Anycast-Edge-B` (`AS 65422`, prepended `[65422 65422]`) until a local HTTP `/health` failure triggers automatic BGP withdrawal.

## Segment 2 — ExaBGP Config & Health-Watchdog API Deep Dive
- Inspect `configs/exabgp-edge-a.conf`, `configs/exabgp-edge-b.conf`, `configs/anycast_watchdog.py`, and `configs/frr-core.conf`.

## Segment 3 — Live 6-Check Failover, Recovery & TCP/179 PCAP Proof
- Run `python3 scripts/verify.py`: prove baseline 3/3 via `Anycast-Edge-A`, fault withdrawal flipping FIB to `172.16.42.20` (`Anycast-Edge-B` 3/3), health restoration re-announcing back to `Anycast-Edge-A`, and real TCP/179 BGP PCAP capture.

## Outro Reminder (Viewer CTA)
- Recap all 6 verified checks and point viewers to the portable `.gns3project` and scripts.
- Remind viewers one more time to check out Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
