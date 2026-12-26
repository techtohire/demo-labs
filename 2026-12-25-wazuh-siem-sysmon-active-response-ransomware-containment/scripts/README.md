# Practice Scripts — Wazuh SIEM, Sysmon & Active Response Automated Ransomware Containment

This folder contains validated Wazuh detection XML rules, Active Response configuration, a safe `nftables` host isolation script that keeps Wazuh telemetry and SOC forensics reachable, and an offline XML/regex self-test script.

## Files

- `wazuh/local_ransomware_rules.xml`: Custom Wazuh rules detecting Shadow Copy deletion (`Rule 100510`, MITRE `T1490`), Office-spawned encoded PowerShell (`Rule 100511`, `T1059.001`), and rapid 25-files-in-30s FIM encryption bursts (`Rule 100520`, `T1486`).
- `wazuh/ossec-active-response.xml`: Real-time `whodata` FIM monitoring + Active Response binding triggering `isolate-host.sh` on Rules `100510` and `100520`.
- `active-response/isolate-host.sh`: Safe `nftables` quarantine script dropping all lateral and C2 traffic while preserving Wazuh Manager TCP `1514/1515` and the SOC forensics jump host.
- `test_wazuh_rules.py`: Offline validator checking XML well-formedness and verifying positive/negative regex matches (`python3 test_wazuh_rules.py`).
