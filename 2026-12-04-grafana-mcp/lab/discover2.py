import asyncio, os, json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
TOK=open("data/grafana_token.txt").read().strip()
WANT=["query_prometheus","create_annotation","update_dashboard"]
async def main():
    params=StdioServerParameters(command="./bin/mcp-grafana",args=["-t","stdio"],
        env={**os.environ,"GRAFANA_URL":"http://127.0.0.1:3000","GRAFANA_SERVICE_ACCOUNT_TOKEN":TOK,"GRAFANA_API_KEY":TOK})
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            tools={t.name:t for t in (await s.list_tools()).tools}
            for n in WANT:
                t=tools[n]
                print("#####",n,flush=True)
                print(json.dumps(getattr(t,'inputSchema',{}),default=str),flush=True)
asyncio.run(main())
