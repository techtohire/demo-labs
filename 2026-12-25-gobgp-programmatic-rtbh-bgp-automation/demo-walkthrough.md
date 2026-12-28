# Demo Walkthrough — osrg/gobgp v4.12.0 Programmatic BGP RTBH Automation Lab

## Opening Reminder (Read to Viewers)
Welcome to Network Technician! Before we peer GoBGP v4.12.0 live over TCP port 179 eBGP with FRRouting in GNS3, inject a surgical slash 32 RTBH blackhole route with community 65400:666 via gRPC, verify instant kernel null-routing while preserving sibling hosts, and withdraw the route for automatic service recovery, be sure to check out our structured hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.

## Step-by-Step Live Lab Cues
1. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py` to launch `GoBGP-Controller` (`AS 65400`), `Edge-FRR-GW` (`AS 65401`), `Attacker-WAN`, and `Protected-App` (`VIP 172.16.34.100/32`).
2. **Baseline & RTBH Injection:** Run `python3 scripts/verify.py` to confirm live eBGP `Established`, inject `gobgp global rib add 172.16.34.100/32 community 65400:666`, and observe `blackhole 172.16.34.100` installed directly in `Edge-FRR-GW` kernel FIB!
3. **Surgical Blast-Radius & Recovery:** Highlight that VIP `172.16.34.100` is 100% blackholed while sibling `172.16.34.10` stays `200 OK`, then withdraw with `gobgp global rib del` to restore VIP reachability and inspect `captures/gobgp-rtbh-bgp-updates.pcap`!

## Closing Reminder (Read to Viewers)
Thank you for watching this live GNS3 GoBGP v4.12.0 Programmatic RTBH Automation masterclass! Be sure to explore our hands-on networking, cloud security, and automation courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.
