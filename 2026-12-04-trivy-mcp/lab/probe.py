import asyncio, os, json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
def text(res):
    return "\n".join(getattr(c,"text","") for c in res.content)
async def main():
    params = StdioServerParameters(command=os.environ["TRIVY"],
        args=["mcp","-t","stdio","--trivy-binary",os.environ["TRIVY"]], env=dict(os.environ))
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            v=await s.call_tool("trivy_version",{}); print("=== trivy_version ==="); print(text(v)[:300])
            sc=await s.call_tool("scan_filesystem",{"target":os.path.abspath("project"),"scanType":"vuln","severities":"CRITICAL,HIGH,MEDIUM"})
            print("=== scan_filesystem (first 1200 chars) ==="); print(text(sc)[:1200])
asyncio.run(main())
