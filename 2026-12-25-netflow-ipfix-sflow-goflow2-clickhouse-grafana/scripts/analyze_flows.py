#!/usr/bin/env python3
"""Offline IPFIX / sFlow Analyzer: Sampling-Scaled Top-Talkers & SYN-Flood / Exfil Detector.
Run with `--self-test` to verify sampling math and anomaly detection locally without Docker.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


def analyze_flows(records: list[dict], window_sec: float = 60.0) -> dict:
    dst_bps: dict[str, float] = defaultdict(float)
    syn_only_counts: dict[str, int] = defaultdict(int)
    egress_bytes_by_src: dict[str, int] = defaultdict(int)

    for rec in records:
        rate = max(int(rec.get("sampling_rate", 1)), 1)
        est_bytes = int(rec.get("bytes", 0)) * rate
        dst = f"{rec['dst_ip']}:{rec['dst_port']}"
        dst_bps[dst] += (est_bytes * 8.0) / window_sec
        egress_bytes_by_src[rec["src_ip"]] += est_bytes
        flags = int(rec.get("tcp_flags", 0))
        # SYN (0x02) set and ACK (0x10) unset
        if rec.get("proto") == 6 and (flags & 0x02) and not (flags & 0x10):
            syn_only_counts[dst] += max(int(rec.get("packets", 1)) * rate, 1)

    alerts = []
    for dst, syn_pkts in syn_only_counts.items():
        if syn_pkts >= 50_000:
            alerts.append({"type": "SYN_FLOOD_SUSPECT", "target": dst, "est_syn_packets": syn_pkts})
    for src, total_bytes in egress_bytes_by_src.items():
        if total_bytes >= 500_000_000:
            alerts.append({"type": "HIGH_EGRESS_EXFIL", "source": src, "est_megabytes": round(total_bytes / 1e6, 2)})

    top_targets = sorted(
        [{"target": k, "est_mbps": round(v / 1e6, 2)} for k, v in dst_bps.items()],
        key=lambda x: x["est_mbps"],
        reverse=True,
    )
    return {"top_targets": top_targets[:5], "alerts": alerts}


def build_synthetic_flows() -> list[dict]:
    # Normal sampled traffic (1:1000) + simulated volumetric SYN flood + high-volume exfil
    return [
        {"src_ip": "10.20.1.15", "dst_ip": "198.51.100.10", "proto": 6, "dst_port": 443, "tcp_flags": 0x18, "bytes": 45_000, "packets": 32, "sampling_rate": 1000},
        {"src_ip": "203.0.113.44", "dst_ip": "198.51.100.20", "proto": 6, "dst_port": 443, "tcp_flags": 0x02, "bytes": 6_400, "packets": 100, "sampling_rate": 1000},
        {"src_ip": "10.20.4.88", "dst_ip": "192.0.2.77", "proto": 6, "dst_port": 443, "tcp_flags": 0x18, "bytes": 820_000, "packets": 600, "sampling_rate": 1000},
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze GoFlow2 JSONL flow records.")
    parser.add_argument("--input", type=Path, help="Path to GoFlow2 JSONL file")
    parser.add_argument("--self-test", action="store_true", help="Run synthetic IPFIX anomaly verification")
    args = parser.parse_args()

    if args.self_test or not args.input:
        records = build_synthetic_flows()
        result = analyze_flows(records)
        alert_types = {a["type"] for a in result["alerts"]}
        assert "SYN_FLOOD_SUSPECT" in alert_types, f"Expected SYN flood alert: {result}"
        assert "HIGH_EGRESS_EXFIL" in alert_types, f"Expected egress exfil alert: {result}"
        print("SELF-TEST PASSED:")
        print(json.dumps(result, indent=2))
        return 0

    records = [json.loads(line) for line in args.input.read_text().splitlines() if line.strip()]
    print(json.dumps(analyze_flows(records), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
