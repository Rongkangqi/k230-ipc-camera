"""Verify pinned HTTPS and concurrent JPEG delivery. Never write or print camera frames."""

import argparse
import asyncio
import hashlib
import json
import ssl
import time

import aiohttp

from gateway.pair import STATE


async def run(demo, seconds):
    folder = STATE.parent / ".demo" if demo else STATE
    port = 9444 if demo else 9443
    base = f"https://127.0.0.1:{port}"
    digest = hashlib.sha256(ssl.PEM_cert_to_DER_cert((folder / "cert.pem").read_text())).digest()
    client = aiohttp.TCPConnector(ssl=aiohttp.Fingerprint(digest))
    async with aiohttp.ClientSession(
        connector=client, cookie_jar=aiohttp.CookieJar(unsafe=True), headers={"Origin": base}
    ) as http:
        async with http.post(
            base + "/api/login", json={"password": (folder / "admin.txt").read_text().strip()}
        ) as r:
            r.raise_for_status()
        try:
            for _ in range(30):
                async with http.get(base + "/api/status") as r:
                    status = await r.json()
                if status["ready"]:
                    break
                await asyncio.sleep(0.2)
            if not status["ready"]:
                raise RuntimeError("Camera offline, paused or not ready")
            end = time.monotonic() + seconds

            async def viewer(delay):
                good = bad = changes = 0
                last = None
                while time.monotonic() < end:
                    async with http.get(base + "/api/live") as r:
                        frame = await r.read()
                        if (
                            r.status == 200
                            and frame.startswith(b"\xff\xd8")
                            and frame.endswith(b"\xff\xd9")
                        ):
                            good += 1
                            changes += int(frame != last)
                            last = frame
                        else:
                            bad += 1
                    await asyncio.sleep(delay)
                return {"valid": good, "bad": bad, "changes": changes}

            views = await asyncio.gather(viewer(0.1), viewer(0.16))
            async with http.get(base + "/api/status") as r:
                final = await r.json()
            print(
                json.dumps(
                    {
                        "source": final["source"],
                        "seconds": seconds,
                        "board_fps": final["fps"],
                        "gateway_fps": final["received"],
                        "viewers": views,
                    }
                )
            )
            if not final["ready"] or any(v["bad"] or not v["valid"] for v in views):
                raise RuntimeError("Preview acceptance failed")
        finally:
            async with http.post(base + "/api/logout", json={}) as r:
                r.raise_for_status()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--demo", action="store_true")
    cli.add_argument("--seconds", type=int, default=20)
    args = cli.parse_args()
    asyncio.run(run(args.demo, args.seconds))
