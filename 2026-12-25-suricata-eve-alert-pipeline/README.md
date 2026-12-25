# Suricata 7 IDS Custom Rules, PCAP Replay & Real-Time EVE JSON Triage Lab

Hands-on ephemeral Suricata 7.0.3 IDS lab demonstrating custom rule engineering, deterministic multi-stage attack PCAP replay, real-time EVE JSON triage with `jq`, and false-positive tuning with `threshold.config`.

## Architecture Overview

1. **Packet Capture & Decode**: Replays synthetic Ethernet/IPv4/TCP/UDP/HTTP/DNS/TLS/SSH traffic (`attack_replay.pcap`, 171 packets, 14,324 bytes) using RFC 5737 documentation IPs (`198.51.100.0/24`, `203.0.113.0/24`) and lab RFC 1918 subnet (`10.20.30.0/24`).
2. **Custom Signatures (`rules/custom.rules`)**:
   - `SID 9001001` — HTTP SQL Injection (`UNION SELECT`) using sticky `http.uri` buffer + `fast_pattern` + PCRE.
   - `SID 9001002` — DNS Tunneling / Exfiltration using sticky `dns.query` buffer + `endswith` + `bsize:>45`.
   - `SID 9001003` — SSH External Client Handshake setting stateful `flowbits:set,custom.ssh.ext_client; flowbits:noalert;`.
   - `SID 9001004` — SSH Brute-Force Connection Spray using `flags:S,12` + `threshold:type both, track by_src, count 5, seconds 60`.
   - `SID 9001005` — Suspicious TLS SNI C2 Beacon using sticky `tls.sni` buffer.
   - `SID 9001099` — Broad HTTP SQL keyword rule (triggers noisy internal health probe `10.20.30.250` for false-positive tuning demo).
3. **Real-Time EVE JSON & `jq` Triage (`scripts/jq_triage.sh`)**: Event type breakdown, top SIDs by severity, tabular alert triage with Community IDs, and enriched JSON extraction.
4. **False-Positive Tuning (`config/threshold.config`)**: Suppresses noisy internal health probe `10.20.30.250` on `SID 9001099` and rate-limits repetitive DNS tunneling alerts on `SID 9001002`, cutting baseline alerts from **15 -> 7** while preserving 100% of true-positive attack detections.

## Repository Layout

```
2026-12-25-suricata-eve-alert-pipeline/
├── Dockerfile
├── docker-compose.yml
├── config/
│   ├── suricata.yaml
│   └── threshold.config
├── rules/
│   └── custom.rules
└── scripts/
    ├── generate_attack_pcap.py
    ├── jq_triage.sh
    └── run_demo.sh
```

## Quick Start (Ephemeral Docker Run)

```bash
# Build and run the ephemeral Suricata lab
docker build -t suricata-demo-ephemeral:latest .
docker run --rm --name suricata-demo-ephemeral-ids -v "$(pwd)/out:/lab/out" suricata-demo-ephemeral:latest

# Inspect triage outputs
cat out/05_jq_triage_baseline.txt
cat out/06_jq_triage_tuned.txt
```

## Mandatory Ephemeral Cleanup

Remove the ephemeral image and any local output artifacts when finished:

```bash
docker rm -f suricata-demo-ephemeral-ids 2>/dev/null || true
docker rmi -f suricata-demo-ephemeral:latest
rm -rf out/
```

## Resources

- Website: https://www.techtohire.com
- Udemy Classes: https://www.udemy.com/user/ccai/
- Consulting & Architecture Help: https://www.techtohire.com/about
