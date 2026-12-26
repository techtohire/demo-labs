#!/usr/bin/env python3
"""
Threat-Hunting Beacon Detector over Zeek JSON conn.log.
Computes inter-arrival time (IAT) jitter coefficient of variation (CV = stdev / mean)
per (orig_h, resp_h, resp_p) pair to surface periodic C2 beacons (low CV < 0.15).
"""
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path


def detect_beacons(conn_log_path: Path, min_hits: int = 8, max_cv: float = 0.15) -> list[dict]:
    flows: dict[tuple[str, str, int], list[float]] = defaultdict(list)
    for line in conn_log_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        rec = json.loads(line)
        key = (rec["id.orig_h"], rec["id.resp_h"], int(rec["id.resp_p"]))
        flows[key].append(float(rec["ts"]))

    findings = []
    for (src, dst, port), ts_list in flows.items():
        if len(ts_list) < min_hits:
            continue
        ts_sorted = sorted(ts_list)
        iats = [ts_sorted[i + 1] - ts_sorted[i] for i in range(len(ts_sorted) - 1) if ts_sorted[i + 1] > ts_sorted[i]]
        if len(iats) < min_hits - 1:
            continue
        mean_iat = statistics.mean(iats)
        if mean_iat < 1.0:
            continue
        stdev_iat = statistics.stdev(iats)
        cv = stdev_iat / mean_iat
        if cv <= max_cv:
            findings.append({
                "src_ip": src,
                "dst_ip": dst,
                "dst_port": port,
                "connections": len(ts_sorted),
                "mean_interval_sec": round(mean_iat, 2),
                "jitter_cv": round(cv, 4),
            })
    return sorted(findings, key=lambda x: x["jitter_cv"])


def _self_test():
    # Built-in self-test with synthetic 60s +/- 1.5s C2 beacon vs noisy human browsing
    tmp = Path("/tmp/zeek_beacon_selftest.jsonl")
    rows = []
    t = 1700000000.0
    for i in range(12):
        rows.append(json.dumps({"ts": t + i * 60.0 + (i % 3) * 0.5, "id.orig_h": "10.70.1.45", "id.resp_h": "198.51.100.99", "id.resp_p": 443}))
    for dt in [2, 47, 5, 190, 12, 310, 4, 88, 19, 410]:
        t += dt
        rows.append(json.dumps({"ts": t, "id.orig_h": "10.70.1.45", "id.resp_h": "93.184.216.34", "id.resp_p": 443}))
    tmp.write_text("\n".join(rows) + "\n")
    hits = detect_beacons(tmp)
    tmp.unlink(missing_ok=True)
    assert len(hits) == 1 and hits[0]["dst_ip"] == "198.51.100.99", f"Unexpected hits: {hits}"
    print("SELF-TEST PASSED:", json.dumps(hits[0]))


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--self-test":
        _self_test()
    elif len(sys.argv) == 2:
        print(json.dumps(detect_beacons(Path(sys.argv[1])), indent=2))
    else:
        print("Usage: hunt_beacons.py <zeek_conn_json.log> | --self-test", file=sys.stderr)
        sys.exit(1)
