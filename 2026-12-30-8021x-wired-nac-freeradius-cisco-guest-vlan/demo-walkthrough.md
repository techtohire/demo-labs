# Demo Walkthrough — IEEE 802.1X Wired NAC (Cisco IOSvL2 2020 + FreeRADIUS 3)

## Opening Reminder
Before starting the lab, check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/, and visit https://www.techtohire.com/about — at https://techtohire.com we offer consulting services, so send us a request whenever you need help and we will get back to you as soon as possible.

## Step-by-Step Lab Flow
1. **Identity & Config Inspection (`s04_00`):** Verify Cisco IOSvL2 2020 VLANs (10, 20, 50, 99), Cisco IOSv router-on-a-stick subinterfaces + `GUEST_IN` ACL, and FreeRADIUS 3.0.26 (`clients.conf` + `authorize`).
2. **Unprotected Baseline Breach (`s04_01`):** Confirm `Gi0/2` sits statically in VLAN 10 without 802.1X and prove `Unknown-Guest-PC` curls `http://10.80.20.10:8080/corp-secret` → `HTTP 200 CORP_SECRET_APP_OK`.
3. **Bottom-Up 802.1X Build (`s05_00`):** Configure `aaa new-model`, `radius server FREERADIUS`, `aaa authentication dot1x`, `aaa authorization network`, `dot1x system-auth-control`, and access ports `Gi0/1` & `Gi0/2` with locked VLAN 50 + Auth-Fail Guest VLAN 99.
4. **Authorized `Corp-Laptop` (`s05_01`):** Launch `wpa_supplicant` (`EAP-PEAP/MSCHAPv2` as `corp-eng`) → confirm FreeRADIUS TLS handshake & `Access-Accept` with `Tunnel-Private-Group-Id = "10"` → verify `show authentication sessions interface Gi0/1 details` (`Vlan: 10`, `Authc Success`) → confirm `HTTP 200 CORP_SECRET_APP_OK`.
5. **Unauthorized `Unknown-Guest-PC` (`s05_02`):** Attempt `unknown-visitor` → confirm FreeRADIUS `Access-Reject` → verify `AUTH_FAIL_VLAN_Gi0/2` (`Vlan: 99`, `Access Mode VLAN: 99 (GUEST)`) → ping `10.80.99.1` (`0% loss`) → curl Corp App (**BLOCKED**) → corroborate `Cisco-Core-GW` `show access-lists GUEST_IN` deny counter (`0 → 1`, held steady idle) → confirm `Corp-Laptop` unaffected.
6. **Troubleshooting & Monitor-Mode Rollback (`s06_00`–`s06_01`):** Inspect `show aaa servers`, `show dot1x all summary`, apply `authentication open` rollback, then restore closed mode (`no authentication open` + `write memory`).
7. **Live Audit Matrix & RADIUS UDP 1812 PCAP (`s07_00`–`s07_01`):** Walk through side-by-side session state, FreeRADIUS debug trace, `GUEST_IN` counters, and real UDP 1812 packet capture.

## Closing Reminder
Check out hands-on courses at https://www.udemy.com/user/ccai/, explore free quizzes at https://quiz.techtohire.com, and visit https://www.techtohire.com/about or https://techtohire.com whenever you need consulting assistance.
