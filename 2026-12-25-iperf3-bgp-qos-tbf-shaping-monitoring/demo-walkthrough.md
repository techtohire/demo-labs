# Demo Walkthrough — iperf3 Routed eBGP QoS TBF Shaping & UDP Jitter Monitoring

## Opening CTA
Welcome everyone! Before we measure live routed FRR eBGP throughput, enforce a 20 Mbps Linux `tc tbf` QoS shaper, and quantify UDP jitter with `iperf3`, check out our hands-on networking and cloud security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Live Demo Script
1. **5-Node Routed eBGP Topology (`gns3/topology.png`):** Show `NetOps-Iperf-Client` (`10.115.10.10`), `R1-Edge (AS 65321)`, `R2-Core (AS 65322)`, `Prod-Iperf-Server` (`172.16.115.20:5201`), and `WAN-Flood` (`198.51.100.20`).
2. **Prove WAN Isolation (`T1`):** Run `iperf3` from `WAN-Flood` and verify `R1-Edge` drop counters increment.
3. **Baseline Unshaped TCP Throughput (`T2`):** Run `iperf3 -c 172.16.115.20 -t 2 -J` and observe full routed line-rate throughput.
4. **Live 20 Mbps QoS Token-Bucket Shaping (`T3`):** Apply `tc qdisc replace dev eth1 root tbf rate 20mbit burst 64kbit latency 50ms` on `R1-Edge` and re-run `iperf3` — watch throughput lock strictly to `~20 Mbps`!
5. **UDP Jitter Injection (`T4`):** Apply `tc netem delay 15ms 4ms` and run `iperf3 -u -b 10M -t 3 -J` to quantify live UDP jitter.
6. **QoS Recovery & PCAP Proof (`T5` & `T6`):** Remove `tc qdisc`, verify throughput recovery, and inspect `captures/iperf3-qos.pcap`.

## Closing CTA
Thanks for watching! Explore all of our hands-on networking, QoS, and cloud security classes on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
