# ApexHunter Report: Beacon to Breach - Autonomous SOC Threat Hunt
**Author:** Network Technician Demo Lab
**Hypothesis:** A finance workstation was compromised via an Excel-spawned PowerShell beacon to an external C2 host, followed by LSASS credential dumping, NTLM Pass-the-Hash lateral movement to internal servers, and post-compromise persistence and data exfiltration.
**Severity:** Critical

## MITRE ATT&CK Mapping
```json
{
  "name": "Beacon to Breach - Autonomous SOC Threat Hunt",
  "versions": {
    "layer": "4.4",
    "navigator": "4.4",
    "platform": "2.0"
  },
  "techniques": [
    {
      "techniqueID": "T1071.001",
      "color": "#ff6666",
      "comment": "Detected via ApexHunter"
    },
    {
      "techniqueID": "T1566.001",
      "color": "#ff6666",
      "comment": "Detected via ApexHunter"
    },
    {
      "techniqueID": "T1059.001",
      "color": "#ff6666",
      "comment": "Detected via ApexHunter"
    },
    {
      "techniqueID": "T1003.001",
      "color": "#ff6666",
      "comment": "Detected via ApexHunter"
    },
    {
      "techniqueID": "T1550.002",
      "color": "#ff6666",
      "comment": "Detected via ApexHunter"
    },
    {
      "techniqueID": "T1053.005",
      "color": "#ff6666",
      "comment": "Detected via ApexHunter"
    },
    {
      "techniqueID": "T1041",
      "color": "#ff6666",
      "comment": "Detected via ApexHunter"
    }
  ]
}
```

## Execution Flow (Mermaid)
```mermaid
graph TD
    step1_c2_beaconing("step1_c2_beaconing{1 hits - SUSPICIOUS}")
    step1_c2_beaconing --> step2_initial_access_office_ps
    step2_initial_access_office_ps("step2_initial_access_office_ps[1 hits]")
    step2_initial_access_office_ps --> step3_credential_dump
    step3_credential_dump("step3_credential_dump[2 hits]")
    step3_credential_dump --> step4_lateral_movement_pth
    step4_lateral_movement_pth("step4_lateral_movement_pth[4 hits]")
    step4_lateral_movement_pth --> step5_agentic_post_compromise
    step5_agentic_post_compromise("step5_agentic_post_compromise{2 hits - SUSPICIOUS}")
```

## Detailed Results
### Step: step1_c2_beaconing - Detect periodic outbound HTTPS C2 beaconing in Zeek connection logs and enrich against threat intelligence
- **Hits Count:** 1
- **LLM Reasoning:** The internal workstation 'WS-FIN-04.corp.example' (src_ip: 192.0.2.44) is establishing persistent HTTPS connections (59 beacons) to a known C2 infrastructure (dst_ip: 203.0.113.77, dst_host: cdn-telemetry.updates.test). The beaconing pattern (60s interval, low deviation) and high-confidence C2 indicators (OP-BEACON-DEMO campaign) strongly suggest malicious exfiltration activity. Internal hosts communicating with synthetic C2 endpoints are classic indicators of compromise.
- **Suspicious:** True
- **Confidence:** 95%
- **Summary:** Internal workstation WS-FIN-04 is beaconing to confirmed C2 infrastructure (OP-BEACON-DEMO) via HTTPS. High-confidence indicators and consistent beaconing pattern indicate active C2 communication.

### Step: step2_initial_access_office_ps - Pivot to Patient Zero in Sysmon logs to detect Office applications spawning PowerShell or scripting interpreters
- **Hits Count:** 1

### Step: step3_credential_dump - Detect LSASS memory dumping tool invocations and suspicious LSASS process access on Patient Zero
- **Hits Count:** 2

### Step: step4_lateral_movement_pth - Detect anomalous NTLM Type 3 network logons with KeyLength=0 (Pass-the-Hash) originating from Patient Zero
- **Hits Count:** 4

### Step: step5_agentic_post_compromise - Agentic LLM hunt for post-compromise persistence, archive staging, and large outbound data exfiltration
- **Hits Count:** 2
- **LLM Reasoning:** The first event shows a scheduled task (schtasks.exe) creating a PowerShell script (sync.ps1) with SYSTEM privileges for daily execution, indicating persistence. The second event logs a file (fin_q1_archive.zip) in ProgramData, a common location for malicious staging. Together, these suggest a persistence mechanism via scheduled tasks and potential data exfiltration or archive-based lateral movement.
- **Suspicious:** True
- **Confidence:** 85%
- **Summary:** Persistence via scheduled task with SYSTEM privileges and staged archive activity in ProgramData. The PowerShell script and ZIP file may support data exfiltration or lateral movement.
