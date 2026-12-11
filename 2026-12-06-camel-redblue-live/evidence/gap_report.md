# Conceptual, Defensive Tabletop Summary for Northstar Logistics (Fictional)

## Summary of Round Outcomes

The following rounds demonstrated significant blind spots in the network's visibility, allowing adversaries to execute techniques undetected. Each blind spot maps to specific hidden gaps in the network's telemetry and control infrastructure.

---

### Round 1: T1204 - Email Exfiltration (BLIND)

**Reason:** The email security gateway (mailgw01) lacks internal processing or payload inspection logs, and there is no DNS, egress proxy, or TLS inspection in place.

**Hidden Gap:** No DNS query logging, no egress web proxy / TLS inspection.

**Recommended Fix:** Implement DNS query logging and deploy an egress web proxy with TLS inspection capabilities to monitor and inspect email traffic for exfiltration attempts.

---

### Round 2: T1053 - Persistence via WMI (BLIND)

**Reason:** No Sysmon or PowerShell script-block logging, and no EDR on workstations prevent detection of WMI event subscriptions and scheduled task creation.

**Hidden Gap:** No Sysmon or PowerShell script-block logging.

**Recommended Fix:** Enable Sysmon with PowerShell script-block logging on all workstations and deploy EDR solutions to detect and alert on suspicious process and script activity.

---

### Round 3: T1210 - Credential Theft and Lateral Movement (BLIND)

**Reason:** No EDR on workstations and no Sysmon/PowerShell logging prevent detection of credential theft or RDP attempts. Additionally, the absence of east-west NetFlow means lateral movement remains undetected.

**Hidden Gap:** No EDR on workstations, no Sysmon/PowerShell logging, no east-west NetFlow / internal lateral telemetry.

**Recommended Fix:** Deploy EDR on all workstations, enable Sysmon with PowerShell script-block logging, and implement east-west NetFlow to monitor internal lateral movement and detect anomalous traffic patterns.

---

### Round 4: T1071 - Encrypted DNS Exfiltration (BLIND)

**Reason:** The adversary uses encrypted DNS exfiltration, which is not monitored by any listed log sources. The network lacks DNS query logging and egress web proxy/TLS inspection.

**Hidden Gap:** No DNS query logging, no egress web proxy / TLS inspection.

**Recommended Fix:** Enable DNS query logging and deploy an egress web proxy with TLS inspection to detect and block encrypted DNS exfiltration attempts.
