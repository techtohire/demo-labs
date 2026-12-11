# ApexHunter Report: Beaconing + Lateral Movement Hunt (Synthetic Lab)
**Author:** SOC Hunt Team (lab)
**Hypothesis:** A compromised internal host is beaconing to an external C2 on a fixed interval and is being used to move laterally and dump credentials.
**Severity:** high

## MITRE ATT&CK Mapping
```json
{
  "name": "Beaconing + Lateral Movement Hunt (Synthetic Lab)",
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
      "techniqueID": "T1021.002",
      "color": "#ff6666",
      "comment": "Detected via ApexHunter"
    },
    {
      "techniqueID": "T1003.001",
      "color": "#ff6666",
      "comment": "Detected via ApexHunter"
    },
    {
      "techniqueID": "T1053.005",
      "color": "#ff6666",
      "comment": "Detected via ApexHunter"
    },
    {
      "techniqueID": "T1059.001",
      "color": "#ff6666",
      "comment": "Detected via ApexHunter"
    }
  ]
}
```

## Execution Flow (Mermaid)
```mermaid
graph TD
    step_1_beaconing("step_1_beaconing{1 hits - SUSPICIOUS}")
    step_1_beaconing --> step_2_c2_dns
    step_2_c2_dns("step_2_c2_dns{3 hits - SUSPICIOUS}")
    step_2_c2_dns --> step_3_lateral
    step_3_lateral("step_3_lateral{7 hits - SUSPICIOUS}")
    step_3_lateral --> step_4_credaccess
    step_4_credaccess("step_4_credaccess{1 hits - SUSPICIOUS}")
    step_4_credaccess --> step_5_agentic_initial_access
    step_5_agentic_initial_access("step_5_agentic_initial_access{1 hits - SUSPICIOUS}")
```

## Detailed Results
### Step: step_1_beaconing - Network: find internal hosts with regular, low-jitter, fixed-size connections to an EXTERNAL host (classic C2 beacon)
- **Hits Count:** 1
- **LLM Reasoning:** The dataset shows a single connection from a known APT beacon C2 IP address (203.0.113.37) to a benign HTTPS port (443). The connection count (18), average interval (60.1 seconds), and jitter (1.85 seconds) suggest a periodic and consistent communication pattern, which is characteristic of automated C2 traffic. The use of a known malicious IP address as the destination further supports this conclusion.
- **Suspicious:** True
- **Confidence:** 95%
- **Summary:** The connection to the known malicious IP address (203.0.113.37) with a consistent interval and jitter is suspicious and indicative of automated C2 traffic.

### Step: step_2_c2_dns - Confirm the callback: DNS queries from the beacon host {{beacon_host}}, cross-referenced with the local threat-intel feed
- **Hits Count:** 3
- **LLM Reasoning:** The domain 'sync.cdn-update.test' is queried 18 times, which is significantly higher than the other domains. The enrichment indicates it is a C2 callback domain, which is synthetic and used for testing. Given its high query frequency and the enrichment, it is highly suspicious.
- **Suspicious:** True
- **Confidence:** 95%
- **Summary:** The domain 'sync.cdn-update.test' is queried 18 times, indicating a high volume of suspicious activity. The enrichment confirms it is a C2 callback domain, making it highly suspicious.

### Step: step_3_lateral - Pivot: did the beacon host {{beacon_host}} authenticate to other servers (Type 3 logons, key length 0) and touch admin shares?
- **Hits Count:** 7
- **LLM Reasoning:** The dataset shows multiple logons and share accesses from the beacon host (192.0.2.15) to the file server (192.0.2.10) and domain controller (192.0.2.40). The user 'svc_backup' is consistently accessing the 'ADMIN$' and 'C$' shares, which is suspicious. The key_length 0 indicates pass-the-hash, and the repeated access patterns suggest lateral movement. The beacon host is also attempting to access the target host directly (4624 event), which is another sign of lateral movement.
- **Suspicious:** True
- **Confidence:** 85%
- **Summary:** The dataset indicates suspicious activity with repeated access to critical shares and a beacon host attempting to access the target host directly. This suggests potential lateral movement and pass-the-hash techniques.

### Step: step_4_credaccess - On the targeted servers, look for credential-access behavior (process access to LSASS)
- **Hits Count:** 1
- **LLM Reasoning:** The event indicates that the process 'rundll32.exe' is attempting to access the LSASS process with full control. This is suspicious as it suggests potential credential dumping. However, the process is running under the SYSTEM account, which is typically used for system services and is less likely to be associated with malicious activities.
- **Suspicious:** True
- **Confidence:** 70%
- **Summary:** A non-system process ('rundll32.exe') is attempting to access LSASS with full control, which is suspicious. However, the SYSTEM account suggests this might be a legitimate system activity.

### Step: step_5_agentic_initial_access - Autonomous step: let the LLM write a DuckDB query to reconstruct how the beacon host was first compromised
- **Hits Count:** 1
- **LLM Reasoning:** The provided data shows a PowerShell command executed by user 'alice' on host '192.0.2.15'. The command is obfuscated and likely contains malicious code. However, without additional context such as the presence of a beacon, lateral movement, or credential access, this event alone does not conclusively indicate a full intrusion.
- **Suspicious:** True
- **Confidence:** 30%
- **Summary:** Initial PowerShell command executed by user 'alice' on host '192.0.2.15'. No additional indicators of a full intrusion such as beaconing, lateral movement, or credential access are present.
