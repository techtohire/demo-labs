# Trippy 0.13.0 Multi-Hop eBGP Path Diagnostics — Recording Walkthrough

## Opening CTA
Welcome! Before diving into this hands-on Trippy 0.13.0 multi-hop eBGP path monitoring lab, be sure to check out our comprehensive networking, routing, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering labs and career guidance.

## Step-by-Step Demo Flow
1. **Architecture Overview:** Highlight the 5-node eBGP topology (`NetMon-Trippy-Probe -> R1-Access-FRR AS 65101 -> R2-Core-FRR AS 65102 -> App-Target-Server`) and the blocked `WAN-Scanner` zone (`192.0.2.50`).
2. **Verify eBGP & Perimeter Lockdown (T1):** Run `vtysh -c 'show ip bgp summary'` on `R1` and `R2`, then show `WAN-Scanner` ping/curl blocked by `R1-Access-FRR` `iptables-nft` DROP counters.
3. **Baseline Multi-Hop ICMP Trace (T2):** Execute `trippy_slo_audit.py --proto icmp` on `NetMon-Trippy-Probe`, highlighting all 3 hops (`10.91.10.1`, `10.91.12.2`, `10.91.20.20`) with `< 15 ms` RTT and `0.0%` loss.
4. **Live `tc netem` Transit Impairment & Isolation (T3):** Apply `tc qdisc replace dev eth0 root netem delay 55ms 5ms loss 25%` on `R2-Core-FRR` `eth0`. Re-run Trippy and show Hop 1 stays `< 2 ms / 0%` while Hop 2 (`10.91.12.2`) and Hop 3 (`10.91.20.20`) spike above `40 ms` with measurable loss (`SLO=BREACHED`).
5. **Layer-4 TCP `:8080` Path Verification & Recovery (T4 & T5):** Remove the `tc netem` impairment, run `trip --tcp -P 8080 --mode json` to validate application-port reachability, and verify ICMP SLO returns to `HEALTHY`.
6. **Wire PCAP Inspection (T6):** Open `captures/trippy-bgp-path.pcap` proving live routed trace traffic from `10.91.10.10` with zero `192.0.2.50` packets leaking onto the transit link.

## Closing CTA
Thanks for watching! Explore all our full-length networking and security masterclasses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on projects.
