#!/usr/bin/env python3
"""Live, readable view of a QodeX --json event stream (lab helper, standard library only).
usage: qodex ... --json --print "..." 2>&1 | python3 qxview.py RAW_LOG.ndjson
       python3 qxview.py receipt RECEIPT.json   (compact view of a signed run receipt)
       python3 qxview.py edits RAW_LOG.ndjson   (the exact edit_text calls the model made)"""
import json, sys, time, textwrap

def clean(s, n=150):
    s = (s or "").replace("\t", " ")
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 3] + "..."

def receipt(p):
    r = json.load(open(p, encoding="utf-8"))
    c = (r.get("budgets") or {}).get("consumed") or {}
    print(f"{p}: kind={r.get('kind')} v{r.get('schemaVersion')}  verdict={r.get('verdict')}  scope={r.get('scope')}")
    print(f"  started {r.get('startedAt')}  ended {r.get('endedAt')}  tokens {c.get('tokens')}  wallSec {c.get('wallSec')}  iterations {c.get('iterations')}  cost ${c.get('costUsd')}")
    for f in r.get("files") or []:
        print(f"  file {f.get('path', '').split('/')[-2:]}  reverted={f.get('reverted')}")
    for a in r.get("actions") or []:
        print(f"  action {a.get('seq')}: {a.get('kind'):<8} ok={str(a.get('ok')):<5} {clean(a.get('detail'), 40):<32} prev {str(a.get('prevHash'))[:16]}  hash {str(a.get('hash'))[:16]}")
    for x in r.get("failReasons") or []:
        print("  fail reason: " + clean(x, 120))
    print(f"  chain head {str(r.get('head'))[:16]}  algo {r.get('algo')}  keyId {r.get('keyId')}  signature {str(r.get('signature'))[:24]}...")

def edits(p):
    args, names, cur = {}, {}, None
    for line in open(p, encoding="utf-8"):
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("type") == "tool_call_start":
            cur = d.get("id"); args[cur] = ""; names[cur] = d.get("name")
        elif d.get("type") == "tool_call_args_delta" and cur:
            args[cur] += d.get("delta") or ""
    n = 0
    for k, v in args.items():
        if names[k] != "edit_text":
            continue
        n += 1
        a = json.loads(v)
        print(f"--- edit_text call {n} on {a.get('path')}")
        print("old_string (dots = spaces):")
        for l in (a.get("old_string") or "").splitlines():
            print("  |" + l.replace(" ", ".", len(l) - len(l.lstrip(" "))))
        print("new_string (dots = spaces):")
        for l in (a.get("new_string") or "").splitlines():
            print("  |" + l.replace(" ", ".", len(l) - len(l.lstrip(" "))))

def main():
    if len(sys.argv) > 2 and sys.argv[1] == "edits":
        return edits(sys.argv[2])
    if len(sys.argv) > 2 and sys.argv[1] == "receipt":
        return receipt(sys.argv[2])
    raw = open(sys.argv[1], "w", encoding="utf-8") if len(sys.argv) > 1 else None
    t0 = time.time()
    text = []
    def out(msg):
        print(f"[{time.time() - t0:6.1f}s] {msg}", flush=True)
    out("QODEX RUN STARTED (local qwen3:8b, CPU only)")
    for line in sys.stdin:
        if raw:
            raw.write(line); raw.flush()
        try:
            d = json.loads(line)
        except Exception:
            if line.strip():
                out("  " + clean(line, 160))
            continue
        t = d.get("type")
        if t == "notice":
            out("notice: " + clean(d.get("message")))
        elif t == "iteration_start":
            out(f"ITERATION {d.get('iteration')} START - model is working")
        elif t == "tool_call_start":
            out(f"  tool call: {d.get('name')}")
        elif t == "tool_result":
            r = d.get("result") or ""
            out(f"  tool result ({d.get('name')}): " + clean(r.splitlines()[0] if r else "", 130))
        elif t == "progress":
            out("  guard rail: " + clean(d.get("message")))
        elif t == "budget_update":
            out(f"  tokens so far {d.get('tokens')}  this call in/out {d.get('lastInputTokens')}/{d.get('lastOutputTokens')}  "
                f"wall {d.get('wallTimeMs', 0) / 1000:.0f}s  cost ${d.get('costUsd')}  local={d.get('providerIsLocal')}")
        elif t == "diff":
            out(f"  edit recorded for {d.get('path')}")
        elif t == "text_delta":
            text.append(d.get("delta") or "")
        elif t == "final":
            out("MODEL FINAL REPLY:")
            for l in textwrap.wrap(clean(d.get("content"), 600), 140):
                print("    " + l, flush=True)
        elif t == "run_report":
            v = d.get("verify") or {}
            rb = d.get("rollback") or {}
            out(f"RUN REPORT verdict={d.get('verdict')}  verify ok={v.get('ok')} exit={v.get('exitCode')}  "
                f"reverted={d.get('reverted')}  files restored={rb.get('filesRestored', 0)}")
            tail = [l for l in (v.get("outputTail") or "").splitlines() if l.strip()]
            for l in [x for x in tail if x.endswith((" ok", " FAIL", " ERROR")) or x.startswith(("Ran ", "OK", "FAILED", "AssertionError"))][:12]:
                print("    " + clean(l.replace("(test_audit.TestCiscoIosAuditor.", "("), 140), flush=True)
        elif t == "run_receipt":
            r = d.get("receipt") or {}
            c = (r.get("budgets") or {}).get("consumed") or {}
            out(f"SIGNED RECEIPT written: {d.get('path')}  scope={r.get('scope')}  tokens={c.get('tokens')}  wallSec={c.get('wallSec')}")
    out("QODEX RUN FINISHED")

if __name__ == "__main__":
    main()
