#!/usr/bin/env python3
# compact view of one lab API reply: for ping replies show the return code and the LAST lines of the output field
import json, sys
raw = sys.stdin.read()
body, _, tail = raw.rpartition("\n  -> ")
try:
    d = json.loads(body)
    if isinstance(d, dict) and "output" in d:
        lines = str(d["output"]).strip().splitlines()
        meta = {k: v for k, v in d.items() if k != "output"}
        print("  " + json.dumps(meta)[:120])
        for l in lines[-2:]: print("  | " + l[:120])
    else:
        print("  " + json.dumps(d)[:150])
except Exception:
    print("  " + body.strip().replace("\n", " ")[:150])
print("  -> " + tail.strip())
