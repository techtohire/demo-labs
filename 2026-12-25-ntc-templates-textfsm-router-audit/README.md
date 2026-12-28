# NTC-Templates v9.4.1 TextFSM Structured Multi-Vendor Router Telemetry Audit Lab (GNS3)

- **Featured GitHub Project:** [networktocode/ntc-templates](https://github.com/networktocode/ntc-templates) (**1,311★**, industry-standard TextFSM structured CLI parser library for multi-vendor networking, `v9.4.1`)
- **Category:** Network Automation
- **GNS3 Project:** `ag-demo-ntc-templates-textfsm-router-audit`

## Overview & Learning Objectives

Screen-scraping router CLI output with fragile ad-hoc regular expressions breaks whenever whitespace shifts or a peer drops to `Idle`. **NTC-Templates** (`TextFSM`) turns raw multi-vendor CLI tables (`ip route show`, `show ip interface brief`, `show ip bgp summary`) into clean typed JSON dictionaries automatically. In this 3-zone air-gapped GNS3 lab, you will:

1. Isolate `Core-Router` (`172.16.76.10:22`) behind `Mgmt-FRR-FW`, dropping `Corp-User` (`10.76.30.10`) cold on SSH `:22` while pinning Ed25519 host keys (`RejectPolicy`).
2. Collect live CLI output over SSHv2 and parse Linux routing tables, Cisco IOS interface tables, and BGP summary tables into structured JSON via `ntc_templates.parse.parse_output()`.
3. Inject an interface shutdown (`GigabitEthernet0/1 administratively down`) and BGP peer drop (`10.200.76.3 Idle`), prove automated structured drift detection catches both instantly, and verify clean restoration (`42` total BGP prefixes, `0` drift).
4. Inspect live encrypted SSHv2 wire traffic in `captures/ntc-templates-ssh.pcap` (`cleartext_leak=False`).

## Topology

![NTC-Templates Structured Router Audit Topology](gns3/topology.png)

## Replication Paths

### Option A: Import Portable GNS3 Project
1. **File -> Import portable project** -> `gns3/ntc-templates-textfsm-router-audit.gns3project`.
2. Start nodes and run `python3 scripts/setup_lab.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Cleanup

Stop all nodes and close the GNS3 project after verification.
