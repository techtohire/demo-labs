# Demo Walkthrough — VictoriaLogs v1.57.0 SecOps LogsQL Threat-Hunting Lab

## Opening Reminder (Read to Viewers)
Welcome to Network Technician! Before we build an air-gapped three-zone GNS3 Security Operations lab powered by VictoriaLogs v1.57.0, block direct WAN-to-SIEM tampering at Edge-FRR-FW, stream real multi-vector firewall and WAF attack logs across routed subnets, and hunt MITRE ATT&CK techniques live with LogsQL, be sure to check out our structured hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.

## Step-by-Step Live Lab Cues
1. **Deploy Lab:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py` to launch `Attacker-WAN`, `Edge-FRR-FW`, `DMZ-App-GW`, and air-gapped `SOC-VictoriaLogs` (`:9428`, `OOB-eth1=down`).
2. **Perimeter Isolation Check:** Confirm `Attacker-WAN` (`10.32.30.10`) is blocked from connecting directly to `SOC-VictoriaLogs` (`10.32.10.10:9428`).
3. **Live Multi-Vector Attack:** Execute `python3 scripts/verify.py` to replay T1046 shadow-port drops, 18x T1110 brute-force logins (`401`), 12x T1190 SQLi/traversal probes (`403`), and 5 normal web requests (`200`).
4. **LogsQL Threat Hunting:** Highlight `mitre_id:in(T1046,T1110,T1190) | stats by (mitre_id, service, src_ip) count() as events | sort by (events) desc`, indexed field names, and the wire PCAP `captures/victorialogs-secops-ingest.pcap`.

## Closing Reminder (Read to Viewers)
Thank you for watching this live GNS3 VictoriaLogs v1.57.0 SecOps LogsQL threat-hunting masterclass! Be sure to explore our hands-on networking, cloud security, and automation courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.
