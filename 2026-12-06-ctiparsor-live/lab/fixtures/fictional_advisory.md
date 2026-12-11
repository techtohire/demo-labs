# Fictional SOC Threat Advisory: UNC-9901 (CopperLoom) FrostBeacon Campaign

**Notice:** This is a completely fictional, defensive-only threat advisory created for offline SOC training using RFC 5737 documentation addresses and RFC 2606 example domains.

## Summary
In November 2026, SOC analysts investigated a fictional intrusion attributed to **UNC-9901** (also tracked as **CopperLoom**) targeting the energy and manufacturing sectors in North America. The actor delivered the **FrostBeacon** loader via spearphishing emails containing a malicious link and established persistent command-and-control (C2) channels over HTTPS and DNS.

## Malware Analysis & Observed Behaviors
1. **Initial Delivery:** Targeted employees received phishing emails from `billing-alert[at]updates.example.org` directing them to `hxxps://updates[.]example[.]org/api/v1/stage2.bin`.
2. **Execution:** Upon retrieval, a launcher script executed an encoded PowerShell command that wrote the **FrostBeacon** binary to `/opt/frostbeacon/updater` and launched it in memory.
3. **Persistence:** FrostBeacon installed a recurring scheduled task via `/etc/cron.d/frostbeacon-sync` to restart the implant every 15 minutes after reboot.
4. **Command and Control:** The implant beaconed over HTTPS to `c2.example.net` (`198.51.100[.]77`) and used periodic DNS TXT queries to `telemetry.example.com` (`203.0.113.19`) as a fallback channel. Initial staging traffic was observed from `192.0.2.44`.

## Vulnerabilities
Analysts observed attempts to exploit **CVE-2099-0001** (fictional remote parsing flaw) on an internet-facing edge gateway during reconnaissance, though initial access succeeded via phishing.

## Indicators of Compromise (IoCs)
- **IPv4 (RFC 5737):** `192.0.2.44`, `198.51.100[.]77`, `203.0.113.19`
- **Domains (RFC 2606):** `c2.example.net`, `updates.example.org`, `telemetry.example.com`
- **URL:** `hxxps://updates[.]example[.]org/api/v1/stage2.bin`
- **Email:** `billing-alert[at]updates.example.org`
- **SHA-256 (FrostBeacon loader, synthetic):** `a76655681e2aa75e340f58c326dcf733b6bc6390a1f58a6c61bc863e192d5c36`
- **SHA-256 (FrostBeacon payload, synthetic):** `6df15fc85128b45b49f95bd1640850f84a319ab11275f80292d273978b98caaf`
- **MD5 (FrostBeacon loader, synthetic):** `e849b682c87efc470b9aaa123e5c52d1`
- **File Paths:** `/opt/frostbeacon/updater`, `/etc/cron.d/frostbeacon-sync`

## Attribution & Scope Boundaries
Evidence links this activity to **UNC-9901 / CopperLoom** based on FrostBeacon beacon headers. Telemetry review confirmed that the actor did **not** perform credential dumping, lateral movement, or ransomware file encryption before containment.

## Defensive Recommendations
Block the listed documentation IPs and example domains in lab detection rules, alert on encoded PowerShell execution, and audit scheduled tasks under `/etc/cron.d/`.
