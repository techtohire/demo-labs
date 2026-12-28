import asyncio

async def bridge(reader, writer):
    port = writer.get_extra_info("sockname")[1]
    async def copy(src, dst):
        try:
            while data := await src.read(16384):
                dst.write(data)
                await dst.drain()
        finally:
            dst.close()
    try:
        remote, peer = await asyncio.open_connection("decoy", port)
        await asyncio.gather(copy(reader, peer), copy(remote, writer))
    finally:
        writer.close()

async def main():
    servers = [await asyncio.start_server(bridge, "0.0.0.0", port)
               for port in (2222, 8080)]
    await asyncio.gather(*(s.serve_forever() for s in servers))

asyncio.run(main())
