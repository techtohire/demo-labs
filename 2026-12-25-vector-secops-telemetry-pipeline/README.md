# Vector v0.64.0 Enterprise SecOps Telemetry Pipeline, VRL PII Redaction & SIEM Alert Routing Lab

Watch the demo: https://www.youtube.com/watch?v=NwM-cz8PB4s

## Overview

Comprehensive hands-on live Security Operations (SecOps) masterclass in GNS3 powered by Vector (vectordotdev/vector — 23,214+ stars on GitHub)! Deploy Vector v0.64.0 inside a real 6-node OSPF Area 0 enterprise topology alongside a Cisco IOSv 15.9.3-M12 QEMU WAN edge router, FRR core router, DMZ HTTP application, and dedicated SOC-SIEM webhook collector — proving live Cisco ACL syslog parsing, 100% /healthz SIEM noise reduction, zero-leak VRL PII/credential redaction, and real-time high-severity alert routing!

What You Will Master & Replicate:
• 6-node routed OSPF Area 0 GNS3 topology: WAN-Attacker + Cisco IOSv 15.9 QEMU (`Edge-IOSv`) + `Core-FRR` + `DMZ-App` + `SOC-Vector` + `SOC-SIEM`
• Live Cisco IOSv extended ACL `WAN-IN` (`log-input`) blocking SSH (22/tcp) & MySQL (3306/tcp) and streaming RFC 3164 UDP/514 syslogs sourced from `Loopback0` (`10.120.0.1`)
• Vector Remap Language (VRL) compile-time type safety: diagnosing & fixing real `vector validate` `error[E103]` issues cleanly
• 100% SIEM noise reduction: dropping 10/10 `/healthz` probes in `drop_healthcheck_noise` before compliance archive or SIEM ingestion
• Zero-leak PII & credential redaction: masking `sk_live_*` API keys, `Bearer *` tokens, and emails (`[REDACTED_API_KEY]`, `[REDACTED_TOKEN]`, `[REDACTED_EMAIL]`) with 0 plaintext leaks across every sink
• Real-time routed SIEM alert delivery (`SOC-SIEM /stats`: 10 structured alerts — 3 `edge-iosv` ACL denies + 7 `dmz-app` 401/403 attacks) & 41.6 KB wire-level PCAP forensics!

Upstream Open-Source Project:
• Vector on GitHub: https://github.com/vectordotdev/vector

Hands-On Courses & Resources:
• Udemy Classes: https://www.udemy.com/user/ccai/
• TechToHire Engineering Resources: https://www.techtohire.com/about

Chapters:
00:00 Intro: Vector v0.64.0 Enterprise SecOps Telemetry Pipeline Masterclass
02:50 6-Node Multi-Segment OSPF Area 0 Architecture & Telemetry Placement
05:13 Hop-by-Hop Walk #1: Cisco IOSv ACL Deny & Routed UDP/514 Syslog Pipeline
07:54 Hop-by-Hop Walk #2: DMZ Log Noise Filtering, VRL PII Redaction & SIEM Delivery
10:21 Real QEMU Capture & Vector Remap Language (VRL) Compile-Time Type Safety
12:15 Deep Dive: Cisco IOSv ACL Syslog & FRR OSPF Area 0 Configurations
14:09 Deep Dive: Vector v0.64.0 YAML Pipeline — Sources, VRL Transforms & Sinks
16:09 Live Demo Part 1: Verifying OSPF FULL, Vector Validation & OOB Isolation
17:49 Live Demo Part 2: Live Cisco ACL Hits & VRL Structured Syslog Parsing
19:47 Live Demo Part 3: 100% Noise Reduction, Zero-Leak PII Redaction & SIEM Stats
21:43 Wire-Level PCAP Forensics & Vector SecOps Troubleshooting Playbook
23:58 Enterprise HA Vector Architecture, Self-Contained Replication Kit & Outro

Lab Package Contents:
• gns3/vector-secops-telemetry-pipeline.gns3project (103 KB portable GNS3 import)
• configs/ (edge-iosv.cfg, core-frr.conf, vector.yaml, dmz_app.py, siem_receiver.py)
• scripts/ (build_gns3_lab.py, deploy_lab.py, verify.py, capture_iosv_screens.py)
• captures/ (verify-output.txt, compliance-archive.jsonl, soc-alerts.jsonl, siem-stats.json, vector-telemetry-flow.pcap, Edge-IOSv-boot.png)

## Contents

- README.md — this file
- demo-walkthrough.md
- scripts/ — build_gns3_lab.py, capture_iosv_screens.py, deploy_lab.py, verify.py
- configs/ — core-frr.conf, dmz_app.py, edge-iosv.cfg, siem_receiver.py, vector.yaml
- gns3/ — topology.json, topology.png, topology.svg, vector-secops-telemetry-pipeline.gns3, vector-secops-telemetry-pipeline.gns3project

These files accompany the video on the Network Technician channel.
