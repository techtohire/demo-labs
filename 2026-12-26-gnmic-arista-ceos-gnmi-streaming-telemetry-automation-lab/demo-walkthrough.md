# Recording Walkthrough — Arista cEOS OpenConfig gNMI Automation & Streaming Telemetry (`openconfig/gnmic v0.50.0`)

## Intro & Viewer Reminder
- Welcome viewers to this hands-on Network Automation GNS3 masterclass featuring **`openconfig/gnmic v0.50.0`** automating **two real Arista cEOS 4.37.0F switches** over OpenConfig gNMI `:6030` and streaming live interface counters directly into **Prometheus TSDB**!
- **CTA Reminder (Beginning):** Invite viewers to check out our complete networking, cloud, and cybersecurity courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.

---

## Segment 1 — OOB gNMI Architecture & Real Arista cEOS Fabric
- Show `gns3/topology.png` highlighting the OOB gNMI firewall (`Mgmt-Firewall-FRR`) restricting `:6030` to `gNMIc-Automation-Hub`, plus the live `Ethernet2` data-plane fabric link between `cEOS-Leaf1` and `cEOS-Leaf2`.

---

## Segment 2 — Live gNMI Capabilities, Declarative Set/Get & Streaming Telemetry (6/6 PASS)
- Run `build_gns3_lab.py`, `setup_lab.py`, and `verify.py`.
- Highlight live proof:
  - Unauthorized direct `:6030` access from `Prometheus-TSDB` DROPPED by `Mgmt-Firewall-FRR`.
  - `gnmic capabilities` discovers live `openconfig-interfaces` YANG models on both Arista cEOS 4.37.0F switches.
  - `gnmic set` updates `Ethernet1` descriptions across both switches simultaneously; `gnmic get` confirms `oper-status=UP`.
  - `gnmic subscribe` streams live `Ethernet1` packet counters to `:9804/metrics`, and Prometheus TSDB captures the real-time counter jump when 25 live pings cross `Ethernet1`!
  - Live wire PCAP confirms gNMI `:6030` flows with zero WAN leakage.

---

## Outro & Viewer Reminder
- **CTA Reminder (End):** Remind viewers to explore Udemy classes at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about**.
