# Video & Live Demo Walkthrough — Multi-Vendor Network Automation with Netmiko in GNS3

## Opening & Course Callout (0:00 – 0:45)

- **On Screen:** Show `gns3/topology.png` alongside `https://github.com/ktbyers/netmiko` (4,356★).
- **Narration Cue:**
  > "Welcome! Today we are putting **Netmiko** (`ktbyers/netmiko`, over 4,300 stars on GitHub) to work against a real multi-vendor GNS3 fabric combining **Cisco IOSv** and **Arista cEOS**. Before we dive into the code and live CLI, be sure to check out the full hands-on networking and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more architecture labs."

## Section 1 — Separation of OOB Management & Multi-Vendor Data Plane (0:45 – 2:15)

- **On Screen:** Highlight the top purple OOB plane (`10.99.0.0/24`) and the bottom green 4-router OSPF Area 0 ring in `gns3/topology.png`.
- **Narration Cue:**
  > "Production network automation never pushes routing changes over the same links it is reconfiguring. Here `Auto-Ctrl` sits on a dedicated out-of-band switch `Mgmt-SW` (`10.99.0.0/24`) reaching `IOS-R1`, `IOS-R2`, `CEOS-S1`, and `CEOS-S2` over SSH while the 4 routers form a cross-vendor Cisco + Arista OSPF Area 0 ring."

## Section 2 — Build & Day-0 Bootstrap (2:15 – 4:15)

- **On Screen:** Split GNS3 GUI and terminal.
- **Commands:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/bootstrap_lab.py
  ```
- **Highlight on Screen:**
  - All 7 nodes wired automatically via the GNS3 REST API.
  - `bootstrap_lab.py` configures ONLY Day-0 OOB management IPs and SSHv2 credentials (`netadmin`) — leaving OSPF, loopbacks, NTP, and SNMP completely untouched for Netmiko.

## Section 3 — Declarative YAML Source of Truth + Vendor Jinja2 Templates (4:15 – 6:15)

- **On Screen:** Open `configs/inventory.yaml`, `configs/templates/cisco_ios.j2`, and `configs/templates/arista_eos.j2` side by side.
- **Narration Cue:**
  > "Notice how both vendors are driven from one YAML file (`inventory.yaml`), while Jinja2 cleanly handles vendor syntax differences: Cisco IOS uses dotted subnet masks and `ip ospf 10 area 0`, whereas Arista cEOS requires `ip routing`, `no switchport`, CIDR notation, and `ip ospf area 0.0.0.0`."

## Section 4 — Concurrent Netmiko Provisioning, TextFSM Parsing & Live Drift Remediation (6:15 – 9:30)

- **On Screen:** Run `scripts/verify.py` and inspect `captures/ospf-textfsm-summary.json`.
- **Commands:**
  ```bash
  python3 scripts/verify.py
  ```
- **Highlight on Screen:**
  - All 4 routers provisioned concurrently in seconds using Netmiko's `ConnectHandler` + `send_config_set()` + `save_config()`.
  - `send_command("show ip ospf neighbor", use_textfsm=True)` returns structured JSON neighbor tables from BOTH Cisco IOS and Arista EOS (`8/8` FULL adjacencies across the ring!).
  - Cross-vendor loopback pings (`IOS-R1 10.255.0.11 → CEOS-S2 10.255.0.22` and `CEOS-S1 10.255.0.21 → IOS-R2 10.255.0.12`) pass 100%.
  - **Config Drift Demo:** Watch the script inject a rogue NTP server (`192.0.2.99`) and delete the standard SNMP community on `IOS-R1` and `CEOS-S1`, catch both violations with unified diffs, and automatically remediate both devices back to golden compliance!

## Closing & Call to Action (9:30 – 10:15)

- **On Screen:** Show `captures/verify-output.txt` (`4/4 CHECKS PASSED`) and the exported `gns3/netmiko-multivendor-ospf-bgp-drift.gns3project`.
- **Narration Cue:**
  > "You can import the portable `.gns3project` or recreate the whole multi-vendor Cisco + Arista lab from scratch with `scripts/build_gns3_lab.py`. For more deep-dive labs on network automation, routing, and security, check out the Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**. See you in the next demo!"
