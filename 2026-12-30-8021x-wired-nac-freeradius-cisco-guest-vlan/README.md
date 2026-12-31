# IEEE 802.1X Wired Port Authentication (NAC) with Cisco IOSvL2 2020 & FreeRADIUS 3

**Upstream Open-Source Project:** [FreeRADIUS/freeradius-server](https://github.com/FreeRADIUS/freeradius-server) (3.0.26)  
**Category:** Network Security — Enterprise Campus Wired NAC  
**Locked & Verified GNS3 Stack:** `Cisco IOSvL2 2020 (CML)` + `Cisco IOSv 15.9.3-M12 (CML)` + Alpine Linux (`freeradius-3.0.26`, `freeradius-eap`, `wpa_supplicant-2.10`, `openssl`)

---

## Overview & Observable Proof
This hands-on GNS3 lab builds production-style **IEEE 802.1X wired NAC** using **EAP-PEAP/MSCHAPv2 over TLS 1.2** (not deprecated EAP-MD5) and proves every control end-to-end on real traffic:

1. **Unprotected Baseline Breach:** Before 802.1X is enabled, `Unknown-Guest-PC` plugged into open `Gi0/2` (static VLAN 10) fetches `http://10.80.20.10:8080/corp-secret` → **`HTTP 200 CORP_SECRET_APP_OK`**.
2. **Authorized Endpoint → Dynamic VLAN 10 (`Gi0/1`):** `Corp-Laptop` (`corp-eng`) negotiates real TLS 1.2 EAP-PEAP/MSCHAPv2 with `FreeRADIUS-Auth` → `Access-Accept` with RFC 3580 attributes (`Tunnel-Type = VLAN`, `Tunnel-Medium-Type = IEEE-802`, `Tunnel-Private-Group-Id = "10"`) → `Cisco-Access-SW` dynamically moves `Gi0/1` from locked VLAN 50 to **VLAN 10** → `Corp-Laptop` reaches `CORP_SECRET_APP_OK`.
3. **Unauthorized Visitor → Auth-Fail Guest VLAN 99 (`Gi0/2`):** `Unknown-Guest-PC` (`unknown-visitor`) receives `Access-Reject` → `Cisco-Access-SW` applies `AUTH_FAIL_VLAN_Gi0/2` and moves `Gi0/2` to **VLAN 99 (GUEST)** → Guest gateway `10.80.99.1` responds (`0% loss`), while Corp App (`10.80.20.10:8080`) is **BLOCKED** by `Cisco-Core-GW` `GUEST_IN` ACL (verified deny counter `0 → 1`, held steady at `1` while idle, zero collateral damage to `Corp-Laptop`).
4. **Live Troubleshooting & Monitor-Mode Rollback:** Inspect `show aaa servers` / `show dot1x all summary`, apply Cisco's safe campus monitor mode (`authentication open`), then remove it (`no authentication open` + `write memory`) to restore closed enforcement.

---

## Topology & Addressing

| Node | GNS3 Template | Role | VLAN / Interface / IP |
| --- | --- | --- | --- |
| `Cisco-Access-SW` | `Cisco IOSvL2 2020 (CML)` | 802.1X Authenticator | Trunk `Gi0/0` (VLAN 10,20,50,99); SVI `Vlan20: 10.80.20.2/24`; `Gi0/1` Corp; `Gi0/2` Guest; `Gi0/3` FreeRADIUS (VLAN 20) |
| `Cisco-Core-GW` | `Cisco IOSv 15.9.3-M12 (CML)` | L3 Router-on-a-Stick & Guest ACL | `Gi0/0.10` `10.80.10.1/24`, `Gi0/0.20` `10.80.20.1/24`, `Gi0/0.99` `10.80.99.1/24` (`GUEST_IN` in) |
| `FreeRADIUS-Auth` | Alpine (`FRR - LabForge`) | FreeRADIUS 3.0.26 (`UDP 1812`) + Corp App (`:8080`) | `eth0: 10.80.20.10/24` (gw `10.80.20.1`) |
| `Corp-Laptop` | Alpine (`FRR - LabForge`) | Authorized EAP-PEAP Supplicant (`corp-eng`) | `eth0: 10.80.10.11/24` (Dynamic **VLAN 10**) |
| `Unknown-Guest-PC` | Alpine (`FRR - LabForge`) | Unauthorized Visitor (`unknown-visitor`) | `eth0: 10.80.99.50/24` (Auth-Fail **VLAN 99**) |

---

## Replication Paths

### Option A: Import Portable GNS3 Project
1. In GNS3, click **File → Import portable project** and select `gns3/8021x-wired-nac-freeradius-cisco-guest-vlan.gns3project`.
2. Start all nodes and verify with `python3 scripts/verify.py`.

### Option B: Build from Scratch via GNS3 REST API
```bash
GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py
```
Then apply the configs in `configs/` (`cisco-core-gw.cfg`, `cisco-access-sw.cfg`, `clients.conf`, `authorize`, `wpa_supplicant.conf`) and run:
```bash
GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
```

---

## Evidence Included
- `captures/verify-output.txt` — Real `5/5 PASS` automated verification output
- `captures/radius_1812.pcap` — Real UDP 1812 RADIUS `Access-Request`/`Access-Challenge`/`Access-Accept`/`Access-Reject` wire capture
- `captures/m03_evidence.json` — Structured live captures from Cisco IOSvL2, Cisco IOSv, and FreeRADIUS 3.0.26
- `gns3/8021x-wired-nac-freeradius-cisco-guest-vlan.gns3project` & `gns3/topology.json`

---

## Courses & Consulting
- **Udemy Hands-On Courses:** https://www.udemy.com/user/ccai/
- **Consulting & Engineering Help:** https://techtohire.com | https://www.techtohire.com/about
- **Free Quizzes & Tutorials:** https://quiz.techtohire.com | https://learn.techtohire.com
