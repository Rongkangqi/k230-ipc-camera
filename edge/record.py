"""Bounded pre/post roll and a durable offline outbox. Each clip is self-contained."""

import io
import secrets
import sqlite3
import struct
import threading
from collections import deque

MAX_BYTES = 16 * 1024**2
HEADER = struct.Struct(">II")


def pack(frames):
    first = frames[0][0]
    out = io.BytesIO()
    for t, frame in frames:
        if out.tell() + len(frame) + HEADER.size > MAX_BYTES:
            break
        out.write(HEADER.pack(round((t - first) * 1000), len(frame)))
        out.write(frame)
    return out.getvalue()


def unpack(data):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("clip size")
    pos = 0
    frames = []
    while pos < len(data):
        if pos + 8 > len(data) or len(frames) >= 400:
            raise ValueError("bad header")
        ms, size = HEADER.unpack_from(data, pos)
        pos += 8
        if (
            size > 512 * 1024
            or ms > 32000
            or (frames and frames[-1][0] > ms)
            or pos + size > len(data)
        ):
            raise ValueError("bad packet")
        frame = data[pos : pos + size]
        if not frame.startswith(b"\xff\xd8") or not frame.endswith(b"\xff\xd9"):
            raise ValueError("bad JPEG")
        frames.append((ms, frame))
        pos += size
    return frames


class Recorder:
    def __init__(self):
        self.ring = deque(maxlen=36)
        self.active = None

    def start(self, kind, ts, now):
        if self.active or not self.ring:
            return False
        self.active = (kind, ts, now + 5, list(self.ring))
        return True

    def feed(self, now, frame):
        while self.ring and now - self.ring[0][0] > 3:
            self.ring.popleft()
        self.ring.append((now, frame))
        if self.active:
            self.active[-1].append((now, frame))
            if now >= self.active[2] or len(self.active[-1]) >= 100:
                return self.finish()

    def finish(self):
        if self.active:
            kind, ts, _, frames = self.active
            self.active = None
            return kind, ts, pack(frames)


class Outbox:
    def __init__(self, path, budget=256 * 1024**2):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        self.budget = budget
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA synchronous=FULL;
            CREATE TABLE IF NOT EXISTS pending(id TEXT PRIMARY KEY,kind TEXT,ts INTEGER,clip BLOB);
        """)

    def save(self, kind, ts, clip):
        with self.lock, self.db:
            self.db.execute(
                "INSERT INTO pending VALUES(?,?,?,?)", (secrets.token_hex(16), kind, ts, clip)
            )
            while (
                self.db.execute("SELECT coalesce(sum(length(clip)),0) FROM pending").fetchone()[0]
                > self.budget
            ):
                self.db.execute("DELETE FROM pending WHERE rowid=(SELECT min(rowid) FROM pending)")

    def pending(self):
        with self.lock:
            return [
                {"id": k, "kind": kind, "ts": ts}
                for k, kind, ts in self.db.execute(
                    "SELECT id,kind,ts FROM pending ORDER BY rowid LIMIT 8"
                )
            ]

    def read(self, key):
        with self.lock:
            row = self.db.execute("SELECT clip FROM pending WHERE id=?", (key,)).fetchone()
            return row[0] if row else None

    def ack(self, key):
        with self.lock, self.db:
            self.db.execute("DELETE FROM pending WHERE id=?", (key,))
