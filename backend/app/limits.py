"""Stop oversized or anonymous uploads before their body is read (FastAPI parses it before the route runs)."""
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

from .api import tokens
from .config import get_settings


def max_body() -> int:
    return int(get_settings().max_upload_mb * 1.4 * 1024 * 1024) + 1024 * 1024  # base64 overhead + form


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH"):
            return await self.app(scope, receive, send)
        request, limit = Request(scope), max_body()
        path = scope["path"]
        try:
            if path == "/mcp" or (path.startswith("/agent/") and not path.startswith("/agent/drop/")):
                tokens.require(request)
            if int(request.headers.get("content-length") or 0) > limit:
                raise HTTPException(413, "request too large")
        except HTTPException as e:
            return await JSONResponse({"detail": e.detail}, e.status_code, headers=e.headers)(scope, receive, send)
        except ValueError:
            return await JSONResponse({"detail": "bad content-length"}, 400)(scope, receive, send)
        got = 0

        async def counted():  # chunked requests carry no length
            nonlocal got
            message = await receive()
            got += len(message.get("body", b""))
            if got > limit:
                raise HTTPException(413, "request too large")
            return message

        await self.app(scope, counted, send)
