#!/usr/bin/env python3
"""Run Trippy 0.13.0 in JSON mode and evaluate hop-by-hop RTT & packet-loss SLOs."""
import argparse, json, subprocess, sys

def run_trippy(target: str, proto: str, cycles: int, port: int) -> dict:
    cmd = [
        "trip", "--mode", "json",
        "--report-cycles", str(cycles),
        "--min-round-duration", "40ms",
        "--max-round-duration", "120ms",
    ]
    if proto == "tcp":
        cmd += ["--tcp", "-P", str(port)]
    elif proto == "udp":
        cmd += ["--udp", "-P", str(port)]
    cmd.append(target)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(proc.stdout)

def summarize(data: dict, max_avg_ms: float, max_loss_pct: float) -> dict:
    hops_out = []
    breaches = []
    for h in data.get("hops", []):
        ips = [x.get("ip") for x in h.get("hosts", []) if x.get("ip")]
        avg_ms = float(h.get("avg") or 0.0)
        loss_pct = float(h.get("loss_pct") or 0.0)
        entry = {
            "ttl": h["ttl"],
            "ips": ips,
            "sent": h.get("sent", 0),
            "recv": h.get("recv", 0),
            "loss_pct": loss_pct,
            "avg_ms": avg_ms,
            "jitter_ms": float(h.get("javg") or 0.0),
        }
        hops_out.append(entry)
        if avg_ms > max_avg_ms or loss_pct > max_loss_pct:
            breaches.append(entry)
    return {
        "target": data.get("info", {}).get("target", {}).get("ip"),
        "hop_count": len(hops_out),
        "hops": hops_out,
        "slo_status": "BREACHED" if breaches else "HEALTHY",
        "breaches": breaches,
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default="10.91.20.20")
    ap.add_argument("--proto", choices=["icmp", "tcp", "udp"], default="icmp")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--cycles", type=int, default=15)
    ap.add_argument("--max-avg-ms", type=float, default=20.0)
    ap.add_argument("--max-loss-pct", type=float, default=5.0)
    args = ap.parse_args()
    raw = run_trippy(args.target, args.proto, args.cycles, args.port)
    summary = summarize(raw, args.max_avg_ms, args.max_loss_pct)
    print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()
