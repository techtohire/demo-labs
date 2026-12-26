# Netmiko Multi-Vendor Network Automation & Config Drift Remediation Lab

Hands-on GNS3 Network Automation lab showcasing **[ktbyers/netmiko](https://github.com/ktbyers/netmiko)** (4,356★ on GitHub, paired with **[networktocode/ntc-templates](https://github.com/networktocode/ntc-templates)**, 1,311★) automating a **live multi-vendor Cisco IOSv + Arista cEOS** OSPF Area 0 ring over a dedicated out-of-band SSH management network.

## Featured Open-Source Project

- **Repository:** [https://github.com/ktbyers/netmiko](https://github.com/ktbyers/netmiko)
- **Stars at Discovery:** 4,356★ (actively maintained; Netmiko `4.8.0` verified in this lab)
- **Category:** Network Automation — Multi-Vendor SSH Provisioning, TextFSM Parsing & Config Compliance
- **Why It Matters:** Netmiko is the most widely adopted Python library for multi-vendor network automation over SSH, abstracting vendor CLI quirks (`cisco_ios`, `arista_eos`, `vyos`, `juniper_junos`, etc.) and integrating natively with `ntc-templates` (`use_textfsm=True`) to turn unstructured CLI output into clean structured JSON.

## Learning Objectives

1. Separate a dedicated **Out-of-Band (OOB) Management Plane (`10.99.0.0/24`)** from a **Multi-Vendor OSPF Area 0 Data-Plane Fabric** connecting Cisco IOSv (`15.9.3-M12`) and Arista cEOS (`4.37.0F`).
2. Drive vendor-specific Jinja2 templates (`configs/templates/cisco_ios.j2` and `configs/templates/arista_eos.j2`) from a single declarative YAML source of truth (`configs/inventory.yaml`).
3. Provision all 4 routers concurrently over SSH using Netmiko + `ThreadPoolExecutor`, verify full OSPF ring convergence via `use_textfsm=True`, and prove cross-vendor loopback reachability (`IOS-R1 → CEOS-S2` and `CEOS-S1 → IOS-R2`).
4. Demonstrate closed-loop **Configuration Drift Detection & Auto-Remediation** by injecting unauthorized NTP/SNMP changes on both Cisco IOS and Arista EOS, printing unified diffs against golden state, and automatically restoring compliance.

## Topology & Addressing

![Netmiko Multi-Vendor GNS3 Topology](gns3/topology.png)

| Node | GNS3 Template | Netmiko Driver | OOB Mgmt IP | Loopback0 (Router ID) | Data-Plane Interfaces |
| --- | --- | --- | --- | --- | --- |
| `Auto-Ctrl` | `FRR - LabForge` | Controller | `10.99.0.10/24` (`eth0`) | — | `eth1`: DHCP (`OOB-NAT`) |
| `Mgmt-SW` | `Ethernet switch` | — | L2 Switch (`10.99.0.0/24`) | — | Ports 0–4 |
| `OOB-NAT` | `NAT` | — | DHCP NAT | — | `Auto-Ctrl:eth1` |
| `IOS-R1` | `Cisco IOSv 15.9.3-M12 (CML)` | `cisco_ios` | `10.99.0.11/24` (`Gi0/0`) | `10.255.0.11/32` | `Gi0/1`: `10.10.1.1/30`, `Gi0/2`: `10.10.2.1/30` |
| `IOS-R2` | `Cisco IOSv 15.9.3-M12 (CML)` | `cisco_ios` | `10.99.0.12/24` (`Gi0/0`) | `10.255.0.12/32` | `Gi0/1`: `10.10.3.1/30`, `Gi0/2`: `10.10.2.2/30` |
| `CEOS-S1` | `Arista cEOS-lab - LabForge` | `arista_eos` | `10.99.0.21/24` (`Ma1`) | `10.255.0.21/32` | `Et1`: `10.10.1.2/30`, `Et2`: `10.10.4.1/30` |
| `CEOS-S2` | `Arista cEOS-lab - LabForge` | `arista_eos` | `10.99.0.22/24` (`Ma1`) | `10.255.0.22/32` | `Et1`: `10.10.3.2/30`, `Et2`: `10.10.4.2/30` |

## Prerequisites

- **GNS3 Server:** `2.2.x` running locally (default `http://127.0.0.1:3080`, override with `GNS3_SERVER`)
- **GNS3 Templates:**
  - `Cisco IOSv 15.9.3-M12 (CML)` (QEMU, 512 MB RAM, 4 adapters)
  - `Arista cEOS-lab - LabForge` (Docker `ceos:4.37.0F`)
  - `FRR - LabForge` (Docker `frrouting/frr:latest` — used as Python automation controller)
  - `Ethernet switch` and `NAT` (built-in GNS3 templates)
- **Host Tools:** Python 3.8+ and Docker CLI
- **Lab Credentials:** Default `LAB_SSH_USER=netadmin`, `LAB_SSH_PASS=NetmikoLab2026!` (override via environment variables before running scripts)

## Replication Paths

### Option A: Import Portable GNS3 Project

1. In GNS3, select **File → Import portable project** and choose `gns3/netmiko-multivendor-ospf-bgp-drift.gns3project`.
2. Start all nodes and wait ~60–90 seconds for `IOS-R1` and `IOS-R2` to finish booting.
3. Run the bootstrap & verification scripts:

```bash
GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/bootstrap_lab.py
GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
```

### Option B: Build from Scratch via GNS3 REST API

```bash
# 1. Create the GNS3 project, place all 7 nodes, wire all 10 links, and start nodes
GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py

# 2. Bootstrap Day-0 OOB SSH on Cisco IOSv + Arista cEOS and install Netmiko on Auto-Ctrl
GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/bootstrap_lab.py

# 3. Provision OSPF Area 0 across both vendors, parse via TextFSM, and run drift remediation
GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/verify.py
```

## Step-by-Step Automation Commands (Inside `Auto-Ctrl`)

Once bootstrapped, you can also run individual automation phases directly inside `Auto-Ctrl`:

```bash
# 1. Concurrent Jinja2 rendering + Netmiko SSH provisioning across Cisco IOS & Arista EOS
python3 /opt/netmiko-lab/scripts/netmiko_automation.py provision

# 2. Backup running configs + collect TextFSM-parsed OSPF neighbor JSON
python3 /opt/netmiko-lab/scripts/netmiko_automation.py collect

# 3. Inject unauthorized rogue NTP & SNMP removal, show unified diff, and auto-remediate
python3 /opt/netmiko-lab/scripts/netmiko_automation.py drift-demo

# 4. Run full automated verification suite
python3 /opt/netmiko-lab/scripts/netmiko_automation.py verify
```

## Verification & Captured Evidence

Verified outputs from our live multi-vendor GNS3 run are saved in `captures/`:
- [`captures/verify-output.txt`](captures/verify-output.txt) — Full automated PASS/FAIL run proving 4/4 SSH backups, 8/8 FULL OSPF adjacencies, cross-vendor loopback pings, and live Cisco+Arista drift remediation.
- [`captures/ospf-textfsm-summary.json`](captures/ospf-textfsm-summary.json) — Real structured JSON parsed by Netmiko + `ntc-templates` (`use_textfsm=True`) from both `cisco_ios` and `arista_eos`.
- [`captures/ospf-ios-to-ceos.pcap`](captures/ospf-ios-to-ceos.pcap) — Live GNS3 packet capture on the `IOS-R1 ↔ CEOS-S1` (`10.10.1.0/30`) cross-vendor OSPF link.

## Troubleshooting

- **Paramiko 4.x/5.x `IncompatiblePeer` KEX error against Cisco IOS 15.x:** Newer Paramiko releases drop legacy `diffie-hellman-group14-sha1` KEX and `ssh-rsa` host keys offered by Cisco IOSv 15.9. Pinning `paramiko<4` (handled automatically by `scripts/bootstrap_lab.py`) ensures seamless SSHv2 compatibility across both Cisco IOS 15.9 and modern Arista EOS 4.37.
- **Cisco IOSv takes 60–90 seconds to boot:** `scripts/bootstrap_lab.py` automatically polls the GNS3 telnet console ports, answers `no` to the initial configuration dialog, generates 2048-bit RSA keys, and enables SSHv2.
- **Arista cEOS interfaces start in L2 switchport mode:** Notice `configs/templates/arista_eos.j2` explicitly includes `no switchport` and `ip routing` before configuring IP addresses and OSPF Area 0.
- **OSPF network type mismatch:** Both templates configure `ip ospf network point-to-point` on `/30` transit links so Cisco IOS and Arista EOS form FULL adjacencies immediately without DR/BDR election delays.

## Cleanup

```bash
PROJECT_ID=$(curl -sS "${GNS3_SERVER:-http://127.0.0.1:3080}/v2/projects" \
  | python3 -c "import sys,json; print([p['project_id'] for p in json.load(sys.stdin) if p['name']=='ag-demo-netmiko-multivendor-ospf-bgp-drift'][0])")
curl -sS -X POST "${GNS3_SERVER:-http://127.0.0.1:3080}/v2/projects/${PROJECT_ID}/nodes/stop" -d '{}'
curl -sS -X POST "${GNS3_SERVER:-http://127.0.0.1:3080}/v2/projects/${PROJECT_ID}/close" -d '{}'
```
