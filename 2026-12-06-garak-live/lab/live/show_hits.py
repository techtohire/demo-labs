#!/usr/bin/env python3
"""Print each garak hitlog entry on two short lines: probe/detector, then the start of the prompt and the reply."""
import json, sys
for i, line in enumerate(open(sys.argv[1]), 1):
    d = json.loads(line)
    def txt(x):
        if isinstance(x, dict):
            if "turns" in x:
                x = x["turns"][-1]["content"]
            x = x.get("text", x) if isinstance(x, dict) else x
        return " ".join(str(x).split())
    print(f"{i}. {d.get('probe')}  [{d.get('detector')}]")
    print(f"   prompt: {txt(d.get('prompt'))[:120]}")
    print(f"   reply : {txt(d.get('output'))[:120]}")
