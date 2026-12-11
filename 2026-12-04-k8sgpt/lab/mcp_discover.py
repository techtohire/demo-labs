import asyncio, json
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
async def main():
    async with streamable_http_client("http://127.0.0.1:8089/mcp") as (r,w):
        async with ClientSession(r,w) as s:
            await s.initialize()
            for t in (await s.list_tools()).tools:
                md=t.model_dump()
                props=(md.get("input_schema") or {}).get("properties",{})
                print("TOOL:",t.name,"| params:",list(props.keys()))
                print("   ",(t.description or "")[:120])
asyncio.run(main())
