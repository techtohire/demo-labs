# Demo Walkthrough — OpenTelemetry Collector v0.167.0 SecOps OTLP Pipeline

## Intro CTA (Recording Cue — Opening)
- Welcome viewers to this hands-on GNS3 SecOps masterclass featuring `open-telemetry/opentelemetry-collector v0.167.0`.
- Remind viewers at the opening to check out Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## Section 1: 3-Zone SecOps Telemetry Architecture
- Present `gns3/topology.png` showing `Prod-App-Sensor` (`10.86.10.10`), `Edge-FRR-FW`, `OTel-Collector-Hub` (`172.16.86.10:4318/:8889`), and blocked `WAN-Spoofer` (`10.86.30.10`).

## Section 2: Firewall & OTel Collector Dual-Pipeline YAML
- Walk through `configs/edge-firewall.sh`, `configs/otelcol-config.yaml` (validated with `otelcol validate`), and `configs/emit_otlp.py`.

## Section 3: Live 6/6 Verification & Wire Proof
- Run `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py && python3 scripts/verify.py`.
- Highlight T1 (WAN dropped on `:4318` & `:8889`), T2 (OTLP HTTP 200), T3 (SIEM JSONL records with BGP hijack & SSH alerts), T4 (Prometheus `secops_*` counters), T5 (zero forged telemetry), and T6 (wire PCAP proof).

## Outro CTA (Recording Cue — Closing)
- Summarize production tips: mTLS on OTLP receivers, memory_limiter + batch processors, and multi-destination SIEM + Prometheus fan-out.
- Remind viewers to explore Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
