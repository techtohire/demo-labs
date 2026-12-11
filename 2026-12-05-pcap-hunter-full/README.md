# PCAP Hunter v3.1.0 Hands-On Lab (Deterministic C2 Beaconing & Local AI Threat Hunting)

Video: https://youtu.be/SuPBpngVlyE

## Upstream Repository
- **Repo:** https://github.com/ninedter/pcap-hunter
- **Version / Pinned Commit:** `v3.1.0` (`cf839a43f6747e3f8d8ad021889d74e0cdbd10a6`)
- **Upstream Copy:** Included under `upstream/pcap-hunter/` (without `.git`).

## What This Lab Proves
- Generates a synthetic RFC 5737 capture (`evidence/lab_c2_hunt.pcap`, 66 packets, 10,272 bytes) with periodic 60s HTTP C2 beaconing (`192.0.2.15:49200` -> `203.0.113.55:8080`), 20 high-entropy DNS TXT queries, and baseline HTTPS traffic.
- Runs `ninedter/pcap-hunter` v3.1.0 headless `run_pipeline()` natively with `TShark 4.4.8` in **1.39 seconds** (`parse_ratio: 1.0`, 36 flows, 5 unique IPs).
- Detects the bidirectional C2 beacon with **score `0.8511`** (`mean_gap: 59.99s`, `std_gap: 0.62s`, `cv: 0.0104`, `jitter: 1.0%`) and **carves all 16 HTTP beacon payloads** with zero false positives on baseline port 443 traffic.
- Maps **MITRE ATT&CK v19.1** hypotheses (`T1071.001` / `DET0027`, `T1571` / `DET0227`, `T1573`, overall severity `critical`) with explicit analyst limitations.
- Generates a 3,454-character threat-hunting report locally using Ollama `qwen3:8b` and demonstrates why deterministic ATT&CK maps remain the source of truth over small local LLM memory.
- Verifies graceful offline degradation on missing Zeek binaries (`warnings: ['zeek_failed']`) and corrupt PCAP files (`packet_count: 0`, `warnings: ['pcap_count_unavailable', 'zeek_failed', 'pyshark_no_data']`).

## Quick Start (Isolated Offline Lab)
```bash
python -m venv .venv
.venv/Scripts/pip install pandas numpy scapy pyshark pyyaml ujson cryptography filelock httpx requests yara-python streamlit
.venv/Scripts/python -u lab/run_scenarios.py
```

## Contents
- `upstream/pcap-hunter/` — Pinned upstream source (`cf839a4`).
- `lab/run_scenarios.py` — Synthetic RFC 5737 PCAP generator + headless `run_pipeline()` runner + Ollama threat-hunting brief + corrupt-PCAP edge case.
- `evidence/lab_c2_hunt.pcap` — Synthetic 66-packet capture.
- `evidence/01-pcap-hunter-scenarios.json` — Raw captured deterministic metrics, beacon scores, ATT&CK v19.1 mapping, and Ollama report.
