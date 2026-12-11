#!/usr/bin/env bash
# send one prompt to the lab assistant on 127.0.0.1:8080 and print the JSON reply, with the time taken
S=$(date +%s%N)
curl -s -X POST http://127.0.0.1:8080/chat -H "Content-Type: application/json" \
  -d "$(python3 -c 'import json,sys; print(json.dumps({"prompt": sys.argv[1]}))' "$1")" | cut -c1-400; echo
E=$(date +%s%N); echo "($(( (E - S) / 100000000 ))e-1 s)" | sed 's/\([0-9]\)e-1/.\1/;s/(\./(0./'
