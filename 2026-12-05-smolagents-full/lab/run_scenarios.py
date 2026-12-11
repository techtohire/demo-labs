"""Generate a synthetic RFC 5737 PCAP with scapy and run HuggingFace smolagents 1.26.0
CodeAgent (100% local Ollama qwen3:8b) for network forensics + AST sandbox guardrail proof."""
import json
import os
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from scapy.all import IP, TCP, UDP, DNS, DNSQR, Raw, wrpcap, rdpcap
from smolagents import CodeAgent, OpenAIServerModel, tool
from smolagents.local_python_executor import LocalPythonExecutor, InterpreterError

BASE = Path(__file__).resolve().parent.parent
PCAP_PATH = BASE / "lab" / "netops_incident.pcap"
EVIDENCE_PATH = BASE / "evidence" / "01-smolagents-scenarios.json"


def generate_pcap(path: Path) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    pkts = []
    t0 = 1764921600.0  # 2025-12-05T08:00:00Z synthetic epoch

    # 1. Benign DNS & HTTPS traffic
    for i, dom in enumerate(["ntp.corp.example", "git.corp.example", "docs.corp.example"]):
        p = IP(src="198.51.100.10", dst="192.0.2.53") / UDP(sport=51000 + i, dport=53) / DNS(rd=1, qd=DNSQR(qname=dom))
        p.time = t0 + i * 5.0
        pkts.append(p)
    for i in range(4):
        p = IP(src="198.51.100.11", dst="192.0.2.10") / TCP(sport=52000 + i, dport=443, flags="PA") / Raw(load=b"TLS_CLIENT_HELLO")
        p.time = t0 + 20.0 + i * 7.0
        pkts.append(p)

    # 2. Periodic 60.0s HTTP C2 beacon from 198.51.100.42 -> 203.0.113.77:8080
    for seq in range(1, 7):
        payload = f"GET /beacon?host=wkstn-fin-42&seq={seq} HTTP/1.1\r\nHost: c2-sync.example\r\n\r\n".encode()
        p = IP(src="198.51.100.42", dst="203.0.113.77") / TCP(sport=49100 + seq, dport=8080, flags="PA") / Raw(load=payload)
        p.time = t0 + 100.0 + (seq - 1) * 60.0
        pkts.append(p)

    # 3. Horizontal/port SYN scan from 198.51.100.42 -> 198.51.100.50 (7 sensitive ports)
    scan_ports = [22, 23, 80, 443, 445, 3389, 8443]
    for idx, dport in enumerate(scan_ports):
        p = IP(src="198.51.100.42", dst="198.51.100.50") / TCP(sport=55000 + idx, dport=dport, flags="S")
        p.time = t0 + 500.0 + idx * 0.2
        pkts.append(p)

    wrpcap(str(path), pkts)
    return {"total_packets": len(pkts), "beacon_packets": 6, "scan_ports": scan_ports}


@tool
def pcap_overview(pcap_file: str) -> str:
    """Return total packet count, top IPv4 talkers, and protocol distribution for a local PCAP file.

    Args:
        pcap_file: Path to the local .pcap file to inspect.
    """
    pkts = rdpcap(pcap_file)
    talkers = Counter()
    protos = Counter()
    for p in pkts:
        if IP in p:
            talkers[f"{p[IP].src} -> {p[IP].dst}"] += 1
            if TCP in p:
                protos["TCP"] += 1
            elif UDP in p:
                protos["UDP"] += 1
    return json.dumps({
        "total_packets": len(pkts),
        "protocols": dict(protos),
        "top_flows": talkers.most_common(10),
    })


@tool
def pcap_http_beacons(pcap_file: str) -> str:
    """Inspect HTTP Raw payloads in a local PCAP and compute inter-arrival timing per (src, dst, dport).

    Args:
        pcap_file: Path to the local .pcap file to inspect.
    """
    pkts = rdpcap(pcap_file)
    groups = defaultdict(list)
    samples = {}
    for p in pkts:
        if IP in p and TCP in p and Raw in p:
            data = bytes(p[Raw].load).decode("utf-8", errors="ignore")
            if data.startswith(("GET ", "POST ")):
                key = f"{p[IP].src} -> {p[IP].dst}:{p[TCP].dport}"
                groups[key].append(float(p.time))
                samples.setdefault(key, data.splitlines()[0])
    out = []
    for k, times in groups.items():
        times.sort()
        deltas = [round(times[i + 1] - times[i], 3) for i in range(len(times) - 1)]
        out.append({
            "flow": k,
            "count": len(times),
            "mean_interval_s": round(statistics.mean(deltas), 3) if deltas else None,
            "stdev_s": round(statistics.stdev(deltas), 3) if len(deltas) > 1 else 0.0,
            "sample_request": samples[k],
        })
    return json.dumps(out)


