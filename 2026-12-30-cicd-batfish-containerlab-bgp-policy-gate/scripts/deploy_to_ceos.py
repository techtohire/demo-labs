#!/usr/bin/env python3
"""Deploy PL-EXPORT-ISP rules from configs/border-1.cfg live onto Arista cEOS border-1."""
import re
import subprocess
import sys
from pathlib import Path

cfg_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("configs/border-1.cfg")
text = cfg_path.read_text()
m = re.search(r"ip prefix-list PL-EXPORT-ISP\n((?:   seq .*\n)+)", text)
if not m:
    print("ERROR: PL-EXPORT-ISP block not found", file=sys.stderr)
    sys.exit(1)
seq_lines = [ln.strip() for ln in m.group(1).strip().splitlines()]
eos_cmds = ["enable", "configure", "no ip prefix-list PL-EXPORT-ISP", "ip prefix-list PL-EXPORT-ISP"]
eos_cmds.extend(seq_lines)
eos_cmds.extend(["end", "clear bgp 172.16.50.2 soft out", "write memory"])
p = subprocess.run(
    ["docker", "exec", "-i", "clab-ag-batfish-bgp-gate-border-1", "FastCli"],
    input="\n".join(eos_cmds) + "\n", text=True, capture_output=True, check=True,
)
print("Deployed PL-EXPORT-ISP to live Arista cEOS border-1:")
for ln in seq_lines:
    print("  " + ln)
print("Soft BGP outbound refresh sent to ISP-Peer (172.16.50.2) and saved to startup-config.")
