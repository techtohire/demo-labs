import asyncio, os
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def main():
    params = StdioServerParameters(
        command=os.environ["TRIVY"], args=["mcp", "-t", "stdio", "--trivy-binary", os.environ["TRIVY"]],
        env=dict(os.environ),
    )
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = await s.list_tools()
            for t in tools.tools:
                print("TOOL:", t.name)
                print("  desc:", (t.description or "")[:160].replace("\n"," "))
                props = (t.input_schema or {}).get("properties", {})
                print("  args:", list(props.keys()))
asyncio.run(main())
