import asyncio
import time
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from edge.record import Outbox, Recorder, pack, unpack
from gateway.archive import Archive
from gateway.camera import Camera, picture


@pytest.fixture
def clip():
    img = picture(Image.new("RGB", (640, 360), "blue"))
    return pack([(i / 10, img) for i in range(12)])


def test_recorder(clip):
    jpeg = unpack(clip)[0][1]
    rec = Recorder()
    for i in range(41):
        rec.feed(i / 10, jpeg)
    assert rec.start("manual", 10, 4)
    assert not rec.start("person", 11, 4)
    for i in range(41, 91):
        result = rec.feed(i / 10, jpeg)
    assert result[:2] == ("manual", 10)
    assert len(unpack(result[2])) == 81 and unpack(result[2])[-1][0] == 8000


def test_bad_packet(clip):
    for data in [b"", b"bad", clip[:-1], clip + b"junk", clip[:8] + b"junk" + clip[12:]]:
        with pytest.raises(ValueError):
            unpack(data)


def test_outbox_restart_limit_and_ack(tmp_path, clip):
    path = tmp_path / "events"
    store = Outbox(path, len(clip))
    store.save("motion", 0, clip)
    store.save("pet", 0, clip)
    store.db.close()
    store = Outbox(path)
    assert len(store.pending()) == 1
    event = store.pending()[0]
    assert event["kind"] == "pet" and store.read(event["id"]) == clip
    store.ack(event["id"])
    store.ack(event["id"])
    assert not store.pending()
    store.db.close()


@pytest.mark.asyncio
async def test_eviction_and_idempotence(tmp_path, clip):
    arc = Archive(tmp_path)
    uid = "1" * 32
    await arc.save("pet", 0, clip, uid)
    assert arc.events()[0]["estimated"]
    assert b"ftyp" in arc.media(uid, False)[:20]
    arc.budget = 2 * arc.size()
    arc.action(uid, "star")
    old = await arc.save("person", 12, clip)
    new = await arc.save("manual", 15, clip)
    assert arc.media(old, False) is None
    assert arc.media(new, False)
    arc.action(new, "star")
    with pytest.raises(OSError):
        await arc.save("manual", 18, clip)
    assert len(arc.events(kind="star")) == 2
    arc.action(uid, "delete")
    await arc.save("pet", 0, clip, uid)
    assert not arc.media(uid, True)
    arc.db.close()


@pytest.mark.asyncio
async def test_bridge_privacy_clears_buffers(tmp_path):
    cam = Camera(tmp_path, {"source": "demo"}, None)
    cam.source = "bridge"
    cam.connection = AsyncMock()
    cam.online = True
    await cam.configure({"continuous": True})
    cam.capture(time.monotonic(), cam.demo)
    assert cam.rec.start("manual", 1, time.monotonic())
    await cam.configure({"privacy": True})
    assert not cam.frame and not cam.rec.ring and not cam.segment
    assert cam.writes.empty() and cam.blocked
    cam.connection.call.assert_not_called()
    restored = Camera(tmp_path, {"source": "bridge"}, None)
    assert restored.blocked
    with pytest.raises(ValueError):
        await cam.configure({"hd": True})


@pytest.mark.asyncio
async def test_continuous(tmp_path):
    cam = Camera(tmp_path, {"source": "demo"}, None)
    await cam.configure({"continuous": True})
    for i in range(301):
        cam.capture(i / 10, cam.demo)
    kind, ts, data = cam.writes.get_nowait()
    assert kind == "continuous" and len(unpack(data)) == 151


@pytest.mark.asyncio
async def test_replay_lost_ack(tmp_path, clip):
    archive = Archive(tmp_path)
    cam = Camera(tmp_path, {"source": "native"}, archive)
    key = "3" * 32
    cam.events = [{"id": key, "kind": "pet", "ts": 99}]
    cam.online = True

    class Device:
        def __init__(self):
            self.reads = 0
            self.ack = asyncio.Event()

        async def call(self, path, data=None):
            if path.startswith("/clip/"):
                self.reads += 1
                return clip
            assert path == "/ack" and archive.received(key)
            self.ack.set()

    cam.connection = Device()
    for _ in range(2):
        task = asyncio.create_task(cam.receive())
        await asyncio.wait_for(cam.connection.ack.wait(), 8)
        cam.connection.ack.clear()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    assert cam.connection.reads == 1 and len(archive.events()) == 1
    archive.db.close()
