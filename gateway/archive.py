"""Local event index and MP4 bytes commit together before device acknowledgement."""

import asyncio
import re
import secrets
import sqlite3
import subprocess
import tempfile
import time
from pathlib import Path

from edge.record import unpack

KINDS = {"person", "pet", "motion", "cover", "linger", "manual", "continuous"}


def encode(data, folder):
    frames = unpack(data)
    duration = max(0.1, frames[-1][0] / 1000)
    fps = max(1, min(30, (len(frames) - 1) / duration))
    with tempfile.TemporaryDirectory(dir=folder) as work:
        movie = Path(work) / "event.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-nostdin",
                "-f",
                "mjpeg",
                "-framerate",
                f"{fps:.4f}",
                "-i",
                "pipe:0",
                "-an",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-preset",
                "veryfast",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                str(movie),
            ],
            input=b"".join(f for _, f in frames),
            capture_output=True,
            check=True,
            timeout=45,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return round(len(frames) / fps, 1), frames[len(frames) // 3][1], movie.read_bytes()


class Archive:
    def __init__(self, state, budget=4 * 1024**3):
        self.state = state
        self.budget = budget
        self.writer = asyncio.Lock()
        self.db = sqlite3.connect(state / "archive.sqlite")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=FULL;
            PRAGMA secure_delete=ON;
            CREATE TABLE IF NOT EXISTS events(
                id TEXT PRIMARY KEY, ts INTEGER, kind TEXT, duration REAL, cover BLOB, movie BLOB, star INTEGER DEFAULT 0, estimated INTEGER);
            CREATE INDEX IF NOT EXISTS by_time ON events(ts DESC);
            CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY, added INTEGER);
        """)

    def received(self, key):
        return self.db.execute("SELECT 1 FROM receipts WHERE id=?", (key,)).fetchone() is not None

    def size(self):
        return self.db.execute(
            "SELECT coalesce(sum(length(movie)+length(cover)),0) FROM events"
        ).fetchone()[0]

    async def save(self, kind, ts, data, key=None):
        uid = key or secrets.token_hex(16)
        if kind not in KINDS or not re.fullmatch("[a-f0-9]{32}", uid):
            raise ValueError("invalid event")
        async with self.writer:
            if self.received(uid):
                return uid
            duration, cover, movie = await asyncio.to_thread(encode, data, self.state)
            now = int(time.time())
            with self.db:
                needed = self.size() + len(movie) + len(cover) - self.budget
                while needed > 0:
                    row = self.db.execute(
                        "SELECT id,length(movie)+length(cover) FROM events WHERE star=0 ORDER BY ts LIMIT 1"
                    ).fetchone()
                    if not row:
                        raise OSError("archive full, unstar clips")
                    self.db.execute("DELETE FROM events WHERE id=?", (row[0],))
                    needed -= row[1]
                self.db.execute(
                    "INSERT INTO events VALUES(?,?,?,?,?,?,0,?)",
                    (uid, ts or now, kind, duration, cover, movie, int(not ts)),
                )
                if key:
                    self.db.execute("INSERT INTO receipts VALUES(?,?)", (key, now))
            return uid

    def events(self, start=0, end=2**40, kind="", offset=0):
        where = "ts>=? AND ts<?"
        args = [start, end]
        if kind == "star":
            where += " AND star=1"
        elif kind == "alerts":
            where += " AND kind!='continuous'"
        elif kind:
            where += " AND kind=?"
            args.append(kind)
        rows = self.db.execute(
            "SELECT id,kind,ts,duration,star,estimated FROM events WHERE "
            + where
            + " ORDER BY ts DESC,rowid DESC LIMIT 48 OFFSET ?",
            (*args, max(0, offset)),
        )
        return [dict(r) for r in rows]

    def media(self, key, cover):
        row = self.db.execute(
            "SELECT " + ("cover" if cover else "movie") + " FROM events WHERE id=?", (key,)
        ).fetchone()
        return row[0] if row else None

    def action(self, key, op):
        queries = {
            "star": "UPDATE events SET star=1-star WHERE id=?",
            "delete": "DELETE FROM events WHERE id=?",
        }
        with self.db:
            return self.db.execute(queries[op], (key,)).rowcount == 1
