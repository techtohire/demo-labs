# Recording Walkthrough: ProjectDiscovery Nuclei Routed Vulnerability Scanning Lab

## Intro CTA (Required at Beginning)
> Welcome to Network Technician! In this comprehensive hands-on Open-Source Security Tools masterclass, we are deploying ProjectDiscovery Nuclei v3.11.1 inside a routed FRR OSPF Area 0 GNS3 topology to author custom YAML vulnerability templates, scan vulnerable and hardened web servers simultaneously, and verify closed-loop patch remediation from 4 findings down to zero. Before we launch our first scan, check out our structured hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional guides and career resources.

## Key Demo Sequence
1. Present the 7-node routed OSPF topology (`gns3/topology.svg`).
2. Inspect the 4 declarative YAML templates (`exposed-dotenv.yaml`, `exposed-git-config.yaml`, `exposed-actuator.yaml`, `missing-security-headers.yaml`) and run `nuclei -validate`.
3. Execute `python3 scripts/verify.py`:
   - Confirm FRR OSPF Area 0 FULL (`Core-OSPF1` ↔ `App-OSPF2`).
   - Run pre-patch scan: 4/4 findings (`critical`/`high`/`medium`) on `Web-Vuln` (`10.110.20.10:8080`) & 0 false positives on `Web-Hardened` (`10.110.20.20:8080`).
   - Apply live hardening patch to `Web-Vuln` and re-scan: **0 findings across both targets**.
   - Review `captures/nuclei-pre-patch.jsonl` and `captures/nuclei-scan-traffic.pcap`.

## Outro CTA (Required at End)
> Thank you for watching this complete Network Technician ProjectDiscovery Nuclei masterclass! For structured hands-on courses in vulnerability management, network security, and cloud architecture, check out our Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional guides and career resources. Subscribe, hit the bell, and we will see you in the next live GNS3 masterclass!
