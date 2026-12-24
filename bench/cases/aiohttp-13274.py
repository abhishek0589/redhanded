import asyncio

import aiohttp
from aiohttp import WSMsgType, web


async def _scenario():
    result = asyncio.get_running_loop().create_future()

    async def handler(request):
        ws = web.WebSocketResponse(autoping=False, compress=True)
        await ws.prepare(request)
        await ws.ping()
        pong = await ws.receive()
        assert pong.type is WSMsgType.PONG
        msg = await ws.receive()
        result.set_result((msg.type, msg.data))
        await ws.close()
        return ws

    app = web.Application()
    app.router.add_get("/", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    try:
        async with aiohttp.ClientSession() as session:
            async with session.ws_connect(f"http://127.0.0.1:{port}/", compress=15) as ws:
                # The client answers the server's PING with a PONG while it reads.
                reader = asyncio.ensure_future(ws.receive())
                await asyncio.sleep(0.2)
                await ws.send_str("hello after pong")
                try:
                    return await asyncio.wait_for(result, 5)
                finally:
                    reader.cancel()
    finally:
        await runner.cleanup()


def test_compressed_text_after_pong_is_accepted():
    msg_type, data = asyncio.run(_scenario())
    assert msg_type is WSMsgType.TEXT
    assert data == "hello after pong"
