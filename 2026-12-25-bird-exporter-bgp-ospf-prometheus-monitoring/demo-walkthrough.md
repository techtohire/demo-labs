# Demo Walkthrough — BIRD Exporter Multi-Vendor eBGP & OSPF Telemetry

## Opening CTA
Welcome everyone! Before we explore live multi-vendor BIRD 2.0.9 and FRR routing telemetry with Prometheus `bird_exporter`, check out our hands-on networking and cloud security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Live Demo Script
1. **Multi-Vendor Topology (`gns3/topology.png`):** Show `BIRD-Edge` (Alpine + BIRD 2.0.9, AS `65201`) peering eBGP and OSPF Area 0 with `FRR-Core` (AS `65202`), monitored over `172.16.105.0/24` by `NetOps-Monitor` and isolated from `WAN-Probe` (`198.51.100.20`).
2. **Prove Exporter Firewall Hardening (`T1`):** Attempt `curl http://198.51.100.1:9324/metrics` from `WAN-Probe` and observe `iptables` INPUT drop counters increment.
3. **Inspect Healthy BGP + OSPF Prometheus Metrics (`T2`):** Scrape `http://172.16.105.1:9324/metrics` from `NetOps-Monitor` and highlight `bird_protocol_up{name="ebgp_frr_core",proto="BGP"} 1`, `bird_protocol_prefix_import_count 2`, and `bird_protocol_up{name="ospf_core",proto="OSPF"} 1`.
4. **Live eBGP Outage Simulation (`T3`):** Run `birdc disable ebgp_frr_core` on `BIRD-Edge` and re-scrape `:9324` — watch BGP immediately drop to `0` while OSPF stays `1`.
5. **Live eBGP Recovery & Data-Plane Verification (`T4` & `T5`):** Run `birdc enable ebgp_frr_core`, verify prefix import count returns to `2`, and ping `10.205.20.1` from `NetOps-Monitor`.
6. **Packet Capture Verification (`T6`):** Inspect `captures/bird-exporter.pcap` confirming authorized LAN scrapes and zero WAN responses.

## Closing CTA
Thanks for watching! Explore all of our hands-on networking, automation, and cloud security classes on Udemy at https://www.udemy.com/user/ccai/ and learn more at https://www.techtohire.com/about.
