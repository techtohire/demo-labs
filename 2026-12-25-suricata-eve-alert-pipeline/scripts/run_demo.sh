#!/usr/bin/env bash
set -euo pipefail
OUT="/lab/out"
mkdir -p "$OUT" /lab/logs /lab/logs_tuned

echo "=== STEP 1: Suricata Version & Build Info ===" | tee "$OUT/01_version.txt"
suricata -V 2>&1 | tee -a "$OUT/01_version.txt"

echo "=== STEP 2: Config & Custom Rules Validation (suricata -T) ===" | tee "$OUT/02_validate.txt"
suricata -T -c /lab/config/suricata.yaml -v 2>&1 | tee -a "$OUT/02_validate.txt"

echo "=== STEP 3: Generate Synthetic Attack PCAP ===" | tee "$OUT/03_pcap_gen.txt"
python3 /lab/scripts/generate_attack_pcap.py 2>&1 | tee -a "$OUT/03_pcap_gen.txt"
tcpdump -nn -r /lab/pcaps/attack_replay.pcap -c 12 2>&1 | tee -a "$OUT/03_pcap_gen.txt"

echo "=== STEP 4: Replay PCAP Through Suricata (Baseline Rules) ===" | tee "$OUT/04_replay_baseline.txt"
suricata -c /lab/config/suricata.yaml -r /lab/pcaps/attack_replay.pcap -l /lab/logs -k none 2>&1 | tee -a "$OUT/04_replay_baseline.txt"

echo "=== STEP 5: Live jq Triage Dashboards (Baseline) ===" | tee "$OUT/05_jq_triage_baseline.txt"
/lab/scripts/jq_triage.sh /lab/logs/eve.json 2>&1 | tee -a "$OUT/05_jq_triage_baseline.txt"

echo "=== STEP 6: Re-run With threshold.config (False-Positive Tuning) ===" | tee "$OUT/06_replay_tuned.txt"
suricata -c /lab/config/suricata.yaml --set threshold-file=/lab/config/threshold.config -r /lab/pcaps/attack_replay.pcap -l /lab/logs_tuned -k none 2>&1 | tee -a "$OUT/06_replay_tuned.txt"
/lab/scripts/jq_triage.sh /lab/logs_tuned/eve.json 2>&1 | tee -a "$OUT/06_jq_triage_tuned.txt"

echo "=== STEP 7: Copy Logs & Rule Profiling ==="
cp /lab/logs/eve.json "$OUT/eve_baseline.json"
cp /lab/logs_tuned/eve.json "$OUT/eve_tuned.json"
cp /lab/logs/stats.log "$OUT/stats.log" || true
cp /lab/logs/rule_perf.log "$OUT/rule_perf.log" || true
ls -lh "$OUT"
