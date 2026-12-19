"""Hardware pipeline. Only run on the AIMaix image."""

import json
import logging
import os
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from .audio import Audio
from .hd import Stream
from .record import Outbox, Recorder
from .rules import Policy, armed, corners, validate
from .vision import Detector


class Device:
    def __init__(self, path):
        root = Path(path)
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.store = Outbox(root / "events.sqlite")
        self.file = Path("/etc/ipc/settings.json")
        self.settings = validate(json.loads(self.file.read_text()) if self.file.exists() else {})
        self.lock = threading.RLock()
        self.audio = Audio()
        self.mic = threading.Lock()
        self.deadline = time.monotonic()
        self.offset = None
        self.frame = self.main = None
        self.stats = {}
        self.hd_fault = False
        self.reset()

    def reset(self):
        self.frame = None
        self.stats = {}
        self.rec = Recorder()
        self.policy = Policy()

    def configure(self, patch):
        with self.lock:
            cfg = validate(self.settings | patch)
            tmp = self.file.with_suffix(".tmp")
            with tmp.open("w") as f:
                json.dump(cfg, f)
                f.flush()
                os.fsync(f.fileno())
            tmp.replace(self.file)
            self.settings = cfg
            self.reset()
            if cfg["privacy"]:
                self.audio.silence()

    def status(self):
        with self.lock:
            return {
                "settings": self.settings,
                "stats": self.stats,
                "camera": bool(self.frame),
                "version": "ipc-1",
                "hd_fault": self.hd_fault,
                "hd_active": bool(
                    self.main
                    and self.frame
                    and self.settings["hd"]
                    and not self.settings["privacy"]
                ),
            }

    def run(self):
        cv2.setNumThreads(1)
        detector = Detector()
        tone = np.round(255 * (np.arange(256) / 255.0) ** 0.7).astype(np.uint8)
        while True:
            self.deadline = time.monotonic()
            cfg = self.settings
            if cfg["privacy"]:
                time.sleep(0.1)
                continue
            if cfg["hd"]:
                try:
                    self.main = Stream()
                    for _ in range(50):
                        if self.main.last or self.main.process.poll() is not None:
                            break
                        time.sleep(0.1)
                    if not self.main.last or self.main.process.poll() is not None:
                        raise OSError("encoder did not produce a frame")
                    self.hd_fault = False
                except OSError:
                    self.fallback()
                    continue
            capture = cv2.VideoCapture(2 if self.main else 1)
            try:
                capture.set(3, 640)
                capture.set(4, 360)
                self.loop(capture, cfg, detector, tone)
            except Exception:
                logging.exception("capture interrupted")
                if self.main:
                    self.fallback()
                time.sleep(0.5)
            finally:
                capture.release()
                if self.main:
                    self.main.close()
                    self.main = None
                with self.lock:
                    self.reset()

    def fallback(self):
        if self.main:
            self.main.close()
            self.main = None
        self.hd_fault = True
        self.configure({"hd": False})

    def loop(self, capture, cfg, detector, tone):
        start = time.monotonic()
        warm = start + 0.8
        prev = None
        enhanced = False
        frames = fps = 0
        detections = []
        while cfg is self.settings:
            now = self.deadline = time.monotonic()
            if self.main and now - self.main.last > 3:
                raise OSError("VPU stalled")
            ok, bgr = capture.read()
            if not ok or bgr.shape[:2] != (360, 640):
                raise OSError("ISP output")
            if now < warm:
                continue
            if cfg["mask"]:
                x, y, r, b = corners(cfg["mask"], 640, 360)
                bgr[y:b, x:r] = 0
            gray = cv2.cvtColor(cv2.resize(bgr, (96, 54)), cv2.COLOR_BGR2GRAY)
            x, y, r, b = corners(cfg["zone"], 96, 54)
            roi = gray[y:b, x:r]
            moved = prev is not None and (cv2.absdiff(roi, prev) > 25).mean() > 0.06
            prev = roi
            light = float(gray.mean())
            enhanced = cfg["enhance"] and light < (65 if enhanced else 46)
            if frames % 3 == 0:
                detections = detector.detect(bgr, cfg["threshold"])
            view = cv2.LUT(bgr, tone) if enhanced else bgr
            jpeg = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()
            frames += 1
            if now - start >= 2:
                fps = round(frames / (now - start), 1)
                frames, start = 0, now
            epoch = int(now + self.offset) if self.offset else 0
            with self.lock:
                if cfg is not self.settings:
                    break
                self.frame = jpeg
                self.stats = {
                    "fps": fps,
                    "detections": detections,
                    "enhanced": enhanced,
                    "brightness": round(light),
                    "recording": bool(self.rec.active),
                }
                clip = self.rec.feed(now, jpeg)
                if armed(cfg, epoch):
                    kind = self.policy.evaluate(
                        now,
                        cfg,
                        detections,
                        moved,
                        gray.std() < 5 and light < 25,
                        bool(self.rec.active),
                    )
                    if kind:
                        self.rec.start(kind, epoch, now)
                else:
                    self.policy = Policy()
            if clip:
                self.store.save(*clip)
            time.sleep(max(0, 0.1 - (time.monotonic() - now)))
