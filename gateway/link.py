"""Pinned transport for trusted firmware APIs."""

import json

import aiohttp


class Link:
    def __init__(self, cfg):
        if not cfg["endpoint"].startswith("https://"):
            raise ValueError("HTTPS required")
        self.cfg = cfg

        self.pin = aiohttp.Fingerprint(bytes.fromhex(cfg["fingerprint"]))

        self.session = aiohttp.ClientSession(
            headers={"Authorization": "Bearer " + cfg["secret"]},
            timeout=aiohttp.ClientTimeout(total=9, connect=3),
            auto_decompress=False,
        )

    def open(self, path, payload=None, **kwargs):
        if isinstance(payload, dict):
            payload = json.dumps(payload).encode()
        return self.session.request(
            "GET" if payload is None else "POST",
            self.cfg["endpoint"] + path,
            data=payload,
            ssl=self.pin,
            allow_redirects=False,
            **kwargs,
        )

    async def call(self, path, payload=None):
        async with self.open(path, payload) as r:
            r.raise_for_status()
            if r.status != 200 or r.content_length is None or r.content_length > 20 * 1024**2:
                raise ValueError("invalid device response")
            return await r.read()
