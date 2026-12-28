# Recording-Ready Demo Walkthrough: ProjectDiscovery Katana v1.9.0 DMZ Attack-Surface Audit

## Intro & Viewer Resources
- **On screen:** Show `gns3/topology.png` and `https://github.com/projectdiscovery/katana` (`18,045★`).
- **Narration cue:**
  > Welcome! Before we run this live GNS3 AppSec crawling and hardening lab with ProjectDiscovery Katana v1.9.0, be sure to check out our complete networking, cloud, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides.
  > Today we are spidering a routed DMZ web portal across Edge-FRR with Katana `-jc -kf all` to expose 5 hidden internal APIs buried inside `app.bundle.js`, `robots.txt`, and `sitemap.xml` — then hardening the portal and re-crawling to prove a 100% attack-surface reduction!

## Live Verification (`python3 scripts/verify.py`)
1. `Katana v1.9.0` ready on `Recon-Katana` (`10.27.10.10`), OOB-NAT `DOWN`.
2. Phase 1 crawl (`-jc -kf all -d 3 -jsonl`) catches ALL 5 hidden routes (`/api/v1/internal/users`, `/api/v1/internal/config`, `/graphql/playground`, `/admin/debug-console`, `/swagger/openapi.json`) — all confirmed `200 OK`!
3. Phase 2 hardening strips internal routes from JS/robots/sitemap and locks all 5 endpoints to `403 Forbidden` — Katana re-crawl confirms `0/5` leaks while `/health` & `/docs` remain `200 OK`!
4. Before/after JSONL reports + wire-level DMZ PCAP saved in `captures/`.

## Outro & Viewer Resources
- **Narration cue:**
  > Six out of six automated checks passed live in GNS3! Check out all of our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs. Thanks for watching!
