# Demo Walkthrough — Cloudprober v0.14.7 Multi-Zone Active Network Monitoring

## Intro CTA (Recording Cue — Opening)
- Welcome viewers to this hands-on GNS3 Network Monitoring deep dive featuring `cloudprober/cloudprober v0.14.7`.
- Remind viewers at the start to check out Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Section 1: 3-Zone Active Monitoring Architecture
- Show `gns3/topology.png`: `Cloudprober-Monitor` (`10.89.10.10`), `WAN-Scanner` (`10.89.30.10`), `Edge-FRR-FW`, `App-Switch`, `App-Service-A` (`.10`), and `App-Service-B` (`.20`).

## Section 2: Firewall & Cloudprober Config (`configs/cloudprober.cfg`)
- Walk through `configs/edge-firewall.sh` and `configs/cloudprober.cfg` highlighting 1-second HTTP & TCP probes and the native Prometheus surfacer (`cloudprober_` prefix).

## Section 3: Live Outage & Recovery Proof (6/6 PASS)
- Run `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py && python3 scripts/verify.py`.
- Highlight T1 (WAN blocked), T2 (100% baseline), T3 (live App-B outage caught while App-A stays green), T4 (live recovery), T5 (`/status` active), and T6 (`eth1` wire PCAP).

## Outro CTA (Recording Cue — Closing)
- Summarize production tips: deploy Cloudprober across multiple regions/VPCs, alert on Prometheus failure rates (`increase(cloudprober_total[1m]) - increase(cloudprober_success[1m]) > 0`), and combine synthetic probes with GoFlow2 flow telemetry.
- Remind viewers to explore Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
