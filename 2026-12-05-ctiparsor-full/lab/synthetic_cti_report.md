# Synthetic Threat Advisory: Operation CopperBeacon (RFC 5737 Lab Exercise)

**TLP:CLEAR** | **Date:** 2026-12-05 | **Author:** Network Technician Synthetic CTI Lab

> Notice: All IP addresses (RFC 5737), domains (RFC 2606), hashes, and actor names in this advisory are 100% synthetic training fixtures.

## Executive Summary

During a December 2026 tabletop exercise, analysts observed a simulated intrusion cluster tracked as **CopperBeacon** targeting edge network operations workstations. The campaign delivered a macro-enabled document that executed encoded PowerShell (`T1059.001`) and deployed a lightweight Go implant named **SyncPulse**.

## Observed Tactics, Techniques, and Procedures (TTPs)

- **Spearphishing Attachment (T1566.001):** Analysts observed a lure document named `Q4_BGP_Cutover.docm` spawning `powershell.exe` from `winword.exe`.
- **PowerShell Execution (T1059.001):** The macro ran `powershell.exe -nop -w hidden -enc` to stage `SyncPulse` in `C:\Users\Public\syncpulse.exe`.
- **Web Protocols Command and Control (T1071.001):** `SyncPulse` beaconed every 60 seconds over HTTPS to `https://c2-sync.example/api/heartbeat` resolving to `203.0.113.77`.
- **Domain Generation Algorithms (T1568.002):** Fallback queries rotated across subdomains of `beacon-fallback.example` from internal host `198.51.100.42`.
- **Exploitation of Vulnerability:** CopperBeacon attempted to exploit `CVE-2024-3094` style supply-chain checks before falling back to local credential harvesting (`T1003.001`).

## Indicators of Compromise (Synthetic)

- C2 IPv4: `203.0.113.77`
- Compromised Lab Host IPv4: `198.51.100.42`
- C2 Domain: `c2-sync.example`
- Fallback Domain: `beacon-fallback.example`
- C2 URL: `https://c2-sync.example/api/heartbeat`
- Implant SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
- Related CVE: `CVE-2024-3094`
