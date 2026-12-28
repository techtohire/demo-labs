# Recording Walkthrough — Chisel SSH-over-HTTP Zero-Inbound Reverse Tunnel & ACL Lab

## Intro CTA (Required at Beginning)
> Welcome to Network Technician! Before we build and verify our hardened Chisel SSH-over-HTTP zero-inbound reverse tunnel and regex ACL lab live in GNS3, be sure to check out our structured hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## Walkthrough Segments
1. **Topology (`gns3/topology.png`):** Explain how `Private-App-Agent` keeps its sensitive service bound strictly to `127.0.0.1:8080`, dials outbound to `DMZ-Chisel-Edge:8000`, and how `Edge-FRR-FW` drops both `WAN → LAN` and `WAN → :8000`.
2. **Configs (`configs/users.json` & `configs/edge-firewall.sh`):** Show strict per-user regex allowlisting (`^R:0\.0\.0\.0:18080$`) and persistent SSH `--keyfile` fingerprint pinning.
3. **Build & Verify (`scripts/build_gns3_lab.py`, `setup_lab.py`, `verify.py`):** Show all 6 passing checks — zero-inbound drops, `:18080` delivery, bad-auth & bad-fingerprint rejection, rogue `:2222` ACL denial, fail-closed teardown/recovery, and zero-cleartext `:8000` PCAP inspection.

## Outro CTA (Required at End)
> Everything from this verified 6/6 GNS3 lab is packaged for you to replicate today. Before you go, check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for technical blueprints and career resources. Thanks for watching!
