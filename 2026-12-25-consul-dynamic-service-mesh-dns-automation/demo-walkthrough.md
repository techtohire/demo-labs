# Recording-Ready Demo Walkthrough: HashiCorp Consul v2.1.1 Dynamic Service Discovery & DNS Failover

## Intro & Viewer Resources
- **On screen:** Show `gns3/topology.png` and `https://github.com/hashicorp/consul` (`30,163★`).
- **Narration cue:**
  > Welcome! Before we build this live Network Automation lab with HashiCorp Consul v2.1.1 in GNS3, be sure to check out our complete networking, cloud, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides.
  > Today we're demonstrating zero-touch service discovery, automatic 2-second HTTP health-checked DNS failover, automatic self-healing re-admission, and versioned NetOps KV automation across a 3-zone routed GNS3 fabric!

## Live Verification Highlights (`python3 scripts/verify.py`)
1. Consul v2.1.1 Raft leader elected (`10.26.10.10:8300`), OOB-NAT `DOWN`.
2. Baseline DNS query `corp-api.service.consul` returns BOTH healthy backends (`172.16.26.11`, `172.16.26.12`).
3. Live crash of `App-Node-A` (`.11`) triggers automatic Consul DNS failover → returns ONLY `172.16.26.12` (`App-Node-B`)!
4. Restart of `App-Node-A` automatically re-admits `.11` back into DNS with zero manual changes!
5. Consul KV NetOps policy update increments `ModifyIndex` cleanly + wire-level PCAP captured in `captures/consul-dns-failover.pcap`.

## Outro & Viewer Resources
- **Narration cue:**
  > Six out of six checks passed live in GNS3! For more hands-on networking, automation, and security engineering labs, explore our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about. Thanks for watching!
