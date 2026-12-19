"""Exercise the actual device HTTP and TLS stack on loopback with synthetic media."""

import asyncio
import json
import secrets
import ssl
import threading
from types import SimpleNamespace

import aiohttp
import pytest

from edge.hd import Stream
from edge.record import Outbox, pack
from edge.rules import validate
from edge.server import API, Server
from gateway.link import Link
from gateway.pair import cert


@pytest.mark.asyncio
async def test_device_protocol(tmp_path):
    pin = cert(tmp_path, "Loopback test", ["127.0.0.1"])
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(tmp_path / "cert.pem", tmp_path / "private.pem")
    token = secrets.token_urlsafe(32)
    event = Outbox(tmp_path / "outbox")
    frame = b"\xff\xd8sample\xff\xd9"
    data = pack([(0, frame)])
    event.save("person", 0, data)
    dev = SimpleNamespace(settings=validate({}), lock=threading.Lock(), store=event, frame=frame)
    dev.status = lambda: {"settings": dev.settings, "version": "ipc-1", "camera": bool(dev.frame)}

    def configure(cfg):
        dev.settings = validate(cfg)
        if dev.settings["privacy"]:
            dev.frame = None

    dev.configure = configure
    dev.audio = SimpleNamespace(listen=lambda: iter([bytes(2560)]), play=lambda b: None)
    dev.mic = threading.Lock()
    with Server(("127.0.0.1", 0), API) as server:
        server.tls = tls
        server.auth = ("Bearer " + token).encode()
        server.device = dev
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cfg = {
            "endpoint": "https://127.0.0.1:" + str(server.server_port),
            "fingerprint": pin,
            "secret": token,
        }
        link = Link(cfg)
        rejected = Link(cfg | {"secret": "invalid"})
        wrong = Link(cfg | {"fingerprint": "00" * 32})
        try:
            with pytest.raises(aiohttp.ServerFingerprintMismatch):
                await wrong.call("/state")
            with pytest.raises(aiohttp.ClientResponseError) as exc:
                await rejected.call("/live")
            assert exc.value.status == 401
            assert await link.call("/live") == frame
            assert await link.call("/sync", {"epoch": 1234}) == b"true"
            state = json.loads(await link.call("/state"))
            uid = state["events"][0]["id"]
            assert await link.call("/clip/" + uid) == data
            assert await link.call("/ack", {"id": uid}) == b"true"
            assert not event.pending()
            async with link.open("/listen") as r:
                assert await r.read() == bytes(2560)
            assert await link.call("/speak", bytes(2560)) == b"true"
            await link.call("/configure", {"privacy": True})
            assert await link.call("/live") == b""
            async with link.open("/listen") as r:
                assert r.status == 409
        finally:
            for conn in (link, rejected, wrong):
                await conn.session.close()
            await asyncio.to_thread(server.shutdown)
            thread.join(2)
            event.db.close()


def test_headers_and_backpressure():
    stream = Stream.__new__(Stream)
    stream.lock = threading.Lock()
    stream.params = {}
    stream.clients = set()
    stream.send(b"\0\0\0\1\x67a\0\0\1\x68b")
    assert set(stream.params) == {7, 8}
    import queue

    q = queue.Queue(1)
    stream.clients.add(q)
    stream.send(b"\0\0\1\x65data")
    assert q.queue[0][0]
    stream.send(b"\0\0\1\x41more")
    assert not stream.clients
