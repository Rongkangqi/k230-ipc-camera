"""Home IPC HTTPS gateway. Only declared routes can reach the board."""

import argparse
import asyncio
import json
import logging
import os
import shutil
import ssl
import time
from contextlib import suppress

import aiohttp
from aiohttp import web

from .archive import Archive
from .auth import SECURITY, Auth
from .camera import WEB, Camera
from .pair import STATE


class Console:
    def __init__(self, state, port):
        self.config = json.loads((state / "gateway.json").read_text())
        self.auth = Auth(state, self.config, port)
        self.archive = Archive(state)
        self.cam = Camera(state, self.config, self.archive)
        self.hd_clients = 0

    async def session(self, r):
        return web.json_response(
            {"authenticated": self.auth.valid(r), "demo": self.cam.source == "demo"}
        )

    async def status(self, r):
        self.cam.last_view = time.monotonic()
        return web.json_response(self.cam.status())

    async def settings(self, r):
        try:
            await self.cam.configure(await r.json())
        except OSError as exc:
            raise web.HTTPServiceUnavailable() from exc
        return web.json_response(True)

    async def live(self, r):
        now = time.monotonic()
        self.cam.last_view = now
        if (
            self.cam.blocked
            or not self.cam.online
            or now - self.cam.fetched >= 2
            or not self.cam.frame
        ):
            return web.Response(status=204)
        return web.Response(body=self.cam.frame, content_type="image/jpeg")

    async def record(self, r):
        if not self.cam.status()["ready"] or not self.cam.rec.start(
            "manual", int(time.time()), time.monotonic()
        ):
            raise web.HTTPConflict()
        return web.json_response(True)

    async def events(self, r):
        q = r.query
        return web.json_response(
            self.archive.events(
                int(q.get("from", 0)),
                int(q.get("to", 2**40)),
                q.get("kind", ""),
                int(q.get("offset", 0)),
            )
        )

    async def timeline(self, r):
        start = int(r.query["from"])
        rows = self.archive.db.execute(
            "SELECT id,kind,ts,duration,star,estimated FROM events WHERE ts>=? AND ts<? ORDER BY ts LIMIT 5000",
            (start, start + 86400),
        )
        return web.json_response([dict(row) for row in rows])

    async def edit(self, r):
        if not self.archive.action(r.match_info["key"], r.match_info["action"]):
            raise web.HTTPNotFound()
        return web.json_response(True)

    async def media(self, r):
        key = r.match_info["key"]
        cover = r.match_info["type"] == "cover"
        data = self.archive.media(key, cover)
        if data is None:
            raise web.HTTPNotFound()
        if cover:
            return web.Response(body=data, content_type="image/jpeg")
        length = len(data)
        headers = {"Accept-Ranges": "bytes"}
        code = 200
        if "download" in r.query:
            headers["Content-Disposition"] = f'attachment; filename="ipc-{key}.mp4"'
        if "Range" in r.headers:
            try:
                a, b, _ = r.http_range.indices(length)
                if a >= b:
                    raise ValueError()
            except ValueError as exc:
                raise web.HTTPRequestRangeNotSatisfiable(
                    headers={"Content-Range": f"bytes */{length}"}
                ) from exc
            headers["Content-Range"] = f"bytes {a}-{b - 1}/{length}"
            data = data[a:b]
            code = 206
        return web.Response(body=data, status=code, content_type="video/mp4", headers=headers)

    def allowed(self, r, gen):
        return (
            self.auth.valid(r)
            and self.cam.online
            and not self.cam.blocked
            and self.cam.generation is gen
        )

    async def audio(self, r):
        cam = self.cam
        gen = cam.generation
        if not cam.connection or not self.allowed(r, gen):
            raise web.HTTPConflict()
        timeout = aiohttp.ClientTimeout(total=305, sock_read=6, connect=5)
        async with cam.connection.open("/listen", timeout=timeout) as src:
            if src.status != 200:
                raise web.HTTPConflict()
            ws = web.WebSocketResponse(max_msg_size=2560 + 100, heartbeat=10, compress=False)
            await ws.prepare(r)

            async def relay():
                try:
                    while self.allowed(r, gen):
                        data = await src.content.readexactly(2560)
                        if self.allowed(r, gen):
                            await ws.send_bytes(data)
                except (TimeoutError, OSError, asyncio.IncompleteReadError, aiohttp.ClientError):
                    pass
                finally:
                    await ws.close()

            task = asyncio.create_task(relay())
            try:
                async for msg in ws:
                    if (
                        msg.type != aiohttp.WSMsgType.BINARY
                        or len(msg.data) != 2560
                        or not self.allowed(r, gen)
                    ):
                        break
                    await cam.connection.call("/speak", msg.data)
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
                await ws.close()
            return ws

    async def hd(self, r):
        cam = self.cam
        gen = cam.generation
        if (
            self.hd_clients >= 2
            or cam.source != "native"
            or not cam.status()["hd"]
            or cam.cfg["mask"]
            or not self.allowed(r, gen)
        ):
            raise web.HTTPConflict()
        self.hd_clients += 1
        try:
            timeout = aiohttp.ClientTimeout(total=None, sock_read=6, connect=5)
            async with cam.connection.open("/main", timeout=timeout) as src:
                if src.status != 200:
                    raise web.HTTPConflict()
                return await self.remux(src, r, gen)
        finally:
            self.hd_clients -= 1

    async def remux(self, src, r, gen):
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg",
            "-loglevel",
            "error",
            "-nostdin",
            "-fflags",
            "+genpts",
            "-probesize",
            "32768",
            "-analyzeduration",
            "200000",
            "-f",
            "h264",
            "-i",
            "pipe:0",
            "-c:v",
            "copy",
            "-f",
            "mp4",
            "-movflags",
            "frag_keyframe+empty_moov+default_base_moof",
            "pipe:1",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
        )

        async def pump():
            try:
                async for chunk in src.content.iter_any():
                    if not self.allowed(r, gen):
                        break
                    proc.stdin.write(chunk)
                    await proc.stdin.drain()
            finally:
                proc.stdin.close()

        task = asyncio.create_task(pump())
        resp = web.StreamResponse(headers={"Content-Type": "video/mp4"})
        try:
            await resp.prepare(r)
            while self.allowed(r, gen):
                data = await asyncio.wait_for(proc.stdout.read(65536), 8)
                if not data or not self.allowed(r, gen):
                    break
                await asyncio.wait_for(resp.write(data), 6)
        except (OSError, TimeoutError):
            pass
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            if proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.kill()
            await proc.communicate()
        return resp


