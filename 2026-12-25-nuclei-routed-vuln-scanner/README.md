# ProjectDiscovery Nuclei YAML Vulnerability Scanning & Patch Verification Lab (FRR OSPF)

Watch the demo: https://www.youtube.com/watch?v=OFDR9iRv4ko

## Overview

Comprehensive hands-on live Open-Source Security Tools masterclass in GNS3 powered by ProjectDiscovery Nuclei (projectdiscovery/nuclei — 34,021+ stars on GitHub)! Author and validate custom declarative YAML vulnerability templates, scan BOTH a vulnerable server (`Web-Vuln`) and a hardened control server (`Web-Hardened`) across an FRR OSPF Area 0 backbone, prove 4/4 detections with 0 false positives, apply a live hardening patch, and re-scan down to 0 findings!

What You Will Master & Replicate:
• 7-node routed FRR OSPF Area 0 GNS3 lab separating `Nuclei-Scanner` (`10.110.10.10`) from `App-DMZ` (`10.110.20.0/24`)
• Authoring & validating 4 custom Nuclei v3.11.1 YAML templates (`exposed-dotenv`, `exposed-git-config`, `exposed-actuator`, `missing-security-headers` with negative header matching)
• Multi-target JSONL scanning (`-l targets.txt -jsonl -duc`) catching 4/4 Critical/High/Medium findings on `Web-Vuln` & 0 false positives on `Web-Hardened`
• Closed-loop live remediation & post-patch verification scan proving 0 remaining vulnerabilities across both servers
• Wire-level `tshark` PCAP forensics (`nuclei-scan-traffic.pcap`) & enterprise Continuous Attack Surface Management (ASM)!

Upstream Open-Source Project:
• ProjectDiscovery Nuclei on GitHub: https://github.com/projectdiscovery/nuclei

Hands-On Courses & Resources:
• Udemy Classes: https://www.udemy.com/user/ccai/
• TechToHire Engineering Resources: https://www.techtohire.com/about

Chapters:
00:00 Intro: ProjectDiscovery Nuclei Routed Vulnerability Scanning Masterclass
02:32 7-Node FRR OSPF Area 0 Topology & Dual-Target Control Design
04:33 Hop-by-Hop Walk #1: Pre-Patch Routed Scan & 4/4 Vulnerability Discovery
06:23 Hop-by-Hop Walk #2: Live Hardening Patch & Closed-Loop Zero-Finding Re-Scan
07:45 Deep Dive: Authoring Custom Nuclei YAML Templates (Matchers & Negative Checks)
09:18 Deep Dive: FRR OSPF Area 0 Backbone & Dual-Mode Target Instrumentation
10:55 Deep Dive: Structured JSONL Output, Template Validation & CI/CD Integration
12:04 Live Demo Part 1: OSPF FULL & Validating All 4 Custom YAML Templates
13:05 Live Demo Part 2: Pre-Patch Scan (4/4 Findings on Web-Vuln & 0 FP on Hardened)
14:20 Live Demo Part 3: Live Hardening Patch, Zero-Finding Re-Scan & 6/6 PASS
15:32 Wire PCAP Forensics & ProjectDiscovery Nuclei Troubleshooting Playbook
17:14 Enterprise Continuous ASM & CI/CD Security Gates, Kit & Outro

Lab Package Contents:
• gns3/nuclei-routed-vuln-scanner.gns3project (portable GNS3 import)
• configs/ (FRR OSPF configs, web_service.py, 4 custom Nuclei YAML templates)
• scripts/ (build_gns3_lab.py, deploy_lab.py, verify.py)
• captures/ (verify-output.txt, nuclei-pre-patch.jsonl, nuclei-post-patch.jsonl, nuclei-scan-traffic.pcap)

## Contents

- `README.md`
- `configs/App-OSPF2-frr.conf`
- `configs/Core-OSPF1-frr.conf`
- `configs/templates/exposed-actuator.yaml`
- `configs/templates/exposed-dotenv.yaml`
- `configs/templates/exposed-git-config.yaml`
- `configs/templates/missing-security-headers.yaml`
- `configs/web_service.py`
- `demo-walkthrough.md`
- `gns3/nuclei-routed-vuln-scanner.gns3`
- `gns3/nuclei-routed-vuln-scanner.gns3project`
- `gns3/topology.json`
- `gns3/topology.svg`
- `nuclei-routed-vuln-scanner-chapters.txt`
- `nuclei-routed-vuln-scanner-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/deploy_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
