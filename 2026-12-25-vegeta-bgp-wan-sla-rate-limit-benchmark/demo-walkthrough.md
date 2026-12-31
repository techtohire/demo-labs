# Demo Walkthrough — Vegeta Routed eBGP WAN SLA & Rate-Limit Benchmarking

## Opening CTA
Welcome everyone! Before we run constant-rate HTTP SLA benchmarking across a live routed FRR eBGP WAN with Vegeta, be sure to check out our hands-on networking and cloud security classes on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Live Demo Script
1. **5-Node Routed eBGP Topology (`gns3/topology.png`):** Show `SLA-Probe` (`10.108.10.10/24`) traversing `R1-Edge (AS 65301)` and `R2-Core (AS 65302)` to `Prod-API` (`172.16.108.20:8080`), while `WAN-Attacker` (`198.51.100.20`) is blocked at `R1-Edge`.
2. **Prove WAN Flood Isolation (`T1`):** Attempt `curl` from `WAN-Attacker` to `172.16.108.20:8080` and inspect `R1-Edge` `iptables-nft` drop counters.
3. **Establish Baseline Routed SLA (`T2`):** Run `vegeta attack -rate=20/s -duration=3s | vegeta report -type=json` and verify `100% HTTP 200` and low `p99` latency.
4. **Inject WAN Latency & Catch SLA Breach (`T3`):** Apply `tc qdisc replace dev eth1 root netem delay 45ms 5ms` on `R1-Edge` and re-run Vegeta — watch `p95` and `p99` jump immediately above `45ms`.
5. **Validate API Token-Bucket Rate Limiting (`T4`):** Push a `90 req/s` burst and inspect Vegeta's `status_codes` histogram capturing both `200` and `429` responses cleanly.
6. **Verify SLA Recovery & Wire PCAP (`T5` & `T6`):** Remove `tc netem`, confirm `p99` recovery, and inspect `captures/vegeta-sla.pcap`.

## Closing CTA
Thanks for watching! Explore all of our hands-on networking, monitoring, and cloud security classes on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
