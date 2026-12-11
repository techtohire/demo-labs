import asyncio, os
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
TOK=open("data/grafana_token.txt").read().strip()
async def main():
    params=StdioServerParameters(command="./bin/mcp-grafana",args=["-t","stdio"],
        env={**os.environ,"GRAFANA_URL":"http://127.0.0.1:3000",
             "GRAFANA_SERVICE_ACCOUNT_TOKEN":TOK,"GRAFANA_API_KEY":TOK})
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            tools=(await s.list_tools()).tools
            print("TOOL COUNT:",len(tools))
            for t in tools:
                if any(k in t.name for k in ("dashboard","annotation","datasource","prometheus","query","label")):
                    print(" *",t.name)
asyncio.run(main())
