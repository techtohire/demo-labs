# Prometheus v3.17.0 + Blackbox Exporter v0.30.0 SecOps Network SLA Monitoring & PromQL Alerting Lab

Watch the demo: https://www.youtube.com/watch?v=5MNAnUwqsDE

## Overview

Comprehensive hands-on live Security Operations (SecOps) masterclass in GNS3 powered by Prometheus (prometheus/prometheus — 68,444+ stars on GitHub) and Blackbox Exporter (6,015+ stars)! Deploy synthetic HTTP 2xx, TCP connect, and ICMP reachability probes across a live OSPF Area 0 enterprise topology, inject simultaneous service and link outages, watch PromQL rules fire critical alerts automatically, and verify clean automated alert resolution!

What You Will Master & Replicate:
• 5-node OSPF Area 0 GNS3 topology: `SOC-Prometheus` (v3.17.0 + Blackbox v0.30.0) + `Core-FRR` + `DMZ-App` + `Branch-FRR` + `Branch-Host`
• Multi-target Blackbox Exporter relabeling (`__address__` → `__param_target`), `promtool check config` validation & `blackbox.yml` HTTP/TCP/ICMP modules
• Real-world debugging lesson solved live: why `tcp_connect == 1` while `http_2xx == 0` (HTTP/1.0 vs. `valid_http_versions: ["HTTP/1.1", "HTTP/2.0"]`)!
• Live dual fault injection (DMZ HTTP crash + Branch-FRR `eth1` shutdown) firing BOTH `DMZEndpointDown` (`team=secops`) and `BranchLinkUnreachable` (`team=netops`)!
• Automated alert resolution back to 3/3 `probe_success == 1` & 0 firing alerts + 6.2 KB wire PCAP!

Upstream Open-Source Projects:
• Prometheus on GitHub: https://github.com/prometheus/prometheus
• Blackbox Exporter on GitHub: https://github.com/prometheus/blackbox_exporter

Hands-On Courses & Resources:
• Udemy Classes: https://www.udemy.com/user/ccai/
• TechToHire Engineering Resources: https://www.techtohire.com/about

Chapters:
00:00 Intro: Prometheus + Blackbox Exporter SecOps Network SLA Monitoring Masterclass
02:28 5-Node OSPF Area 0 Topology & Synthetic Probing Architecture
03:59 Hop-by-Hop Walk #1: Healthy Synthetic HTTP, TCP & ICMP SLA Probing
05:59 Hop-by-Hop Walk #2: Dual Incident Fault Injection, PromQL Alert Firing & Recovery
07:49 Real-World Blackbox Exporter Debugging: The HTTP/1.0 vs. HTTP/1.1 Trap!
09:15 Deep Dive: Prometheus Multi-Target Relabeling (`prometheus.yml`) & `blackbox.yml`
10:36 Deep Dive: PromQL Alerting Rules (`alert_rules.yml`) & `promtool` Validation
11:45 Live Demo Part 1: OSPF FULL, promtool SUCCESS & 3/3 Healthy Baseline SLA
12:54 Live Demo Part 2: Live Dual Fault Injection & PromQL Critical Alerts Firing
13:53 Live Demo Part 3: Live Remediation, Automated Alert Resolution & 6/6 PASS
14:48 Wire-Level Probe PCAP Forensics & Blackbox Troubleshooting Playbook
16:25 Enterprise HA Prometheus, Alertmanager & Thanos Scale + Outro

Lab Package Contents:
• gns3/prometheus-blackbox-secops-monitoring.gns3project (28 KB portable GNS3 import)
• configs/ (prometheus.yml, alert_rules.yml, blackbox.yml, core-frr.conf, branch-frr.conf)
• scripts/ (build_gns3_lab.py, deploy_lab.py, verify.py)
• captures/ (verify-output.txt, baseline-probes.json, firing-alerts.json, prometheus-blackbox-sla.pcap)

## Contents

- `README.md`
- `configs/alert_rules.yml`
- `configs/blackbox.yml`
- `configs/branch-frr.conf`
- `configs/core-frr.conf`
- `configs/prometheus.yml`
- `demo-walkthrough.md`
- `gns3/prometheus-blackbox-secops-monitoring.gns3`
- `gns3/prometheus-blackbox-secops-monitoring.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `prometheus-blackbox-secops-monitoring-chapters.txt`
- `prometheus-blackbox-secops-monitoring-youtube-description.txt`
- `scripts/build_gns3_lab.py`
- `scripts/deploy_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
