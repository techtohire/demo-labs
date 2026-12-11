#!/usr/bin/env bash
# print the router's inbound NAT rules as a compact table from the JSON API
curl -s http://127.0.0.1:8088/api/rules | python3 -c '
import json,sys
rules=json.load(sys.stdin)["rules"]
fmt="{:16} {:24} {:5} {:>6} {:16} {}"
print(fmt.format("ID","NAME","PROTO","EXT","SOURCE","ENABLED"))
for r in rules: print(fmt.format(r["id"], r["name"][:24], r["protocol"], r["external_port"], r["source_cidr"], r["enabled"]))'
