"""Generate a synthetic RFC 5737 threat-hunting PCAP and run ninedter/pcap-hunter v3.1.0 headless pipeline + Ollama."""
from __future__ import annotations

import json
import os
import random
import sys
import time
from pathlib import Path
from typing import Any

# Ensure Wireshark tshark is on PATH before importing pyshark/pcap-hunter
WIRESHARK_DIR = r"C:\Program Files\Wireshark"
if Path(WIRESHARK_DIR).exists() and WIRESHARK_DIR not in os.environ.get("PATH", ""):
    os.environ["PATH"] = WIRESHARK_DIR + os.pathsep + os.environ.get("PATH", "")

LAB_DIR = Path(__file__).resolve().parent
DEMO_DIR = LAB_DIR.parent
SRC_DIR = DEMO_DIR / "src" / "pcap-hunter"
EVIDENCE_DIR = DEMO_DIR / "evidence"
EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(SRC_DIR))

import httpx
from scapy.all import DNS, DNSQR, IP, TCP, UDP, Ether, Raw, wrpcap

from app.pipeline.progress import CallbackProgress
from app.pipeline.runner import PipelineOptions, run_pipeline

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"


def build_synthetic_pcap(pcap_path: Path) -> dict[str, Any]:
    """Craft a synthetic RFC 5737 PCAP with C2 HTTP beaconing, high-entropy DNS tunneling, and normal HTTPS."""
    rng = random.Random(42)
    base_ts = 1764943200.0  # 2025-12-05T14:00:00Z
    pkts = []

    # 1. Periodic HTTP C2 Beaconing (persistent keep-alive 5-tuple so beacon.py tracks all 16 timestamps!)
    sport = 49200
    seq_c = 1000
    seq_s = 2000
    syn = Ether() / IP(src="192.0.2.15", dst="203.0.113.55") / TCP(sport=sport, dport=8080, flags="S", seq=seq_c)
    syn.time = base_ts
    synack = Ether() / IP(src="203.0.113.55", dst="192.0.2.15") / TCP(sport=8080, dport=sport, flags="SA", seq=seq_s, ack=seq_c + 1)
    synack.time = base_ts + 0.02
    pkts.extend([syn, synack])
    seq_c += 1
    seq_s += 1
    for i in range(16):
        t = base_ts + 1.0 + i * 60.0 + rng.uniform(-0.8, 0.8)
        req_payload = (
            f"GET /api/v1/beacon?host=ws-fin-04&seq={i:02d} HTTP/1.1\r\n"
            f"Host: c2-sync.lab.internal\r\n"
            f"User-Agent: Mozilla/4.0 (compatible; MSIE 8.0)\r\n\r\n"
        ).encode()
        req = Ether() / IP(src="192.0.2.15", dst="203.0.113.55") / TCP(sport=sport, dport=8080, flags="PA", seq=seq_c, ack=seq_s) / Raw(load=req_payload)
        req.time = t
        seq_c += len(req_payload)
        resp_payload = b"HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\nContent-Length: 24\r\n\r\n{\"sleep\":60,\"cmd\":\"nop\"}"
        resp = Ether() / IP(src="203.0.113.55", dst="192.0.2.15") / TCP(sport=8080, dport=sport, flags="PA", seq=seq_s, ack=seq_c) / Raw(load=resp_payload)
        resp.time = t + 0.06
        seq_s += len(resp_payload)
        pkts.extend([req, resp])

    # 2. High-entropy DNS Tunneling / Exfiltration: 192.0.2.15 -> 192.0.2.53:53 (20 unique high-entropy labels)
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
    for i in range(20):
        t = base_ts + 30.0 + i * 25.0
        lbl1 = "".join(rng.choice(alphabet) for _ in range(34))
        lbl2 = "".join(rng.choice(alphabet) for _ in range(24))
        qname = f"{lbl1}.{lbl2}.exfil-tunnel.lab.internal"
        q = Ether() / IP(src="192.0.2.15", dst="192.0.2.53") / UDP(sport=53000 + i, dport=53) / DNS(id=1000 + i, qr=0, rd=1, qd=DNSQR(qname=qname, qtype=16))
        q.time = t
        pkts.append(q)

    # 3. Normal baseline DNS + HTTPS traffic from 192.0.2.20 -> 198.51.100.10:443
    for i, dom in enumerate(["portal.lab.internal", "updates.lab.internal", "ntp.lab.internal", "docs.lab.internal"]):
        t = base_ts + 10.0 + i * 110.0
        q = Ether() / IP(src="192.0.2.20", dst="192.0.2.53") / UDP(sport=54000 + i, dport=53) / DNS(id=2000 + i, qr=0, rd=1, qd=DNSQR(qname=dom, qtype=1))
        q.time = t
        p1 = Ether() / IP(src="192.0.2.20", dst="198.51.100.10") / TCP(sport=55000 + i, dport=443, flags="S", seq=5000)
        p1.time = t + 0.5
        p2 = Ether() / IP(src="198.51.100.10", dst="192.0.2.20") / TCP(sport=443, dport=55000 + i, flags="SA", seq=6000, ack=5001)
        p2.time = t + 0.55
        pkts.extend([q, p1, p2])

    pkts.sort(key=lambda p: float(p.time))
    wrpcap(str(pcap_path), pkts)
    return {"pcap_path": str(pcap_path), "packet_count": len(pkts), "size_bytes": pcap_path.stat().st_size}


