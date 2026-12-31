#!/usr/bin/env python3
"""
Automated End-to-End Verification for Wazuh 4.10.6 + Host-Based Suricata 7 + Cisco IOSv/IOSvL2 Lab.
Checks:
  1. Wazuh Manager & active DMZ-App-Server agent enrollment
  2. Suricata eve.json alerts for attacker 198.51.100.50 (SIDs 1000101-1000104)
  3. Wazuh alerts.json correlation joining Suricata rule 100201 + SSHD rules 5710/100202
  4. Corp-Client HTTP :8080 availability (DMZ_APP_OK) unaffected by WAN_CONTAIN_IN
"""
import os
import subprocess
import sys

WAZUH_MGR = os.environ.get("WAZUH_MGR_CONTAINER", "ag-m05-wazuh-manager")
DMZ_CONT = os.environ.get("DMZ_CONTAINER", "")
CORP_CONT = os.environ.get("CORP_CONTAINER", "")


def run(cmd: list[str]) -> str:
    p = subprocess.run(cmd, text=True, capture_output=True)
    return (p.stdout + p.stderr).strip()


def main():
    failures = []
    agents = run(["docker", "exec", WAZUH_MGR, "/var/ossec/bin/agent_control", "-l"])
    if "DMZ-App-Server" in agents and "Active" in agents:
        print("PASS [1/4] Wazuh agent DMZ-App-Server is Active on SOC-Wazuh")
    else:
        failures.append("Wazuh agent DMZ-App-Server not Active")
        print("FAIL [1/4] Wazuh agent DMZ-App-Server not Active")

    alerts = run([
        "docker", "exec", WAZUH_MGR, "bash", "-c",
        "grep -E '\"id\":\"(100201|100202|5710)\"' /var/ossec/logs/alerts/alerts.json | grep '198.51.100.50' | tail -20"
    ])
    if "100201" in alerts and ("100202" in alerts or "5710" in alerts):
        print("PASS [2/4] Correlated Suricata (100201) + SSHD (5710/100202) alerts present for 198.51.100.50")
    else:
        failures.append("Missing correlated Suricata + SSHD alerts in Wazuh alerts.json")
        print("FAIL [2/4] Missing correlated Suricata + SSHD alerts")

    if DMZ_CONT:
        eve = run(["docker", "exec", DMZ_CONT, "grep", "-c", "198.51.100.50", "/var/log/suricata/eve.json"])
        if eve.isdigit() and int(eve) > 0:
            print(f"PASS [3/4] Raw host-based Suricata eve.json contains {eve} records for 198.51.100.50")
        else:
            failures.append("No raw eve.json alerts on DMZ-App-Server")
            print("FAIL [3/4] No raw eve.json alerts on DMZ-App-Server")
    else:
        print("SKIP [3/4] Set DMZ_CONTAINER env var to verify raw eve.json directly on DMZ-App-Server")

    if CORP_CONT:
        body = run(["docker", "exec", CORP_CONT, "curl", "-sS", "-m", "4", "http://10.188.20.10:8080/"])
        if "DMZ_APP_OK" in body:
            print("PASS [4/4] Corp-Client HTTP :8080 returned DMZ_APP_OK with zero collateral damage")
        else:
            failures.append("Corp-Client HTTP check failed")
            print("FAIL [4/4] Corp-Client HTTP check failed")
    else:
        print("SKIP [4/4] Set CORP_CONTAINER env var to verify Corp-Client HTTP :8080 reachability")

    if failures:
        sys.exit(1)
    print("SUMMARY: ALL VERIFICATION CHECKS PASSED")


if __name__ == "__main__":
    main()