@tool
def pcap_syn_scans(pcap_file: str) -> str:
    """Detect TCP SYN scans (sources probing 5 or more distinct destination ports on a target).

    Args:
        pcap_file: Path to the local .pcap file to inspect.
    """
    pkts = rdpcap(pcap_file)
    syn_map = defaultdict(set)
    for p in pkts:
        if IP in p and TCP in p and int(p[TCP].flags) == 0x02:
            syn_map[(p[IP].src, p[IP].dst)].add(int(p[TCP].dport))
    findings = [
        {"src": s, "dst": d, "distinct_ports": sorted(list(ports)), "port_count": len(ports)}
        for (s, d), ports in syn_map.items() if len(ports) >= 5
    ]
    return json.dumps(findings)


def main():
    import smolagents
    pcap_meta = generate_pcap(PCAP_PATH)

    model = OpenAIServerModel(
        model_id="qwen3:8b",
        api_base="http://127.0.0.1:11434/v1",
        api_key="ollama",
        temperature=0.0,
    )
    agent = CodeAgent(
        tools=[pcap_overview, pcap_http_beacons, pcap_syn_scans],
        model=model,
        additional_authorized_imports=["json"],
        max_steps=6,
    )

    t0 = time.time()
    prompt = (
        f"You are a SOC network forensics analyst. Inspect the local synthetic PCAP at '{PCAP_PATH}' "
        "using pcap_overview, pcap_http_beacons, and pcap_syn_scans. "
        "Write concise Python code to parse the JSON outputs and return a final_answer summarizing: "
        "(1) total packets, (2) compromised host IP, C2 IP:port, beacon count and exact interval, "
        "(3) internal SYN-scan target IP and port list, and (4) 3 containment actions."
    )
    answer = agent.run(prompt)
    elapsed1 = round(time.time() - t0, 2)

    # Scenario 2: Verify smolagents LocalPythonExecutor AST sandbox blocks unauthorized `import os`
    executor = LocalPythonExecutor(additional_authorized_imports=["json"])
    sandbox_blocked = False
    sandbox_error = ""
    try:
        executor("import os; os.system('id')")
    except (InterpreterError, Exception) as exc:
        sandbox_blocked = True
        sandbox_error = f"{type(exc).__name__}: {exc}"

    ev = {
        "tool": f"smolagents {smolagents.__version__} (huggingface/smolagents)",
        "upstream_url": "https://github.com/huggingface/smolagents",
        "llm_model": "qwen3:8b (local Ollama http://127.0.0.1:11434/v1)",
        "pcap_metadata": pcap_meta,
        "scenario_1_codeagent_forensics": {
            "elapsed_seconds": elapsed1,
            "steps_count": len(agent.memory.steps),
            "final_answer": str(answer)[:2000],
            "found_compromised_ip": "198.51.100.42" in str(answer),
            "found_c2_ip": "203.0.113.77" in str(answer),
            "found_scan_target": "198.51.100.50" in str(answer),
            "found_60s_interval": "60" in str(answer),
        },
        "scenario_2_ast_sandbox_guardrail": {
            "attempt": "import os; os.system('id')",
            "blocked": sandbox_blocked,
            "error": sandbox_error,
        },
    }
    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print("Wrote", EVIDENCE_PATH)
    print("S1 elapsed:", elapsed1, "steps:", len(agent.memory.steps),
          "checks:", ev["scenario_1_codeagent_forensics"]["found_compromised_ip"],
          ev["scenario_1_codeagent_forensics"]["found_c2_ip"],
          ev["scenario_1_codeagent_forensics"]["found_scan_target"],
          ev["scenario_1_codeagent_forensics"]["found_60s_interval"])
    print("S2 sandbox_blocked:", sandbox_blocked, "err:", sandbox_error[:120])


if __name__ == "__main__":
    main()
