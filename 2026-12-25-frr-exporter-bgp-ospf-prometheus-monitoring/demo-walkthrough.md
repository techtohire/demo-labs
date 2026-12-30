# frr_exporter v1.12.0 eBGP & OSPF Prometheus Monitoring — Recording Walkthrough

## Opening CTA
Welcome! Before we launch this live FRRouting eBGP and OSPF Prometheus monitoring lab, check out our comprehensive networking, routing, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and mentorship.

## Demo Walkthrough Steps
1. Explain the 4-node topology (`NetMon-Scraper -> R1-Edge-FRR AS 65101 <-> R2-Peer-FRR AS 65102`, plus blocked `WAN-Scanner`).
2. Prove `WAN-Scanner` (`192.0.2.50`) is blocked from scraping `:9342/metrics` by `R1-Edge-FRR` `iptables-nft` INPUT rules (T1).
3. Scrape `http://10.92.10.1:9342/metrics` from `NetMon-Scraper` to verify healthy baseline BGP + OSPF metrics (T2).
4. Shut down BGP neighbor `10.92.12.1` on `R2-Peer-FRR` and show `frr_bgp_peer_state` immediately drop to `0` while OSPF stays healthy (T3).
5. Restore BGP peering, confirm `frr_bgp_peer_state=1` + received prefixes return + exporter collector self-health (T4–T5).
6. Inspect `captures/frr-exporter-netmon.pcap` proving live TCP `:9342` scrapes with zero WAN leakage (T6).

## Closing CTA
Thanks for watching! Explore all our full-length networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs.
