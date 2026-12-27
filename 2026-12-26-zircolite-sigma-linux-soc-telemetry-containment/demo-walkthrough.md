# Demo Walkthrough — Zircolite v4.12.0 Sigma Linux Detection & Automated Containment in GNS3

## Intro & Viewer Reminder
Welcome! Before we build a live closed-loop Sigma SOC detection and firewall containment pipeline using **Zircolite v4.12.0** inside GNS3, check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Walkthrough Segments
1. **Live Telemetry Shipping:** Trigger clean and malicious Linux process events against `DMZ-App-Sensor` (`10.152.20.10:8080`) and watch them stream into `Zircolite-SOC-Collector` (`10.152.30.10:9100/ingest`).
2. **217 Official Sigma Linux Rules in <0.5s:** Execute `Zircolite v4.12.0` (`rules_linux.json`) and inspect the `CRITICAL` `Linux Reverse Shell Indicator` (`attack.t1059.004`) detection and SQLite Sigma query.
3. **Authenticated Firewall Containment (`401` vs `200`):** Show `Edge-FRR-FW`'s Containment API rejecting invalid tokens (`401`) and dynamically dropping `10.152.10.10` via `iptables-nft` when Zircolite confirms a `CRITICAL` threat.
4. **Post-Containment & Wire Proof:** Prove `10.152.10.10` is blocked cold while `DMZ -> SOC` telemetry remains healthy, backed by `captures/zircolite-soc-telemetry.pcap`.

## Outro & Viewer Reminder
Thanks for watching! Explore all our networking, SOC, and security courses on Udemy at https://www.udemy.com/user/ccai/ and connect with us at https://www.techtohire.com/about.
