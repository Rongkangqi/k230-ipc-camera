"""Pure policy shared by firmware and the companion for earlier boards."""

import math

DEFAULTS = {
    "name": "客厅",
    "mode": "home",
    "privacy": False,
    "mask": None,
    "zone": [0.0, 0.0, 1.0, 1.0],
    "threshold": 0.5,
    "linger": 15,
    "pets": True,
    "motion": True,
    "enhance": True,
    "hd": False,
    "start": 1320,
    "end": 420,
    "offset": 480,
}


def validate(patch):
    if not isinstance(patch, dict) or patch.keys() - DEFAULTS.keys():
        raise ValueError("unsupported setting")
    for k, v in patch.items():
        if k in ("zone", "mask"):
            if k == "mask" and v is None:
                continue
            if (
                type(v) is not list
                or len(v) != 4
                or any(type(i) not in (float, int) or not 0 <= i <= 1 for i in v)
            ):
                raise ValueError(k)
            x, y, w, h = v
            if min(w, h) < 0.05 or x + w > 1.000001 or y + h > 1.000001:
                raise ValueError(k)
        elif k == "mode":
            if v not in ("home", "away", "schedule"):
                raise ValueError(k)
        elif k == "name":
            if not isinstance(v, str) or not v.strip() or not v.isprintable() or len(v) > 20:
                raise ValueError(k)
        elif k == "threshold":
            if type(v) not in (float, int) or not 0.2 <= v <= 0.95:
                raise ValueError(k)
        elif k in ("linger", "start", "end", "offset"):
            low, high = {"linger": (3, 300), "offset": (-720, 840)}.get(k, (0, 1439))
            if type(v) is not int or not low <= v <= high:
                raise ValueError(k)
        elif type(v) is not bool:
            raise ValueError(k)
    cfg = DEFAULTS | patch
    if cfg["start"] == cfg["end"]:
        raise ValueError("schedule")
    if cfg["hd"] and cfg["mask"]:
        raise ValueError("HD does not support a mask")
    return cfg


def armed(cfg, epoch):
    if cfg["privacy"] or cfg["mode"] == "home":
        return False
    if cfg["mode"] == "away" or not epoch:
        return True  # fail armed when the board lacks wall time
    now = (int(epoch) // 60 + cfg["offset"]) % 1440
    start, end = cfg["start"], cfg["end"]
    return start <= now < end if start < end else now >= start or now < end


def inside(box, zone):
    x, y, w, h = box
    left, top, width, height = zone
    return left <= (x + w / 2) / 640 <= left + width and top <= (y + h / 2) / 360 <= top + height


def corners(rect, w, h):
    x, y, dx, dy = rect
    return int(x * w), int(y * h), min(w, math.ceil((x + dx) * w)), min(h, math.ceil((y + dy) * h))


class Policy:
    def __init__(self):
        self.first = {}
        self.seen = {}
        self.last = {}
        self.prev = -100

    def evaluate(self, now, cfg, detections, motion=False, obscured=False, busy=False):
        if now - self.prev > 1.8:
            self.first.clear()
            self.seen.clear()
        self.prev = now
        labels = {
            d["label"]
            for d in detections
            if d["score"] >= cfg["threshold"] and inside(d["box"], cfg["zone"])
        }
        signals = {
            "cover": (obscured, 6, 300),
            "linger": ("person" in labels, cfg["linger"], 120),
            "person": ("person" in labels, 0.55, 40),
            "pet": (cfg["pets"] and bool(labels & {"dog", "cat"}), 0.55, 45),
            "motion": (cfg["motion"] and motion and not labels, 0.35, 45),
        }
        result = None
        for kind, (on, hold, cool) in signals.items():
            if not on:
                if now - self.seen.get(kind, -100) > 0.75:
                    self.first.pop(kind, None)
                continue
            self.seen[kind] = now
            if (
                now - self.first.setdefault(kind, now) >= hold
                and not busy
                and now - self.last.get(kind, -1000) >= cool
            ):
                if not result:
                    result = kind
                self.last[kind] = now
        return result
