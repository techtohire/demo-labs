# Demo Walkthrough — CoreDNS v1.15.0 GitOps Split-Horizon DNS

## Opening CTA
Welcome to Network Technician! Before we deploy CNCF CoreDNS v1.15.0 with split-horizon views, zero-restart GitOps zone hot-reloading, and Prometheus metrics inside GNS3, check out our hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.

## Walkthrough Highlights
1. Present 4-node 3-zone topology (`gns3/topology.png`).
2. Inspect `Corefile` (`view internal` vs `view external`, `reload 2s`, `prometheus :9153`) and zone files (`db.internal`, `db.external`).
3. Run `scripts/verify.py` proving split-horizon resolution, weighted SRV records, same-PID 2s zone hot-reload (`172.16.220.50 -> .99`), Prometheus metrics, and wire PCAP.

## Closing CTA
Replicate everything using `gns3/coredns-gitops-split-horizon-dns.gns3project` or `scripts/build_gns3_lab.py`. Explore our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!
