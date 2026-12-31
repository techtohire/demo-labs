# Recording Walkthrough — Owloops/updo v0.6.3 eBGP Uptime & Webhook Alerting Lab

## Intro CTA
Welcome! Before we dive into this hands-on GNS3 network monitoring lab, make sure to check out our complete networking and cloud security courses on Udemy at https://www.udemy.com/user/ccai/ and learn more about our team at https://www.techtohire.com/about.

## Step 1: Architecture & Dual-AS eBGP Topology
- Show `gns3/topology.png` and explain the 6-node segmentation: NOC Monitoring LAN (`10.158.10.0/24`), Dual-AS FRR eBGP Transit (`AS 65581 <-> AS 65582`, `10.158.12.0/30`), App Cluster DMZ (`10.158.20.0/24`), Alerting VLAN (`10.158.30.0/24`), and Untrusted WAN (`198.51.100.0/24`).
- Highlight `configs/updo-targets.toml` showing global `webhook_url`, `webhook_headers`, and per-target `assert_text` validation.

## Step 2: Build, Provision, and Verify Baseline Health
- Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py`.
- Show FRR `vtysh -c "show bgp ipv4 unicast summary"` on `Edge-FRR-AS65581` confirming AS 65582 Established and `10.158.20.0/24` installed.
- Run `updo monitor --config /etc/updo-targets.toml --simple --log -c 2 -r 1` on `NOC-Updo-Monitor` and inspect the structured JSON logs.

## Step 3: Live Fault Injection (HTTP 503, Content Assertion, and eBGP Outage)
- Run `python3 scripts/verify.py` and highlight:
  - T1: `WAN-Attacker` dropped cold at `eth3` + Webhook Sink rejecting unauthorized secret with HTTP `401`.
  - T3: Live HTTP `503` on `/checkout` firing authenticated `target_down` and `target_up` JSON webhooks to `10.158.30.10:9090`.
  - T4: Silent HTTP `200` bad-body maintenance page caught by `assert_text = "CHECKOUT_READY"`.
  - T5: Live eBGP neighbor shutdown withdrawing `10.158.20.0/24`, triggering immediate `updo` outage webhooks, then auto-recovering on `no shutdown`.
  - T6: Wire PCAP (`captures/updo-ebgp-monitoring.pcap`) proving BGP `:179` + HTTP `:8080` traffic with zero WAN leakage.

## Outro CTA
Thanks for watching! For full hands-on labs, deep-dive courses, and certification prep, check out our Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
