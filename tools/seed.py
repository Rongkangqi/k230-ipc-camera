"""Create playable examples from a single synthetic still, never from the household."""

import asyncio
import json
import time

from PIL import Image

from edge.record import pack
from gateway.archive import Archive
from gateway.camera import WEB, picture
from gateway.pair import STATE


async def seed():
    folder = STATE.parent / ".demo"
    if json.loads((folder / "gateway.json").read_text())["source"] != "demo":
        raise ValueError("Demo only")
    marker = folder / "seeded"
    if marker.exists():
        return
    archive = Archive(folder)
    try:
        with Image.open(WEB / "room.jpg") as im:
            for i, (kind, ago, box) in enumerate(
                [
                    ("pet", 65, (505, 283, 1137, 639)),
                    ("motion", 715, (0, 0, 1280, 720)),
                    ("manual", 1493, (0, 85, 1024, 661)),
                    ("pet", 2892, (400, 225, 1280, 720)),
                ]
            ):
                jpg = picture(im.crop(box).resize((640, 360)))
                await archive.save(
                    kind, int(time.time()) - ago, pack([(n / 10, jpg) for n in range(60 + i * 10)])
                )
        marker.touch()
    finally:
        archive.db.close()


if __name__ == "__main__":
    asyncio.run(seed())
