#!/usr/bin/env python3
"""Compact viewer for Hookline JSON reports (lab helper, standard library only).
usage: hlview.py view REPORT.json   |   hlview.py table OUTDIR"""
import json, sys, glob, os, textwrap

def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)

def view(p):
    d = load(p); v = d.get("verdict") or {}; ai = d.get("ai") or {}; a = ai.get("assessment") or {}
    print(f"{os.path.basename(p)}: {str(v.get('label')).upper()}  score {v.get('score')}  mode {v.get('mode')}")
    print("score contributions:")
    for c in v.get("contributions", []):
        print(f"  +{c['points']:>5}  {c['label']:<22} {c.get('note') or ''}")
    if ai.get("status") and ai.get("status") != "disabled":
        ms = ai.get("duration_ms") or 0
        print(f"AI: status={ai['status']} model={ai.get('model')} seconds={ms/1000:.1f} redacted={ai.get('redacted')}")
        for n in ai.get("notes") or []:
            print("  note:", n)
    if a:
        print(f"AI likelihood {a.get('phishing_likelihood')}  attack_type {a.get('attack_type')}")
        print("AI tactics: " + ", ".join(a.get("tactics") or []))
        print("AI explanation:")
        print(textwrap.fill(a.get("explanation") or "", 150, initial_indent="  ", subsequent_indent="  "))

def table(o):
    rows = []
    for h in sorted(glob.glob(os.path.join(o, "*_rules.json"))):
        base = os.path.basename(h)[:-len("_rules.json")]
        r = load(h)["verdict"]; ap = os.path.join(o, base + "_ai.json")
        if os.path.exists(ap):
            d = load(ap); v = d["verdict"]; ai = d.get("ai") or {}; a = ai.get("assessment") or {}
            pts = sum(c["points"] for c in v.get("contributions", []) if c.get("source") == "ai")
            rows.append((base, f"{r['score']:.0f} {r['label']}", f"{v['score']:.0f} {v['label']}", str(a.get("phishing_likelihood", "-")),
                         f"+{pts:.0f}", str(a.get("attack_type", "-")), f"{(ai.get('duration_ms') or 0)/1000:.0f}s"))
    hdr = ("fixture", "rules only", "rules + qwen3:8b", "AI lik.", "AI pts", "AI attack type", "AI time")
    w = [max(len(x[i]) for x in rows + [hdr]) for i in range(len(hdr))]
    for x in [hdr] + rows:
        print("  ".join(s.ljust(w[i]) for i, s in enumerate(x)))

if __name__ == "__main__":
    {"view": view, "table": table}[sys.argv[1]](sys.argv[2])
