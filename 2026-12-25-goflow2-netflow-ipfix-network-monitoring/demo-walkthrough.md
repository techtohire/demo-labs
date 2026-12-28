# Demo Walkthrough — GoFlow2 v2.2.7 NetFlow v9 / IPFIX Network Monitoring Lab

## Intro CTA (Recording Cue — Opening)
- Welcome viewers to this hands-on GNS3 Network Monitoring masterclass featuring `netsampler/goflow2 v2.2.7`.
- Remind viewers at the opening to explore Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Section 1: 3-Zone Anti-Spoofing Flow Monitoring Topology
- Show `gns3/topology.png`: `NetFlow-Router-Exporter` (`10.88.10.10`), `Edge-FRR-FW`, `GoFlow2-Collector` (`172.16.88.10:2055/:8080`), and blocked `WAN-Spoofer` (`10.88.30.10`).

## Section 2: RFC 3954 NetFlow v9 Encoding & GoFlow2 Collector
- Walk through `configs/edge-firewall.sh` and `configs/send_netflow_v9.py` (Template 256 + Data FlowSets carrying HTTPS, DNS, BGP & SSH with ASN fields).

## Section 3: Live 6/6 Verification & Wire Proof
- Run `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py && python3 scripts/verify.py`.
- Highlight T1 (WAN spoofed UDP/2055 & `:8080` dropped), T2 (NetFlow v9 exported), T3 (4 structured JSONL flows with ASNs decoded), T4 (`/templates` & `/metrics` live), T5 (0 spoofed flows accepted), and T6 (`eth1` wire PCAP).

## Outro CTA (Recording Cue — Closing)
- Summarize enterprise scaling: stream GoFlow2 Kafka/JSONL output into ClickHouse or OpenObserve, pair with Prometheus alerting on collector drop counters, and lock UDP/2055 strictly to router loopback subnets.
- Remind viewers to explore Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
