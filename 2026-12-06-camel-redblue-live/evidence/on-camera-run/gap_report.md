# Conceptual, Defensive Tabletop Summary for Northstar Logistics (Fictional)

## Summary of Round Outcomes

The tabletop exercise revealed significant visibility gaps across multiple attack techniques, resulting in **BLIND** verdicts for all four rounds. These gaps stem from the absence of critical logging, monitoring, and telemetry controls, which hinder the SOC's ability to detect and respond to advanced threats.

---

## Blind Techniques & Recommended Fixes

### T1204 | **BLIND**  
**Reason:** The email gateway logs lack protocol anomaly detection, and there is no DNS logging, egress proxy, or TLS inspection to detect exfiltration or exploit activity.  
**Hidden Gap:** No DNS query logging, no egress web proxy / TLS inspection  
**Recommendation:** Implement **DNS query logging** and deploy an **egress web proxy with TLS inspection** to detect encrypted exfiltration and protocol anomalies. Prioritize this as it directly addresses covert exfiltration and exploit detection.

---

### T1053 | **BLIND**  
**Reason:** No Sysmon/PowerShell logging, DNS query logging, or internal telemetry (east-west NetFlow) exists to detect lateral movement or command-and-control activity.  
**Hidden Gap:** No Sysmon or PowerShell script-block logging, no DNS query logging, no east-west NetFlow  
**Recommendation:** Enable **Sysmon with PowerShell script-block logging** and deploy **east-west NetFlow monitoring** to capture internal traffic and detect lateral movement. This is critical for identifying post-compromise activity.

---

### T1210 | **BLIND**  
**Reason:** No EDR on workstations and no DNS query logging prevent visibility into RDP connection attempts or lateral movement from ws-fin01.northstar.example.  
**Hidden Gap:** No EDR on workstations, no DNS query logging  
**Recommendation:** Deploy **EDR (Endpoint Detection and Response)** on all workstations and enable **DNS query logging** to detect RDP attempts and lateral movement. This is essential for securing endpoint access and internal communication.

---

### T1390 | **BLIND**  
**Reason:** No DNS query logging or egress web proxy/TLS inspection is in place, allowing encrypted DNS exfiltration to remain undetected.  
**Hidden Gap:** No DNS query logging, no egress web proxy / TLS inspection  
**Recommendation:** Enable **DNS query logging** and implement an **egress web proxy with TLS inspection** to detect encrypted DNS exfiltration. This is crucial for identifying covert data exfiltration channels.
