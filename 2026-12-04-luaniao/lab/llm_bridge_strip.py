#!/usr/bin/env python3
"""Lab LLM bridge. Runs OUTSIDE the sandbox. Listens on a Unix socket, forwards
only allowlisted OpenAI API paths to api.openai.com, and adds the API key itself
so the key never enters the sandbox. ALSO normalizes the request body for a
standard OpenAI Chat Completions endpoint by dropping fields some agent SDKs add
that gpt-4.1 rejects with HTTP 400 (e.g. `thinking`, `reasoning_effort`).
Logs method, path, status, and any stripped fields only."""
import os, sys, json, time, asyncio
from aiohttp import web, ClientSession, ClientTimeout
SOCK = sys.argv[1]; LOG = open(sys.argv[2], "a", buffering=1)
KEY = os.environ.pop("OPENAI_API_KEY")
ALLOW = ("/v1/chat/completions", "/v1/responses", "/v1/embeddings", "/v1/models")
STRIP = ("thinking", "reasoning_effort")
async def handle(req):
    if not req.path.startswith(ALLOW):
        LOG.write(f"{time.strftime('%H:%M:%S')} DENY {req.method} {req.path}\n")
        return web.Response(status=403, text="blocked by lab bridge")
    body = await req.read()
    stripped = []
    if body and req.path.startswith(("/v1/chat/completions", "/v1/responses")):
        try:
            obj = json.loads(body)
            for k in STRIP:
                if k in obj:
                    obj.pop(k, None); stripped.append(k)
            if stripped:
                body = json.dumps(obj).encode()
        except Exception:
            pass
    hdr = {"Authorization": f"Bearer {KEY}", "Content-Type": req.headers.get("Content-Type", "application/json")}
    async with ClientSession(timeout=ClientTimeout(total=600)) as s:
        async with s.request(req.method, "https://api.openai.com" + req.path_qs, data=body, headers=hdr) as r:
            data = await r.read()
            note = (" stripped=" + ",".join(stripped)) if stripped else ""
            LOG.write(f"{time.strftime('%H:%M:%S')} ALLOW {req.method} {req.path} -> {r.status}{note}\n")
            return web.Response(status=r.status, body=data, content_type=r.content_type)
app = web.Application(client_max_size=64 * 1024 * 1024); app.router.add_route("*", "/{tail:.*}", handle)
web.run_app(app, path=SOCK, print=None)
