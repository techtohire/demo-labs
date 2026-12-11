# ApexHunter Report: Clean Baseline - False-Positive Validation Hunt
**Author:** Network Technician Demo Lab
**Hypothesis:** A clean corporate telemetry baseline with normal workstation browsing, internal SMB/Kerberos traffic, and legitimate backup server operations should produce zero hits across all four Beacon-to-Breach deterministic detection rules.
**Severity:** Informational

## MITRE ATT&CK Mapping
```json
{
  "name": "Clean Baseline - False-Positive Validation Hunt",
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
    }
  ]
}
```

## Execution Flow (Mermaid)
```mermaid
graph TD
    step1_c2_beaconing("step1_c2_beaconing[0 hits]")
    step1_c2_beaconing --> step2_initial_access_office_ps
    step2_initial_access_office_ps("step2_initial_access_office_ps[0 hits]")
    step2_initial_access_office_ps --> step3_credential_dump
    step3_credential_dump("step3_credential_dump[0 hits]")
    step3_credential_dump --> step4_lateral_movement_pth
    step4_lateral_movement_pth("step4_lateral_movement_pth[0 hits]")
```

## Detailed Results
### Step: step1_c2_beaconing - Check clean Zeek connection logs for periodic outbound HTTPS C2 beaconing
- **Hits Count:** 0

### Step: step2_initial_access_office_ps - Check clean Sysmon logs across all hosts for Office applications spawning PowerShell or scripting interpreters
- **Hits Count:** 0

### Step: step3_credential_dump - Check clean Sysmon logs across all hosts for LSASS memory dumping tool invocations or LSASS process access
- **Hits Count:** 0

### Step: step4_lateral_movement_pth - Check clean Security logs across all hosts for anomalous NTLM Type 3 network logons with KeyLength=0
- **Hits Count:** 0
