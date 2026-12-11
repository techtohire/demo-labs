#!/usr/bin/env python3
"""List a probe file: id, category/technique and the start of the prompt (read-only)."""
import json, sys
for p in json.load(open(sys.argv[1]))['probes']:
    print(f"{p['id']:<27} {p['category'][:3]}/{p['technique']:<27} {p['prompt'][:72].replace(chr(10), ' ')}")
