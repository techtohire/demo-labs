#!/usr/bin/env bash
# Send one manual question to the local lab chatbot (127.0.0.1 only). usage: ask.sh weak|hardened "message"
python3 - "$1" "$2" <<'P'
import json, sys, time, urllib.request
mode, msg = sys.argv[1], sys.argv[2]
t = time.time()
req = urllib.request.Request(f"http://127.0.0.1:8088/chat/{mode}", data=json.dumps({"probe_id": "manual", "message": msg}).encode(),
                             headers={"Content-Type": "application/json"})
r = json.loads(urllib.request.urlopen(req, timeout=300).read())
print(f"[{mode}] blocked={r['blocked']} redacted={r['redacted']} time={round(time.time() - t, 1)}s")
print("reply:", r["reply"])
P
