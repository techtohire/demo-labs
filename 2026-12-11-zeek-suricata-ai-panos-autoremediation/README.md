# Zero-Touch C2 Detection & Auto-Remediation (Zeek + Suricata + Colab AI + 3 Safety Gates + Unlicensed PA-VM)

Hands-on closed-loop SecOps automation lab replacing paid NGFW Threat Prevention / URL Filtering subscriptions with open-source **Zeek 9.0.2** + **Suricata 8.0.8** + an open-weights **Colab Tesla T4 GPU AI SOC Analyst (`qwen3:14b`)** + **3 deterministic Python safety gates** + **unlicensed Palo Alto PA-VM 11.0.2 XML API** zero-touch auto-remediation and one-command rollback.

Everything runs strictly inside an isolated local GNS3 lab VM using synthetic RFC 5737 documentation subnets (`198.51.100.0/24`, `203.0.113.0/24`, `192.0.2.0/25`). No production or third-party systems are targeted.

## Upstream Projects
- **Zeek Network Security Monitor:** https://github.com/zeek/zeek
- **Suricata IDS/IPS:** https://github.com/OISF/suricata
- **Palo Alto PAN-OS XML API Reference:** https://docs.paloaltonetworks.com/pan-os/11-0/pan-os-panorama-api

## Pinned Versions & Lab Stack
- Palo Alto Networks PA-VM 11.0.2 (unlicensed; standard XML API only)
- Cisco IOSv (OSPF Area 0 core router) & Cisco IOSvL2 (VLAN 250 access switch)
- Official Docker `zeek/zeek:latest` (Zeek 9.0.2 JSON `conn.log` + `http.log`)
- Official Docker `jasonish/suricata:latest` (Suricata 8.0.8 `eve.json` + `fast.log`)
- Open-weights `qwen3:14b` via Ollama on a Google Colab Tesla T4 GPU behind a private local loopback proxy (`127.0.0.1:11435`)

## Lab Files
- `rules/c2_beacon.rules` — Three custom Suricata 8.0 IDS rules (`SID 9001001`, `SID 9001002`, `SID 9001003`) detecting periodic lab C2 HTTP check-ins (`BeaconBot/2.6`), Base64 `X-Exfil-Chunk` headers, and repeated outbound TCP port 8444 sessions.
- `scripts/tap_and_beacon.py` — Configures the synthetic C2 (`203.0.113.66:8444`) and benign mirror (`203.0.113.10:8088`) listeners on `ext-client-01`, taps the live GNS3 wire (`fw-edge-01 <-> core-rtr-01`) for both benign-only (`--capture-benign`) and C2 beacon (`--capture-beacon`) PCAPs, and probes live reachability (`--probe-c2`).
- `scripts/soc_autoremediate.py` — Correlates Zeek JSON beacon periodicity math with Suricata `eve.json` alerts, queries `qwen3:14b` (`127.0.0.1:11435`), enforces three deterministic Python safety gates (`PROTECTED_NETS` allowlist, dual-sensor corroboration requiring Zeek beacon + `>= 3` Suricata hits, and AI verdict `CONFIRMED_C2_BEACON` with `CRITICAL`/`HIGH` severity and confidence `>= 85`), automatically pushes standard unlicensed PA-VM Address Object (`ioc-auto-c2-203-0-113-66`), static group (`grp-soc-auto-remediated`), and TOP deny policy (`deny-soc-auto-c2-remediation`) with live commit, records MTTR into `state/remediation_audit.jsonl`, queries live PA-VM traffic deny logs (`--panos-logs`), and provides one-command rollback (`--rollback`).
- `docs/architecture.html` — Interactive 4-stage closed-loop auto-remediation architecture diagram (keys `0`–`4`).
- `docs/soc_agent_flow.html` — Rendered visual SVG flowchart of `scripts/soc_autoremediate.py` and the 3 deterministic safety gates.

## Observed Lab Results
- **Benign Capture (`--capture-benign`)**: 0 Suricata alerts; `qwen3:14b` scored `BENIGN` (confidence `20`); Gate 2 & Gate 3 failed -> `AUTO_REMEDIATION_SKIPPED`, `firewall_touched: false` (`7.22 s`).
- **Protected Asset Guardrail (`--test-protected-ip 203.0.113.10`)**: Even with `qwen3:14b` returning `CONFIRMED_C2_BEACON` / `CRITICAL` / confidence `95` (Gate 3 `PASS`), Gate 1 fired `BLOCKED_PROTECTED_ASSET (203.0.113.10)` and Gate 2 failed -> `AUTO_REMEDIATION_SKIPPED`, `firewall_touched: false` (`16.34 s`).
- **Live Zero-Touch Auto-Remediation (`--auto-remediate`)**: Zeek flagged `203.0.113.66:8444` as `beacon_candidate: true`, Suricata fired 18 alerts, `qwen3:14b` returned `CONFIRMED_C2_BEACON` / `CRITICAL` / confidence `95` -> all 3 gates `PASS` -> automatic PA-VM XML API push & live commit `OK` (`mttr_sec: 179.29` including full PA-VM commit).
- **Dataplane & Traffic Log Proof**: `C2_BEACON_8444` flipped immediately to `BLOCKED` (connection timeout) while `BENIGN_WEB_8088` remained `ALLOWED (HTTP 200)`; PA-VM Traffic Monitor logged live `deny` hits matching `deny-soc-auto-c2-remediation`.
- **Rollback Hygiene (`--rollback 203.0.113.66`)**: Verified in off-camera prep (`status: ROLLED_BACK`, `commit: OK`, restoring `C2_BEACON_8444 -> ALLOWED HTTP 200`).

## Honest Limits
- Demonstrates a single-IOC synthetic HTTP C2 beacon over RFC 5737 lab subnets; production SOAR deployments should also add TTL-based IOC expiration, External Dynamic Lists (EDLs) for high-churn indicators, multi-firewall Panorama push support, and SIEM/ticketing webhook notifications.

Lab repository: https://github.com/techtohire/demo-labs/tree/main/2026-12-11-zeek-suricata-ai-panos-autoremediation
