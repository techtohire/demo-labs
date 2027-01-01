# Demo Walkthrough: Nokia SR Linux & Arista cEOS Atomic gNMI Config Push (`Set`/`Delete`), Schema Validation & Data-Plane Proof

## Opening Reminder
Welcome! Before we dive into the lab, check out our hands-on networking and automation courses on Udemy at https://www.udemy.com/user/ccai/, and remember that at https://techtohire.com (https://www.techtohire.com/about) we offer consulting services — send a request if you need help and we will get back to you as soon as possible.

## Scene-by-Scene Flow
- **Scene 0 (Intro & Distinction):** Explicitly distinguishes this lab from our earlier `gnmic` streaming telemetry demo — this build headlines on atomic gNMI `Set` and `Delete` configuration mutations, YANG schema rejection, and real multi-vendor eBGP data-plane proof across Nokia SR Linux `v26.7.2` and Arista cEOS `4.37.0F`.
- **Scene 1 (Core Concepts Flowchart):** YANG Data Models, gRPC/HTTP2 & `json_ietf`, Atomic gNMI `Set`/`Delete` Transactions, Server-Side Schema Validation (`InvalidArgument`), and Compressed `on-change` Verification.
- **Scene 2–3 (Architecture & 1-Hop Packet Walks):** Step-by-step animated walks covering Atomic `Set` -> eBGP advertisement -> `host-b` ICMP echo/reply, followed by Schema Rejection & Atomic `Delete` withdrawal.
- **Scene 4 (Config Walkthrough):** Line-by-line review of `configs/topology.clab.yml`, `configs/srl-leaf-1.cli`, and `configs/gnmic-set-loopback.yaml`.
- **Scene 5 (Live Baseline — `s04_00` & `s04_01`):** `gnmic version` (`0.50.0`), `gnmic capabilities`, typed `gnmic -e json_ietf get` showing eBGP `established`, Arista `show ip bgp summary` + `show ip route 10.75.100.1/32` (absent), and `host-b` ping failing (`100% loss`).
- **Scene 6 (Headline Proofs — `s05_00` & `s05_01`):** Single atomic `gnmic set` pushing `lo0` + binding `lo0.0` to `network-instance default` -> Arista installs `B E 10.75.100.1/32` -> `host-b` ping succeeds (`0% loss`, `3.43 ms` verify avg / `4.29 ms` live); then invalid YANG payload rejected (`InvalidArgument`) + compressed `on-change` notification capture (`gNMI-Pushed-Service-Loopback` -> `gNMI-OnChange-Verified`).
- **Scene 7 (Troubleshooting & Atomic Rollback — `s06_00` & `s06_01`):** `sr_cli` gRPC server state, `info interface lo0`, SR Linux BGP RIB (`4 used, 4 valid`), followed by atomic `gnmic set --delete` rollback (`100% loss`) and clean restore (`0% loss`).
- **Scene 8 (Light-Theme Audit Portal — `s07_00` & `s07_01`):** Synced browser walkthrough of the Atomic gNMI Config Push Audit matrix and Schema Rejection / `on-change` capture view.
- **Scene 9–10 (5-Question Knowledge Check & Closing CTAs):** 5 multiple-choice questions with full rationales, followed by final Udemy (https://www.udemy.com/user/ccai/) and TechToHire consulting (https://techtohire.com / https://www.techtohire.com/about) reminders.
