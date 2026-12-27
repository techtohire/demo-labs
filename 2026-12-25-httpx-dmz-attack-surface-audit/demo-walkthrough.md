# Demo Walkthrough: ProjectDiscovery httpx v1.13.1 Routed DMZ Attack-Surface Audit in GNS3

> **Viewer Intro Reminder:** Welcome! Before we audit a live multi-service DMZ with ProjectDiscovery httpx in GNS3, be sure to check out our structured hands-on courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for additional engineering guides and career resources.

---

## Segment 1 — Continuous Attack-Surface Auditing with ProjectDiscovery `httpx`
- **Visual:** Show `gns3/topology.png` highlighting the 4 exposed DMZ services (`:80`, `:8080`, `:8443`, `:9090`) and explain how continuous pre/post-hardening `httpx` diffing eliminates shadow IT exposures.

## Segment 2 — Cross-Vendor OSPF Area 0 Perimeter & Cisco IOSv QEMU Verification
- **Visual:** Show `captures/Core-IOSv-boot.png` (captured directly via `gns3-mcp` `capture_node_screen`) and `Edge-FRR` ↔ `Core-IOSv` OSPF Area 0 FULL adjacency.

## Segment 3 — Pre-Hardening `httpx` Discovery & TLS Certificate Grab
- **Command:** `httpx -l targets.txt -sc -title -server -td -cl -tls-grab -json -o pre-hardening.jsonl`
- **Visual:** Show `captures/pre-hardening.jsonl` exposing Apache/2.4.49 (`:80`), Express Swagger (`:8080`), Prometheus Debug (`:9090`), and TLS CN `dmz-portal.corp.example` (`:8443`).

## Segment 4 — Live `nftables` Hardening & Post-Hardening 75% Surface Reduction (4 → 1)
- **Visual:** Apply `configs/edge-frr-nftables-hardened.conf`, re-run `httpx`, and inspect `captures/post-hardening.jsonl` (`:8443` ONLY), `Edge-FRR` `nftables` drop counters, and `captures/httpx-dmz-audit.pcap`.

> **Viewer Outro Reminder:** Thanks for watching! Explore all of our hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more labs and career resources.
