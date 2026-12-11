#!/usr/bin/env bash
# print the router console audit log, one line per entry
curl -s http://127.0.0.1:8088/api/audit | python3 -c '
import json,sys
for e in json.load(sys.stdin)["audit_log"]: print(e["timestamp"], e["actor"], e["action"], e["rule_id"] or "-", "|", e["detail"])'
