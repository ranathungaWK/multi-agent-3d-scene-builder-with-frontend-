"""Keeps the local server private: only this computer and only our own pages may use it."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

LOCAL_NAMES = {"127.0.0.1", "localhost", "testserver"}
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
    "connect-src 'self'; font-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}
# A saved report has its own inline script. "sandbox" keeps that script away from this server.
REPORT_POLICY = (
    "sandbox allow-scripts; default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'"
)
OUR_HEADER = "x-scene-builder"


def refusal(request: Request) -> str:
    """Why a request is refused, or an empty text.

    The host check stops other websites that point their own name at this computer. The extra header and the origin
    check stop other websites from starting runs, which would spend money.
    """
    host = request.headers.get("host", "")
    if host.rsplit(":", 1)[0] not in LOCAL_NAMES:
        return "this address is not allowed"
    if request.method in ("GET", "HEAD"):
        return ""
    if request.headers.get(OUR_HEADER) != "1":
        return "only the Scene Builder page may do this"
    origin = request.headers.get("origin")
    if origin and origin != f"{request.url.scheme}://{host}":
        return "another website tried to do this"
    return ""


async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    problem = refusal(request)
    response = JSONResponse({"detail": problem}, 403) if problem else await call_next(request)
    for name, value in HEADERS.items():
        response.headers.setdefault(name, value)
    response.headers.setdefault("Cache-Control", "no-cache")
    return response
