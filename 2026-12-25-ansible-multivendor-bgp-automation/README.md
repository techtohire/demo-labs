# Ansible Multi-Vendor 3-AS eBGP Automation & Idempotent Drift Remediation Lab (GNS3)

**Category:** Network Automation  
**Featured Open-Source Project:** [ansible/ansible](https://github.com/ansible/ansible) (**72,067★** on GitHub, actively maintained)  
**GNS3 Project:** `ag-demo-ansible-multivendor-bgp-automation`

## Overview & Learning Objectives

[Ansible](https://github.com/ansible/ansible) is the industry-standard agentless IT and network automation platform. In this hands-on GNS3 lab, a single `Ansible-Ctrl` control node automates a live **3-AS multi-vendor eBGP transit chain** mixing **Arista cEOS 4.37 (`DC-CEOS1`, AS `65100`)** and **FRR 10.3 Linux routers (`WAN-FRR1` AS `65200`, `Branch-FRR2` AS `65300`)** across an isolated Out-of-Band management plane (`10.97.0.0/24`):

- Provision FRR routers declaratively via **Jinja2 templates (`frr.conf.j2`)** over OOB SSH AND Arista `DC-CEOS1` via **native `ansible.builtin.uri` over Arista eAPI JSON-RPC** (`http://10.97.0.11/command-api`).
- Prove **true Ansible idempotency**: re-running `ansible-playbook provision.yml` immediately reports **`changed=0`** across all 3 heterogeneous routers.
- Run `ansible-playbook audit_verify.yml` to assert 3-AS eBGP convergence (`AS Path 65200 65300` on Arista `DC-CEOS1`, `AS Path 65200 65100` on FRR `Branch-FRR2`) AND zero-loss bidirectional ping between `DC-Tenant` (`10.100.1.1`) and `Branch-LAN` (`10.200.1.1`).
- Inject live manual configuration drift (`ROGUE-MANUAL-DRIFT` in `/etc/frr/frr.conf` + unauthorized `/etc/motd`), catch it non-destructively via **`ansible-playbook --check --diff`**, and auto-remediate back to `changed=0`!

---

## Topology & IP Addressing Plan

![Topology Diagram](gns3/topology.svg)

| Node | GNS3 Template | OOB Mgmt (`10.97.0.0/24`) | Data Plane Interfaces | BGP ASN / Tenant |
|---|---|---|---|---|
| `Ansible-Ctrl` | `FRR - LabForge` | `eth0: 10.97.0.10/24` | `eth1` → `OOB-NAT` (setup only) | Ansible Control Node |
| `Mgmt-SW` | `Ethernet switch` | L2 Switch | — | Isolated OOB plane |
| `DC-CEOS1` | `Arista cEOS-lab - LabForge` | `eth0: 10.97.0.11/24` (eAPI) | `Ethernet1: 10.100.12.1/30` | **AS `65100`** • `Lo10 10.100.1.1/24` |
| `WAN-FRR1` | `FRR - LabForge` | `eth0: 10.97.0.21/24` (SSH) | `eth1 .12.2/30`, `eth2 .23.1/30` | **AS `65200`** (Core eBGP Transit) |
| `Branch-FRR2` | `FRR - LabForge` | `eth0: 10.97.0.22/24` (SSH) | `eth1 .23.2/30` | **AS `65300`** • `lo 10.200.1.1/24` |

---

## Replication Paths

### Option A — Import Portable GNS3 Project
1. In GNS3, click **File → Import portable project** and open [`gns3/ansible-multivendor-bgp-automation.gns3project`](gns3/ansible-multivendor-bgp-automation.gns3project).
2. Start all nodes, then run `python3 scripts/deploy_lab.py` and `python3 scripts/verify.py`.

### Option B — Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
# Start all nodes in GNS3, then deploy & verify:
python3 scripts/deploy_lab.py
python3 scripts/verify.py
```

---

## Verification (`6/6 PASS`)

Run `python3 scripts/verify.py` (full saved output in [`captures/verify-output.txt`](captures/verify-output.txt)):
1. **Check 1 (`PASS`)** — `ansible-playbook provision.yml` configures all 3 routers cleanly.
2. **Check 2 (`PASS`)** — Second run of `provision.yml` proves true idempotency (`changed=0` on all 3 routers).
3. **Check 3 (`PASS`)** — `ansible-playbook audit_verify.yml` asserts 3-AS eBGP convergence & exact AS paths (`65200 65300` / `65200 65100`).
4. **Check 4 (`PASS`)** — Bidirectional `0% packet loss` ping between `DC-Tenant` (`10.100.1.1`) and `Branch-LAN` (`10.200.1.1`).
5. **Check 5 (`PASS`)** — Live drift caught via `--check --diff` (`captures/ansible-drift-diff.txt`) & auto-remediated to `changed=0`.
6. **Check 6 (`PASS`)** — Live cross-vendor eBGP PCAP archived at `captures/ansible-ebgp-3as.pcap`.

---

## Cleanup

Stop all nodes and close project `ag-demo-ansible-multivendor-bgp-automation` in GNS3 when finished.
