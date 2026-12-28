# Demo Walkthrough — Prometheus Node Exporter SecOps Kernel & NIC Telemetry Lab

## Opening & CTA
Welcome to Network Technician! Before we build and verify a live 3-zone SecOps host and network telemetry lab with `prometheus/node_exporter` v1.13.1 (14,076★) in GNS3, check out our structured networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and resources.

## Step-by-Step Live Walkthrough
1. **Topology & Metrics Security:** Review `gns3/topology.png` showing how `Edge-FRR-FW` blocks external WAN scraping of `:9100` while allowing `SOC-Scraper`.
2. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py`.
3. **Live Verification (`6/6 PASS`):** Run `python3 scripts/verify.py`:
   - External `WAN -> DMZ :9100` metrics recon dropped by `Edge-FRR-FW`
   - `SOC-Scraper` ingests `node_exporter v1.13.1` kernel & `eth0` NIC metrics
   - 40-request WAN HTTP burst increments `eth0` packets/bytes & `Tcp_PassiveOpens`
   - Custom atomic textfile collector exports `secops_firewall_default_drop=1` & catches SSH brute-force spike `14 -> 42`
   - Wire PCAP (`captures/node-exporter-secops.pcap`) proves live `:9100` scrapes and `:8080` bursts.

## Closing & CTA
Thank you for watching! Replicate this lab using `gns3/node-exporter-secops-kernel-net-telemetry.gns3project` or `scripts/build_gns3_lab.py`. Check out our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!
