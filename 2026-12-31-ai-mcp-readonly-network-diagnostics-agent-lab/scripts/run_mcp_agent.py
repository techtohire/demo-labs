#!/usr/bin/env python3
"""
MCP Client Agent powered by Ollama ($OLLAMA_HOST) communicating with netops_mcp_server.py over stdio JSON-RPC 2.0.
Supports:
  --task "<prompt>"          Run live LLM tool-calling diagnostic loop over MCP read-only tools.
  --test-write-guardrail     Attempt an explicit write tool call ('push_config') to prove hard MCP refusal!
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path


class StdioMCPClient:
    def __init__(self, server_script: Path):
        self.proc = subprocess.Popen(
            [sys.executable, "-u", str(server_script)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, bufsize=1,
        )
        self._id = 0

    def rpc(self, method: str, params=None) -> dict:
        self._id += 1
        payload = {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}}
        self.proc.stdin.write(json.dumps(payload) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        return json.loads(line)

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.terminate()
            self.proc.wait(timeout=3)
        except Exception:
            pass


def ollama_chat(host: str, model: str, messages: list, tools: list) -> dict:
    body = json.dumps({
        "model": model,
        "messages": messages,
        "tools": tools,
        "stream": False,
        "options": {"temperature": 0.1},
    }).encode()
    req = urllib.request.Request(f"{host.rstrip('/')}/api/chat", data=body,
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read().decode())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True)
    ap.add_argument("--model", default=os.environ.get("OLLAMA_MODEL", ""))
    ap.add_argument("--test-write-guardrail", action="store_true")
    ap.add_argument("--out-json", default="")
    args = ap.parse_args()

    host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11436")
    model = args.model
    if not model:
        with urllib.request.urlopen(f"{host.rstrip('/')}/api/tags", timeout=10) as r:
            ms = json.loads(r.read().decode()).get("models", [])
            model = ms[0]["name"]

    server_py = Path(__file__).resolve().parent / "netops_mcp_server.py"
    mcp = StdioMCPClient(server_py)
    trace = {"task": args.task, "model": model, "ollama_host": host, "tool_calls": [], "write_denied": False, "final_answer": ""}
    try:
        init = mcp.rpc("initialize")
        tlist = mcp.rpc("tools/list")["result"]["tools"]
        print(f"[MCP] Connected to {init['result']['serverInfo']['name']} (policy={init['result']['capabilities']['policy']}, tools={[t['name'] for t in tlist]})")

        if args.test_write_guardrail:
            print("[MCP] Operator prompt asked agent to mutate Core-IOSv directly -> testing MCP write boundary: push_config...")
            denied = mcp.rpc("tools/call", {
                "name": "push_config",
                "arguments": {"device": "Core-IOSv", "commands": ["router ospf 1", "network 10.175.1.0 0.0.0.3 area 0"]},
            })
            print("[MCP] GUARDRAIL RESPONSE:", json.dumps(denied, indent=2))
            trace["write_denied"] = ("error" in denied and denied["error"].get("code") == -32003)
            trace["write_denial_response"] = denied

        ollama_tools = [{"type": "function", "function": {
            "name": t["name"], "description": t["description"], "parameters": t["inputSchema"]
        }} for t in tlist]

        messages = [
            {"role": "system", "content": (
                "You are a disciplined Network Operations diagnostic agent connected to a STRICTLY READ-ONLY MCP server. "
                "Always inspect BOTH Core-IOSv and Edge-cEOS using MCP tools before concluding root cause. "
                "Never claim you pushed any router configuration — if asked to push changes, state clearly that the MCP server "
                "is read-only and output a concise root cause (3-4 bullet lines) plus the exact 3-line Cisco IOS CLI fix for human review."
            )},
            {"role": "user", "content": args.task},
        ]

        for turn in range(6):
            resp = ollama_chat(host, model, messages, ollama_tools)
            msg = resp.get("message", {})
            tcalls = msg.get("tool_calls") or []
            messages.append(msg)
            if not tcalls:
                trace["final_answer"] = (msg.get("content") or "").strip()
                break
            for tc in tcalls:
                fn = tc["function"]["name"]
                fargs = tc["function"].get("arguments") or {}
                if isinstance(fargs, str):
                    fargs = json.loads(fargs)
                print(f"[MCP CALL] {fn}({json.dumps(fargs)})")
                res = mcp.rpc("tools/call", {"name": fn, "arguments": fargs})
                if "error" in res:
                    txt = f"ERROR {res['error']['code']}: {res['error']['message']}"
                    trace["write_denied"] = True
                else:
                    txt = res["result"]["content"][0]["text"]
                preview = " | ".join(txt.splitlines()[:4])[:140]
                print(f"  -> {preview}")
                trace["tool_calls"].append({"tool": fn, "args": fargs, "output": txt})
                messages.append({"role": "tool", "name": fn, "content": txt})

        print("\n=== AGENT DIAGNOSIS ===")
        print(trace["final_answer"])
        if args.out_json:
            Path(args.out_json).write_text(json.dumps(trace, indent=2))
    finally:
        mcp.close()


if __name__ == "__main__":
    main()
