# Demo Walkthrough — Google Capirca Multi-Vendor Firewall Policy-as-Code Lab

## Opening & Viewer CTA
- Welcome viewers to this hands-on Network Automation GNS3 masterclass featuring **Google Capirca** (`https://github.com/google/capirca`, 861★).
- Remind viewers to explore comprehensive hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and engineering resources at https://www.techtohire.com/about.

## Step 1 — Declarative Multi-Vendor Policy Compilation
- Show `configs/def/NETWORK.net`, `configs/def/SERVICES.svc`, and `configs/pol/edge_dmz_phase1.pol` targeting BOTH `cisco` and `iptables` simultaneously.
- Inspect generated `captures/edge_dmz_phase1.acl` (Cisco IOS extended ACL) and `captures/edge_dmz_phase1.ipt` (Linux `iptables`).

## Step 2 — Pinned SSHv2 Push & Phase 1 → Phase 2 Policy-as-Code Evolution
- Run `python3 scripts/verify.py` to prove Phase 1 permits `:443` while dropping `:8443`, `:5432`, and WAN probes, then Phase 2 opens `:8443` automatically via `edge_dmz_phase2.pol` without hand-editing a single firewall command!

## Closing & Viewer CTA
- Highlight Option A (portable `.gns3project` import) and Option B (`scripts/build_gns3_lab.py` + `setup_lab.py` + `verify.py`).
- Remind viewers once more to check out hands-on courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
