# Recording Walkthrough — Yamato-Security/hayabusa v4.6.0 Sigma DFIR Timeline & C2 Containment

## Intro CTA
Welcome to Network Technician! In this hands-on GNS3 SecOps lab, we deploy **Yamato-Security/hayabusa v4.6.0** (**3,594+ stars**), a blazing-fast Rust Sigma threat-hunting and DFIR timeline generator loaded with **4,412 official SigmaHQ and Hayabusa rules**, to catch multi-stage DMZ intrusion telemetry in milliseconds and trigger authenticated surgical C2 firewall containment. Before we begin, check out our full networking, cloud, and cybersecurity courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Step-by-Step Demo Flow
1. **Architecture Walkthrough (`gns3/topology.png`):** Walk through the 6-node segmented lab: SOC DFIR Hunting VLAN (`Hayabusa-SOC-Hunter`), L3 Firewall (`Edge-Firewall-FRR` with `iptables-nft` + authenticated `:9000/block` API), DMZ segment (`DMZ-App-Clean` + `DMZ-App-Breached`), and External C2 segment (`External-C2-Drop :4444`).
2. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `HAYABUSA_DIR=/path/to/hayabusa python3 scripts/setup_lab.py`.
3. **Live Verification (`python3 scripts/verify.py`):**
   - **Check 1:** Ship benign and multi-stage attack Sysmon JSONL events across Edge-Firewall to the SOC collector and confirm pre-hunt C2 beacon reaches `:4444`.
   - **Check 2:** Execute `hayabusa dfir-timeline -J` across 4,412 rules, catching `mklink` shadow-copy tampering, Base64 PowerShell `IEX`, and `certutil.exe` direct-IP download exclusively on `DMZ-App-Breached` (`0` false positives on `DMZ-App-Clean`).
   - **Check 3:** Inspect the generated executive DFIR HTML report (`captures/hayabusa-report.html`) and JSONL timeline (`captures/hayabusa-timeline.jsonl`).
   - **Check 4:** Demonstrate fail-closed Containment API (`401` without `X-API-Key` -> `200` with token).
   - **Check 5:** Prove surgical isolation: `Breached -> C2` is DROPPED, `Clean` stays online, and `Breached -> SOC` forensic telemetry remains open.
   - **Check 6:** Audit the live DMZ uplink PCAP (`captures/hayabusa-dmz-uplink.pcap`) proving real routed telemetry and C2 traffic with zero WAN leakage.

## Outro CTA
Thanks for watching Network Technician! Download the portable GNS3 project and automation scripts from the demo folder, and check out our Udemy courses at https://www.udemy.com/user/ccai/ and engineering resources at https://www.techtohire.com/about.
