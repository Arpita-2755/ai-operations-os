"""Local TCP -> Neon WebSocket bridge (dev-only workaround for networks that block outbound port 5432).

Neon accepts the Postgres wire protocol over `wss://<host>/v2` (the transport used by Neon's serverless driver).
Run: python scripts/neon_ws_bridge.py  -> then connect psycopg to 127.0.0.1:5433 with sslmode=disable and
`options=endpoint=<endpoint-id>` (scripts/env.sh exports DATABASE_URL_LOCAL for this). TLS is provided by wss.
"""
from __future__ import annotations

import asyncio
import os
import urllib.parse as up

import websockets

LISTEN_PORT = int(os.environ.get("NEON_BRIDGE_PORT", "5433"))


def _target_host() -> str:
    host = up.urlparse(os.environ["DATABASE_URL"]).hostname
    if not host:
        raise SystemExit("DATABASE_URL has no host")
    return host


async def _pipe_tcp_to_ws(reader: asyncio.StreamReader, ws: websockets.ClientConnection) -> None:
    while data := await reader.read(65536):
        await ws.send(data)
    await ws.close()


async def _pipe_ws_to_tcp(ws: websockets.ClientConnection, writer: asyncio.StreamWriter) -> None:
    async for msg in ws:
        writer.write(msg if isinstance(msg, bytes) else msg.encode())
        await writer.drain()
    writer.close()


async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    host = _target_host()
    try:
        async with websockets.connect(f"wss://{host}/v2?address={host}:5432", max_size=None,
                                      user_agent_header="aiops-dev-bridge") as ws:
            await asyncio.gather(_pipe_tcp_to_ws(reader, ws), _pipe_ws_to_tcp(ws, writer))
    except Exception as exc:  # noqa: BLE001 - dev tool: never print connection strings
        print(f"bridge connection closed: {type(exc).__name__}")
        writer.close()


async def main() -> None:
    server = await asyncio.start_server(handle, "127.0.0.1", LISTEN_PORT)
    print(f"neon ws bridge listening on 127.0.0.1:{LISTEN_PORT}")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
