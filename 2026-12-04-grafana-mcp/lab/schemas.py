import asyncio, os, json
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
TOK=open("data/grafana_token.txt").read().strip()
WANT={"query_prometheus","create_annotation","update_dashboard","list_datasources","get_annotations","search_dashboards","get_dashboard_by_uid"}
async def main():
    params=StdioServerParameters(command="./bin/mcp-grafana",args=["-t","stdio"],
        env={**os.environ,"GRAFANA_URL":"http://127.0.0.1:3000","GRAFANA_SERVICE_ACCOUNT_TOKEN":TOK,"GRAFANA_API_KEY":TOK})
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            tools=(await s.list_tools()).tools
            out={t.name:{"required":t.inputSchema.get("required"),"props":t.inputSchema.get("properties",{})} for t in tools if t.name in WANT}
            open("out/schemas.json","w").write(json.dumps(out,indent=1,default=str))
asyncio.run(main())
