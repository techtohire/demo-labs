# Demo Walkthrough: Headscale v0.29.9 Self-Hosted Mesh Control Plane & Zero-Trust ACL Shield

## Intro & Course Resources
Welcome to this hands-on GNS3 network security walkthrough! Before we deploy a self-hosted Headscale WireGuard coordination plane with tag-based HuJSON ACLs and segmented perimeter controls, check out our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## 1. Architecture & Control-Plane Segmentation
- Walk through `gns3/topology.png`: `Corp-Admin` (`10.75.10.10`), `Edge-FRR-FW` (drops `WAN -> :9090` metrics & `:50443` gRPC), `Headscale-Control-Plane` (`172.16.75.10`), and `WAN-Untrusted` (`10.75.30.10`).
- Highlight `configs/acl-policy.hujson` (`tag:netops -> tag:routers:22`, `tag:secops -> tag:routers:9100`, implicit deny everywhere else).

## 2. Live Provisioning & 6-Test Verification
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```
- Show all 6 passing tests: `WAN-Untrusted` dropped on `:9090` & `:50443`, live `/health` + Noise `/key?v=100`, `401 Unauthorized` vs Bearer `200 OK` user listing, ephemeral pre-auth key issuance, live HuJSON ACL + Prometheus metrics, and wire PCAP.

## Outro & Next Steps
You now have a complete, repeatable GNS3 blueprint for running and defending a sovereign Headscale zero-trust control plane. Check out our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs.
