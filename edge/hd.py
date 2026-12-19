"""One bounded fan-out for the optional VPU process, no public RTSP port."""

import queue
import re
import subprocess
import threading
import time


class Stream:
    def __init__(self):
        self.lock = threading.Lock()
        self.clients = set()
        self.params = {}
        self.last = 0
        self.process = subprocess.Popen(["/usr/bin/ipc-main"], stdout=subprocess.PIPE)
        self.reader = threading.Thread(target=self.pump, daemon=True)
        self.reader.start()

    def pump(self):
        pipe = self.process.stdout
        while True:
            size = int.from_bytes(pipe.read(4), "big")
            if not 0 < size <= 2**21:
                break
            packet = pipe.read(size)
            if len(packet) != size:
                break
            self.send(packet)

    def send(self, packet):
        idr = False
        with self.lock:
            for nal in re.split(b"\x00\x00\x00?\x01", packet):
                if not nal:
                    continue
                kind = nal[0] & 31
                if kind in (7, 8):
                    self.params[kind] = b"\x00\x00\x00\x01" + nal
                idr |= kind == 5
            self.last = time.monotonic()
            for client in self.clients.copy():
                if client.full():
                    self.clients.remove(client)
                else:
                    client.put_nowait((idr, packet))

    def subscribe(self):
        q = queue.Queue(45)
        with self.lock:
            if len(self.clients) >= 3:
                return
            self.clients.add(q)
        try:
            synced = False
            while q in self.clients:
                key, data = q.get(timeout=3)
                if not synced:
                    if not key or len(self.params) != 2:
                        continue
                    yield self.params[7] + self.params[8]
                    synced = True
                yield data
        except queue.Empty:
            return
        finally:
            with self.lock:
                self.clients.discard(q)

    def close(self):
        self.process.terminate()
        try:
            self.process.wait(2)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.reader.join(1)
        self.process.stdout.close()
        with self.lock:
            self.clients.clear()
