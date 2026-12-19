import hmac
import secrets
import time
from collections import defaultdict, deque

import aiohttp
from aiohttp import web

SESSION = "__Host-ipc"
TTL = 8 * 3600
SECURITY = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; media-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
}


class Auth:
    def __init__(self, state, cfg, port):
        self.cfg = cfg
        self.port = port
        self.cookie = SESSION + str(port)
        self.password = (state / "admin.txt").read_bytes().strip()
        if len(self.password) < 16:
            raise ValueError("Missing gateway password")
        self.sessions = {}
        self.attempts = defaultdict(deque)

    def valid(self, r):
        return self.sessions.get(r.cookies.get(self.cookie), 0) > time.monotonic()

    @web.middleware
    async def guard(self, r, handler):
        if r.host not in [ip + ":" + str(self.port) for ip in self.cfg["host"]]:
            raise web.HTTPForbidden()
        if (r.method == "POST" or r.path == "/api/audio") and r.headers.get(
            "Origin"
        ) != "https://" + r.host:
            raise web.HTTPForbidden()
        if (
            r.path.startswith("/api/")
            and r.path not in ("/api/login", "/api/session")
            and not self.valid(r)
        ):
            raise web.HTTPUnauthorized()
        try:
            return await handler(r)
        except aiohttp.ClientResponseError as e:
            raise web.HTTPConflict() from e
        except (TimeoutError, aiohttp.ClientError) as exc:
            raise web.HTTPServiceUnavailable() from exc
        except (ValueError, KeyError, TypeError) as exc:
            raise web.HTTPBadRequest() from exc

    async def login(self, r):
        now = time.monotonic()
        for key in list(self.attempts):
            if not self.attempts[key] or self.attempts[key][-1] < now - 60:
                del self.attempts[key]
        tries = self.attempts[r.remote]
        while tries and tries[0] < now - 60:
            tries.popleft()
        if len(tries) >= 6:
            raise web.HTTPTooManyRequests()
        tries.append(now)
        data = await r.json()
        if not isinstance(data, dict) or not hmac.compare_digest(
            self.password, str(data.get("password", "")).encode()
        ):
            raise web.HTTPUnauthorized()
        tries.clear()
        token = secrets.token_urlsafe(32)
        self.sessions = {k: v for k, v in self.sessions.items() if v > now}
        self.sessions[token] = now + TTL
        resp = web.json_response(True)
        resp.set_cookie(
            self.cookie,
            token,
            max_age=TTL,
            secure=True,
            httponly=True,
            samesite="Strict",
            path="/",
        )
        return resp

    async def logout(self, r):
        self.sessions.pop(r.cookies.get(self.cookie), None)
        resp = web.json_response(True)
        resp.del_cookie(self.cookie, path="/", secure=True, httponly=True, samesite="Strict")
        return resp
