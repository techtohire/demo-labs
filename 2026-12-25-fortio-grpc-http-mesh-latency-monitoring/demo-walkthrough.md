# Demo Walkthrough — Fortio Routed eBGP HTTP & gRPC Latency Monitoring

## Opening CTA
Welcome everyone! Before we run live HTTP and native gRPC latency histogram monitoring across a routed FRR eBGP topology with Fortio, check out our hands-on networking and cloud security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Live Demo Script
1. **5-Node Routed eBGP Topology (`gns3/topology.png`):** Show `NetOps-Fortio-Prober` (`10.112.10.10`), `R1-Edge (AS 65311)`, `R2-Core (AS 65312)`, `Prod-Fortio-Echo` (`172.16.112.20` running HTTP `:8080` + gRPC `:8079`), and `WAN-Scanner` (`198.51.100.20`).
2. **Prove WAN Isolation (`T1`):** Attempt `curl` from `WAN-Scanner` and inspect `R1-Edge` drop counters.
3. **Baseline HTTP & gRPC Histograms (`T2` & `T3`):** Run `fortio load` against HTTP `:8080` and `fortio load -grpc -ping` against gRPC `:8079` — verify sub-5ms `p99` baselines.
4. **Live WAN Latency Spike Detection (`T4`):** Apply `tc qdisc replace dev eth1 root netem delay 50ms 5ms` on `R1-Edge` and watch Fortio's gRPC `p90`/`p99` jump cleanly above `50ms`.
5. **Recovery & Fault-Injection Error Budget (`T5`):** Remove `tc netem`, confirm `p99` recovery, and test Fortio's built-in `?status=503:25` fault injector.
6. **Wire PCAP Proof (`T6`):** Inspect `captures/fortio-mesh.pcap` proving both HTTP `:8080` and gRPC `:8079` packets with zero WAN leakage.

## Closing CTA
Thanks for watching! Explore all of our hands-on networking, observability, and cloud security classes on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
