import asyncio
import json
import secrets
import subprocess

import pytest
import pytest_asyncio
from aiohttp.test_utils import TestClient, TestServer

from edge.record import pack
from gateway.main import Console, create

BASE = "https://127.0.0.1:9444"
HEADERS = {"Host": "127.0.0.1:9444", "Origin": BASE}


@pytest_asyncio.fixture
async def home(tmp_path):
    (tmp_path / "gateway.json").write_text(json.dumps({"source": "demo", "host": ["127.0.0.1"]}))
    (tmp_path / "admin.txt").write_text(secrets.token_urlsafe(20))
    console = Console(tmp_path, 9444)
    async with TestClient(TestServer(create(console)), headers=HEADERS) as client:
        yield console, client


async def login(console, client):
    r = await client.post("/api/login", json={"password": console.auth.password.decode()})
    assert r.status == 200
    cookie = r.cookies[console.auth.cookie]
    assert cookie["secure"] and cookie["httponly"] and cookie["samesite"] == "Strict"
    return {console.auth.cookie: cookie.value}


@pytest.mark.asyncio
async def test_guard(home):
    console, client = home
    assert (await client.get("/api/live")).status == 401
    assert (await client.get("/api/status", headers={"Host": "unknown"})).status == 403
    assert (
        await client.post("/api/login", json={}, headers={"Origin": "https://elsewhere"})
    ).status == 403
    for _ in range(6):
        assert (await client.post("/api/login", json={})).status == 401
    assert (await client.post("/api/login", json={})).status == 429


@pytest.mark.asyncio
async def test_live_privacy_logout(home):
    console, client = home
    cookies = await login(console, client)
    assert (await client.get("/api/status", cookies=cookies)).status == 200
    await asyncio.sleep(0.3)
    live = await client.get("/api/live", cookies=cookies)
    assert live.status == 200 and live.headers["Cache-Control"] == "no-store"
    assert (await client.post("/api/settings", cookies=cookies, json={"mode": "bad"})).status == 400
    assert (
        await client.post("/api/settings", cookies=cookies, json={"privacy": True})
    ).status == 200
    assert (await client.get("/api/live", cookies=cookies)).status == 204
    assert (await client.post("/api/record", cookies=cookies, json={})).status == 409
    assert (await client.post("/api/logout", cookies=cookies, json={})).status == 200
    assert (await client.get("/api/live", cookies=cookies)).status == 401


@pytest.mark.asyncio
async def test_range_and_delete(home):
    home, client = home
    cookies = await login(home, client)
    key = await home.archive.save("manual", 100, pack([(0, home.cam.demo), (0.1, home.cam.demo)]))
    path = "/api/movie/" + key
    assert (await client.get(path)).status == 401
    assert (await client.get("/api/events?from=99&to=101", cookies=cookies)).status == 200
    r = await client.get(path, cookies=cookies, headers={"Range": "bytes=0-15"})
    assert r.status == 206 and len(await r.read()) == 16
    assert (
        await client.get(path, cookies=cookies, headers={"Range": "bytes=99999999-"})
    ).status == 416
    assert (await client.post("/api/delete/" + key, cookies=cookies, json={})).status == 200
    assert (await client.get(path, cookies=cookies)).status == 404


@pytest.mark.asyncio
async def test_fmp4_remux(home, monkeypatch):
    console, client = home
    cookies = await login(console, client)
    data = subprocess.check_output(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=1280x720:r=10",
            "-frames:v",
            "25",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-g",
            "10",
            "-f",
            "h264",
            "pipe:1",
        ]
    )

    class Source:
        status = 200

        async def __aenter__(self):
            self.content = self
            return self

        async def __aexit__(self, *args):
            pass

        async def iter_any(self):
            for i in range(0, len(data), 32768):
                yield data[i : i + 32768]

        def open(self, *args, **kwargs):
            return self

    cam = console.cam
    monkeypatch.setattr(cam, "source", "native")
    monkeypatch.setattr(cam, "connection", Source())
    monkeypatch.setattr(cam, "status", lambda: {"hd": True})
    monkeypatch.setattr(cam, "online", True)

    async def poll():
        return {"device": {"camera": False, "settings": cam.cfg}, "events": []}

    monkeypatch.setattr(cam, "poll", poll)
    r = await client.get("/api/hd", cookies=cookies)
    assert r.status == 200
    result = await r.read()
    assert b"ftyp" in result and result.count(b"moof") >= 2