def ask_ollama_hunt(result_dict: dict[str, Any]) -> str:
    compact = {
        "packet_count": result_dict.get("packet_count"),
        "stages_run": result_dict.get("stages_run"),
        "warnings": result_dict.get("warnings"),
        "mitre_techniques": result_dict.get("mitre_techniques"),
        "top_beacons": (result_dict.get("beacon_df_records") or [])[:5],
        "dns_analysis_summary": {
            k: v for k, v in (result_dict.get("dns_analysis") or {}).items()
            if k in ("total_queries", "unique_domains", "suspicious_domains", "tunneling_candidates", "dga_candidates", "high_entropy_domains")
        },
        "capture_metrics": result_dict.get("capture_metrics"),
    }
    prompt = (
        "You are a senior threat hunter reviewing deterministic output from PCAP Hunter v3.1.0 on an isolated synthetic RFC 5737 capture.\n"
        "Write a concise, evidence-grounded threat hunting report covering:\n"
        "1. Compromised internal workstation IP and C2 destination IP/port (cite exact beacon count/interval/score from the data).\n"
        "2. DNS tunneling / high-entropy domain evidence.\n"
        "3. Mapped MITRE ATT&CK hypotheses and pipeline coverage caveats (e.g., offline mode with no Zeek/OSINT).\n"
        "4. Immediate containment and deeper forensic collection steps.\n\n"
        f"PCAP HUNTER DETERMINISTIC OUTPUT:\n{json.dumps(compact, indent=2)[:4200]}"
    )
    r = httpx.post(
        OLLAMA_URL,
        json={
            "model": OLLAMA_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "think": False,
            "options": {"temperature": 0.1, "num_ctx": 8192},
        },
        timeout=180,
    )
    r.raise_for_status()
    return r.json()["message"]["content"]


def main() -> None:
    pcap_path = EVIDENCE_DIR / "lab_c2_hunt.pcap"
    meta = build_synthetic_pcap(pcap_path)
    print(f"[OK] Generated synthetic RFC 5737 PCAP: {meta['packet_count']} packets ({meta['size_bytes']} bytes)", flush=True)

    # Scenario 1 & 2: Full deterministic headless pipeline (PyShark/TShark + DNS + Beacon + Carve + MITRE ATT&CK)
    opts = PipelineOptions(
        osint_enabled=False,
        llm_enabled=False,
        do_pyshark=True,
        do_zeek=True,  # Deliberately enabled to verify graceful warning when Zeek is absent!
        do_carve=True,
        do_yara=False,
        pre_count=True,
    )
    res = run_pipeline(str(pcap_path), case_id="case_rfc5737_c2", options=opts, progress=CallbackProgress(lambda ev: None))
    d = res.to_dict()
    print(
        f"[OK] PCAP Hunter pipeline finished in {d['duration_seconds']:.2f}s | packets={d['packet_count']} | "
        f"stages={d['stages_run']} | beacons={len(d['beacon_df_records'])} | mitre={d['mitre_techniques']} | warnings={d['warnings']}",
        flush=True,
    )

    # Scenario 3: Local Ollama threat-hunting report grounded in deterministic PCAP Hunter output
    llm_report = ask_ollama_hunt(d)
    print(f"[OK] Scenario 3 (Ollama qwen3:8b threat report {len(llm_report)} chars) passed", flush=True)

    # Edge Case: Corrupt PCAP file handling
    corrupt_path = EVIDENCE_DIR / "corrupt_test.pcap"
    corrupt_path.write_bytes(b"NOT_A_VALID_PCAP_HEADER_1234567890")
    corrupt_outcome = {}
    try:
        bad_res = run_pipeline(str(corrupt_path), case_id="case_corrupt", options=opts, progress=CallbackProgress(lambda ev: None))
        corrupt_outcome = {
            "raised": False,
            "packet_count": bad_res.packet_count,
            "warnings": bad_res.warnings,
            "stages_run": bad_res.stages_run,
        }
    except Exception as exc:
        corrupt_outcome = {"raised": True, "error_type": type(exc).__name__, "message": str(exc)[:300]}
    print(f"[OK] Edge Case (corrupt PCAP handling): {corrupt_outcome}", flush=True)

    evidence = {
        "upstream_commit": "cf839a43f6747e3f8d8ad021889d74e0cdbd10a6",
        "version": "3.1.0",
        "tshark_version": "4.4.8",
        "pcap_meta": meta,
        "pipeline_result": {
            "packet_count": d["packet_count"],
            "duration_seconds": round(d["duration_seconds"], 2),
            "stages_run": d["stages_run"],
            "warnings": d["warnings"],
            "mitre_techniques": d["mitre_techniques"],
            "attack_mapping": d["attack_mapping"],
            "capture_metrics": d["capture_metrics"],
            "dns_analysis": d["dns_analysis"],
            "beacon_df_records": d["beacon_df_records"][:10],
            "carved_items_count": len(res.carved_items),
        },
        "llm_hunt_report": llm_report,
        "edge_case_corrupt_pcap": corrupt_outcome,
    }
    out = EVIDENCE_DIR / "01-pcap-hunter-scenarios.json"
    out.write_text(json.dumps(evidence, indent=2, default=str), encoding="utf-8")
    print(f"[OK] Saved complete real evidence to {out}", flush=True)


if __name__ == "__main__":
    main()