async def headers(r, response):
    response.headers.update(SECURITY)


async def static(r):
    return web.FileResponse(WEB / r.match_info.get("file", "index.html"))


def create(home):
    app = web.Application(middlewares=[home.auth.guard], client_max_size=8192)
    app.cleanup_ctx.append(home.cam.context)
    app.on_response_prepare.append(headers)
    app.add_routes(
        [
            web.get("/", static),
            web.get(r"/{file:app\.js|controls\.js|app\.css|mic\.js|room\.jpg|mark\.svg}", static),
            web.get("/api/session", home.session),
            web.post("/api/login", home.auth.login),
            web.post("/api/logout", home.auth.logout),
            web.get("/api/status", home.status),
            web.post("/api/settings", home.settings),
            web.get("/api/live", home.live),
            web.get("/api/hd", home.hd),
            web.get("/api/audio", home.audio),
            web.post("/api/record", home.record),
            web.get("/api/events", home.events),
            web.get("/api/timeline", home.timeline),
            web.get("/api/{type:cover|movie}/{key:[a-f0-9]{32}}", home.media),
            web.post("/api/{action:star|delete}/{key:[a-f0-9]{32}}", home.edit),
        ]
    )
    return app


def main():
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    demo = parser.parse_args().demo
    state, port = (STATE.parent / ".demo", 9444) if demo else (STATE, 9443)
    if not (state / "gateway.json").exists():
        raise SystemExit("Run python -m gateway.pair first. See README.")
    if not shutil.which("ffmpeg"):
        raise SystemExit("Install FFmpeg with libx264 on PATH.")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(state / "cert.pem", state / "private.pem")
    home = Console(state, port)
    web.run_app(create(home), host=home.config["host"], port=port, ssl_context=ctx, access_log=None)


if __name__ == "__main__":
    main()
