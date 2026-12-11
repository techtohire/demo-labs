import asyncio, os, json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
TOK=open("data/grafana_token.txt").read().strip()
async def main():
    params=StdioServerParameters(command="./bin/mcp-grafana",args=["-t","stdio"],
        env={**os.environ,"GRAFANA_URL":"http://127.0.0.1:3000","GRAFANA_SERVICE_ACCOUNT_TOKEN":TOK,"GRAFANA_API_KEY":TOK})
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            for t in (await s.list_tools()).tools:
                if t.name in ("create_annotation","query_prometheus","update_dashboard"):
                    md=t.model_dump()
                    print("#####",t.name,flush=True)
                    print(json.dumps(md.get("input_schema"),default=str)[:1700],flush=True)
asyncio.run(main())
