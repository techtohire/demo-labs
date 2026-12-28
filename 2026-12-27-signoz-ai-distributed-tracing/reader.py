"""Read one trace through SigNoz MCP."""
import json, urllib.request
from pathlib import Path

class Reader:
    def __init__(self):
        self.headers = {"Accept":"application/json, text/event-stream",
                        "Content-Type":"application/json",
                        "SIGNOZ-API-KEY":json.loads(Path("private.json").read_text())["key"]}
        self.number = 0
        self.call("initialize",dict(protocolVersion="2025-06-18",capabilities={},
                                   clientInfo=dict(name="order-lab",version="1")))
        self.call("notifications/initialized",{})

    def call(self,method,params):
        self.number += 1
        message = dict(jsonrpc="2.0",method=method,params=params)
        if not method.startswith("notifications/"):
            message["id"] = self.number
        request = urllib.request.Request("http://127.0.0.1:13082/mcp",json.dumps(message).encode(),self.headers)
        with urllib.request.urlopen(request,timeout=120) as reply:
            if reply.headers.get("Mcp-Session-Id"):
                self.headers["Mcp-Session-Id"] = reply.headers["Mcp-Session-Id"]
            if "id" not in message:
                return
            if "text/event-stream" in reply.headers["Content-Type"]:
                for line in reply:
                    if line.startswith(b"data:"):
                        data = json.loads(line[5:])
                        if data.get("id")==self.number:
                            break
            else:
                data = json.load(reply)
        if "error" in data:
            raise ValueError(data["error"])
        return data["result"]

    def trace(self,number,question):
        import re
        if not re.fullmatch("[0-9a-f]{32}",number):
            raise ValueError("Invalid trace number")
        args = dict(filter=f"trace_id = '{number}'",searchContext=question,timeRange="1h",limit=10)
        result = self.call("tools/call",dict(name="signoz_search_traces",arguments=args))
        if result.get("isError"):
            raise ValueError(result["content"][0]["text"][:350])
        rows = json.loads(result["content"][0]["text"])["data"]["data"]["results"][0]["rows"]
        steps = [row["data"] for row in rows if row["data"]["trace_id"]==number]
        if len(steps)!=5:
            raise ValueError("Need five spans. Wait for the collector and try again.")
        return [(s["service.name"],s["name"],round(s["duration_nano"]/1e6,2))
                for s in sorted(steps,key=lambda s:s["timestamp"])]
