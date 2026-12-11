#!/usr/bin/env python3
"""Verify every citation in the generated report maps to a real file in the local corpus."""
import re, os
report = open("out/report.md").read()
cited = sorted(set(re.findall(r'\]\((\d{2}-[a-z0-9-]+\.md)\)', report)))
corpus = set(os.listdir("corpus"))
print("CITATION VERIFICATION")
for c in cited:
    print(("OK " if c in corpus else "MISSING ") + c)
print("inline citation links:", len(re.findall(r'\]\(\d{2}-[a-z0-9-]+\.md\)', report)))
print("files cited:", f"{len(cited)} / {len(corpus)}")
print("all citations map to real files:", all(c in corpus for c in cited))
print("corpus files uncited:", sorted(corpus - set(cited)) or "none")
