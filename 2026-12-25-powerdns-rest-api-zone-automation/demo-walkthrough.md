# Demo Walkthrough — PowerDNS Authoritative REST API Zone Automation & AXFR ACL Lab

## Opening & CTA
Welcome to Network Technician! Before we celebrate our 50th live GNS3 masterclass by automating PowerDNS Authoritative zones via its REST API with strict AXFR access controls, check out our structured networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and resources.

## Step-by-Step Live Walkthrough
1. **Topology & API Shielding:** Review `gns3/topology.png` showing `NetAuto-Controller`, `Edge-FRR-FW`, `Auth-PowerDNS`, and `Client-Resolver`.
2. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py`.
3. **Live Verification (`6/6 PASS`):** Run `python3 scripts/verify.py`:
   - Untrusted client access to PowerDNS REST API `:8081` dropped by `Edge-FRR-FW`
   - Automated `POST /zones` creates `corp.lab.` (`HTTP 201`) and seeds `A` + `TXT` records
   - Client resolves live UDP/53 answers cleanly
   - Automated `PATCH /rrsets` (`HTTP 204`) cuts over `api.corp.lab` `.100 -> .200` and adds `canary.corp.lab`
   - AXFR ACL blocks untrusted client while permitting `NetAuto-Controller`
   - Wire PCAP (`captures/pdns-automation.pcap`) captures both REST API `:8081` and DNS/AXFR `:53`.

## Closing & CTA
Thank you for watching! Replicate this lab locally using `gns3/powerdns-rest-api-zone-automation.gns3project` or `scripts/build_gns3_lab.py`. Explore our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!
