# Demo Walkthrough: Vector v0.64.0 Enterprise SecOps Telemetry Pipeline in GNS3

> **Viewer Intro Reminder:** Welcome! Before we dive into the architecture and live GNS3 lab, check out our hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and learn more about our engineering community at **https://www.techtohire.com/about**.

---

## Segment 1 — Why Modern SOCs Deploy a Telemetry Pipeline Before the SIEM
- **Visual:** Show `gns3/topology.png` alongside the 3 core SecOps pain points: unstructured vendor syslogs, 40–60% `/healthz` SIEM billing bloat, and accidental PII/token leaks.
- **Narration cue:** Introduce `vectordotdev/vector` (23,214★ on GitHub, v0.64.0 written in Rust) as an ultra-fast, single-binary telemetry router using Vector Remap Language (VRL) with compile-time type safety.

## Segment 2 — Multi-Segment OSPF Area 0 Topology & Hop-by-Hop Architecture
- **Visual:** Trace the 6-node lab: `WAN-Attacker` (`198.51.100.10`) → `Edge-IOSv` (`198.51.100.1` / `10.120.12.1`) → `Core-FRR` (`10.120.12.2`) fanning out to `DMZ-App` (`172.16.120.10`), `SOC-Vector` (`10.120.30.10`), and `SOC-SIEM` (`10.120.40.10`).
- **Highlight:** Explain why `Edge-IOSv` sources UDP/514 syslogs from `Loopback0` (`10.120.0.1/32`) so collector identity remains stable across link failovers.

## Segment 3 — Live Build & Cisco IOSv QEMU Verification
- **Command:**
  ```bash
  python3 scripts/build_gns3_lab.py
  python3 scripts/deploy_lab.py
  ```
- **Visual:** Display QEMU framebuffer capture `captures/Edge-IOSv-boot.png` (captured directly via `gns3-mcp` `capture_node_screen`), plus `show ip ospf neighbor` on `Core-FRR` showing `FULL` adjacency with `10.120.0.1`.

## Segment 4 — Deep Dive into `configs/vector.yaml` & VRL Type Safety
- **Visual:** Walk line-by-line through the 4 VRL stages in `configs/vector.yaml`:
  1. `parse_cisco_ios`: Regex extraction of `%FACILITY-SEV-MNEMONIC` and `IPACCESSLOGP` ACL hits (`src_ip`, `dst_ip`, `dst_port`, `action`, `severity`).
  2. `drop_healthcheck_noise`: `filter` transform dropping `path == "/healthz"` before disk or SIEM sinks.
  3. `redact_and_classify_dmz`: Deterministic regex scrubbing of `sk_live_*`, `Bearer *`, and email addresses, plus 401/403 severity tagging.
  4. `route_secops`: Splitting `high_severity` events to real-time `siem_webhook` (`http://10.120.40.10:8080/alerts`) and `soc-alerts.jsonl`, while archiving all non-noise sanitized logs to `compliance-archive.jsonl`.
- **Command:** `/usr/local/bin/vector validate --no-environment /etc/vector/vector.yaml`

## Segment 5 — Live Attack Replay, ACL Syslog, Noise Drop & Zero-Leak PII Proof
- **Command:** `python3 scripts/verify.py`
- **Visual:**
  - Show `captures/Edge-IOSv-acl-syslog.png` proving `WAN-IN` ACL hit counters for TCP/22 and TCP/3306.
  - Show parsed Cisco JSON alerts in `captures/soc-alerts.jsonl`.
  - Show `captures/compliance-archive.jsonl` proving zero `/healthz` entries and `[REDACTED_API_KEY]` / `Bearer [REDACTED_TOKEN]` / `[REDACTED_EMAIL]` replacements with zero plaintext leaks.
  - Show `captures/siem-stats.json` from `SOC-SIEM` confirming routed high-severity alert delivery from both `edge-iosv` and `dmz-app`.
  - Highlight `captures/vector-telemetry-flow.pcap` showing UDP/514, TCP/5514, and HTTP/8080 packets traversing the OSPF fabric.

## Segment 6 — Production Best Practices & Outro
- **Takeaways:** Always enable disk buffering (`buffer.type: disk`) on HTTP SIEM sinks for backpressure resilience, use TLS/mTLS for cross-segment syslog/HTTP ingestion, and run `vector validate` in CI/CD before pushing VRL changes.

> **Viewer Outro Reminder:** Thanks for watching! Explore all of our deep-dive networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more labs and career resources.
