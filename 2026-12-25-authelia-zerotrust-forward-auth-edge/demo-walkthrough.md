# Demo Walkthrough — Authelia v4.39.28 Zero-Trust Forward-Auth Edge Lab

## Opening & Viewer CTA
- Welcome viewers to this hands-on Network Security GNS3 masterclass featuring **Authelia `v4.39.28`** (`https://github.com/authelia/authelia`, 30,016★).
- Remind viewers to explore comprehensive hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and engineering resources at https://www.techtohire.com/about.

## Step 1 — 4-Zone Anti-Bypass Forward-Auth Topology
- Walk through `gns3/topology.png`: `Corp-Client`, `Edge-FRR-FW`, `Auth-Edge-Gateway` (NGINX `:443` + Authelia `127.0.0.1:9091`), `Internal-App (:8080)`, and `WAN-Untrusted`.
- Highlight why `Edge-FRR-FW` drops direct `:8080` and `:9091` so every user MUST authenticate via NGINX `auth_request`.

## Step 2 — Authelia `configuration.yml` & NGINX `auth_request` Deep Dive
- Inspect `configs/configuration.yml` (`default_policy: deny`, `admin.lab.internal` -> `group:netsec-admins`, `app.lab.internal` -> `group:corp-users`) and `configs/nginx-edge.conf` forwarding `Remote-User` and `Remote-Groups`.

## Step 3 — Live 6/6 Verification & Encrypted HTTPS Wire PCAP Proof
- Run `python3 scripts/verify.py` to prove L3 drops, `401` unauth deny, `alice` `200` on app + `403` on admin, `netadmin` `200` on admin, and `cleartext_leak=False` in `captures/authelia-edge-sso.pcap`.

## Closing & Viewer CTA
- Highlight Option A (portable `.gns3project` import) and Option B (`scripts/build_gns3_lab.py` + `setup_lab.py` + `verify.py`).
- Remind viewers once more to check out hands-on courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
