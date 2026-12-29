# Zero-CA eBPF TLS Plaintext Inspection & Automated Exfiltration Containment with gojue/ecapture

Watch the demo: https://www.youtube.com/watch?v=IHsBc3QMx_E

## Overview

GNS3 Live Masterclass #175 — gojue/ecapture Zero-CA eBPF TLS Inspection

Hands-on GNS3 live lab walkthrough covering Network Security with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/gojue/ecapture
Full Networking, Routing, Automation & Security Courses on Udemy: https://www.udemy.com/user/ccai/
Engineering Guides & Career Mentorship: https://www.techtohire.com/about

Chapters:
00:00 Intro: Zero-CA eBPF TLS Plaintext Inspection with gojue/ecapture
02:04 4-Node Segmented GNS3 Architecture: eBPF Sensor, Firewall & Dual HTTPS Zones
03:39 Hop-by-Hop Walk #1: Live HTTPS Flows vs Zero-CA eBPF Uprobe Plaintext Capture
05:26 Hop-by-Hop Walk #2: Authenticated DLP Containment & Surgical TLS Egress Block
07:11 How eBPF Uprobes Beat Inline MITM Proxies for Modern TLS 1.3 Inspection
09:11 Inside eCapture CLI & Real OpenSSL 3.0.13 Decrypted Output
10:45 Authenticated Firewall Containment API & Surgical iptables-nft Isolation
11:52 Self-Signed TLS 1.3 Lab Servers & Automated Provisioning
13:09 Automated 4-Node GNS3 Topology Build & Portable Replication
14:10 Live GNS3 Proof — Checks 1 to 3: eBPF Probe Attachment & Plaintext DLP Catch
15:12 Live GNS3 Proof — Checks 4 to 6: Surgical Block & Opaque Wire PCAP Proof
16:29 Knowledge Check Quiz: Test Your Zero-CA eBPF TLS Security Mastery
19:32 Production eBPF TLS Rollout Blueprint, Governance & Next Steps

Check out our full Udemy catalog at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!

## Contents

- `README.md`
- `configs/ecapture-dlp.sh`
- `demo-walkthrough.md`
- `ecapture-ebpf-tls-plaintext-exfil-inspection-lab-chapters.txt`
- `ecapture-ebpf-tls-plaintext-exfil-inspection-lab-youtube-description.txt`
- `gns3/ecapture-ebpf-tls-plaintext-exfil-inspection-lab.gns3`
- `gns3/ecapture-ebpf-tls-plaintext-exfil-inspection-lab.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `scripts/build_gns3_lab.py`
- `scripts/setup_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
