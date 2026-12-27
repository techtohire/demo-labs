# ProjectDiscovery Nuclei Routed Vulnerability Scanning & Patch Verification Lab (GNS3)

**Category:** Open-Source Security Tools  
**Featured Open-Source Project:** [projectdiscovery/nuclei](https://github.com/projectdiscovery/nuclei) (**34,021★** on GitHub, actively maintained)  
**GNS3 Project:** `ag-demo-nuclei-routed-vuln-scanner`

## Overview & Learning Objectives

[ProjectDiscovery Nuclei](https://github.com/projectdiscovery/nuclei) is the leading fast, customizable YAML-template vulnerability scanner used across SecOps, Bug Bounty, and CI/CD pipelines. In this hands-on GNS3 lab, `Nuclei-Scanner` (`10.110.10.10`) scans two routed web servers across an **FRR OSPF Area 0** enterprise backbone using **Nuclei v3.11.1** and four declarative YAML templates:

- Author & validate custom YAML templates (`nuclei -validate`) detecting exposed `.env` secrets (`critical`), `.git/config` (`high`), `/actuator/env` (`high`), and missing HSTS/CSP headers (`medium`).
- Scan BOTH `Web-Vuln` (`10.110.20.10:8080`) and `Web-Hardened` (`10.110.20.20:8080`) simultaneously via `-l targets.txt -jsonl`, proving **4/4 detections** on `Web-Vuln` and **0 false positives** on `Web-Hardened`.
- Apply live hardening remediation to `Web-Vuln` and re-scan with Nuclei to verify **0 remaining findings across all targets**!

## Topology & IP Plan

![Topology Diagram](gns3/topology.svg)

| Node | Template | Interfaces | Role |
|---|---|---|---|
| `Nuclei-Scanner` | `FRR - LabForge` | `eth0 10.110.10.10/24`, `eth1 OOB` (shut post-setup) | Nuclei v3.11.1 YAML Scanner |
| `Core-OSPF1` | `FRR - LabForge` | `eth0 .10.1/24`, `eth1 10.255.110.1/30` | OSPF Area 0 Router (RID `.111`) |
| `App-OSPF2` | `FRR - LabForge` | `eth0 10.255.110.2/30`, `eth1 .20.1/24` | OSPF Area 0 Router (RID `.112`) |
| `App-SW` | `Ethernet switch` | L2 Bridge | App DMZ Switch (`10.110.20.0/24`) |
| `Web-Vuln` | `FRR - LabForge` | `eth0 10.110.20.10/24:8080` | Vulnerable → Hardened Target |
| `Web-Hardened` | `FRR - LabForge` | `eth0 10.110.20.20/24:8080` | Hardened Control Target (0 FP) |

## Replication Paths
- **Option A:** Import [`gns3/nuclei-routed-vuln-scanner.gns3project`](gns3/nuclei-routed-vuln-scanner.gns3project) in GNS3, start all nodes, then run `deploy_lab.py` & `verify.py`.
- **Option B:** Run `python3 scripts/build_gns3_lab.py`, start nodes, then run `python3 scripts/deploy_lab.py` and `python3 scripts/verify.py`.

## Verification (`6/6 PASS`)
See [`captures/verify-output.txt`](captures/verify-output.txt), [`captures/nuclei-pre-patch.jsonl`](captures/nuclei-pre-patch.jsonl), [`captures/nuclei-post-patch.jsonl`](captures/nuclei-post-patch.jsonl), and [`captures/nuclei-scan-traffic.pcap`](captures/nuclei-scan-traffic.pcap).
