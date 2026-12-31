# Demo Walkthrough: Wazuh 4.10.6 + Host-Based Suricata 7 Correlated IDS & Cisco IOSv Containment Lab

> **Opening CTA:** Check out hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/, and visit https://www.techtohire.com/about if you need network or security consulting help.

## Walkthrough Flow
1. **Introduction & 5-Question Framing:** Explain why single-sensor SOC monitoring misses multi-stage attacks and why we deploy host-based Suricata 7 directly on `DMZ-App-Server` alongside `/var/log/auth.log` -> `wazuh-agent 4.10.6` -> `SOC-Wazuh`.
2. **Core Concepts & Jargon Flowchart:** Host-based Suricata IDS (`AF_PACKET`), structured `eve.json`, Wazuh SIEM/XDR correlation (`local_rules.xml`), MITRE ATT&CK (`T1046` & `T1110`), and surgical perimeter ACL containment (`WAN_CONTAIN_IN`).
3. **Architecture & 1-Hop-at-a-Time Packet Walks:** Walk both Stage 1/2 attack ingestion (`WAN-Attacker` -> `Cisco-DMZ-FW` -> `Cisco-DMZ-SW` -> `DMZ-App-Server` -> `SOC-Wazuh`) and surgical perimeter containment.
4. **Config Walkthrough:** Line-by-line review of `configs/suricata.yaml`, `configs/local.rules`, and `configs/local_rules.xml`.
5. **Live Baseline (`s04_00`, `s04_01`):** Show Cisco IOSv interfaces, `suricata -T`, Wazuh agent `Active`, and `Corp-Client` HTTP `200 DMZ_APP_OK` with `0` false alerts.
6. **Live Two-Stage Attack & Containment (`s05_00`, `s05_01`, `s05_02`):** Launch Nmap SYN/version scan (`SIDs 1000101/1000102/1000104`), launch 12-attempt SSH brute-force (`auth.log` + Wazuh `100201`/`100202`), apply `WAN_CONTAIN_IN` on `Cisco-DMZ-FW`, prove deny counters rise and hold steady while idle, and confirm `Corp-Client` HTTP `:8080` still returns `DMZ_APP_OK`.
7. **Live Troubleshooting & Surgical Rollback/Restore (`s06_00`, `s06_01`):** Verify `HOME_NET`, `ossec.conf` `eve.json` stanza, and `agent_control -i 001`; surgically detach `WAN_CONTAIN_IN` (baseline reachability returns) and re-attach (protection restored).
8. **Light-Theme Wazuh Dashboard Raw-Record Trace (`s07_00`, `s07_01`):** Show correlated Suricata `100201` + SSHD `100202`/`5710` alerts side-by-side and expand each alert row on camera straight to raw `eve.json` `signature_id` and raw `auth.log` `full_log`.
9. **5-Question Knowledge Check Quiz & Closing Summary.**

> **Closing CTA:** Explore hands-on courses at https://www.udemy.com/user/ccai/ and reach out for consulting services at https://techtohire.com / https://www.techtohire.com/about.
