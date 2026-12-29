# PacketFence 15.2 NAC + Real Cisco IOSvL2 & Cisco IOSv Live Lab

Comprehensive enterprise Network Access Control (NAC) lab pairing **PacketFence ZEN 15.2.0** with a real **Cisco IOSvL2 15.2 (CML)** access switch (`SW-ACCESS-01`) and a real **Cisco IOSv 15.9.3-M12 (CML)** edge router (`RTR-EDGE`).

## Lab Architecture
- **Out-of-Band VLAN Enforcement:** PacketFence sits on Management VLAN 10 (`eth0`) and trunks only Registration (VLAN 20) and Isolation (VLAN 30) on `eth1`. Production traffic (VLANs 40, 45, 50) flows directly through `SW-ACCESS-01` and `RTR-EDGE` at line rate.
- **Directory Authentication:** Samba 4 Active Directory DC (`winbind`/`ntlm-auth-api` for 802.1X PEAP-MSCHAPv2 + LDAP `memberOf` group-to-role rules) plus secondary OpenLDAP source.
- **Per-Role Layer 3 Enforcement (`RTR-EDGE`):**
  - **Employees (VLAN 40):** Full Corporate Intranet + Full Public Internet
  - **Contractors (VLAN 45):** Public Internet + Corporate Intranet HTTP (:80) only; Management & Corporate VLANs denied & logged
  - **Guest (VLAN 50):** Public Internet only; all RFC 1918 private networks denied & logged
  - **Unregistered (VLAN 20) / Isolated (VLAN 30):** Pruned off `RTR-EDGE` trunk; sinkholed to PacketFence Captive Portal / Remediation Portal

## Included Sanitized Configs
- `configs/SW-ACCESS-01-iosvl2.cfg` — AAA, RADIUS, RFC 5176 CoA (UDP 3799), SNMP, 802.1X + MAB port template, 802.1Q pruned trunks
- `configs/RTR-EDGE-iosv.cfg` — Per-role DHCP pools, 802.1Q subinterfaces, NAT overload, `ACL-CONTRACTORS-IN`, `ACL-GUEST-IN`
- `configs/pf-switches.conf.example` — PacketFence `Cisco::Cisco_IOS_15_0` switch & Role-to-VLAN mapping
- `configs/pf-authentication.conf.example` — AD + OpenLDAP sources & ordered group-to-role rules
- `configs/pf-profiles.conf.example` — Multi-profile filter precedence (Corp 802.1X vs Lobby Guest Portal)
- `configs/wpa_supplicant-peap.conf.example` — Wired IEEE 802.1X PEAP-MSCHAPv2 supplicant config

## Upstream References
- PacketFence Official Documentation: https://www.packetfence.org/doc/
- Fingerbank Device Profiling: https://www.fingerbank.org/
- Network Technician Channel: https://www.youtube.com/@networktechnician1141
- Udemy Classes: https://www.udemy.com/user/ccai/
- Consulting Services: https://www.techtohire.com/about
