# Linux eBPF XDP Line-Rate DDoS Packet Filtering Lab

Production-pattern libbpf C source code, offline verifier/simulator, and 4-layer CLI playbook accompanying the Network Technician **Linux eBPF XDP Deep Dive** lesson.

## Included Files
- `xdp/xdp_ddos_drop.c` — Complete eBPF XDP C program implementing strict verifier bounds checks (`data_end`), O(1) `BPF_MAP_TYPE_HASH` IPv4 blocklist lookups, UDP/123 amplification filtering, and lock-free `BPF_MAP_TYPE_PERCPU_ARRAY` drop counters — dropping floods BEFORE `sk_buff` allocation.
- `xdp_verifier_sim.py` — Offline C source auditor + packet pipeline simulator (`5/5` self-tests).
- `triage-xdp.sh` — 4-layer `clang`, `ip link xdpdrv`, `bpftool prog/map`, and `ethtool -S` CLI playbook + automated self-test runner.

## Quick Verification (Runs Offline)
```bash
bash scripts/triage-xdp.sh
```
