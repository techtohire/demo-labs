# Demo Walkthrough — GoAccess Real-Time Perimeter Access Log Security Forensics Lab

## Opening & CTA
Welcome to Network Technician! Before we build and verify a live 3-zone SecOps access-log forensics lab using `allinurl/goaccess` (21,239★) in GNS3, check out our structured networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and resources.

## Step-by-Step Live Walkthrough
1. **Topology & Portal Isolation:** Review `gns3/topology.png` showing `WAN-Traffic-Mix`, `Edge-FRR-FW`, `DMZ-Web-GoAccess`, and `SOC-Analyst`.
2. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py`.
3. **Live Verification (`6/6 PASS`):** Run `python3 scripts/verify.py`:
   - Unauthorized `WAN -> DMZ :8090` SOC dashboard access dropped by `Edge-FRR-FW`
   - 45 routed HTTP requests (`20× 200`, `15× 403`, `10× 404`) logged live in NGINX Combined format
   - GoAccess builds both interactive `report.html` and structured `report.json`
   - `SOC-Analyst` pulls `:8090/report.json` verifying exact `200/403/404` counts and scanner attribution `10.51.30.10`
   - Wire PCAP (`captures/goaccess-secops.pcap`) proves live `:80` and `:8090` flows.

## Closing & CTA
Thank you for watching! Replicate this lab using `gns3/goaccess-secops-realtime-access-log-forensics.gns3project` or `scripts/build_gns3_lab.py`. Check out our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!
