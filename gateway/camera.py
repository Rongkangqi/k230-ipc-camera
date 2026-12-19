"""Capture once per device. Bridge mode never updates the other product's settings or outbox."""

import asyncio
import io
import json
import logging
import re
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

from edge.record import Recorder, pack
from edge.rules import Policy, armed, corners, validate

from .link import Link

WEB = Path(__file__).resolve().parents[1] / "web"
log = logging.getLogger(__name__)


def picture(im):
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return buf.getvalue()


def analyze(frame, cfg, prev):
    with Image.open(io.BytesIO(frame)) as im:
        if im.size != (640, 360):
            raise ValueError("expected a 360p bridge frame")
        if cfg["mask"]:
            im.paste((0, 0, 0), corners(cfg["mask"], 640, 360))
            frame = picture(im)
        gray = im.resize((96, 54)).convert("L")
        roi = gray.crop(corners(cfg["zone"], 96, 54))
        changed = (
            prev is not None
            and sum(ImageChops.difference(roi, prev).histogram()[26:])
            > roi.width * roi.height * 0.06
        )
        stat = ImageStat.Stat(gray)
        return frame, roi, changed, stat.stddev[0] < 5 and stat.mean[0] < 25


class Camera:
    def __init__(self, state, config, archive):
        self.source = config["source"]
        if self.source not in {"native", "bridge", "demo"}:
            raise ValueError("unknown source")
        self.connection = None
        self.archive = archive
        self.path = state / "settings.json"
        raw = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.continuous = raw.pop("continuous", False)
        self.cfg = validate(raw)
        self.device = {}
        self.online = False
        self.failure = ""
        self.writes = asyncio.Queue(4)
        self.gate = asyncio.Lock()
        self.sync_at = 0
        self.events = []
        self.fps = 0
        self.last_view = -100
        self.reset()
        self.config = config
        if self.source == "demo":
            with Image.open(WEB / "room.jpg") as im:
                self.demo = picture(im.resize((640, 360)))

    def reset(self):
        self.rec = Recorder()
        self.policy = Policy()
        self.prev = None
        self.frame = None
        self.segment = []
        self.fetched = 0
        self.generation = object()

    @property
    def blocked(self):
        return self.cfg["privacy"] or self.device.get("settings", {}).get("privacy", False)

    def status(self):
        stats = self.device.get("stats", {})
        targets = (
            []
            if self.blocked or self.cfg["mask"] or not self.online
            else [
                d
                for d in stats.get("detections", [])
                if d.get("label") in ("person", "cat", "dog")
                and d["score"] >= self.cfg["threshold"]
            ]
        )
        return {
            "source": self.source,
            "online": self.online,
            "paused": self.blocked,
            "ready": bool(self.frame) and time.monotonic() - self.fetched < 2 and not self.blocked,
            "settings": self.cfg | {"continuous": self.continuous},
            "fps": stats.get("fps", 0),
            "received": self.fps,
            "version": self.device.get("version"),
            "targets": targets,
            "enhanced": stats.get("enhanced", False),
            "hd": self.device.get("hd_active", False),
            "hdFault": self.device.get("hd_fault", False),
            "error": self.failure,
            "armed": armed(self.cfg, time.time()) and not self.blocked,
            "recording": bool(self.rec.active or stats.get("recording")),
            "size": self.archive.size(),
            "quota": self.archive.budget,
        }

    async def configure(self, patch):
        if type(patch) is not dict:
            raise ValueError("settings")
        async with self.gate:
            continuous = patch.pop("continuous", self.continuous)
            if type(continuous) is not bool:
                raise ValueError("continuous")
            cfg = validate(self.cfg | patch)
            if self.source == "native":
                if not self.online:
                    raise OSError("offline")
                await self.connection.call("/configure", cfg)
            elif cfg["hd"] or "enhance" in patch and patch["enhance"] != self.cfg["enhance"]:
                raise ValueError("unsupported")
            if not cfg["privacy"] and cfg["mask"] == self.cfg["mask"]:
                self.flush()
            self.reset()
            self.cfg = cfg
            self.continuous = continuous
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(cfg | {"continuous": continuous}))
            tmp.replace(self.path)

    async def poll(self):
        if self.source == "demo":
            return {
                "device": {
                    "camera": True,
                    "version": "demo",
                    "stats": {
                        "fps": 10,
                        "detections": [{"label": "dog", "score": 0.96, "box": [366, 223, 85, 107]}],
                    },
                }
            }
        if self.source == "native" and time.monotonic() >= self.sync_at:
            await self.connection.call("/sync", {"epoch": int(time.time())})
            self.sync_at = time.monotonic() + 60
        return json.loads(await self.connection.call("/state"))

    def queue(self, clip):
        if not clip:
            return
        try:
            self.writes.put_nowait(clip)
        except asyncio.QueueFull:
            self.failure = "归档队列已满，部分录像未保存"

    def capture(self, now, frame):
        if not frame.startswith(b"\xff\xd8") or len(frame) > 524288:
            raise ValueError("invalid preview")
        wall = int(time.time())
        auto = self.source != "native" and armed(self.cfg, wall)
        if self.source != "native" and (auto or self.cfg["mask"]):
            frame, self.prev, motion, dark = analyze(frame, self.cfg, self.prev)
        self.frame, self.fetched = frame, now
        self.queue(self.rec.feed(now, frame))
        if auto:
            detections = self.device.get("stats", {}).get("detections", [])
            if self.cfg["mask"]:
                detections = [d for d in detections if not self.overlaps_mask(d["box"])]
            kind = self.policy.evaluate(
                now, self.cfg, detections, motion, dark, bool(self.rec.active)
            )
            if kind:
                self.rec.start(kind, wall, now)
        if self.continuous and (not self.segment or now - self.segment[-1][0] >= 0.18):
            self.segment.append((now, frame))
            if now - self.segment[0][0] >= 30 or len(self.segment) >= 160:
                self.queue(
                    ("continuous", wall - round(now - self.segment[0][0]), pack(self.segment))
                )
                self.segment = []

    def overlaps_mask(self, box):
        x, y, w, h = box
        left, t, r, b = corners(self.cfg["mask"], 640, 360)
        return x < r and x + w > left and y < b and y + h > t

    def flush(self):
        self.queue(self.rec.finish())
        if len(self.segment) > 1:
            start = self.segment[0][0]
            self.queue(
                ("continuous", int(time.time() - (time.monotonic() - start)), pack(self.segment))
            )
            self.segment = []

    async def watch(self):
        next_poll = 0
        frames = 0
        start = time.monotonic()
        backoff = 0.5
        while True:
            now = time.monotonic()
            try:
                async with self.gate:
                    if now >= next_poll:
                        data = await self.poll()
                        self.device = data["device"]
                        if self.source == "native":
                            if self.device.get("version") != "ipc-1":
                                raise ValueError("unexpected native firmware")
                            cfg = validate(self.device["settings"])
                            if cfg != self.cfg:
                                self.reset()
                                self.cfg = cfg
                            self.events = data["events"]
                        self.online = True
                        next_poll = now + 0.45
                    demand = (
                        self.continuous
                        or self.rec.active
                        or now - self.last_view < 4
                        or (self.source != "native" and armed(self.cfg, time.time()))
                    )
                    if self.blocked or not self.device.get("camera") or not demand:
                        if self.frame:
                            if not self.blocked:
                                self.flush()
                            self.reset()
                    else:
                        frame = (
                            self.demo
                            if self.source == "demo"
                            else await self.connection.call("/live")
                        )
                        self.capture(now, frame)
                        frames += 1
                    if now - start >= 2:
                        self.fps = round(frames / (now - start), 1)
                        frames, start = 0, now
                backoff = 0.5
                await asyncio.sleep(max(0.005, 0.1 - (time.monotonic() - now)))
            except Exception as exc:
                if self.online or backoff == 0.5:
                    log.warning("Camera retry (%s)", type(exc).__name__)
                self.online = False
                self.flush()
                self.reset()
                next_poll = 0
                await asyncio.sleep(backoff)
                backoff = min(6, backoff * 2)

    async def writer(self):
        while True:
            item = await self.writes.get()
            try:
                await self.archive.save(*item)
                self.failure = ""
            except Exception:
                log.exception("archive")
                self.failure = "录像未保存，请检查磁盘空间和 FFmpeg"
            finally:
                self.writes.task_done()

    async def receive(self):
        while True:
            await asyncio.sleep(1)
            if not self.online or not self.events:
                continue
            try:
                for ev in self.events:
                    uid = ev["id"]
                    if not re.fullmatch("[a-f0-9]{32}", uid):
                        raise ValueError("invalid ID")
                    if not self.archive.received(uid):
                        await self.archive.save(
                            ev["kind"], ev["ts"], await self.connection.call("/clip/" + uid), uid
                        )
                    await self.connection.call("/ack", {"id": uid})
                self.failure = ""
            except Exception as exc:
                log.warning("Outbox retry (%s)", type(exc).__name__)
                self.failure = "补传中断，将自动重试"
                await asyncio.sleep(4)

    async def context(self, app):
        if self.source != "demo":
            cfg = (
                self.config
                if self.source == "native"
                else json.loads(Path(self.config["reference"]).read_text())
            )
            self.connection = Link(cfg)
        tasks = [asyncio.create_task(f()) for f in (self.watch, self.writer, self.receive)]
        try:
            yield
        finally:
            tasks[0].cancel()
            await asyncio.gather(tasks[0], return_exceptions=True)
            self.flush()
            try:
                await asyncio.wait_for(self.writes.join(), 10)
            except TimeoutError:
                log.warning("Unfinished archive on shutdown")
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            if self.connection:
                await self.connection.session.close()
            self.archive.db.close()
