#!/usr/bin/env python3
"""Probe a Sigma rule with two extra benign certutil events (lab-only, synthetic)."""
import sys, yaml
sys.path.insert(0, sys.argv[1])            # DOC-foundry app dir
from src.engine import evaluate
rule = yaml.safe_load(open(sys.argv[2]))
benign = [
    "certutil.exe -f -decode \\Temp\\cert.b64 \\Temp\\cert.der",   # force-overwrite decode
    "certutil.exe -split -dump \\Temp\\cert.der",                  # local dump, no download
]
print("logsource:", rule.get("logsource"))
for cl in benign:
    ev = {"Image": "\\SystemRoot\\System32\\certutil.exe", "OriginalFileName": "CertUtil.exe", "CommandLine": cl}
    print(("FIRES (false positive)" if evaluate(rule["detection"], ev) else "silent (ok)").ljust(24), cl)
