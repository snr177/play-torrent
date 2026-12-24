"""Keeps other websites (and DNS-rebinding tricks) from driving this local server.

- Every request must be addressed to localhost / 127.0.0.1 (blocks DNS rebinding).
- Requests that change something must carry the X-MTL-Client header. Browsers only let
  another site send a custom header after a CORS preflight, which this server never
  approves, so cross-site requests can't reach those endpoints.
- WebSocket connections must come from a localhost page.
- Media URLs (thumbnails, library files) need a secret token; watch streams have their own.
- No other site may show these pages in a frame (clickjacking), and media tokens in URLs are
  never sent on as a Referer.
"""
from __future__ import annotations

from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import PlainTextResponse

LOCAL_HOSTS = {"127.0.0.1", "localhost"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CLIENT_HEADER = "x-mtl-client"
SECURITY_HEADERS = {
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def host_is_local(value: str | None) -> bool:
    if not value:
        return False
    hostname = urlsplit(f"//{value}").hostname
    return hostname in LOCAL_HOSTS


def origin_is_local(value: str | None) -> bool:
    if not value:
        return True  # non-browser clients (VLC, curl) send no Origin
    return urlsplit(value).hostname in LOCAL_HOSTS


class LocalOnlyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        if not host_is_local(request.headers.get("host")):
            response = PlainTextResponse("Forbidden host", status_code=403)
        elif request.method not in SAFE_METHODS and (
                request.headers.get(CLIENT_HEADER) != "1" or not origin_is_local(request.headers.get("origin"))):
            response = PlainTextResponse("Forbidden", status_code=403)
        else:
            response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response
